"""Verify Apache-2.0 third-party license compliance and notice files."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


# @req REQ-COMP-0001
def test_third_party_licenses_and_notice_compliance() -> None:
    """Run scripts/check_licenses.py and verify LICENSE / NOTICE.md presence."""
    assert (REPO_ROOT / "LICENSE").is_file()
    assert (REPO_ROOT / "NOTICE.md").is_file()

    script_path = REPO_ROOT / "scripts" / "check_licenses.py"
    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"check_licenses.py failed:\n{result.stdout}\n{result.stderr}"
    assert "License compliance check PASSED" in result.stdout
