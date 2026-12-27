"""Player: Das Entfernen eines Tags öffnet die Vorschlagsliste nicht."""
import re
from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "videotagger" / "static" / "js"


def test_removing_tag_does_not_open_suggestions():
    js = (JS / "player.js").read_text(encoding="utf-8")
    m = re.search(r'^\$\("#chips"\)\.addEventListener\("click".*?^}\);\n', js, re.S | re.M)
    assert m
    # Der Fokus im Eingabefeld öffnet die Liste, deshalb darf das × ihn nicht setzen
    assert ".focus(" not in m.group(0)
    assert "renderSuggestions" not in m.group(0)
    assert 'input.addEventListener("focus", () => renderSuggestions());' in js
