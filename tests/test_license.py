"""Lizenz und zweisprachige README."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_mit_license_is_declared_everywhere():
    owner = re.search(r"Copyright \(c\) .+", read("LICENSE")).group()
    assert read("LICENSE").startswith("MIT License")
    assert 'license = "MIT"' in read("pyproject.toml")
    for name in ("README.md", "README.de.md", "videotagger/static/js/settings.js"):
        assert owner in read(name), name


def test_readme_links_point_to_existing_files_and_headings():
    for name in ("README.md", "README.de.md"):
        text = read(name)
        anchors = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", text, re.M)}
        for link in re.findall(r"\]\((?!https?:)([^)]+)\)", text):
            assert link[1:] in anchors if link.startswith("#") else (ROOT / link).exists(), f"{name}: {link}"
