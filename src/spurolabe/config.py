"""Project configuration loader and validation for .spurolabe/config.toml."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

# Restrict dashboard server binding strictly to loopback addresses for safety.
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

DEFAULT_MODEL_PATHS = [".spurolabe/model"]
DEFAULT_DECISION_PATHS = [".spurolabe/docs/decisions"]
DEFAULT_ATTACHMENT_PATHS = [".spurolabe/attachments"]
DEFAULT_LOCALE_PATHS = [".spurolabe/locales"]
DEFAULT_SRC_PATHS = ["src"]
DEFAULT_TEST_PATHS = [
    "tests",
    "**/__tests__/**",
    "**/test/**",
    "**/*.test.*",
    "**/*.spec.*",
    "**/*_test.*",
]
DEFAULT_EXCLUDES = [
    ".git",
    ".venv",
    "node_modules",
    "dist",
    "build",
    "target",
    ".spurolabe/reports",
]
DEFAULT_JUNIT_XML = [".spurolabe/reports/junit/*.xml"]
DEFAULT_MODEL_LANGUAGE = "en"
DEFAULT_MODEL_LOCALES: list[str] = []
DEFAULT_MAX_SNIPPET_LINES = 40
DEFAULT_CODE_ATTRIBUTION_MODE: Literal["off", "file", "reachability"] = "reachability"
DEFAULT_CODE_ATTRIBUTION_SCOPE: Literal["all", "changed"] = "all"
DEFAULT_CODE_ATTRIBUTION_ENFORCEMENT: Literal["warn", "fail", "fail_on_new"] = "warn"
DEFAULT_CODE_ATTRIBUTION_COVERAGE_ENFORCEMENT: Literal["warn", "fail", "fail_on_new"] = "warn"
DEFAULT_CODE_ATTRIBUTION_COVERAGE_REPORTS = [
    ".spurolabe/reports/coverage/*.xml",
    ".spurolabe/reports/coverage/*.info",
    ".spurolabe/reports/coverage/*.lcov",
]
DEFAULT_CODE_ATTRIBUTION_IGNORE = [
    "**/__init__.py",
    "**/*.d.ts",
    "**/types/**",
]
VALID_CODE_ATTRIBUTION_MODES = frozenset({"off", "file", "reachability"})
VALID_CODE_ATTRIBUTION_SCOPES = frozenset({"all", "changed"})
VALID_CODE_ATTRIBUTION_ENFORCEMENTS = frozenset({"warn", "fail", "fail_on_new"})

# Restrict locale codes to safe filename segments so `<lang>.yaml` cannot traverse directories.
LOCALE_CODE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")


class ConfigNotFoundError(FileNotFoundError):
    """Raised when .spurolabe/config.toml is missing in a workspace."""


class ConfigValidationError(ValueError):
    """Raised when .spurolabe/config.toml contains invalid types or unsafe settings."""


@dataclass(slots=True)
class DashboardConfig:
    """Local web dashboard server settings."""

    host: str = "127.0.0.1"
    port: int = 8765


@dataclass(slots=True)
class CodeAttributionConfig:
    """Bottom-up multi-language code attribution and unmodeled code detection settings."""

    mode: Literal["off", "file", "reachability"] = DEFAULT_CODE_ATTRIBUTION_MODE
    scope: Literal["all", "changed"] = DEFAULT_CODE_ATTRIBUTION_SCOPE
    enforcement: Literal["warn", "fail", "fail_on_new"] = DEFAULT_CODE_ATTRIBUTION_ENFORCEMENT
    ignore: list[str] = field(default_factory=lambda: list(DEFAULT_CODE_ATTRIBUTION_IGNORE))
    # Cobertura XML / LCOV report globs for dynamic line-coverage analysis.
    coverage_reports: list[str] = field(
        default_factory=lambda: list(DEFAULT_CODE_ATTRIBUTION_COVERAGE_REPORTS)
    )
    coverage_enforcement: Literal["warn", "fail", "fail_on_new"] = (
        DEFAULT_CODE_ATTRIBUTION_COVERAGE_ENFORCEMENT
    )


@dataclass(slots=True)
class SpurolabeConfig:
    """Parsed project-level configuration from .spurolabe/config.toml."""

    model_paths: list[str] = field(default_factory=lambda: list(DEFAULT_MODEL_PATHS))
    decision_paths: list[str] = field(default_factory=lambda: list(DEFAULT_DECISION_PATHS))
    attachment_paths: list[str] = field(default_factory=lambda: list(DEFAULT_ATTACHMENT_PATHS))
    locale_paths: list[str] = field(default_factory=lambda: list(DEFAULT_LOCALE_PATHS))
    src_paths: list[str] = field(default_factory=lambda: list(DEFAULT_SRC_PATHS))
    test_paths: list[str] = field(default_factory=lambda: list(DEFAULT_TEST_PATHS))
    exclude: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDES))
    junit_xml: list[str] = field(default_factory=lambda: list(DEFAULT_JUNIT_XML))
    model_language: str = DEFAULT_MODEL_LANGUAGE
    model_locales: list[str] = field(default_factory=lambda: list(DEFAULT_MODEL_LOCALES))
    max_snippet_lines: int = DEFAULT_MAX_SNIPPET_LINES
    strict: bool = False
    link_root: str = ""
    dashboard: DashboardConfig = field(default_factory=DashboardConfig)
    code_attribution: CodeAttributionConfig = field(default_factory=CodeAttributionConfig)


# @func FUNC-API-0001
def validate_loopback_host(host: str) -> str:
    """Ensure the dashboard server binds only to a local loopback interface."""
    if not isinstance(host, str):
        raise ConfigValidationError("dashboard.host must be a string.")
    normalized = host.strip().lower()
    if normalized not in LOOPBACK_HOSTS:
        allowed = ", ".join(sorted(LOOPBACK_HOSTS))
        raise ConfigValidationError(
            f"Unsafe dashboard.host '{host}'. Only loopback hosts are allowed ({allowed})."
        )
    return normalized


def validate_locale_code(code: str, *, key: str = "model_locales") -> str:
    """Validate that a locale code is a safe filename segment (e.g. 'en', 'ja', 'pt-BR')."""
    if not isinstance(code, str):
        raise ConfigValidationError(f"Config key '{key}' entries must be strings.")
    normalized = code.strip()
    if not normalized or not LOCALE_CODE_PATTERN.match(normalized):
        raise ConfigValidationError(
            f"Invalid locale code '{code}' in '{key}'. "
            "Use ASCII letters, digits, '_' or '-' (e.g. 'ja', 'es', 'pt-BR')."
        )
    return normalized


def _validate_str_list(data: dict[str, Any], key: str, default: list[str]) -> list[str]:
    """Read an optional list of non-empty strings from TOML data."""
    if key not in data:
        return list(default)
    value = data[key]
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigValidationError(f"Config key '{key}' must be an array of strings.")
    return [item for item in value]


def load_config(workspace_root: Path | str, *, require_file: bool = True) -> SpurolabeConfig:
    """Load and validate <workspace_root>/.spurolabe/config.toml using tomllib."""
    root = Path(workspace_root).resolve()
    config_path = root / ".spurolabe" / "config.toml"

    if not config_path.is_file():
        if require_file:
            raise ConfigNotFoundError(
                f"Configuration file not found: {config_path}. Run 'spurolabe init' first."
            )
        return SpurolabeConfig()

    try:
        raw = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigValidationError(f"Invalid TOML in {config_path}: {exc}") from exc

    strict = raw.get("strict", False)
    if not isinstance(strict, bool):
        raise ConfigValidationError("Config key 'strict' must be a boolean.")

    model_language = raw.get("model_language", DEFAULT_MODEL_LANGUAGE)
    if not isinstance(model_language, str) or not model_language.strip():
        raise ConfigValidationError("Config key 'model_language' must be a non-empty string.")

    raw_model_locales = _validate_str_list(raw, "model_locales", DEFAULT_MODEL_LOCALES)
    model_locales: list[str] = []
    seen_locales: set[str] = set()
    for raw_code in raw_model_locales:
        validated = validate_locale_code(raw_code, key="model_locales")
        lowered = validated.lower()
        if lowered not in seen_locales:
            seen_locales.add(lowered)
            model_locales.append(validated)

    max_snippet_lines = raw.get("max_snippet_lines", DEFAULT_MAX_SNIPPET_LINES)
    if (
        isinstance(max_snippet_lines, bool)
        or not isinstance(max_snippet_lines, int)
        or max_snippet_lines < 1
    ):
        raise ConfigValidationError("Config key 'max_snippet_lines' must be an integer >= 1.")

    link_root = raw.get("link_root", "")
    if not isinstance(link_root, str):
        raise ConfigValidationError("Config key 'link_root' must be a string.")

    dash_raw = raw.get("dashboard", {})
    if not isinstance(dash_raw, dict):
        raise ConfigValidationError("Config section '[dashboard]' must be a table.")

    host = validate_loopback_host(dash_raw.get("host", "127.0.0.1"))
    port = dash_raw.get("port", 8765)
    if isinstance(port, bool) or not isinstance(port, int) or not (1 <= port <= 65535):
        raise ConfigValidationError(
            "Config key 'dashboard.port' must be an integer between 1 and 65535."
        )

    attr_raw = raw.get("code_attribution", {})
    if not isinstance(attr_raw, dict):
        raise ConfigValidationError("Config section '[code_attribution]' must be a table.")

    attr_mode = attr_raw.get("mode", DEFAULT_CODE_ATTRIBUTION_MODE)
    if not isinstance(attr_mode, str) or attr_mode not in VALID_CODE_ATTRIBUTION_MODES:
        allowed_modes = ", ".join(sorted(VALID_CODE_ATTRIBUTION_MODES))
        raise ConfigValidationError(
            f"Config key 'code_attribution.mode' must be one of: {allowed_modes}."
        )

    attr_scope = attr_raw.get("scope", DEFAULT_CODE_ATTRIBUTION_SCOPE)
    if not isinstance(attr_scope, str) or attr_scope not in VALID_CODE_ATTRIBUTION_SCOPES:
        allowed_scopes = ", ".join(sorted(VALID_CODE_ATTRIBUTION_SCOPES))
        raise ConfigValidationError(
            f"Config key 'code_attribution.scope' must be one of: {allowed_scopes}."
        )

    attr_enforcement = attr_raw.get("enforcement", DEFAULT_CODE_ATTRIBUTION_ENFORCEMENT)
    if (
        not isinstance(attr_enforcement, str)
        or attr_enforcement not in VALID_CODE_ATTRIBUTION_ENFORCEMENTS
    ):
        allowed_enf = ", ".join(sorted(VALID_CODE_ATTRIBUTION_ENFORCEMENTS))
        raise ConfigValidationError(
            f"Config key 'code_attribution.enforcement' must be one of: {allowed_enf}."
        )

    attr_ignore = _validate_str_list(attr_raw, "ignore", DEFAULT_CODE_ATTRIBUTION_IGNORE)
    attr_coverage_reports = _validate_str_list(
        attr_raw, "coverage_reports", DEFAULT_CODE_ATTRIBUTION_COVERAGE_REPORTS
    )
    attr_coverage_enforcement = attr_raw.get(
        "coverage_enforcement", DEFAULT_CODE_ATTRIBUTION_COVERAGE_ENFORCEMENT
    )
    if (
        not isinstance(attr_coverage_enforcement, str)
        or attr_coverage_enforcement not in VALID_CODE_ATTRIBUTION_ENFORCEMENTS
    ):
        allowed_enf = ", ".join(sorted(VALID_CODE_ATTRIBUTION_ENFORCEMENTS))
        raise ConfigValidationError(
            f"Config key 'code_attribution.coverage_enforcement' must be one of: {allowed_enf}."
        )

    return SpurolabeConfig(
        model_paths=_validate_str_list(raw, "model_paths", DEFAULT_MODEL_PATHS),
        decision_paths=_validate_str_list(raw, "decision_paths", DEFAULT_DECISION_PATHS),
        attachment_paths=_validate_str_list(raw, "attachment_paths", DEFAULT_ATTACHMENT_PATHS),
        locale_paths=_validate_str_list(raw, "locale_paths", DEFAULT_LOCALE_PATHS),
        src_paths=_validate_str_list(raw, "src_paths", DEFAULT_SRC_PATHS),
        test_paths=_validate_str_list(raw, "test_paths", DEFAULT_TEST_PATHS),
        exclude=_validate_str_list(raw, "exclude", DEFAULT_EXCLUDES),
        junit_xml=_validate_str_list(raw, "junit_xml", DEFAULT_JUNIT_XML),
        model_language=model_language.strip(),
        model_locales=model_locales,
        max_snippet_lines=max_snippet_lines,
        strict=strict,
        link_root=link_root,
        dashboard=DashboardConfig(host=host, port=port),
        code_attribution=CodeAttributionConfig(
            mode=attr_mode,  # type: ignore[arg-type]
            scope=attr_scope,  # type: ignore[arg-type]
            enforcement=attr_enforcement,  # type: ignore[arg-type]
            ignore=attr_ignore,
            coverage_reports=attr_coverage_reports,
            coverage_enforcement=attr_coverage_enforcement,  # type: ignore[arg-type]
        ),
    )
