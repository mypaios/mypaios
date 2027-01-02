"""Regression tests for the December 2026 security pass."""

import importlib.util
import stat
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from core.auth import AuthManager
from routes.cookbook_helpers import _validate_remote_host, _validate_token

ROOT = Path(__file__).resolve().parents[1]


def _setup_module():
    spec = importlib.util.spec_from_file_location("setup_hardening_test", ROOT / "setup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_unattended_setup_keeps_the_password_out_of_the_output(tmp_path, monkeypatch, capsys):
    setup_module = _setup_module()
    monkeypatch.setattr(setup_module, "DATA_DIR", str(tmp_path))
    monkeypatch.delenv("PAIOS_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("PAIOS_ADMIN_USER", raising=False)
    monkeypatch.setenv("PAIOS_SKIP_ADMIN_PROMPT", "1")
    assert setup_module.create_default_admin() == "created"

    file = tmp_path / "first-login-password.txt"
    password = file.read_text(encoding="utf-8").strip()
    assert len(password) >= 20
    assert password not in capsys.readouterr().out
    if setup_module.os.name != "nt":
        assert stat.S_IMODE(file.stat().st_mode) == 0o600

    auth = AuthManager(str(tmp_path / "auth.json"))
    assert auth.verify_password("admin", password)
    assert not auth.change_password("admin", "wrong", "another-password")
    assert file.exists()
    assert auth.change_password("admin", password, "another-password")
    assert not file.exists()


@pytest.mark.parametrize("host", ["me@box\n", "me@box\nrm -rf x", "-oProxyCommand@box", "me@-box", "me@box;id"])
def test_remote_host_cannot_carry_a_second_line_or_an_ssh_option(host):
    with pytest.raises(HTTPException):
        _validate_remote_host(host)


def test_normal_remote_host_and_token_still_work():
    assert _validate_remote_host("me_1@gpu-box.local") == "me_1@gpu-box.local"
    assert _validate_token("hf_AbC123") == "hf_AbC123"
    with pytest.raises(HTTPException):
        _validate_token("hf_AbC123\n")


def _shell_client(user=None, configured=False):
    from types import SimpleNamespace
    from routes.shell_routes import setup_shell_routes

    app = FastAPI()
    app.include_router(setup_shell_routes())
    if configured:
        app.state.auth_manager = SimpleNamespace(is_configured=True, is_admin=lambda u: u == "boss")

        @app.middleware("http")
        async def who(request, call_next):
            request.state.current_user = user
            return await call_next(request)
    return TestClient(app)


def test_run_code_passes_quotes_and_lines_through_unchanged():
    client = _shell_client()
    code = "text = '''a \"b\" $HOME `id`\nsecond'''\nprint(text)"
    r = client.post("/api/shell/run-code", json={"language": "python", "code": code}).json()
    assert r["exit_code"] == 0
    assert r["stdout"].splitlines() == ['a "b" $HOME `id`', "second"]

    r = client.post("/api/shell/run-code", json={"language": "bash", "code": "echo one\necho 'two' >&2\nexit 3"}).json()
    assert (r["stdout"].strip(), r["stderr"].strip(), r["exit_code"]) == ("one", "two", 3)


def test_run_code_is_for_admins_and_known_languages_only():
    body = {"language": "python", "code": "print(1)"}
    assert _shell_client("guest", True).post("/api/shell/run-code", json=body).status_code == 403
    assert _shell_client("boss", True).post("/api/shell/run-code", json=body).status_code == 200
    assert _shell_client().post("/api/shell/run-code", json={"language": "ruby", "code": "1"}).status_code == 422


def test_preview_opened_in_its_own_tab_is_sandboxed():
    from routes.artifact_routes import _ARTIFACT_CSP

    sandbox = [p.strip() for p in _ARTIFACT_CSP.split(";") if p.strip().startswith("sandbox")]
    assert len(sandbox) == 1
    assert "allow-same-origin" not in sandbox[0]
