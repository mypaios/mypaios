"""First-run Ollama detection.

A fresh install used to open with "No models available" even when Ollama was
already running on the same machine. This module registers that local server
once, so the first screen is a working chat.

Rules:
- Only runs by itself when NO endpoint exists, and only once per install. An
  owner who deletes the endpoint later does not get it back uninvited.
- Only ever contacts the configured/loopback Ollama address. No LAN scan.
- Set OLLAMA_AUTODETECT=false to turn the automatic run off.
"""
from __future__ import annotations

import json
import logging
import os
import uuid
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

SETTING_DONE = "ollama_autodetect_done"

# Good small all-rounders, best first. Matched on the name before the tag.
_PREFERRED = ("qwen3", "granite4", "lfm2.5", "qwen3.5", "gemma4", "ministral-3", "llama3.2", "llama3.1")
_MIN_GB, _MAX_GB = 1.5, 12.0


def running_in_docker() -> bool:
    if os.path.exists("/.dockerenv"):
        return True
    try:
        with open("/proc/1/cgroup", "r", encoding="utf-8", errors="ignore") as fh:
            cg = fh.read()
        return any(marker in cg for marker in ("docker", "containerd", "kubepods"))
    except Exception:
        return False


def default_ollama_url() -> str:
    """OpenAI-compatible base URL of the Ollama server this install should use."""
    url = os.getenv("OLLAMA_BASE_URL") or os.getenv("OLLAMA_URL")
    if url:
        return url
    host = "host.docker.internal" if running_in_docker() else "127.0.0.1"
    return f"http://{host}:11434/v1"


def _root(url: str) -> str:
    url = url.rstrip("/")
    return url[:-3] if url.endswith("/v1") else url


def list_local_models(url: str, timeout: float = 3.0) -> List[Dict[str, Any]]:
    """Installed models as [{name, size_gb}]; [] when Ollama is not reachable.

    Ollama also lists `*-cloud` entries, which run on Ollama's servers. They are
    left out: nothing should leave the machine without the owner choosing it.
    """
    try:
        r = httpx.get(f"{_root(url)}/api/tags", timeout=timeout)
        r.raise_for_status()
        rows = (r.json() or {}).get("models") or []
    except Exception as e:  # noqa: BLE001
        logger.info("Ollama not reachable at %s: %s", _root(url), type(e).__name__)
        return []
    out = []
    for m in rows:
        name = str(m.get("name") or "")
        if not name or m.get("remote_host") or name.endswith("cloud"):
            continue
        out.append({"name": name, "size_gb": int(m.get("size") or 0) / 1e9})
    return out


def pick_default_model(models: List[Dict[str, Any]]) -> str:
    """A small, capable chat model, so the first reply is quick."""
    from src.endpoint_resolver import _NON_CHAT_MODEL

    chat = [m for m in models if not any(p in m["name"].lower() for p in _NON_CHAT_MODEL)]
    if not chat:
        return ""
    fits = [m for m in chat if _MIN_GB <= m["size_gb"] <= _MAX_GB]
    for family in _PREFERRED:
        match = [m for m in fits if m["name"].split(":")[0].split("/")[-1] == family]
        if match:
            return max(match, key=lambda m: m["size_gb"])["name"]
    general = [m for m in fits if "coder" not in m["name"].lower()]
    return min(general or fits or chat, key=lambda m: m["size_gb"])["name"]


def register_local_ollama(automatic: bool = False) -> Dict[str, Any]:
    """Register the local Ollama server. Returns {found, added, models, model}."""
    from core.database import ModelEndpoint, SessionLocal
    from src.settings import load_settings, save_settings

    result: Dict[str, Any] = {"found": False, "added": False, "models": [], "model": ""}
    if automatic:
        if os.getenv("OLLAMA_AUTODETECT", "true").strip().lower() in ("false", "0", "no"):
            return result
        if load_settings().get(SETTING_DONE):
            return result

    url = default_ollama_url()
    db = SessionLocal()
    try:
        if automatic and db.query(ModelEndpoint.id).first():
            return result
        models = list_local_models(url)
        if not models:
            return result
        names = [m["name"] for m in models]
        result.update(found=True, models=names, model=pick_default_model(models))

        # Same server may already be stored as localhost or 127.0.0.1.
        known = {url, url.replace("127.0.0.1", "localhost"), url.replace("localhost", "127.0.0.1")}
        ep: Optional[Any] = db.query(ModelEndpoint).filter(ModelEndpoint.base_url.in_(known)).first()
        if ep is None:
            ep = ModelEndpoint(id=str(uuid.uuid4())[:8], name="Ollama (this computer)",
                               base_url=url, endpoint_kind="local", model_type="llm")
            db.add(ep)
            result["added"] = True
        ep.is_enabled = True
        ep.cached_models = json.dumps(names)
        db.commit()
        ep_id = ep.id
    finally:
        db.close()

    settings = load_settings()
    if not settings.get("default_endpoint_id"):
        settings["default_endpoint_id"] = ep_id
        settings["default_model"] = result["model"]
    settings[SETTING_DONE] = True
    save_settings(settings)
    logger.info("Ollama registered: %d model(s), default %s", len(names), result["model"])
    return result
