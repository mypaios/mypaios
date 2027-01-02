"""Removing a user erases what they owned, and nothing of anybody else."""

import io
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import core.database as database
import core.user_data as user_data
from src.memory import MemoryManager
from src.upload_handler import UploadHandler


def _upload(name, data):
    return SimpleNamespace(filename=name, file=io.BytesIO(data), content_type="image/png")


_PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32


def test_only_the_deleted_person_is_erased(tmp_path, monkeypatch):
    import routes.prefs_routes as prefs
    import routes.personal_routes as personal

    engine = create_engine(f"sqlite:///{tmp_path / 'app.db'}")
    database.Base.metadata.create_all(engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(database, "DATABASE_URL", f"sqlite:///{tmp_path / 'app.db'}")
    monkeypatch.setattr(user_data, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr("routes.video_routes.VIDEO_DIR", tmp_path / "videos")
    monkeypatch.setattr("services.user_activity_log._LOG_PATH", str(tmp_path / "activity.jsonl"))
    monkeypatch.setattr(prefs, "PREFS_FILE", str(tmp_path / "prefs.json"))
    monkeypatch.setattr(personal, "UPLOADS_DIR", str(tmp_path / "personal"))
    (tmp_path / "prefs.json").write_text(json.dumps({"_users": {"ann": {"a": 1}, "ben": {"b": 1}}}))
    (tmp_path / "deep_research").mkdir()

    memories = MemoryManager(str(tmp_path))
    uploads = UploadHandler(str(tmp_path), str(tmp_path / "uploads"))
    db = database.SessionLocal()
    mail = sqlite3.connect(tmp_path / "mail.db")
    mail.execute("CREATE TABLE summaries (owner TEXT, body TEXT)")
    entries, files = [], {}
    for name in ("ann", "ben"):
        db.add(database.Note(id=name, owner=name, title=name))
        db.add(database.CalendarCal(id=name, owner=name, name=name))
        db.add(database.ModelEndpoint(id=name, owner=name, name=name, base_url="http://localhost"))
        mail.execute("INSERT INTO summaries VALUES (?, 'x')", (name,))
        entries.append(memories.add_entry(f"{name} likes tea", owner=name))
        files[name] = uploads.save_upload(_upload("a.png", _PNG + name.encode()), "1", owner=name)["path"]
        (tmp_path / "deep_research" / f"{name}.json").write_text(json.dumps({"owner": name}))
    memories.save(entries)
    db.commit()
    mail.commit()

    assert user_data.erase_user_data("Ann", "boss", others=["ben"], memories=memories, uploads=uploads) == []

    for model in (database.Note, database.CalendarCal):
        assert [o for (o,) in db.query(model.owner)] == ["ben"]
    assert sorted(o for (o,) in db.query(database.ModelEndpoint.owner)) == ["ben", "boss"]
    assert mail.execute("SELECT owner FROM summaries").fetchall() == [("ben",)]
    assert [e["owner"] for e in memories.load_all()] == ["ben"]
    assert list(json.loads((tmp_path / "prefs.json").read_text())["_users"]) == ["ben"]
    assert [p.name for p in (tmp_path / "deep_research").iterdir()] == ["ben.json"]
    assert [Path(files[n]).exists() for n in ("ann", "ben")] == [False, True]


def test_a_program_named_like_a_picture_is_refused(tmp_path):
    uploads = UploadHandler(str(tmp_path), str(tmp_path / "uploads"))
    with pytest.raises(HTTPException) as e:
        uploads.save_upload(_upload("picture.jpg", b"MZ\x90\0" + b"\0" * 64), "1", owner="ann")
    assert e.value.status_code == 400
