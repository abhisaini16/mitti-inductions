"""Live end-to-end tests against Mitti with Abhi's login. Read-only. Skipped unless MITTI_E2E=1.
   MITTI_E2E=1 pytest -q cli_anything/mitti/tests/test_full_e2e.py"""
import json
import os
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("MITTI_E2E") != "1", reason="live test: set MITTI_E2E=1")
BIN = shutil.which("cli-anything-mitti") or shutil.which("mitti")


def run(*args, timeout=180):
    r = subprocess.run([BIN, "--json", *args], capture_output=True, text=True, timeout=timeout)
    assert r.returncode == 0, r.stderr[-500:]
    return json.loads(r.stdout)


def test_status():
    d = run("status")
    assert d["account"]["email"] and d["training"]["total"] >= 1


def test_courses_and_certificates():
    cs = run("courses")
    assert cs and all("state" in c for c in cs)
    certs = run("certificates", "list")
    assert isinstance(certs, list)


def test_certificate_download(tmp_path):
    certs = run("certificates", "list")
    if not certs:
        pytest.skip("no certificates")
    run("certificates", "download", certs[0]["title"], "--out", str(tmp_path))
    pdfs = list(tmp_path.glob("*.pdf"))
    assert pdfs and pdfs[0].read_bytes()[:4] == b"%PDF"


def test_inductions_list_and_flow():
    rows = run("inductions", "list")
    assert len(rows) >= 10
    f = run("inductions", "flow", rows[0]["title"])
    assert f["coverage"]


def test_reads_do_not_leak_tokens():
    r = subprocess.run([BIN, "--json", "profile"], capture_output=True, text=True, timeout=120)
    assert "eyJ" not in r.stdout and "access_token" not in r.stdout


def test_reset_password_dry_run_only():
    d = run("reset-password", "Abhi", "--dry-run")
    assert d["dryRun"] is True
