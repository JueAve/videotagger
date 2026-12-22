"""Helfer der Build-Skripte (packaging/gemeinsam.sh)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HELFER = ROOT / "packaging" / "gemeinsam.sh"
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(os.name == "nt" or not BASH, reason="braucht bash")


def bash(code, **env):
    return subprocess.run([BASH, "-c", f'set -euo pipefail; . "{HELFER}"; {code}'],
                          capture_output=True, text=True, env={**os.environ, **env})


def falsches_curl(tmp_path, erlaubt):
    """curl-Ersatz: nur Adressen mit „erlaubt“ sind erreichbar, alles andere wie HTTP 403."""
    curl = tmp_path / "curl"
    curl.write_text(f'#!/bin/sh\ncase "$*" in *{erlaubt}*) exit 0;; esac\nexit 22\n')
    curl.chmod(0o755)
    return {"PATH": f"{tmp_path}:{os.environ['PATH']}", "CONDA_KANAL": ""}


@pytest.mark.parametrize("host", ["conda.anaconda.org", "repo.prefix.dev"])
def test_erreichbare_quelle_wird_gewaehlt(tmp_path, host):
    r = bash('waehle_conda_kanal linux-64; echo "$CONDA_KANAL"', **falsches_curl(tmp_path, host))
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[-1] == f"https://{host}/conda-forge"


def test_keine_quelle_erreichbar(tmp_path):
    r = bash("waehle_conda_kanal linux-64", **falsches_curl(tmp_path, "gibt-es-nicht"))
    assert r.returncode == 1
    assert "Keine Paketquelle" in r.stderr


def test_eigener_spiegel_hat_vorrang():
    r = bash('waehle_conda_kanal linux-64; echo "$CONDA_KANAL"', CONDA_KANAL="https://spiegel.example/cf")
    assert r.stdout.strip() == "https://spiegel.example/cf"


def test_fehlende_programme_werden_genannt():
    r = bash("brauche bash gibtesnicht123")
    assert r.returncode == 1
    assert "sudo apt install gibtesnicht123" in r.stderr


@pytest.mark.parametrize("skript", ["release.sh", "packaging/gemeinsam.sh", "packaging/appimage/build.sh",
                                    "packaging/windows/build.sh"])
def test_syntax(skript):
    assert subprocess.run([BASH, "-n", str(ROOT / skript)]).returncode == 0
