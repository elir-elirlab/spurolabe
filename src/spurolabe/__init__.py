"""Spurolabe package root defining package metadata and adapter constants."""

import tomllib
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _package_version
from pathlib import Path


def _load_version() -> str:
    """Resolve package version from installed metadata, falling back to pyproject.toml."""
    try:
        return _package_version("spurolabe")
    except PackageNotFoundError:
        parents = Path(__file__).resolve().parents
        if len(parents) > 2:
            pyproject_path = parents[2] / "pyproject.toml"
            if pyproject_path.is_file():
                data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
                project_version = data.get("project", {}).get("version")
                if isinstance(project_version, str) and project_version:
                    return project_version
        return "0.0.0+unknown"


# Single source of truth is [project].version in pyproject.toml.
__version__ = _load_version()

# Version string written into Common IR v0.2.0 toolchain.adapter_version.
ADAPTER_VERSION = "0.2.0"

__all__ = ["ADAPTER_VERSION", "__version__"]
