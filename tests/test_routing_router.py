"""Local-first / cost-aware router tests.

The rules worth locking down are the ones that fail *silently* if broken:
ordering (local before free before cheapest paid), and the two honesty rules —
an unknown price must never sort as cheap, and paid candidates must disappear
rather than be picked when there's no allowance to spend.
"""
import pytest

from services.routing import (
    TIER_LOCAL,
    TIER_FREE,
    TIER_PAID,
    TIER_UNKNOWN,
    classify_candidate,
    order_candidates,
    plan_route,
)

LOCAL = ("http://localhost:11434/v1/chat/completions", "qwen3-coder:30b", {})
FREE = ("https://openrouter.ai/api/v1/chat/completions", "some/model:free", {})
CHEAP = ("https://openrouter.ai/api/v1/chat/completions", "cheap/model", {})
PRICEY = ("https://openrouter.ai/api/v1/chat/completions", "pricey/model", {})
MYSTERY = ("https://openrouter.ai/api/v1/chat/completions", "nobody/knows-this-model", {})

_PRICES = {
    "some/model:free": {"in_per_m": 0.0, "out_per_m": 0.0, "source": "catalog"},
    "cheap/model": {"in_per_m": 0.10, "out_per_m": 0.30, "source": "catalog"},
    "pricey/model": {"in_per_m": 15.0, "out_per_m": 75.0, "source": "catalog"},
}


@pytest.fixture(autouse=True)
def stub_prices(monkeypatch):
    """Price lookups come from a fixture, not the network or the live DB."""
    import services.routing.router as r

    def fake_price_for(url, model):
        from services.pricing.pricebook import is_local_url
        if is_local_url(url):
            return {"in_per_m": 0.0, "out_per_m": 0.0, "source": "local"}, True
        return _PRICES.get(model), False

    monkeypatch.setattr(r, "_price_for", fake_price_for)


def test_local_is_free_tier_zero():
    row = classify_candidate(LOCAL)
    assert row["tier"] == TIER_LOCAL
    assert row["est_cost_usd"] == 0.0


def test_zero_priced_cloud_model_is_free_not_paid():
    assert classify_candidate(FREE)["tier"] == TIER_FREE


def test_unpriced_model_is_unknown_not_free():
    row = classify_candidate(MYSTERY)
    assert row["tier"] == TIER_UNKNOWN
    assert row["est_cost_usd"] is None


def test_ordering_is_local_then_free_then_cheapest_paid_then_unknown():
    ordered = order_candidates([MYSTERY, PRICEY, FREE, CHEAP, LOCAL])
    assert [r["tier"] for r in ordered] == [
        TIER_LOCAL, TIER_FREE, TIER_PAID, TIER_PAID, TIER_UNKNOWN
    ]
    # Within paid, cheapest first.
    paid = [r for r in ordered if r["tier"] == TIER_PAID]
    assert paid[0]["model"] == "cheap/model"
    assert paid[1]["model"] == "pricey/model"


def test_unknown_price_never_outranks_a_known_paid_model():
    """The trap: treating None as 0 would put the mystery model first."""
    ordered = order_candidates([MYSTERY, PRICEY])
    assert ordered[0]["model"] == "pricey/model"
    assert ordered[-1]["model"] == "nobody/knows-this-model"


def test_plan_prefers_local_and_needs_no_approval():
    plan = plan_route([PRICEY, LOCAL])
    assert plan["chosen"]["model"] == "qwen3-coder:30b"
    assert plan["needs_approval"] is False
    assert "locally" in plan["why"]


def test_plan_free_needs_no_approval_but_warns_about_rate_limits():
    plan = plan_route([CHEAP, FREE])
    assert plan["tier"] == TIER_FREE
    assert plan["needs_approval"] is False
    assert "rate-limited" in plan["why"]


def test_plan_paid_requires_approval_and_explains_cost():
    plan = plan_route([CHEAP], allowance={"remaining_usd": 1.0, "exhausted": False})
    assert plan["tier"] == TIER_PAID
    assert plan["needs_approval"] is True
    assert plan["est_cost_usd"] > 0
    assert "cheapest paid" in plan["why"]


def test_exhausted_allowance_blocks_paid_and_falls_back_to_local():
    plan = plan_route(
        [CHEAP, LOCAL],
        allowance={"remaining_usd": 0.0, "exhausted": True},
    )
    assert plan["tier"] == TIER_LOCAL
    assert any(b["model"] == "cheap/model" for b in plan["blocked"])


def test_exhausted_allowance_with_no_local_yields_no_route_not_a_silent_spend():
    plan = plan_route([CHEAP], allowance={"remaining_usd": 0.0, "exhausted": True})
    assert plan["chosen"] is None
    assert "allowance" in plan["why"]


def test_run_costing_more_than_remaining_allowance_is_blocked():
    plan = plan_route(
        [PRICEY],
        est_input_tokens=1_000_000,
        est_output_tokens=1_000_000,
        allowance={"remaining_usd": 0.01, "exhausted": False},
    )
    assert plan["chosen"] is None
    assert "exceeds" in plan["blocked"][0]["blocked_reason"]


def test_unattended_run_cannot_pick_paid_even_with_allowance():
    plan = plan_route(
        [CHEAP, LOCAL],
        allowance={"remaining_usd": 5.0, "exhausted": False},
        allow_paid=False,
    )
    assert plan["tier"] == TIER_LOCAL


def _settings_stub(monkeypatch, **values):
    """Patch get_setting where filter_for_spend imports it (src.settings)."""
    monkeypatch.setattr("src.settings.get_setting", lambda k, *a, **kw: values.get(k))


def test_not_enforcing_never_drops_a_cloud_fallback(monkeypatch):
    """Regression: enforcement defaults OFF.

    A fresh install has a $0 allowance. If that were treated as "exhausted"
    unconditionally, every already-configured cloud fallback chain would be
    silently disabled — which is exactly what broke tests/test_llm_core_fallback
    before cloud_spend_enforce existed.
    """
    from services.routing import filter_for_spend
    _settings_stub(monkeypatch, cloud_spend_enforce=False, cloud_prefer_free_models=True)
    cands, notes = filter_for_spend([LOCAL, PRICEY, MYSTERY])
    assert notes == []
    assert PRICEY in cands and MYSTERY in cands


def test_enforcing_with_no_allowance_drops_paid_fallbacks(monkeypatch):
    from services.routing import filter_for_spend
    _settings_stub(
        monkeypatch,
        cloud_spend_enforce=True,
        cloud_prefer_free_models=True,
        cloud_spend_allowance_usd=0.0,
    )
    cands, notes = filter_for_spend([LOCAL, FREE, PRICEY])
    assert PRICEY not in cands            # costs money, nothing granted
    assert FREE in cands                  # $0, always allowed
    assert any(n["model"] == "pricey/model" for n in notes)


def test_primary_selection_is_never_reordered_or_dropped(monkeypatch):
    """The user's explicit choice stays at index 0 even when it costs money."""
    from services.routing import filter_for_spend
    _settings_stub(
        monkeypatch,
        cloud_spend_enforce=True,
        cloud_prefer_free_models=True,
        cloud_spend_allowance_usd=0.0,
    )
    cands, _ = filter_for_spend([PRICEY, LOCAL])
    assert cands[0] == PRICEY


def test_fallback_tail_is_reordered_local_first(monkeypatch):
    from services.routing import filter_for_spend
    _settings_stub(monkeypatch, cloud_spend_enforce=False, cloud_prefer_free_models=True)
    cands, _ = filter_for_spend([PRICEY, MYSTERY, CHEAP, LOCAL])
    assert cands[0] == PRICEY   # primary untouched
    assert cands[1] == LOCAL    # tail: local first
    assert cands[-1] == MYSTERY  # unknown price last


def test_auto_approve_threshold_skips_confirmation_for_tiny_runs(monkeypatch):
    import services.routing.router as r
    monkeypatch.setattr(
        "src.settings.get_setting",
        lambda k, *a, **kw: 1.0 if k == "cloud_spend_auto_approve_usd" else None,
    )
    plan = r.plan_route([CHEAP], allowance={"remaining_usd": 5.0, "exhausted": False})
    assert plan["tier"] == TIER_PAID
    assert plan["needs_approval"] is False
