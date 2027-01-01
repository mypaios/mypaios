"""What an ordinary person (signed in, not an admin) may not see or do."""

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient


class _Auth:
    is_configured = True

    def is_admin(self, name):
        return name == "boss"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    from routes.activity_routes import setup_activity_routes
    from routes.code_routes import setup_code_routes
    from routes.codex_routes import setup_codex_routes
    from routes.gateway_routes import setup_gateway_routes
    from routes.hwfit_routes import setup_hwfit_routes
    from routes.mailguard_routes import setup_mailguard_routes
    from routes import video_routes
    from services import user_activity_log
    import services.hwfit.hardware as hardware

    monkeypatch.setattr(user_activity_log, "_LOG_PATH", str(tmp_path / "log.jsonl"))
    monkeypatch.setattr(video_routes, "VIDEO_DIR", tmp_path / "videos")
    seen = []
    monkeypatch.setattr(hardware, "detect_system", lambda **kw: seen.append(kw) or {"ok": True})

    app = FastAPI()
    app.state.auth_manager = _Auth()

    @app.middleware("http")
    async def who(request: Request, call_next):
        request.state.current_user = request.headers.get("x-test-user")
        return await call_next(request)

    for router in (setup_activity_routes(), setup_code_routes(), setup_codex_routes(), setup_gateway_routes(),
                   setup_hwfit_routes(), setup_mailguard_routes(), video_routes.setup_video_routes()):
        app.include_router(router)
    c = TestClient(app)
    c.seen = seen
    return c


def _as(name):
    return {"headers": {"x-test-user": name}}


@pytest.mark.parametrize("path", [
    "/api/code/context?path=/", "/api/code/sessions", "/api/code/sessions/x", "/api/code/job?sid=x",
    "/api/mailguard/status", "/api/mailguard/rules", "/api/mailguard/decisions", "/api/mailguard/digest",
    "/api/gateway/telegram/status", "/api/hwfit/system?host=me@server", "/api/hwfit/models?host=-oProxyCommand=x",
    "/api/codex/cookbook/tasks", "/api/codex/cookbook/servers", "/api/codex/cookbook/presets",
    "/api/codex/cookbook/cached", "/api/codex/cookbook/output/serve-1",
])
def test_reading_is_for_admins(client, path):
    assert client.get(path, **_as("dave")).status_code == 403
    assert client.seen == []


@pytest.mark.parametrize("path", ["serve", "stop/serve-1", "preset/x", "adopt"])
def test_model_commands_are_for_admins(client, path):
    assert client.post(f"/api/codex/cookbook/{path}", json={"tmux_session": "a", "model": "m"}, **_as("dave")).status_code == 403


def test_own_computer_stays_visible(client):
    assert client.get("/api/hwfit/system", **_as("dave")).status_code == 200


@pytest.mark.parametrize("host", ["-oProxyCommand=touch x", "a@-oX", "a b", "a;b", "$(x)"])
def test_a_server_name_is_never_an_ssh_option(client, host):
    assert client.get("/api/hwfit/system", params={"host": host}, **_as("boss")).status_code == 400
    r = client.post("/api/codex/cookbook/adopt", json={"tmux_session": "a", "model": "m", "host": host}, **_as("boss"))
    assert r.status_code == 400
    assert client.seen == []


def test_admin_can_look_at_a_server(client):
    assert client.get("/api/hwfit/system?host=me@gpu-1.local&ssh_port=2222", **_as("boss")).status_code == 200
    assert client.seen[0]["host"] == "me@gpu-1.local"


def test_activity_log_is_each_persons_own(client):
    for name in ("carol", "dave"):
        client.post("/api/user-activity/log", json={"event_type": "click", "details": {"text": name}}, **_as(name))
    texts = lambda who: [e["details"]["text"] for e in client.get("/api/user-activity/logs", **_as(who)).json()]
    assert texts("dave") == ["dave"] and texts("boss") == []
    client.post("/api/user-activity/clear", **_as("dave"))
    assert texts("dave") == [] and texts("carol") == ["carol"]


def test_activity_panel_hides_other_peoples_words(client):
    from services import activity
    one = activity.register("chat", None, "carol's secret", ref="s1", owner="carol")
    try:
        row = lambda who: client.get("/api/activity", **_as(who)).json()["active"][-1]
        assert row("dave")["label"] == "" and row("dave")["ref"] is None
        assert row("carol")["label"] == row("boss")["label"] == "carol's secret"
    finally:
        activity.unregister(one)


def test_writing_style_is_each_persons_own(monkeypatch, tmp_path):
    import routes.prefs_routes as prefs
    import src.settings as settings
    from services import writing_style

    shared = {"email_writing_style": "old shared style"}
    monkeypatch.setattr(prefs, "PREFS_FILE", str(tmp_path / "prefs.json"))
    monkeypatch.setattr(settings, "load_settings", lambda: dict(shared))
    monkeypatch.setattr(settings, "save_settings", shared.update)
    monkeypatch.setattr(writing_style, "_is_admin", lambda o: o == "boss")
    assert writing_style.get("dave") == "" and writing_style.get("boss") == "old shared style"
    writing_style.put("dave", "short")
    assert writing_style.get("dave") == "short" and writing_style.get("boss") == "old shared style"
    writing_style.put(None, "single user")
    assert writing_style.get(None) == "single user"


def test_made_videos_are_each_persons_own(client, tmp_path):
    from routes import video_routes
    folder = tmp_path / "videos"
    for name, owner in (("a", "carol"), ("b", "dave"), ("old", "")):
        (folder / f"{name}.mp4").write_bytes(b"x")
        if owner:
            (folder / f"{name}.owner").write_text(owner)
    names = lambda who: sorted(v["filename"] for v in client.get("/api/video/library", **_as(who)).json()["videos"])
    assert names("dave") == ["b.mp4"] and names("carol") == ["a.mp4"] and names("boss") == ["old.mp4"]
    assert client.get("/api/video/file/a.mp4", **_as("dave")).status_code == 404
    assert client.get("/api/video/file/a.owner", **_as("carol")).status_code == 404
    assert client.get("/api/video/file/a.mp4", **_as("carol")).status_code == 200
    video_routes.rename_owner("carol", "caro")
    video_routes.delete_owned_by("dave")
    assert names("caro") == ["a.mp4"] and not (folder / "b.owner").exists()
