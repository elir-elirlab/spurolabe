#!/usr/bin/env python3
"""Build, inspect, and smoke-test the Spurolabe wheel across Linux, macOS, and Windows.

Uses Python standard library modules only so it can run identically in Bash and
PowerShell CI jobs without Node.js or third-party test helpers.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
import venv
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Required bundled non-Python assets checked inside the built wheel archive.
REQUIRED_WHEEL_FILES = (
    "spurolabe/schema/ir.schema.json",
    "spurolabe/dashboard/static/index.html",
    "spurolabe/dashboard/static/THIRD_PARTY_LICENSES.txt",
    "spurolabe/templates/snapshot/index.html",
    "spurolabe/templates/init/config.toml",
    "spurolabe/templates/init/reports.gitignore",
    "spurolabe/templates/init/system.sysml",
    "spurolabe/templates/init/system.ja.sysml",
    "spurolabe/templates/init/SKILL.md",
    "spurolabe/templates/init/import_skill/SKILL.md",
    "spurolabe/templates/init/references/modeling-rules.md",
    "spurolabe/templates/init/references/troubleshooting.md",
)

REQUIRED_LICENSE_FILES = ("LICENSE", "NOTICE.md", "THIRD_PARTY_LICENSES.txt")


def load_expected_version(repo_root: Path) -> str:
    """Read [project].version from pyproject.toml as the single source of truth."""
    pyproject_path = repo_root / "pyproject.toml"
    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    version = data.get("project", {}).get("version")
    if not isinstance(version, str) or not version.strip():
        raise RuntimeError(f"Could not read [project].version from {pyproject_path}")
    return version.strip()


def run_checked(cmd: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run a command with UTF-8 output decoding so Windows codepages never break parsing."""
    result = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed (exit {result.returncode}): {' '.join(cmd)}\n"
            f"--- stdout ---\n{result.stdout}\n"
            f"--- stderr ---\n{result.stderr}"
        )
    return result


def build_wheel(repo_root: Path, wheel_dir: Path) -> Path:
    """Build a single no-deps wheel into wheel_dir and return its path."""
    wheel_dir.mkdir(parents=True, exist_ok=True)
    run_checked(
        [sys.executable, "-m", "pip", "wheel", "--no-deps", str(repo_root), "-w", str(wheel_dir)]
    )
    return find_single_wheel(wheel_dir)


def find_single_wheel(wheel_dir: Path) -> Path:
    """Locate the single spurolabe wheel file inside wheel_dir."""
    wheels = sorted(wheel_dir.glob("spurolabe-*.whl"))
    if len(wheels) != 1:
        raise RuntimeError(f"Expected exactly 1 spurolabe wheel in {wheel_dir}, found: {wheels}")
    return wheels[0]


def verify_wheel_contents(wheel_path: Path, expected_version: str) -> None:
    """Verify bundled assets, license notices, metadata headers, and zero leaked cache files."""
    with zipfile.ZipFile(wheel_path) as zf:
        names = set(zf.namelist())
        snapshot_html = zf.read("spurolabe/templates/snapshot/index.html").decode("utf-8")
        meta_files = [n for n in sorted(names) if n.endswith(".dist-info/METADATA")]
        if len(meta_files) != 1:
            raise RuntimeError(f"Expected 1 .dist-info/METADATA file, found: {meta_files}")
        metadata = zf.read(meta_files[0]).decode("utf-8")

    missing_files = [path for path in REQUIRED_WHEEL_FILES if path not in names]
    if missing_files:
        raise RuntimeError(f"Missing required wheel assets: {missing_files}")

    for license_name in REQUIRED_LICENSE_FILES:
        if not any(n.endswith(f".dist-info/licenses/{license_name}") for n in names):
            raise RuntimeError(f"Missing .dist-info/licenses/{license_name} in wheel")

    if "THIRD-PARTY LICENSES" not in snapshot_html:
        raise RuntimeError("Missing embedded THIRD-PARTY LICENSES block in snapshot/index.html")

    has_js = any(
        n.startswith("spurolabe/dashboard/static/assets/") and n.endswith(".js") for n in names
    )
    has_css = any(
        n.startswith("spurolabe/dashboard/static/assets/") and n.endswith(".css") for n in names
    )
    if not has_js:
        raise RuntimeError("Missing built static JS asset in wheel")
    if not has_css:
        raise RuntimeError("Missing built static CSS asset in wheel")

    for header in (f"Version: {expected_version}", "License-Expression: Apache-2.0"):
        if header not in metadata:
            raise RuntimeError(f"Missing expected METADATA header in wheel: {header}")

    leaked_pyc = [n for n in sorted(names) if "__pycache__" in n or n.endswith(".pyc")]
    if leaked_pyc:
        raise RuntimeError(f"Unexpected cache files leaked into wheel: {leaked_pyc}")

    print(f"Verified wheel {wheel_path.name} ({len(names)} entries, 0 cache files).")


def venv_executable(venv_dir: Path, name: str) -> Path:
    """Resolve a console script or Python binary inside a venv on POSIX or Windows."""
    if os.name == "nt":
        return venv_dir / "Scripts" / f"{name}.exe"
    return venv_dir / "bin" / name


def pick_free_port() -> int:
    """Reserve and release an ephemeral localhost TCP port for the smoke-test server."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def fetch_loopback(url: str, *, timeout: float = 10.0) -> tuple[int, str]:
    """Fetch a localhost URL while bypassing ambient HTTP proxy environment variables."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as response:
        status = int(response.status)
        body = response.read().decode("utf-8", errors="replace")
        return status, body


def verify_dashboard_server(spurolabe_bin: Path, example_dir: Path, expected_version: str) -> None:
    """Launch `spurolabe dashboard --no-open`, assert HTTP 200 endpoints, and shut down cleanly."""
    port = pick_free_port()
    base_url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [
            str(spurolabe_bin),
            "dashboard",
            "--no-open",
            "--port",
            str(port),
            "--workspace",
            str(example_dir),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    try:
        # Poll /api/health until uvicorn starts listening or the process exits prematurely.
        deadline = time.monotonic() + 25.0
        health_body = ""
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                output = proc.stdout.read() if proc.stdout is not None else ""
                raise RuntimeError(
                    f"Dashboard server exited prematurely (code {proc.returncode}):\n{output}"
                )
            try:
                status, body = fetch_loopback(f"{base_url}/api/health", timeout=2.0)
                if status == 200:
                    health_body = body
                    break
            except (urllib.error.URLError, OSError):
                time.sleep(0.25)
        else:
            raise RuntimeError(f"Timed out waiting for dashboard server at {base_url}/api/health")

        health_data = json.loads(health_body)
        if health_data.get("status") != "ok" or health_data.get("version") != expected_version:
            raise RuntimeError(f"Unexpected /api/health payload: {health_data}")

        index_status, index_html = fetch_loopback(f"{base_url}/", timeout=10.0)
        has_root = 'id="root"' in index_html
        if index_status != 200 or not has_root:
            raise RuntimeError(
                f"Dashboard root HTML check failed (status={index_status}, has_root={has_root})"
            )

        ir_status, ir_body = fetch_loopback(f"{base_url}/api/ir", timeout=30.0)
        if ir_status != 200:
            raise RuntimeError(f"Dashboard /api/ir check failed (status={ir_status}): {ir_body}")
        ir_data = json.loads(ir_body)
        if "schema_version" not in ir_data:
            raise RuntimeError("Dashboard /api/ir response is missing 'schema_version'")

        print(f"Smoke test passed: dashboard ({base_url}/api/health, /, /api/ir -> HTTP 200).")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5.0)
        if proc.stdout is not None:
            proc.stdout.close()


def run_smoke_tests(wheel_path: Path, expected_version: str, repo_root: Path) -> None:
    """Install the built wheel into a clean venv and verify all core CLI commands without Node."""
    example_dir = repo_root / "examples" / "task_app"
    if not example_dir.is_dir():
        raise RuntimeError(f"Showcase workspace not found: {example_dir}")

    with tempfile.TemporaryDirectory(prefix="spurolabe-smoke-") as tmp_str:
        tmp_dir = Path(tmp_str)
        venv_dir = tmp_dir / "venv"
        init_dir = tmp_dir / "init_project"
        init_dir.mkdir()
        snapshot_html = tmp_dir / "snapshot.html"

        print(f"Creating clean virtual environment at {venv_dir}...")
        venv.EnvBuilder(with_pip=True).create(venv_dir)
        venv_python = venv_executable(venv_dir, "python")
        spurolabe_bin = venv_executable(venv_dir, "spurolabe")

        run_checked([str(venv_python), "-m", "pip", "install", str(wheel_path)])

        # 1. Version check
        version_result = run_checked([str(spurolabe_bin), "--version"])
        expected_line = f"spurolabe {expected_version}"
        if expected_line not in version_result.stdout:
            raise RuntimeError(
                f"Expected version output containing {expected_line!r}, "
                f"got {version_result.stdout!r}"
            )
        print(f"Smoke test passed: --version ({version_result.stdout.strip()}).")

        # 2. Project initialization check
        run_checked([str(spurolabe_bin), "init", "--workspace", str(init_dir)])
        for rel in (
            ".spurolabe/config.toml",
            ".spurolabe/model/system.sysml",
            ".agents/skills/spurolabe/SKILL.md",
        ):
            if not (init_dir / rel).is_file():
                raise RuntimeError(f"spurolabe init did not create expected file: {rel}")
        print("Smoke test passed: init.")

        # 3. Discover check
        run_checked(
            [str(spurolabe_bin), "discover", "--format", "summary", "--workspace", str(example_dir)]
        )
        print("Smoke test passed: discover.")

        # 4. Traceability check
        run_checked([str(spurolabe_bin), "check", "--workspace", str(example_dir)])
        print("Smoke test passed: check.")

        # 5. Standalone HTML snapshot export check
        run_checked(
            [
                str(spurolabe_bin),
                "export",
                "--format",
                "html",
                "--output",
                str(snapshot_html),
                "--workspace",
                str(example_dir),
            ]
        )
        if not snapshot_html.is_file():
            raise RuntimeError(f"Exported HTML snapshot was not created: {snapshot_html}")
        exported_text = snapshot_html.read_text(encoding="utf-8")
        if "window.__SPUROLABE_IR__" not in exported_text:
            raise RuntimeError("Exported HTML snapshot is missing window.__SPUROLABE_IR__")
        if "THIRD-PARTY LICENSES" not in exported_text:
            raise RuntimeError("Exported HTML snapshot is missing THIRD-PARTY LICENSES block")
        print("Smoke test passed: export --format html.")

        # 6. Live dashboard server check
        verify_dashboard_server(spurolabe_bin, example_dir, expected_version)


def main() -> int:
    """Parse CLI arguments, verify the wheel archive, and optionally run clean-venv smoke tests."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--wheel-dir",
        type=Path,
        default=None,
        help="Directory to build into (or read an existing wheel from when --skip-build is set).",
    )
    parser.add_argument(
        "--skip-build",
        action="store_true",
        help="Skip building a wheel and inspect the existing spurolabe-*.whl in --wheel-dir.",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Install the wheel into a fresh temporary venv and run CLI/dashboard smoke tests.",
    )
    args = parser.parse_args()

    if args.skip_build and args.wheel_dir is None:
        parser.error("--skip-build requires --wheel-dir")

    expected_version = load_expected_version(REPO_ROOT)

    if args.wheel_dir is None:
        with tempfile.TemporaryDirectory(prefix="spurolabe-wheel-") as tmp_str:
            wheel_path = build_wheel(REPO_ROOT, Path(tmp_str))
            verify_wheel_contents(wheel_path, expected_version)
            if args.smoke_test:
                run_smoke_tests(wheel_path, expected_version, REPO_ROOT)
    else:
        wheel_dir = args.wheel_dir.resolve()
        wheel_path = (
            find_single_wheel(wheel_dir) if args.skip_build else build_wheel(REPO_ROOT, wheel_dir)
        )
        verify_wheel_contents(wheel_path, expected_version)
        if args.smoke_test:
            run_smoke_tests(wheel_path, expected_version, REPO_ROOT)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
