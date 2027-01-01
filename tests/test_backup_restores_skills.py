"""A backup with skills must restore. The import called a save() that the real
SkillsManager does not have, so it stopped halfway and lost the settings after
it. The older import test used a stand-in and could not see that."""
import asyncio
import os
from unittest.mock import MagicMock

import routes.backup_routes as br
from services.memory.skills import SkillsManager


class _Req:
    def __init__(self, body):
        self._body = body

    async def json(self):
        return self._body


def _import(monkeypatch, manager, skills, user="alice"):
    monkeypatch.setattr(br, "require_admin", lambda request: None)
    monkeypatch.setattr(br, "get_current_user", lambda request: user)
    router = br.setup_backup_routes(MagicMock(), MagicMock(), manager)
    endpoint = next(r.endpoint for r in router.routes if r.path == "/api/import")
    return asyncio.run(endpoint(_Req({"skills": skills})))


def test_backup_with_skills_goes_out_and_back(monkeypatch, tmp_path):
    old = SkillsManager(str(tmp_path / "old"))
    old.add_skill(title="Make tea", description="Make tea", procedure=["Boil water", "Pour"],
                  tags=["kitchen"], source="user", owner="alice", status="published")
    new = SkillsManager(str(tmp_path / "new"))
    backup = old.load(owner="alice")
    assert _import(monkeypatch, new, backup)["imported"] == ["1 skills"]
    got = new.load(owner="alice")
    assert len(got) == 1
    for key in ("name", "description", "procedure", "tags", "source", "status", "owner", "created"):
        assert got[0][key] == backup[0][key], key
    assert _import(monkeypatch, new, backup)["imported"] == ["0 skills"]


def test_another_persons_skill_is_no_duplicate(monkeypatch, tmp_path):
    sm = SkillsManager(str(tmp_path))
    sm.add_skill(title="Make tea", source="user", owner="bob")
    _import(monkeypatch, sm, [{"title": "Make tea", "id": "make-tea", "name": "make-tea"}])
    assert len(sm.load(owner="alice")) == 1
    assert len(sm.load(owner="bob")) == 1


def test_backup_cannot_choose_a_folder_or_trust_scripts(monkeypatch, tmp_path):
    data = tmp_path / "data"
    sm = SkillsManager(str(data))
    evil = {"title": "x", "name": "../../../evil", "category": "../../out", "path": "/tmp/evil/SKILL.md",
            "trusted_exec": True, "confidence": "no number", "tags": None}
    _import(monkeypatch, sm, [evil])
    got = sm.load(owner="alice")[0]
    root = os.path.realpath(sm.skills_root)
    assert os.path.commonpath([root, os.path.realpath(got["path"])]) == root
    assert got["trusted_exec"] is False
    assert sorted(p.name for p in tmp_path.iterdir()) == ["data"]
