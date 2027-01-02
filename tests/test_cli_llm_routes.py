"""Claude and Gemini plan logins must never come back as chat models."""
import routes.cli_llm_routes as cli
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _client(monkeypatch):
    # Every CLI "is installed", so only the registry decides what is offered.
    monkeypatch.setattr(cli, "_resolve_binary", lambda name: f"/fake/{name}")
    app = FastAPI()
    app.include_router(cli.setup_cli_llm_routes())
    return TestClient(app)


def test_only_codex_is_offered(monkeypatch):
    data = _client(monkeypatch).get("/cli/v1/models").json()["data"]
    assert [m["id"] for m in data] == ["codex-cli"]


def test_removed_models_never_run_and_say_what_to_do(monkeypatch):
    async def _boom(*a, **k):
        raise AssertionError("a removed CLI was started")
    monkeypatch.setattr(cli, "_run_cli", _boom)
    client = _client(monkeypatch)
    for model in ("claude-cli", "gemini-cli"):
        r = client.post("/cli/v1/chat/completions", json={"model": model, "messages": []})
        assert r.status_code == 410
        assert "API key" in r.json()["error"]["message"]
