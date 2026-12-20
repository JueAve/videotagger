"""Schnellauswahl im Player: zuletzt verwendete Tags stehen vorne, nicht alphabetisch."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parent.parent / "videotagger" / "static" / "js"


def _function(source: str, name: str) -> str:
    """Schneidet eine Funktion der obersten Ebene aus einer JS-Datei aus."""
    m = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    assert m, name
    return m.group(0)


def test_quick_tags_are_not_sorted_by_name():
    js = (JS / "player.js").read_text(encoding="utf-8")
    body = _function(js, "renderRecent")
    assert "sort(byName)" not in body


@pytest.mark.skipif(not shutil.which("node"), reason="node nicht installiert")
def test_last_used_tag_comes_first():
    common = (JS / "common.js").read_text(encoding="utf-8")
    script = "\n".join([
        "const store = {};",
        "const localStorage = { getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; } };",
        re.search(r"^const RECENT_KEY = .*$", common, re.M).group(0),
        _function(common, "recentIds"),
        _function(common, "usageOrder"),
        _function(common, "rememberRecent"),
        # Erstes Video: B, dann A hinzugefügt (A zuletzt); vorhandenes Z war schon gespeichert
        "rememberRecent(usageOrder([{id: 1}, {id: 2}, {id: 26}], [1, 2]));",
        # Zweites Video: C hinzugefügt
        "rememberRecent(usageOrder([{id: 3}], [3]));",
        "console.log(JSON.stringify(recentIds()));",
    ])
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [3, 1, 2, 26]
