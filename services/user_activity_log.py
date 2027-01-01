"""User Activity Log Service — records user clicks, inputs, navigation, and chat back-and-forth for testing/QA."""

import json
import os
import time
import threading

try:
    from core.constants import BASE_DIR
    _LOG_PATH = os.path.join(BASE_DIR, "logs", "user-activity.jsonl")
except Exception:
    _LOG_PATH = os.path.join("logs", "user-activity.jsonl")

_lock = threading.Lock()
_MAX_BYTES = 10_000_000  # 10 MB limit
_KEEP_LINES = 10000

def log(event_type: str, details: dict, owner: str | None = None) -> None:
    """Log an activity event to logs/user-activity.jsonl."""
    try:
        rec = {
            "t": round(time.time(), 3),
            "type": event_type,
            "details": details,
            "owner": owner,
        }
        line = json.dumps(rec, ensure_ascii=False) + "\n"
        with _lock:
            os.makedirs(os.path.dirname(_LOG_PATH), exist_ok=True)
            with open(_LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line)
            
            # Trim check
            if os.path.getsize(_LOG_PATH) > _MAX_BYTES:
                _trim_logs()
    except Exception:
        pass

def _trim_logs() -> None:
    """Trim the log file to stay within limits."""
    try:
        if not os.path.exists(_LOG_PATH):
            return
        with open(_LOG_PATH, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
        if len(lines) > _KEEP_LINES:
            with open(_LOG_PATH, "w", encoding="utf-8") as f:
                f.writelines(lines[-_KEEP_LINES:])
    except Exception:
        pass

def _visible(rec: dict, viewer: str | None, is_admin: bool) -> bool:
    """A person sees their own entries. Entries without a name are the admin's."""
    owner = rec.get("owner")
    return owner == viewer if owner else is_admin


def get_logs(limit: int = 1000, viewer: str | None = None, is_admin: bool = True) -> list:
    """Read the last `limit` logs `viewer` may see (newest first). No viewer = all."""
    try:
        with open(_LOG_PATH, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except FileNotFoundError:
        return []
    except Exception:
        return []
    
    out = []
    for ln in reversed(lines):
        ln = ln.strip()
        if not ln:
            continue
        try:
            rec = json.loads(ln)
        except Exception:
            continue
        if viewer and not _visible(rec, viewer, is_admin):
            continue
        out.append(rec)
        if len(out) >= limit:
            break
    return out

def clear_logs(viewer: str | None = None, is_admin: bool = True) -> None:
    """Clear what `viewer` may see. No viewer = everything."""
    with _lock:
        if not os.path.exists(_LOG_PATH):
            return
        if not viewer:
            os.remove(_LOG_PATH)
            return
        with open(_LOG_PATH, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
        kept = []
        for ln in lines:
            try:
                if not _visible(json.loads(ln), viewer, is_admin):
                    kept.append(ln)
            except ValueError:
                continue
        tmp = _LOG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.writelines(kept)
        os.replace(tmp, _LOG_PATH)


def rename_owner(old: str, new: str) -> None:
    """A renamed person keeps their entries."""
    with _lock:
        if not os.path.exists(_LOG_PATH):
            return
        out = []
        with open(_LOG_PATH, "r", encoding="utf-8", errors="ignore") as f:
            for ln in f:
                try:
                    rec = json.loads(ln)
                except ValueError:
                    continue
                if rec.get("owner") == old:
                    rec["owner"] = new
                    ln = json.dumps(rec, ensure_ascii=False) + "\n"
                out.append(ln)
        tmp = _LOG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.writelines(out)
        os.replace(tmp, _LOG_PATH)
