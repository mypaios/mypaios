"""/api/usage/route-plan must never serialize endpoint auth headers.

The routing candidates it works from are (url, model, headers) tuples, and
those headers carry the provider API key. The handler strips the raw candidate
before returning, and this pins that down — a refactor that forwards the
candidate through would otherwise quietly publish the key to any caller of the
endpoint.

Calls the handler directly rather than via TestClient, matching the pattern in
tests/test_caldav_writeback_route.py.
"""
import asyncio
import json
from types import SimpleNamespace

import pytest

import src.endpoint_resolver as er
from routes.usage_routes import setup_usage_routes

SECRET = "sk-or-v1-THIS-MUST-NOT-APPEAR-ANYWHERE"
PAID = (
    "https://openrouter.ai/api/v1/chat/completions",
    "some/paid-model",
    {"Authorization": f"Bearer {SECRET}"},
)


def _get_handler(path_suffix):
    for r in setup_usage_routes().routes:
        if getattr(r, "path", "").endswith(path_suffix):
            return r.endpoint
    raise AssertionError(f"route {path_suffix} not found")


@pytest.fixture
def handler(monkeypatch):
    monkeypatch.setattr("src.auth_helpers.get_current_user", lambda *_a, **_k: None)
    monkeypatch.setattr("routes.usage_routes.get_current_user", lambda *_a, **_k: None)
    monkeypatch.setattr(er, "resolve_endpoint_by_id", lambda *_a, **_k: PAID)
    monkeypatch.setattr(er, "resolve_chat_fallback_candidates", lambda *_a, **_k: [PAID])
    monkeypatch.setattr(
        "src.settings.get_setting",
        lambda k, *a, **kw: {
            "default_endpoint_id": "ep1",
            "default_model": "some/paid-model",
            "cloud_spend_enforce": False,
            "cloud_prefer_free_models": True,
        }.get(k),
    )
    monkeypatch.setattr(
        "src.settings.get_user_setting",
        lambda k, owner, default="", *a, **kw: default,
    )
    return _get_handler("/route-plan")


def test_route_plan_never_returns_the_api_key(handler):
    resp = asyncio.run(handler(SimpleNamespace(headers={}, cookies={}, state=SimpleNamespace())))
    blob = json.dumps(resp, default=str)
    assert SECRET not in blob
    assert "Authorization" not in blob
    # The raw (url, model, headers) tuple must not be forwarded. Checked
    # structurally, not as a substring — "candidate" legitimately appears in
    # the human-readable `why` prose.
    for row in [resp.get("chosen"), *resp.get("alternatives", []), *resp.get("blocked", [])]:
        if row:
            assert "candidate" not in row


def test_route_plan_still_reports_the_model_it_would_use(handler):
    resp = asyncio.run(handler(SimpleNamespace(headers={}, cookies={}, state=SimpleNamespace())))
    # Stripping the key must not strip the useful part.
    assert resp["chosen"]["model"] == "some/paid-model"
    assert resp["why"]
