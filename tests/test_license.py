"""Lizenz und zweisprachige README."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_cc0_is_declared_everywhere():
    assert "CC0 1.0 Universal" in read("LICENSE")
    assert 'license = "CC0-1.0"' in read("pyproject.toml")
    for name in ("README.md", "README.de.md", "packaging/windows/LIESMICH.txt", "videotagger/static/js/settings.js"):
        assert "CC0 1.0" in read(name), name


def test_no_copyright_notice_of_our_own():
    for name in ("LICENSE", "README.md", "README.de.md", "videotagger/static/js/settings.js"):
        assert "Copyright (c)" not in read(name), name


def test_readme_links_point_to_existing_files_and_headings():
    for name in ("README.md", "README.de.md"):
        text = read(name)
        anchors = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", text, re.M)}
        for link in re.findall(r"\]\((?!https?:)([^)]+)\)", text):
            assert link[1:] in anchors if link.startswith("#") else (ROOT / link).exists(), f"{name}: {link}"
