"""First-run Ollama detection: register once, stay local, respect the owner."""
import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import core.database as database
import src.ollama_autodetect as auto
import src.settings as settings_mod


@pytest.fixture
def env(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=__import__("sqlalchemy.pool", fromlist=["StaticPool"]).StaticPool)
    database.Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    store = {}
    monkeypatch.setattr(database, "SessionLocal", Session)
    monkeypatch.setattr(settings_mod, "load_settings", lambda: dict(store))
    monkeypatch.setattr(settings_mod, "save_settings", lambda s: (store.clear(), store.update(s)))
    monkeypatch.setattr(auto, "default_ollama_url", lambda: "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(auto, "list_local_models",
                        lambda url, timeout=3.0: [{"name": "llama3.3:70b", "size_gb": 42.0},
                                                  {"name": "qwen3:8b", "size_gb": 5.2}])
    monkeypatch.delenv("OLLAMA_AUTODETECT", raising=False)
    return Session, store


def test_first_run_registers_and_sets_a_small_default(env):
    Session, store = env
    out = auto.register_local_ollama(automatic=True)
    assert out["added"] and out["model"] == "qwen3:8b"
    row = Session().query(database.ModelEndpoint).one()
    assert json.loads(row.cached_models) == ["llama3.3:70b", "qwen3:8b"]
    assert store["default_endpoint_id"] == row.id and store["default_model"] == "qwen3:8b"


def test_deleted_endpoint_does_not_come_back_by_itself(env):
    Session, _ = env
    auto.register_local_ollama(automatic=True)
    db = Session(); db.query(database.ModelEndpoint).delete(); db.commit()
    assert not auto.register_local_ollama(automatic=True)["added"]
    # but the owner can still ask for it
    assert auto.register_local_ollama()["added"]


def test_automatic_run_leaves_configured_installs_alone(env):
    Session, store = env
    db = Session()
    db.add(database.ModelEndpoint(id="x", name="mine", base_url="https://example.test/v1")); db.commit()
    assert not auto.register_local_ollama(automatic=True)["found"]
    assert store == {}


def test_opt_out(env, monkeypatch):
    monkeypatch.setenv("OLLAMA_AUTODETECT", "false")
    assert not auto.register_local_ollama(automatic=True)["found"]


def test_asking_twice_does_not_duplicate(env):
    Session, _ = env
    auto.register_local_ollama(); auto.register_local_ollama()
    assert Session().query(database.ModelEndpoint).count() == 1


def test_cloud_models_are_skipped(monkeypatch):
    class R:
        def raise_for_status(self): pass
        def json(self):
            return {"models": [{"name": "gpt-oss:120b-cloud", "size": 400}, {"name": "qwen3:8b", "size": 5.2e9}]}
    monkeypatch.setattr(auto.httpx, "get", lambda *a, **k: R())
    assert [m["name"] for m in auto.list_local_models("http://127.0.0.1:11434/v1")] == ["qwen3:8b"]
