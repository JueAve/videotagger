import re
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

import videotagger

ROOT = Path(__file__).resolve().parent.parent


def test_version_follows_date_pr_scheme():
    version = videotagger.__version__
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d+", version)
    date.fromisoformat(version.split("_")[0])


def test_package_version_is_pep440():
    # PEP 440: reine Release-Nummer aus Zahlen mit Punkten
    assert re.fullmatch(r"\d+(\.\d+)+", videotagger.__paketversion__)
    assert videotagger.__paketversion__ == videotagger.__version__.replace("-", ".").replace("_", ".")


def test_changelog_lists_current_version():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(rf"^## {re.escape(videotagger.__version__)}$", changelog, re.M)


def test_api_reports_version(client: TestClient):
    assert client.get("/api/system").json()["version"] == videotagger.__version__
