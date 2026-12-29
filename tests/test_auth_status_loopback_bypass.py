"""/api/auth/status must report the user that LOCALHOST_BYPASS acts as."""
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routes.auth_routes import setup_auth_routes


def _client(bypass_user):
    mgr = SimpleNamespace(
        status=lambda token: {"configured": True, "authenticated": False, "username": None, "is_admin": False},
        signup_enabled=False, is_admin=lambda u: u == "owner", get_privileges=lambda u: {})
    app = FastAPI()
    app.include_router(setup_auth_routes(mgr))
    app.state.loopback_bypass_user = bypass_user
    return TestClient(app)


def _status(client):
    return client.get("/api/auth/status").json()


def test_bypass_reports_the_owner():
    out = _status(_client(lambda request: "owner"))
    assert out["authenticated"] and out["is_admin"] and out["username"] == "owner"


def test_without_bypass_nobody_is_signed_in():
    out = _status(_client(lambda request: None))
    assert not out["authenticated"] and not out["is_admin"]
