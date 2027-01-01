"""Text from mail, calendars and models lands in quoted attributes too, so
every local escape helper has to cover both quote characters."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

_JS = Path(__file__).resolve().parent.parent / "static" / "js"


def test_no_helper_escapes_text_through_a_detached_element():
    # div.textContent -> div.innerHTML leaves " and ' as they are.
    bad = re.compile(r"function _?esc\w*\([^)]*\)\s*\{[^}]*innerHTML", re.S)
    assert [p.name for p in _JS.rglob("*.js") if bad.search(p.read_text(encoding="utf-8"))] == []


def test_no_helper_forgets_a_quote():
    bad = re.compile(r"_?esc\w*\s*=\s*\(?s\)?\s*=>[^\n]*\[(?![^\]]*')[^\]]*<[^\]]*\]/g")
    assert [p.name for p in _JS.rglob("*.js") if bad.search(p.read_text(encoding="utf-8"))] == []


@pytest.mark.skipif(shutil.which("node") is None, reason="node binary not on PATH")
def test_calendar_colors_cannot_leave_the_style():
    script = f"""
    import fs from 'node:fs';
    const src = fs.readFileSync({str(_JS / 'calendar' / 'utils.js')!r}, 'utf8').replace(/^import .*$/gm, '');
    const u = await import('data:text/javascript,' + encodeURIComponent(src));
    const evil = `/a'); x" onmouseover="hit()`;
    const out = [u._calBgImageUrl('bg:' + evil), u._calBgCss('bg:' + evil), u._calBgCss('red" onclick="hit()', 'blue')];
    if (out.join('').includes('"') || out[0].includes("'")) throw new Error(out.join(' | '));
    if (out[2] !== 'blue' || u._calBgCss('#5b8abf') !== '#5b8abf') throw new Error(out[2]);
    if (u._calBgImageUrl('bg:/static/a.png') !== '/static/a.png') throw new Error('plain');
    if (u._calBgImageUrl('bg:javascript:hit()') !== '') throw new Error('script');
    """
    r = subprocess.run(["node", "--input-type=module"], input=script, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


def test_closing_panels_are_left_alone():
    # Two panels used to close each other forever and freeze the page.
    src = (_JS / "panelCoordinator.js").read_text(encoding="utf-8")
    body = src[src.index("function activate(m)"):src.index("function handle(m)")]
    assert body.count("_closing.has(") == 2
