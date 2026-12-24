"""Lizenz und zweisprachige README."""
import re
from pathlib import Path

import pytest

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


def heading_anchors(text):
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", text, re.M)}


@pytest.mark.parametrize("name", ["README.md", "README.de.md", "docs/usage.md", "docs/bedienung.md"])
def test_links_and_images_point_to_existing_files_and_headings(name):
    for link in re.findall(r"\]\((?!https?:)([^)]+)\)", read(name)):
        path, _, anchor = link.partition("#")
        target = (ROOT / name).parent / path if path else ROOT / name
        assert target.exists(), f"{name}: {link}"
        if anchor:
            assert anchor in heading_anchors(target.read_text(encoding="utf-8")), f"{name}: {link}"


def test_third_party_software_is_named_in_both_readmes():
    names = re.findall(r"^([A-Za-z0-9_-]+)", read("requirements.txt"), re.M)
    names += [p.name.split(".")[0] for p in (ROOT / "videotagger/static/vendor").glob("*.js")]
    names += ["Python", "SQLite", "FFmpeg"]
    for readme, heading in (("README.md", "### Third-party software"), ("README.de.md", "### Drittsoftware")):
        section = read(readme).split(heading, 1)[1].lower()
        for name in names:
            assert f"[{name.lower()}]" in section, f"{readme}: {name}"
