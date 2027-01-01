"""Erase everything a deleted person owned.

Usernames are the ownership key, so rows left behind would also show up for
the next person who gets the same name.
"""

import json
import logging
import os
import shutil
import sqlite3
from pathlib import Path

from sqlalchemy import func

from src.constants import DATA_DIR

logger = logging.getLogger(__name__)

# Shared setup, not personal data: the admin who deletes the person takes it over.
_HANDED_OVER = {"model_endpoints"}


def _unlink(path) -> None:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


def _delete_rows(username: str, heir: str) -> list:
    """Delete owned rows from the main database. Returns their image file names."""
    from core.database import Base, CalendarCal, CalendarEvent, GalleryImage, SessionLocal

    db = SessionLocal()
    try:
        images = [f for (f,) in db.query(GalleryImage.filename).filter(func.lower(GalleryImage.owner) == username)]
        calendars = db.query(CalendarCal.id).filter(func.lower(CalendarCal.owner) == username)
        db.query(CalendarEvent).filter(CalendarEvent.calendar_id.in_(calendars.scalar_subquery())).delete(synchronize_session=False)
        for table in reversed(Base.metadata.sorted_tables):
            if "owner" not in table.c:
                continue
            mine = func.lower(table.c.owner) == username
            if table.name in _HANDED_OVER:
                db.execute(table.update().where(mine).values(owner=heir))
            else:
                db.execute(table.delete().where(mine))
        db.commit()
        return images
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _delete_side_databases(username: str) -> None:
    """Mail summaries, scheduled mail and the like live in their own SQLite files."""
    from core.database import DATABASE_URL

    main = os.path.realpath(DATABASE_URL.replace("sqlite:///", ""))
    for path in Path(DATA_DIR).glob("*.db"):
        if os.path.realpath(path) == main:
            continue
        conn = sqlite3.connect(path, timeout=10)
        try:
            for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                name = '"' + table.replace('"', '""') + '"'
                if "owner" in [c[1] for c in conn.execute(f"PRAGMA table_info({name})")]:
                    conn.execute(f"DELETE FROM {name} WHERE lower(owner) = ?", (username,))
            conn.commit()
        finally:
            conn.close()


def _delete_research(username: str) -> None:
    for path in (Path(DATA_DIR) / "deep_research").glob("*.json"):
        try:
            owner = json.loads(path.read_text(encoding="utf-8")).get("owner")
        except (OSError, ValueError, AttributeError):
            continue
        if str(owner or "").lower() == username:
            _unlink(path)


def _delete_prefs(username: str) -> None:
    from routes.prefs_routes import _load, _save

    prefs = _load()
    users = prefs.get("_users")
    if isinstance(users, dict):
        kept = {k: v for k, v in users.items() if str(k).strip().lower() != username}
        if len(kept) != len(users):
            prefs["_users"] = kept
            _save(prefs)


def _delete_personal_documents(username: str, others, index) -> None:
    from routes.personal_routes import UPLOADS_DIR, _personal_upload_dir_for_owner

    folder = _personal_upload_dir_for_owner(username)
    # Two names can lead to the same folder ("a b" and "a_b"): then it stays.
    if folder == os.path.abspath(UPLOADS_DIR) or folder in {_personal_upload_dir_for_owner(o) for o in others}:
        return
    if index is not None:
        index.remove_directory(folder)
    shutil.rmtree(folder)


def erase_user_data(username: str, heir: str, *, others=(), sessions=None, memories=None, memory_index=None, uploads=None, documents=None) -> list:
    """Erase all data of `username`. Returns the parts that failed (empty = all gone)."""
    from routes.video_routes import delete_owned_by as delete_videos
    from services import user_activity_log
    from src.generated_images import GENERATED_IMAGE_DIR

    username = username.strip().lower()

    def rows():
        for name in _delete_rows(username, heir):
            _unlink(Path(GENERATED_IMAGE_DIR) / os.path.basename(name))
        cached = getattr(sessions, "sessions", None)
        if isinstance(cached, dict):
            for sid in [s for s, v in cached.items() if str(getattr(v, "owner", "") or "").lower() == username]:
                cached.pop(sid, None)

    def memory():
        if memories is None:
            return
        entries = memories.load_all()
        gone = [e for e in entries if str(e.get("owner") or "").lower() == username]
        if gone:
            memories.save([e for e in entries if e not in gone])
            for entry in gone:
                if memory_index is not None and getattr(memory_index, "healthy", False):
                    memory_index.remove(entry["id"])

    def files():
        if uploads is not None:
            uploads.delete_owned_by(username)

    failed = []
    for label, step in (
        ("database", rows), ("mail", lambda: _delete_side_databases(username)), ("memories", memory),
        ("uploads", files), ("documents", lambda: _delete_personal_documents(username, others, documents)),
        ("research", lambda: _delete_research(username)), ("preferences", lambda: _delete_prefs(username)),
        ("videos", lambda: delete_videos(username)),
        ("activity log", lambda: user_activity_log.clear_logs(viewer=username, is_admin=False)),
    ):
        try:
            step()
        except Exception:
            logger.exception("Could not erase %s of a deleted user", label)
            failed.append(label)
    return failed
