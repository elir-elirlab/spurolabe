#!/usr/bin/env python3
"""Verify Python/npm runtime dependency licenses and bundled license artifacts.

Intended for both local pre-release checks and CI enforcement under Apache-2.0.
Uses Python standard library modules only.
"""

from __future__ import annotations

import argparse
import importlib.metadata as importlib_metadata
import json
import re
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

ALLOWED_PYTHON_LICENSES = frozenset(
    {
        "Apache-2.0",
        "MIT",
        "MIT-0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "BSD",
        "ISC",
        "PSF-2.0",
        "Python-2.0",
        "0BSD",
        "Unlicense",
        "CC0-1.0",
    }
)

ALLOWED_NPM_LICENSES = frozenset(
    {
        "MIT",
        "ISC",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "Apache-2.0",
        "0BSD",
        "MIT-0",
        "CC0-1.0",
        "Unlicense",
        "BlueOak-1.0.0",
    }
)

REQ_NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
EXTRA_MARKER_RE = re.compile(r"\bextra\s*==", re.IGNORECASE)
LICENSE_FILE_RE = re.compile(r"(?:^|/)(?:licen[sc]e|copying)(?:[._-][^/]*)?$", re.IGNORECASE)

SINGLE_LINE_LICENSE_MAP = {
    "apache-2.0": "Apache-2.0",
    "apache 2.0": "Apache-2.0",
    "apache license 2.0": "Apache-2.0",
    "apache license, version 2.0": "Apache-2.0",
    "apache software license": "Apache-2.0",
    "mit": "MIT",
    "mit license": "MIT",
    "mit-0": "MIT-0",
    "bsd-2-clause": "BSD-2-Clause",
    "bsd-3-clause": "BSD-3-Clause",
    "bsd license": "BSD",
    "bsd": "BSD",
    "isc": "ISC",
    "isc license": "ISC",
    "isc license (iscl)": "ISC",
    "psf-2.0": "PSF-2.0",
    "python software foundation license": "PSF-2.0",
    "python-2.0": "Python-2.0",
    "0bsd": "0BSD",
    "unlicense": "Unlicense",
    "cc0-1.0": "CC0-1.0",
}

CLASSIFIER_LICENSE_MAP = {
    "License :: OSI Approved :: Apache Software License": "Apache-2.0",
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: BSD License": "BSD",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: Python Software Foundation License": "PSF-2.0",
    "License :: OSI Approved :: The Unlicense (Unlicense)": "Unlicense",
    "License :: CC0 1.0 Universal (CC0 1.0) Public Domain Dedication": "CC0-1.0",
}


def normalize_pkg_name(name: str) -> str:
    """Normalize a Python distribution name per PEP 503."""
    return re.sub(r"[-_.]+", "-", name).lower()


def is_allowed_spdx(expr: str, allowed: frozenset[str]) -> bool:
    """Evaluate a simplified SPDX expression supporting parentheses, OR, and AND."""
    tokens = expr.replace("(", " ( ").replace(")", " ) ").strip().split()
    if not tokens:
        return False

    pos = 0

    def parse_primary() -> bool:
        nonlocal pos
        if pos >= len(tokens):
            return False
        token = tokens[pos]
        if token == "(":
            pos += 1
            value = parse_or()
            if pos >= len(tokens) or tokens[pos] != ")":
                return False
            pos += 1
            return value
        if token in {")", "AND", "OR"}:
            return False
        pos += 1
        return token in allowed

    def parse_and() -> bool:
        nonlocal pos
        result = parse_primary()
        while pos < len(tokens) and tokens[pos] == "AND":
            pos += 1
            rhs = parse_primary()
            result = result and rhs
        return result

    def parse_or() -> bool:
        nonlocal pos
        result = parse_and()
        while pos < len(tokens) and tokens[pos] == "OR":
            pos += 1
            rhs = parse_and()
            result = result or rhs
        return result

    ok = parse_or()
    return ok and pos == len(tokens)


def sniff_license_text(text: str) -> str | None:
    """Identify common permissive licenses from bundled dist-info license files."""
    normalized = re.sub(r"\s+", " ", text.lower())
    if "apache license" in normalized and "version 2.0" in normalized:
        return "Apache-2.0"
    if (
        "permission is hereby granted, free of charge" in normalized
        and "to deal in the software without restriction" in normalized
    ):
        return "MIT"
    if "permission to use, copy, modify, and/or distribute this software" in normalized:
        return "ISC"
    if "redistribution and use in source and binary forms" in normalized:
        if "neither the name of" in normalized or "may be used to endorse or promote" in normalized:
            return "BSD-3-Clause"
        return "BSD-2-Clause"
    if "python software foundation license" in normalized:
        return "PSF-2.0"
    return None


def detect_python_license(dist: importlib_metadata.Distribution) -> str | None:
    """Determine a package's license expression from metadata and dist-info files."""
    meta = dist.metadata

    # 1. PEP 639 License-Expression
    expr = (meta["License-Expression"] if "License-Expression" in meta else "").strip()
    if expr:
        return expr

    # 2. Legacy single-line License field
    raw_license = (meta["License"] if "License" in meta else "").strip()
    if raw_license and "\n" not in raw_license and len(raw_license) <= 80:
        if raw_license.upper() != "UNKNOWN":
            mapped = SINGLE_LINE_LICENSE_MAP.get(raw_license.lower())
            if mapped:
                return mapped
            # Return raw single-line value if it already looks like an SPDX expression.
            return raw_license

    # 3. License classifiers
    classifiers = [
        c.strip() for c in (meta.get_all("Classifier") or []) if c.strip().startswith("License ::")
    ]
    if classifiers:
        mapped_classifiers = [CLASSIFIER_LICENSE_MAP.get(c) for c in classifiers]
        if all(mapped_classifiers):
            if len(mapped_classifiers) == 1:
                return mapped_classifiers[0]
            return " OR ".join(str(m) for m in mapped_classifiers)
        return classifiers[0]

    # 4. Bundled license files inside dist-info (e.g. sigstore-models, markdown-it-py)
    detected_from_files: list[str] = []
    for file_entry in dist.files or []:
        rel = str(file_entry).replace("\\", "/")
        if ".dist-info/" not in rel or not LICENSE_FILE_RE.search(rel):
            continue
        try:
            content = file_entry.read_binary().decode("utf-8", errors="ignore")
        except OSError:
            continue
        found = sniff_license_text(content)
        if found and found not in detected_from_files:
            detected_from_files.append(found)
    if detected_from_files:
        if len(detected_from_files) == 1:
            return detected_from_files[0]
        return " AND ".join(detected_from_files)

    # 5. Multi-line License text fallback
    if raw_license and raw_license.upper() != "UNKNOWN":
        found = sniff_license_text(raw_license)
        if found:
            return found

    return None


def check_python_dependencies(repo_root: Path) -> tuple[int, list[str]]:
    """Inspect all installed runtime Python dependencies declared in pyproject.toml."""
    pyproject_path = repo_root / "pyproject.toml"
    pyproject = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    direct_deps = pyproject.get("project", {}).get("dependencies", [])

    errors: list[str] = []
    seen: set[str] = set()

    def walk(req_str: str, *, is_direct: bool) -> None:
        if ";" in req_str:
            req_part, marker_part = req_str.split(";", 1)
            has_marker = True
            if EXTRA_MARKER_RE.search(marker_part):
                return
        else:
            req_part = req_str
            has_marker = False

        match = REQ_NAME_RE.match(req_part)
        if not match:
            return
        raw_name = match.group(1)
        norm = normalize_pkg_name(raw_name)
        if norm in seen:
            return
        seen.add(norm)

        try:
            dist = importlib_metadata.distribution(raw_name)
        except importlib_metadata.PackageNotFoundError:
            if not is_direct and has_marker:
                # Optional platform/version-gated transitive dependency (e.g. colorama).
                return
            errors.append(f"[python] Missing installed runtime dependency: {raw_name}")
            return

        detected = detect_python_license(dist)
        if not detected or not is_allowed_spdx(detected, ALLOWED_PYTHON_LICENSES):
            pkg_label = f"{dist.metadata['Name']}=={dist.version}"
            errors.append(
                f"[python] Disallowed or unknown license for {pkg_label}: {detected or '(none)'}"
            )

        for child_req in dist.requires or []:
            walk(child_req, is_direct=False)

    for dep in direct_deps:
        walk(dep, is_direct=True)

    return len(seen), errors


def check_npm_dependencies(repo_root: Path) -> tuple[int, list[str]]:
    """Inspect all runtime npm dependencies recorded in frontend/package-lock.json."""
    lock_path = repo_root / "frontend" / "package-lock.json"
    lock_data = json.loads(lock_path.read_text(encoding="utf-8"))
    packages = lock_data.get("packages", {})

    checked = 0
    errors: list[str] = []
    for pkg_path, info in sorted(packages.items()):
        if not pkg_path or info.get("dev"):
            continue
        checked += 1
        name = pkg_path.removeprefix("node_modules/")
        version = info.get("version", "unknown")
        lic = (info.get("license") or "").strip()
        if not lic or not is_allowed_spdx(lic, ALLOWED_NPM_LICENSES):
            errors.append(
                f"[npm] Disallowed or unknown license for {name}@{version}: {lic or '(none)'}"
            )

    return checked, errors


def check_artifacts(repo_root: Path) -> list[str]:
    """Verify root license files, static bundle sync, JS banners, and snapshot embedding."""
    errors: list[str] = []

    for rel in ("LICENSE", "NOTICE.md", "THIRD_PARTY_LICENSES.txt"):
        p = repo_root / rel
        if not p.is_file() or not p.read_text(encoding="utf-8").strip():
            errors.append(f"[artifacts] Missing or empty required file: {rel}")

    root_third_party = repo_root / "THIRD_PARTY_LICENSES.txt"
    static_dir = repo_root / "src" / "spurolabe" / "dashboard" / "static"
    static_third_party = static_dir / "THIRD_PARTY_LICENSES.txt"
    if not static_third_party.is_file():
        errors.append(
            "[artifacts] Missing src/spurolabe/dashboard/static/THIRD_PARTY_LICENSES.txt. "
            "Run 'npm --prefix frontend run build:all'."
        )
    elif root_third_party.is_file():
        if root_third_party.read_text(encoding="utf-8") != static_third_party.read_text(
            encoding="utf-8"
        ):
            errors.append(
                "[artifacts] THIRD_PARTY_LICENSES.txt is out of sync with "
                "src/spurolabe/dashboard/static/THIRD_PARTY_LICENSES.txt. "
                "Run 'npm --prefix frontend run build:all && "
                "npm --prefix frontend run licenses:sync'."
            )

    assets_dir = static_dir / "assets"
    js_files = sorted(assets_dir.glob("*.js")) if assets_dir.is_dir() else []
    if not js_files:
        errors.append(
            "[artifacts] No built JS files found under src/spurolabe/dashboard/static/assets/."
        )
    for js_file in js_files:
        text = js_file.read_text(encoding="utf-8")
        if "THIRD_PARTY_LICENSES.txt" not in text:
            errors.append(
                "[artifacts] Built JS bundle lacks THIRD_PARTY_LICENSES.txt reference: "
                f"{js_file.name}"
            )

    snapshot_html_path = repo_root / "src" / "spurolabe" / "templates" / "snapshot" / "index.html"
    if not snapshot_html_path.is_file():
        errors.append(
            "[artifacts] Missing src/spurolabe/templates/snapshot/index.html. "
            "Run 'npm --prefix frontend run build:all'."
        )
    else:
        snap_text = snapshot_html_path.read_text(encoding="utf-8")
        required_markers = [
            "THIRD-PARTY LICENSES",
            "Copyright",
            "Permission is hereby granted",
            "Permission to use, copy, modify",
            "Redistribution and use in source and binary forms",
        ]
        for marker in required_markers:
            if marker not in snap_text:
                errors.append(
                    "[artifacts] Snapshot HTML template is missing expected license marker: "
                    f"{marker!r}"
                )

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-artifacts",
        action="store_true",
        help="Only check Python and npm runtime dependency licenses.",
    )
    args = parser.parse_args()

    py_count, py_errors = check_python_dependencies(REPO_ROOT)
    npm_count, npm_errors = check_npm_dependencies(REPO_ROOT)
    artifact_errors = [] if args.skip_artifacts else check_artifacts(REPO_ROOT)

    all_errors = py_errors + npm_errors + artifact_errors
    if all_errors:
        print("License compliance check FAILED:", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"License compliance check PASSED "
        f"(python={py_count} packages, npm={npm_count} packages, "
        f"artifacts={'skipped' if args.skip_artifacts else 'verified'})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
