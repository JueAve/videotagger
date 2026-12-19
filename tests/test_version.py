import re
from pathlib import Path

from fastapi.testclient import TestClient

import videotagger

ROOT = Path(__file__).resolve().parent.parent


def test_version_is_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+", videotagger.__version__)


def test_changelog_lists_current_version():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(rf"^## {re.escape(videotagger.__version__)} – \d{{4}}-\d{{2}}-\d{{2}}$", changelog, re.M)


def test_api_reports_version(client: TestClient):
    assert client.get("/api/system").json()["version"] == videotagger.__version__
