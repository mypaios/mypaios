"""Local-first, cost-aware model routing.

Ordering policy, always: **local → free cloud → cheapest paid → unknown
price**. Local is first on quality as much as cost here — a machine running
qwen3-coder:30b beats most free hosted models for coding and has no rate
limit — so preferring it is not a compromise.

Two honesty rules this module will not bend:

1. **An unknown price is never treated as cheap.** `get_price()` returns None
   for models we have no rate for; those sort *last*, behind known-paid ones.
   Sorting unknowns as 0 would make the cheapest-first order silently pick the
   thing most likely to be expensive.
2. **Free cloud is rate-limited, and we say so.** OpenRouter ":free" models
   allow 20 req/min and 50 req/day (1000/day only after $10 of credits has
   been bought, lifetime), then return HTTP 429. An agent loop can burn 50
   requests in one task, so free cloud is a supplement — the `why` text says
   this rather than implying free is unlimited.

The shape mirrors `services/crew/router.py`, which already does local-first
with a policy-gated cloud fallback and returns a meta dict for the audit
trail. This generalizes that to price tiers and adds an explainable decision.
"""
import logging
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

TIER_LOCAL = 0
TIER_FREE = 1
TIER_PAID = 2
TIER_UNKNOWN = 3

TIER_NAMES = {
    TIER_LOCAL: "local",
    TIER_FREE: "free",
    TIER_PAID: "paid",
    TIER_UNKNOWN: "unknown-price",
}

# Rough default shape of a request when the caller can't estimate. Only used
# for *comparing* candidates and showing an order-of-magnitude estimate, never
# for billing — real cost always comes from the provider or the PriceBook
# after the fact.
_DEFAULT_EST_INPUT_TOKENS = 2000
_DEFAULT_EST_OUTPUT_TOKENS = 600


def _price_for(url: str, model: str) -> Tuple[Optional[Dict[str, Any]], bool]:
    """(price_row, is_local) for a candidate."""
    from services.pricing import get_price
    from services.pricing.pricebook import is_local_url
    local = is_local_url(url)
    if local:
        return {"in_per_m": 0.0, "out_per_m": 0.0, "source": "local"}, True
    meta = None
    try:
        from services.usage.recorder import _lookup_model_meta
        meta = _lookup_model_meta(url, model)
    except Exception:
        meta = None
    return get_price(model, model_meta=meta, is_local=False), False


def estimate_cost(
    price: Optional[Dict[str, Any]],
    est_input_tokens: int = _DEFAULT_EST_INPUT_TOKENS,
    est_output_tokens: int = _DEFAULT_EST_OUTPUT_TOKENS,
    provider: str = "openai",
) -> Optional[float]:
    """Order-of-magnitude cost for a hypothetical request, or None if unknown."""
    from services.pricing import compute_cost
    return compute_cost(
        {"input_tokens": est_input_tokens, "output_tokens": est_output_tokens},
        price,
        provider,
    )


def classify_candidate(
    candidate: Tuple[str, str, Any],
    est_input_tokens: int = _DEFAULT_EST_INPUT_TOKENS,
    est_output_tokens: int = _DEFAULT_EST_OUTPUT_TOKENS,
) -> Dict[str, Any]:
    """Classify one (url, model, headers) candidate into a routing tier."""
    url, model = (candidate[0] or ""), (candidate[1] or "")
    price, local = _price_for(url, model)

    if local:
        tier = TIER_LOCAL
        est = 0.0
    elif price is None:
        tier = TIER_UNKNOWN
        est = None
    else:
        est = estimate_cost(price, est_input_tokens, est_output_tokens)
        free = (
            float(price.get("in_per_m") or 0) == 0.0
            and float(price.get("out_per_m") or 0) == 0.0
            and not float(price.get("request_usd") or 0)
        )
        tier = TIER_FREE if free else TIER_PAID

    return {
        "url": url,
        "model": model,
        "candidate": candidate,
        "tier": tier,
        "tier_name": TIER_NAMES[tier],
        "price_source": (price or {}).get("source"),
        "in_per_m": (price or {}).get("in_per_m"),
        "out_per_m": (price or {}).get("out_per_m"),
        "est_cost_usd": est,
    }


def order_candidates(
    candidates: List[Tuple[str, str, Any]],
    est_input_tokens: int = _DEFAULT_EST_INPUT_TOKENS,
    est_output_tokens: int = _DEFAULT_EST_OUTPUT_TOKENS,
    prefer_free: bool = True,
) -> List[Dict[str, Any]]:
    """Order candidates local → free → cheapest paid → unknown price.

    `prefer_free=False` collapses free and paid into one price-sorted group
    (free rows are $0 so they still sort first, but a caller that would rather
    take a reliable paid model than a rate-limited free one can turn the hard
    tier boundary off).
    """
    scored = [classify_candidate(c, est_input_tokens, est_output_tokens) for c in candidates]

    def sort_key(row):
        tier = row["tier"]
        if not prefer_free and tier == TIER_FREE:
            tier = TIER_PAID
        # Unknown cost must never sort as cheap — it's already tier 3, and we
        # give it +inf within its group so it stays last regardless.
        est = row["est_cost_usd"]
        return (tier, float("inf") if est is None else est, row["model"] or "")

    return sorted(scored, key=sort_key)


def filter_for_spend(
    candidates: List[Tuple[str, str, Any]],
    *,
    owner: Optional[str] = None,
    allow_paid: bool = True,
    keep_primary: bool = True,
) -> Tuple[List[Tuple[str, str, Any]], List[Dict[str, Any]]]:
    """Apply the spend policy to a fallback chain.

    Returns (candidates, notes).

    `keep_primary` deliberately leaves `candidates[0]` exactly where it is:
    that slot is the model the user actually selected, and silently rerouting
    an explicit choice — or budget-blocking it — would be worse than the spend
    it saves. The policy therefore governs the *automatic* fallbacks: they get
    ordered local → free → cheapest paid, and the ones that cost money are
    dropped when there's no allowance to spend. An AI-proposed switch away from
    the primary goes through plan_route() + user confirmation instead.
    """
    notes: List[Dict[str, Any]] = []
    if not candidates:
        return [], notes

    head = list(candidates[:1]) if keep_primary else []
    tail = list(candidates[1:]) if keep_primary else list(candidates)
    if not tail:
        return head, notes

    try:
        from src.settings import get_setting
        prefer_free = bool(get_setting("cloud_prefer_free_models"))
        enforce = bool(get_setting("cloud_spend_enforce"))
    except Exception:
        prefer_free, enforce = True, False

    # Enforcement is opt-in. With it off we only *reorder* (local-first, which
    # costs nothing and loses no capability) and never drop a candidate — a
    # fresh install has a $0 allowance, so dropping on that basis would have
    # quietly broken every already-configured cloud fallback chain.
    allowance = None
    if not enforce:
        allow_paid = True
    elif allow_paid:
        try:
            from services.usage import remaining_allowance
            allowance = remaining_allowance(owner)
            if allowance.get("exhausted"):
                allow_paid = False
        except Exception:
            allowance = None

    kept: List[Tuple[str, str, Any]] = []
    for row in order_candidates(tail, prefer_free=prefer_free):
        if row["tier"] in (TIER_PAID, TIER_UNKNOWN) and not allow_paid:
            notes.append({
                "model": row["model"],
                "tier_name": row["tier_name"],
                "dropped_reason": (
                    "allowance exhausted"
                    if (allowance or {}).get("exhausted")
                    else "no cloud spend allowance granted"
                ),
            })
            continue
        kept.append(row["candidate"])

    return head + kept, notes


def plan_route(
    candidates: List[Tuple[str, str, Any]],
    *,
    est_input_tokens: int = _DEFAULT_EST_INPUT_TOKENS,
    est_output_tokens: int = _DEFAULT_EST_OUTPUT_TOKENS,
    prefer_free: bool = True,
    allowance: Optional[Dict[str, Any]] = None,
    allow_paid: bool = True,
) -> Dict[str, Any]:
    """Choose a route and explain the choice.

    Returns a decision dict the UI can render for confirmation:
      {chosen, tier, tier_name, est_cost_usd, why, needs_approval,
       alternatives: [...], blocked: [...]}

    `allow_paid=False` (unattended runs, or no allowance left) drops paid
    candidates from consideration rather than failing — falling back to local
    keeps the app working instead of erroring out.
    """
    ordered = order_candidates(candidates, est_input_tokens, est_output_tokens, prefer_free)
    if not ordered:
        return {
            "chosen": None,
            "tier": None,
            "why": "No candidate endpoint resolved.",
            "needs_approval": False,
            "alternatives": [],
            "blocked": [],
        }

    paid_ok = allow_paid
    remaining = None
    if allowance is not None:
        remaining = allowance.get("remaining_usd")
        if allowance.get("exhausted"):
            paid_ok = False

    eligible, blocked = [], []
    for row in ordered:
        costs_money = row["tier"] in (TIER_PAID, TIER_UNKNOWN)
        if costs_money and not paid_ok:
            blocked.append({**row, "blocked_reason": (
                "allowance exhausted" if (allowance or {}).get("exhausted")
                else "paid cloud not permitted for this run"
            )})
            continue
        if (
            costs_money
            and remaining is not None
            and row["est_cost_usd"] is not None
            and row["est_cost_usd"] > remaining
        ):
            blocked.append({**row, "blocked_reason": (
                f"estimated ${row['est_cost_usd']:.4f} exceeds ${remaining:.4f} remaining"
            )})
            continue
        eligible.append(row)

    if not eligible:
        return {
            "chosen": None,
            "tier": None,
            "why": (
                "Every candidate that could run this costs money, and paid cloud "
                "isn't available right now (allowance exhausted or not granted). "
                "Add to the allowance, or configure a local model."
            ),
            "needs_approval": False,
            "alternatives": ordered,
            "blocked": blocked,
        }

    chosen = eligible[0]
    tier = chosen["tier"]

    if tier == TIER_LOCAL:
        why = (
            f"Running locally on {chosen['model']} — free, no rate limit, and "
            f"nothing leaves the machine."
        )
    elif tier == TIER_FREE:
        why = (
            f"{chosen['model']} is free on this endpoint ($0), so this run costs "
            f"nothing. Note free tiers are rate-limited (OpenRouter allows 20/min "
            f"and 50/day until $10 of credits is purchased) — on a 429 the next "
            f"candidate is used automatically."
        )
    elif tier == TIER_PAID:
        est = chosen["est_cost_usd"]
        why = (
            f"No local or free model was available, so {chosen['model']} is the "
            f"cheapest paid option that resolved"
            + (f" (~${est:.4f} for a request this size)" if est is not None else "")
            + (f"; ${remaining:.4f} of allowance remains." if remaining is not None else ".")
        )
    else:
        why = (
            f"{chosen['model']} is the only candidate available, and its price is "
            f"unknown — cost can't be estimated in advance, so it is treated as "
            f"the last resort rather than as cheap."
        )

    # Free and local never need a spend decision; anything that can cost money
    # does, unless it lands under the auto-approve threshold.
    needs_approval = tier in (TIER_PAID, TIER_UNKNOWN)
    if needs_approval:
        try:
            from src.settings import get_setting
            auto = float(get_setting("cloud_spend_auto_approve_usd") or 0.0)
        except (TypeError, ValueError):
            auto = 0.0
        est = chosen["est_cost_usd"]
        if auto > 0 and est is not None and est <= auto:
            needs_approval = False

    return {
        "chosen": chosen,
        "tier": tier,
        "tier_name": chosen["tier_name"],
        "est_cost_usd": chosen["est_cost_usd"],
        "why": why,
        "needs_approval": needs_approval,
        "alternatives": [r for r in eligible[1:]],
        "blocked": blocked,
    }
