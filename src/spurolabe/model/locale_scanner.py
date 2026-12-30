"""Sidecar translation scanner and sync engine for multilingual SysML v2 models."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from spurolabe.config import DEFAULT_LOCALE_PATHS
from spurolabe.model.ir_builder import natural_id_key
from spurolabe.model.opensysml_adapter import ModelExtractResult

CORE_SECTIONS: tuple[str, ...] = (
    "requirements",
    "functions",
    "components",
    "activities",
    "behaviors",
    "decisions",
    "actors",
    "use_cases",
)


@dataclass(slots=True)
class LocaleScanResult:
    """Normalized localization catalog and diagnostics from sidecar YAML files."""

    localization: dict[str, Any] | None = None
    diagnostics: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class LocaleSyncFileResult:
    """Per-locale sync summary returned by `sync_locale_files`."""

    locale: str
    file: str
    action: str  # created | updated | up_to_date
    added: int = 0
    stale: int = 0
    orphan: int = 0
    pruned: int = 0
    total: int = 0


@dataclass(slots=True)
class LocaleSyncReport:
    """Aggregated summary across all synced locales."""

    dry_run: bool
    prune: bool
    files: list[LocaleSyncFileResult] = field(default_factory=list)


def _normalize_text(text: str | None) -> str:
    """Normalize line endings and trim outer whitespace for stable source hashing."""
    if not text:
        return ""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def compute_source_hash(primary_text: str, description: str | None = None) -> str:
    """Compute an 8-character SHA-256 hex digest of an element's base text."""
    payload = f"{_normalize_text(primary_text)}\n{_normalize_text(description)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]


def compute_use_case_source_hash(
    title: str,
    description: str | None = None,
    objective: str | None = None,
) -> str:
    """Compute an 8-character SHA-256 hex digest of a UseCase's translatable fields."""
    payload = "\n".join(
        [
            _normalize_text(title),
            _normalize_text(description),
            _normalize_text(objective),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]


def compute_decision_source_hash(
    title: str,
    context: str | None = None,
    decision: str | None = None,
    consequences: str | None = None,
) -> str:
    """Compute an 8-character SHA-256 hex digest of an ADR's translatable fields."""
    parts = [
        _normalize_text(title),
        _normalize_text(context),
        _normalize_text(decision),
        _normalize_text(consequences),
    ]
    payload = "\n\n---\n\n".join(parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]


def _single_line_preview(text: str | None, *, limit: int = 100) -> str:
    """Collapse whitespace for concise YAML comments showing source text."""
    collapsed = " ".join((text or "").split())
    if len(collapsed) <= limit:
        return collapsed
    return f"{collapsed[: limit - 3].rstrip()}..."


def _yaml_scalar(value: str) -> str:
    """Format a scalar string safely as valid UTF-8 YAML (single-line)."""
    dumped = yaml.safe_dump(
        value,
        allow_unicode=True,
        default_flow_style=True,
        width=10_000,
    ).strip()
    if dumped.endswith("..."):
        dumped = dumped[:-3].strip()
    return dumped


def _yaml_key(key: str) -> str:
    """Format a YAML mapping key, quoting when special characters are present."""
    # Simple ASCII identifiers and IDs stay unquoted; qualified names with :: or quotes get quoted.
    if (
        key
        and all(ch.isalnum() or ch in ("-", "_") for ch in key)
        and key.lower() not in ("true", "false", "null", "yes", "no", "on", "off")
    ):
        return key
    return _yaml_scalar(key)


def _diag(
    severity: str,
    code: str,
    message: str,
    rel_file: str,
    line: int = 1,
    location: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a Diagnostic dictionary compatible with ir.schema.json."""
    resolved_loc = (
        location
        if location is not None
        else {
            "file": rel_file,
            "line": max(1, line),
            "column": None,
            "end_line": None,
            "end_column": None,
        }
    )
    return {
        "severity": severity,
        "source": "locale_scanner",
        "code": code,
        "message": message,
        "location": resolved_loc,
    }


def _repo_relative_posix(path: Path, workspace_root: Path) -> str:
    """Convert a path under workspace_root into a POSIX relative string."""
    try:
        return path.resolve().relative_to(workspace_root.resolve()).as_posix()
    except ValueError:
        return path.as_posix().lstrip("/") or path.name


def _resolve_locale_file(
    workspace_root: Path,
    locale: str,
    locale_paths: Sequence[str],
) -> tuple[Path, str, bool]:
    """Find `<locale>.yaml` across configured locale_paths, falling back to first path."""
    effective_paths = list(locale_paths) if locale_paths else list(DEFAULT_LOCALE_PATHS)
    first_candidate: Path | None = None
    for raw_dir in effective_paths:
        base_dir = Path(raw_dir)
        if not base_dir.is_absolute():
            base_dir = workspace_root / base_dir
        candidate = (base_dir / f"{locale}.yaml").resolve()
        if first_candidate is None:
            first_candidate = candidate
        if candidate.is_file():
            return candidate, _repo_relative_posix(candidate, workspace_root), True

    assert first_candidate is not None
    return first_candidate, _repo_relative_posix(first_candidate, workspace_root), False


def _clean_str(value: Any) -> str | None:
    """Return stripped non-empty string or None."""
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else None
    return None


def _clean_multiline_str(value: Any) -> str | None:
    """Normalize line endings and trim outer whitespace for multiline YAML text."""
    if isinstance(value, str):
        normalized = value.replace("\r\n", "\n").replace("\r", "\n").strip()
        return normalized if normalized else None
    return None


def _yaml_block_field(
    lines: list[str],
    *,
    indent: str,
    field_name: str,
    value: str,
) -> None:
    """Append a YAML field using literal block style (`|-`) for multiline text."""
    if "\n" in value:
        lines.append(f"{indent}{field_name}: |-")
        for line in value.split("\n"):
            lines.append(f"{indent}  {line}" if line else "")
    else:
        lines.append(f"{indent}{field_name}: {_yaml_scalar(value)}")


def _behavior_base_name(behavior: dict[str, Any]) -> str:
    """Extract the display name of a behavior state machine from its qualified name."""
    qname = str(behavior.get("qname", "")).strip()
    return qname.split("::")[-1] if qname else str(behavior.get("id", ""))


def _collect_source_items(
    extracted: ModelExtractResult,
    decisions: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Index all translatable model and ADR elements in deterministic order."""
    requirements = sorted(extracted.requirements, key=lambda r: natural_id_key(r["req_id"]))
    functions = sorted(extracted.functions, key=lambda f: natural_id_key(f["func_id"]))
    components = sorted(extracted.architecture.get("nodes", []), key=lambda n: str(n["id"]))
    activities = sorted(extracted.activities, key=lambda a: (str(a["name"]), str(a["id"])))
    behaviors = sorted(extracted.behaviors, key=lambda b: str(b["id"]))
    sorted_decisions = sorted(decisions or [], key=lambda d: natural_id_key(str(d["adr_id"])))
    actors = sorted(extracted.actors, key=lambda a: (str(a["name"]).casefold(), str(a["id"])))
    use_cases = sorted(extracted.use_cases, key=lambda u: natural_id_key(str(u["uc_id"])))
    return {
        "requirements": requirements,
        "functions": functions,
        "components": components,
        "activities": activities,
        "behaviors": behaviors,
        "decisions": sorted_decisions,
        "actors": actors,
        "use_cases": use_cases,
    }


def _count_total_core_items(source: dict[str, Any]) -> int:
    """Count core tracked items (reqs, funcs, comps, acts, behs, states, ADRs, actors, UCs)."""
    state_count = sum(len(beh.get("states", [])) for beh in source["behaviors"])
    return (
        len(source["requirements"])
        + len(source["functions"])
        + len(source["components"])
        + len(source["activities"])
        + len(source["behaviors"])
        + state_count
        + len(source["decisions"])
        + len(source["actors"])
        + len(source["use_cases"])
    )


def _load_yaml_catalog(file_path: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Load a locale YAML file safely, returning (data_dict, error_message)."""
    try:
        raw_text = file_path.read_text(encoding="utf-8").lstrip("\ufeff")
    except (OSError, UnicodeDecodeError) as exc:
        return None, f"Failed to read locale file: {exc}"

    try:
        parsed = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        return None, f"Invalid YAML syntax: {exc}"

    if parsed is None:
        return {}, None
    if not isinstance(parsed, dict):
        return None, "Locale file top-level YAML value must be a mapping."
    return parsed, None


def _get_section_dict(
    raw_data: dict[str, Any],
    section: str,
    *,
    lang: str,
    rel_file: str,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate and extract a section mapping from a loaded locale YAML dictionary."""
    if section not in raw_data or raw_data[section] is None:
        return {}
    value = raw_data[section]
    if not isinstance(value, dict):
        diagnostics.append(
            _diag(
                "warning",
                "L4_INVALID_LOCALE_FILE",
                f"[{lang}] Section '{section}' must be a YAML mapping.",
                rel_file,
            )
        )
        return {}
    return value


def _extract_string_map(raw_map: Any) -> dict[str, str]:
    """Extract a clean string-to-string dictionary from an optional YAML mapping."""
    if not isinstance(raw_map, dict):
        return {}
    result: dict[str, str] = {}
    for k, v in raw_map.items():
        if isinstance(k, str) and isinstance(v, str):
            val = v.strip()
            if val:
                result[k] = val
    return result


# @func FUNC-MOD-0011
def scan_model_locales(
    workspace_root: Path | str,
    extracted: ModelExtractResult,
    *,
    base_language: str,
    model_locales: Sequence[str],
    locale_paths: Sequence[str] = DEFAULT_LOCALE_PATHS,
    decisions: Sequence[dict[str, Any]] | None = None,
) -> LocaleScanResult:
    """Scan configured sidecar locale YAML files and detect missing/orphan/stale entries."""
    base_norm = base_language.strip() or "en"
    target_locales: list[str] = []
    seen_lower: set[str] = set()
    for raw_loc in model_locales:
        loc = raw_loc.strip()
        if not loc or loc.lower() == base_norm.lower() or loc.lower() in seen_lower:
            continue
        seen_lower.add(loc.lower())
        target_locales.append(loc)

    # Single-language modeling (default): zero overhead, no localization payload, no diagnostics.
    if not target_locales:
        return LocaleScanResult(localization=None, diagnostics=[])

    root = Path(workspace_root).resolve()
    source = _collect_source_items(extracted, decisions=decisions)
    total_core = _count_total_core_items(source)
    diagnostics: list[dict[str, Any]] = []
    locales_map: dict[str, dict[str, Any]] = {}

    for lang in target_locales:
        file_path, rel_file, exists = _resolve_locale_file(root, lang, locale_paths)
        catalog_reqs: dict[str, dict[str, Any]] = {}
        catalog_funcs: dict[str, dict[str, Any]] = {}
        catalog_comps: dict[str, dict[str, Any]] = {}
        catalog_acts: dict[str, dict[str, Any]] = {}
        catalog_behs: dict[str, dict[str, Any]] = {}
        catalog_decisions: dict[str, dict[str, Any]] = {}
        catalog_actors: dict[str, dict[str, Any]] = {}
        catalog_use_cases: dict[str, dict[str, Any]] = {}

        if not exists:
            diagnostics.append(
                _diag(
                    "info",
                    "L1_MISSING_TRANSLATION",
                    f"[{lang}] Locale file not found ({rel_file}). "
                    f"Run `spurolabe locale sync --lang {lang}` to scaffold it.",
                    rel_file,
                )
            )
            locales_map[lang] = {
                "file": rel_file,
                "stats": {
                    "total": total_core,
                    "translated": 0,
                    "missing": total_core,
                    "stale": 0,
                    "orphan": 0,
                },
                "requirements": catalog_reqs,
                "functions": catalog_funcs,
                "components": catalog_comps,
                "activities": catalog_acts,
                "behaviors": catalog_behs,
                "decisions": catalog_decisions,
                "actors": catalog_actors,
                "use_cases": catalog_use_cases,
            }
            continue

        raw_data, load_error = _load_yaml_catalog(file_path)
        if load_error is not None or raw_data is None:
            diagnostics.append(
                _diag(
                    "warning",
                    "L4_INVALID_LOCALE_FILE",
                    f"[{lang}] {load_error or 'Invalid locale file.'}",
                    rel_file,
                )
            )
            locales_map[lang] = {
                "file": rel_file,
                "stats": {
                    "total": total_core,
                    "translated": 0,
                    "missing": total_core,
                    "stale": 0,
                    "orphan": 0,
                },
                "requirements": catalog_reqs,
                "functions": catalog_funcs,
                "components": catalog_comps,
                "activities": catalog_acts,
                "behaviors": catalog_behs,
                "decisions": catalog_decisions,
                "actors": catalog_actors,
                "use_cases": catalog_use_cases,
            }
            continue

        translated = 0
        missing = 0
        stale = 0
        orphan = 0

        # 1. Requirements (title/description)
        raw_reqs = _get_section_dict(
            raw_data, "requirements", lang=lang, rel_file=rel_file, diagnostics=diagnostics
        )
        valid_req_keys: set[str] = set()
        for req in source["requirements"]:
            key = str(req["req_id"])
            valid_req_keys.add(key)
            expected_hash = compute_source_hash(str(req["title"]), req.get("description"))
            entry = raw_reqs.get(key)
            title = _clean_str(entry.get("title")) if isinstance(entry, dict) else None
            if not title:
                missing += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L1_MISSING_TRANSLATION",
                        f"[{lang}] Missing requirement translation: {key}",
                        rel_file,
                    )
                )
                continue
            desc = _clean_str(entry.get("description")) if isinstance(entry, dict) else None
            raw_hash = _clean_str(entry.get("source_hash")) if isinstance(entry, dict) else None
            is_stale = bool(raw_hash is not None and raw_hash.lower() != expected_hash)
            if is_stale:
                stale += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L3_STALE_TRANSLATION",
                        f"[{lang}] Stale requirement translation: {key} (source text changed)",
                        rel_file,
                    )
                )
            translated += 1
            catalog_reqs[key] = {"title": title, "description": desc, "stale": is_stale}
        for raw_key in sorted(str(k) for k in raw_reqs):
            if raw_key not in valid_req_keys:
                orphan += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L2_ORPHAN_TRANSLATION",
                        f"[{lang}] Orphan requirement translation: {raw_key}",
                        rel_file,
                    )
                )

        # 2. Functions (title/description)
        raw_funcs = _get_section_dict(
            raw_data, "functions", lang=lang, rel_file=rel_file, diagnostics=diagnostics
        )
        valid_func_keys: set[str] = set()
        for fn in source["functions"]:
            key = str(fn["func_id"])
            valid_func_keys.add(key)
            expected_hash = compute_source_hash(str(fn["title"]), fn.get("description"))
            entry = raw_funcs.get(key)
            title = _clean_str(entry.get("title")) if isinstance(entry, dict) else None
            if not title:
                missing += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L1_MISSING_TRANSLATION",
                        f"[{lang}] Missing function translation: {key}",
                        rel_file,
                    )
                )
                continue
            desc = _clean_str(entry.get("description")) if isinstance(entry, dict) else None
            raw_hash = _clean_str(entry.get("source_hash")) if isinstance(entry, dict) else None
            is_stale = bool(raw_hash is not None and raw_hash.lower() != expected_hash)
            if is_stale:
                stale += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L3_STALE_TRANSLATION",
                        f"[{lang}] Stale function translation: {key} (source text changed)",
                        rel_file,
                    )
                )
            translated += 1
            catalog_funcs[key] = {"title": title, "description": desc, "stale": is_stale}
        for raw_key in sorted(str(k) for k in raw_funcs):
            if raw_key not in valid_func_keys:
                orphan += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L2_ORPHAN_TRANSLATION",
                        f"[{lang}] Orphan function translation: {raw_key}",
                        rel_file,
                    )
                )

        # 3. Components (name/description)
        raw_comps = _get_section_dict(
            raw_data, "components", lang=lang, rel_file=rel_file, diagnostics=diagnostics
        )
        valid_comp_keys: set[str] = set()
        for comp in source["components"]:
            key = str(comp["id"])
            valid_comp_keys.add(key)
            expected_hash = compute_source_hash(str(comp["name"]), comp.get("description"))
            entry = raw_comps.get(key)
            name = _clean_str(entry.get("name")) if isinstance(entry, dict) else None
            if not name:
                missing += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L1_MISSING_TRANSLATION",
                        f"[{lang}] Missing component translation: {key}",
                        rel_file,
                    )
                )
                continue
            desc = _clean_str(entry.get("description")) if isinstance(entry, dict) else None
            raw_hash = _clean_str(entry.get("source_hash")) if isinstance(entry, dict) else None
            is_stale = bool(raw_hash is not None and raw_hash.lower() != expected_hash)
            if is_stale:
                stale += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L3_STALE_TRANSLATION",
                        f"[{lang}] Stale component translation: {key} (source text changed)",
                        rel_file,
                    )
                )
            translated += 1
            catalog_comps[key] = {"name": name, "description": desc, "stale": is_stale}
        for raw_key in sorted(str(k) for k in raw_comps):
            if raw_key not in valid_comp_keys:
                orphan += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L2_ORPHAN_TRANSLATION",
                        f"[{lang}] Orphan component translation: {raw_key}",
                        rel_file,
                    )
                )

        # 4. Activities (name/description + optional labels map)
        raw_acts = _get_section_dict(
            raw_data, "activities", lang=lang, rel_file=rel_file, diagnostics=diagnostics
        )
        valid_act_keys: set[str] = set()
        for act in source["activities"]:
            key = str(act["id"])
            valid_act_keys.add(key)
            expected_hash = compute_source_hash(str(act["name"]), act.get("description"))
            entry = raw_acts.get(key)
            name = _clean_str(entry.get("name")) if isinstance(entry, dict) else None
            labels = _extract_string_map(entry.get("labels")) if isinstance(entry, dict) else {}
            if not name:
                missing += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L1_MISSING_TRANSLATION",
                        f"[{lang}] Missing activity translation: {key}",
                        rel_file,
                    )
                )
                continue
            desc = _clean_str(entry.get("description")) if isinstance(entry, dict) else None
            raw_hash = _clean_str(entry.get("source_hash")) if isinstance(entry, dict) else None
            is_stale = bool(raw_hash is not None and raw_hash.lower() != expected_hash)
            if is_stale:
                stale += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L3_STALE_TRANSLATION",
                        f"[{lang}] Stale activity translation: {key} (source text changed)",
                        rel_file,
                    )
                )
            translated += 1
            catalog_acts[key] = {
                "name": name,
                "description": desc,
                "stale": is_stale,
                "labels": labels,
            }
        for raw_key in sorted(str(k) for k in raw_acts):
            if raw_key not in valid_act_keys:
                orphan += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L2_ORPHAN_TRANSLATION",
                        f"[{lang}] Orphan activity translation: {raw_key}",
                        rel_file,
                    )
                )

        # 5. Behaviors (machine name + tracked states + optional transitions map)
        raw_behs = _get_section_dict(
            raw_data, "behaviors", lang=lang, rel_file=rel_file, diagnostics=diagnostics
        )
        valid_beh_keys: set[str] = set()
        for beh in source["behaviors"]:
            beh_key = str(beh["id"])
            valid_beh_keys.add(beh_key)
            base_name = _behavior_base_name(beh)
            expected_hash = compute_source_hash(base_name, None)
            entry = raw_behs.get(beh_key)
            beh_name = _clean_str(entry.get("name")) if isinstance(entry, dict) else None
            transitions = (
                _extract_string_map(entry.get("transitions")) if isinstance(entry, dict) else {}
            )
            raw_states = entry.get("states") if isinstance(entry, dict) else None
            states_dict = raw_states if isinstance(raw_states, dict) else {}

            beh_stale = False
            if not beh_name:
                missing += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L1_MISSING_TRANSLATION",
                        f"[{lang}] Missing behavior translation: {beh_key}",
                        rel_file,
                    )
                )
            else:
                raw_hash = _clean_str(entry.get("source_hash")) if isinstance(entry, dict) else None
                beh_stale = bool(raw_hash is not None and raw_hash.lower() != expected_hash)
                if beh_stale:
                    stale += 1
                    diagnostics.append(
                        _diag(
                            "info",
                            "L3_STALE_TRANSLATION",
                            f"[{lang}] Stale behavior translation: {beh_key} (source text changed)",
                            rel_file,
                        )
                    )
                translated += 1

            catalog_states: dict[str, dict[str, Any]] = {}
            valid_state_keys: set[str] = set()
            for st in beh.get("states", []):
                st_key = str(st["id"])
                valid_state_keys.add(st_key)
                st_expected_hash = compute_source_hash(str(st["name"]), None)
                st_entry = states_dict.get(st_key)
                st_name = _clean_str(st_entry.get("name")) if isinstance(st_entry, dict) else None
                if not st_name:
                    missing += 1
                    diagnostics.append(
                        _diag(
                            "info",
                            "L1_MISSING_TRANSLATION",
                            f"[{lang}] Missing state translation: {beh_key} -> {st_key}",
                            rel_file,
                        )
                    )
                    continue
                st_hash = (
                    _clean_str(st_entry.get("source_hash")) if isinstance(st_entry, dict) else None
                )
                st_stale = bool(st_hash is not None and st_hash.lower() != st_expected_hash)
                if st_stale:
                    stale += 1
                    diagnostics.append(
                        _diag(
                            "info",
                            "L3_STALE_TRANSLATION",
                            f"[{lang}] Stale state translation: {beh_key} -> {st_key} "
                            "(source text changed)",
                            rel_file,
                        )
                    )
                translated += 1
                catalog_states[st_key] = {"name": st_name, "stale": st_stale}

            for raw_st_key in sorted(str(k) for k in states_dict):
                if raw_st_key not in valid_state_keys:
                    orphan += 1
                    diagnostics.append(
                        _diag(
                            "info",
                            "L2_ORPHAN_TRANSLATION",
                            f"[{lang}] Orphan state translation: {beh_key} -> {raw_st_key}",
                            rel_file,
                        )
                    )

            if beh_name or catalog_states or transitions:
                catalog_behs[beh_key] = {
                    "name": beh_name or base_name,
                    "stale": beh_stale,
                    "states": catalog_states,
                    "transitions": transitions,
                }

        for raw_key in sorted(str(k) for k in raw_behs):
            if raw_key not in valid_beh_keys:
                orphan += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L2_ORPHAN_TRANSLATION",
                        f"[{lang}] Orphan behavior translation: {raw_key}",
                        rel_file,
                    )
                )

        # 6. Decisions / ADRs (title + optional context/decision/consequences prose)
        raw_decisions = _get_section_dict(
            raw_data, "decisions", lang=lang, rel_file=rel_file, diagnostics=diagnostics
        )
        valid_decision_keys: set[str] = set()
        for adr in source["decisions"]:
            key = str(adr["adr_id"])
            valid_decision_keys.add(key)
            expected_hash = compute_decision_source_hash(
                str(adr["title"]),
                adr.get("context"),
                adr.get("decision"),
                adr.get("consequences"),
            )
            entry = raw_decisions.get(key)
            title = _clean_str(entry.get("title")) if isinstance(entry, dict) else None
            if not title:
                missing += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L1_MISSING_TRANSLATION",
                        f"[{lang}] Missing decision translation: {key}",
                        rel_file,
                    )
                )
                continue
            ctx = _clean_multiline_str(entry.get("context")) if isinstance(entry, dict) else None
            dec = _clean_multiline_str(entry.get("decision")) if isinstance(entry, dict) else None
            cons = (
                _clean_multiline_str(entry.get("consequences")) if isinstance(entry, dict) else None
            )
            raw_hash = _clean_str(entry.get("source_hash")) if isinstance(entry, dict) else None
            is_stale = bool(raw_hash is not None and raw_hash.lower() != expected_hash)
            if is_stale:
                stale += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L3_STALE_TRANSLATION",
                        f"[{lang}] Stale decision translation: {key} (source text changed)",
                        rel_file,
                    )
                )
            translated += 1
            catalog_decisions[key] = {
                "title": title,
                "context": ctx,
                "decision": dec,
                "consequences": cons,
                "stale": is_stale,
            }
        for raw_key in sorted(str(k) for k in raw_decisions):
            if raw_key not in valid_decision_keys:
                orphan += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L2_ORPHAN_TRANSLATION",
                        f"[{lang}] Orphan decision translation: {raw_key}",
                        rel_file,
                    )
                )

        # 7. Actors (name/description)
        raw_actors = _get_section_dict(
            raw_data, "actors", lang=lang, rel_file=rel_file, diagnostics=diagnostics
        )
        valid_actor_keys: set[str] = set()
        for actor in source["actors"]:
            key = str(actor["id"])
            valid_actor_keys.add(key)
            expected_hash = compute_source_hash(str(actor["name"]), actor.get("description"))
            entry = raw_actors.get(key)
            name_tr = _clean_str(entry.get("name")) if isinstance(entry, dict) else None
            if not name_tr:
                missing += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L1_MISSING_TRANSLATION",
                        f"[{lang}] Missing actor translation: {key}",
                        rel_file,
                    )
                )
                continue
            desc_tr = _clean_str(entry.get("description")) if isinstance(entry, dict) else None
            raw_hash = _clean_str(entry.get("source_hash")) if isinstance(entry, dict) else None
            is_stale = bool(raw_hash is not None and raw_hash.lower() != expected_hash)
            if is_stale:
                stale += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L3_STALE_TRANSLATION",
                        f"[{lang}] Stale actor translation: {key} (source text changed)",
                        rel_file,
                    )
                )
            translated += 1
            catalog_actors[key] = {
                "name": name_tr,
                "description": desc_tr,
                "stale": is_stale,
            }
        for raw_key in sorted(str(k) for k in raw_actors):
            if raw_key not in valid_actor_keys:
                orphan += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L2_ORPHAN_TRANSLATION",
                        f"[{lang}] Orphan actor translation: {raw_key}",
                        rel_file,
                    )
                )

        # 8. UseCases (title/description/objective)
        raw_use_cases = _get_section_dict(
            raw_data, "use_cases", lang=lang, rel_file=rel_file, diagnostics=diagnostics
        )
        valid_uc_keys: set[str] = set()
        for uc in source["use_cases"]:
            key = str(uc["uc_id"])
            valid_uc_keys.add(key)
            expected_hash = compute_use_case_source_hash(
                str(uc["title"]), uc.get("description"), uc.get("objective")
            )
            entry = raw_use_cases.get(key)
            title_tr = _clean_str(entry.get("title")) if isinstance(entry, dict) else None
            if not title_tr:
                missing += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L1_MISSING_TRANSLATION",
                        f"[{lang}] Missing use case translation: {key}",
                        rel_file,
                    )
                )
                continue
            desc_tr = _clean_str(entry.get("description")) if isinstance(entry, dict) else None
            obj_tr = _clean_str(entry.get("objective")) if isinstance(entry, dict) else None
            raw_hash = _clean_str(entry.get("source_hash")) if isinstance(entry, dict) else None
            is_stale = bool(raw_hash is not None and raw_hash.lower() != expected_hash)
            if is_stale:
                stale += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L3_STALE_TRANSLATION",
                        f"[{lang}] Stale use case translation: {key} (source text changed)",
                        rel_file,
                    )
                )
            translated += 1
            catalog_use_cases[key] = {
                "title": title_tr,
                "description": desc_tr,
                "objective": obj_tr,
                "stale": is_stale,
            }
        for raw_key in sorted(str(k) for k in raw_use_cases):
            if raw_key not in valid_uc_keys:
                orphan += 1
                diagnostics.append(
                    _diag(
                        "info",
                        "L2_ORPHAN_TRANSLATION",
                        f"[{lang}] Orphan use case translation: {raw_key}",
                        rel_file,
                    )
                )

        locales_map[lang] = {
            "file": rel_file,
            "stats": {
                "total": total_core,
                "translated": translated,
                "missing": missing,
                "stale": stale,
                "orphan": orphan,
            },
            "requirements": catalog_reqs,
            "functions": catalog_funcs,
            "components": catalog_comps,
            "activities": catalog_acts,
            "behaviors": catalog_behs,
            "decisions": catalog_decisions,
            "actors": catalog_actors,
            "use_cases": catalog_use_cases,
        }

    return LocaleScanResult(
        localization={
            "base_language": base_norm,
            "locales": locales_map,
        },
        diagnostics=diagnostics,
    )


def _render_simple_entry_lines(
    lines: list[str],
    *,
    indent: str,
    key: str,
    primary_field: str,
    primary_source: str,
    desc_source: str | None,
    existing: dict[str, Any] | None,
    expected_hash: str,
    extra_map_field: str | None = None,
) -> tuple[bool, bool]:
    """Append YAML lines for a requirement/function/component/activity entry.

    Returns (was_added, is_stale).
    """
    existing_primary = _clean_str(existing.get(primary_field)) if existing else None
    existing_desc = _clean_str(existing.get("description")) if existing else None
    existing_hash = _clean_str(existing.get("source_hash")) if existing else None
    is_missing = not existing_primary
    is_stale = bool(
        existing_primary and existing_hash is not None and existing_hash.lower() != expected_hash
    )

    if is_missing:
        lines.append(f"{indent}# Source: {_single_line_preview(primary_source)}")
    elif is_stale:
        lines.append(
            f"{indent}# STALE (expected source_hash: {expected_hash}) | "
            f"Source: {_single_line_preview(primary_source)}"
        )

    lines.append(f"{indent}{_yaml_key(key)}:")
    inner = f"{indent}  "
    hash_to_write = expected_hash if is_missing else (existing_hash or expected_hash)
    lines.append(f"{inner}source_hash: {_yaml_scalar(hash_to_write)}")
    lines.append(f"{inner}{primary_field}: {_yaml_scalar(existing_primary or '')}")

    if desc_source is not None or existing_desc is not None:
        if is_missing and desc_source:
            lines.append(f"{inner}# Source desc: {_single_line_preview(desc_source)}")
        lines.append(f"{inner}description: {_yaml_scalar(existing_desc or '')}")

    if extra_map_field is not None and existing is not None:
        extra_map = _extract_string_map(existing.get(extra_map_field))
        if extra_map:
            lines.append(f"{inner}{extra_map_field}:")
            for mk in sorted(extra_map):
                lines.append(f"{inner}  {_yaml_key(mk)}: {_yaml_scalar(extra_map[mk])}")

    return is_missing, is_stale


def _render_orphan_mapping_lines(
    lines: list[str],
    *,
    indent: str,
    key: str,
    value: Any,
) -> None:
    """Preserve an orphan YAML entry with an `# ORPHAN` comment."""
    lines.append(f"{indent}# ORPHAN (not found in current model; run --prune to remove)")
    dumped = yaml.safe_dump(
        {key: value},
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    ).rstrip()
    for dline in dumped.splitlines():
        lines.append(f"{indent}{dline}")


def _render_locale_yaml(
    *,
    locale: str,
    base_language: str,
    source: dict[str, Any],
    existing_data: dict[str, Any],
    prune: bool,
) -> tuple[str, int, int, int, int, int]:
    """Render deterministic, comment-annotated sidecar YAML for one locale.

    Returns (content, added, stale, orphan, pruned, total).
    """
    lines: list[str] = [
        f"locale: {_yaml_scalar(locale)}",
        f"base_language: {_yaml_scalar(base_language)}",
    ]

    added = 0
    stale = 0
    orphan = 0
    pruned = 0
    total = _count_total_core_items(source)

    def _section_map(name: str) -> dict[str, Any]:
        val = existing_data.get(name)
        return val if isinstance(val, dict) else {}

    # Requirements
    raw_reqs = _section_map("requirements")
    valid_req_ids = {str(r["req_id"]) for r in source["requirements"]}
    orphan_reqs = [k for k in sorted(raw_reqs, key=str) if str(k) not in valid_req_ids]
    if source["requirements"] or (orphan_reqs and not prune):
        lines.extend(["", "requirements:"])
        for req in source["requirements"]:
            key = str(req["req_id"])
            existing = raw_reqs.get(key) if isinstance(raw_reqs.get(key), dict) else None
            was_added, is_stale = _render_simple_entry_lines(
                lines,
                indent="  ",
                key=key,
                primary_field="title",
                primary_source=str(req["title"]),
                desc_source=req.get("description"),
                existing=existing,
                expected_hash=compute_source_hash(str(req["title"]), req.get("description")),
            )
            added += int(was_added)
            stale += int(is_stale)
        for okey in orphan_reqs:
            if prune:
                pruned += 1
            else:
                orphan += 1
                _render_orphan_mapping_lines(
                    lines, indent="  ", key=str(okey), value=raw_reqs[okey]
                )
    else:
        pruned += len(orphan_reqs) if prune else 0
        lines.extend(["", "requirements: {}"])

    # Functions
    raw_funcs = _section_map("functions")
    valid_func_ids = {str(f["func_id"]) for f in source["functions"]}
    orphan_funcs = [k for k in sorted(raw_funcs, key=str) if str(k) not in valid_func_ids]
    if source["functions"] or (orphan_funcs and not prune):
        lines.extend(["", "functions:"])
        for fn in source["functions"]:
            key = str(fn["func_id"])
            existing = raw_funcs.get(key) if isinstance(raw_funcs.get(key), dict) else None
            was_added, is_stale = _render_simple_entry_lines(
                lines,
                indent="  ",
                key=key,
                primary_field="title",
                primary_source=str(fn["title"]),
                desc_source=fn.get("description"),
                existing=existing,
                expected_hash=compute_source_hash(str(fn["title"]), fn.get("description")),
            )
            added += int(was_added)
            stale += int(is_stale)
        for okey in orphan_funcs:
            if prune:
                pruned += 1
            else:
                orphan += 1
                _render_orphan_mapping_lines(
                    lines, indent="  ", key=str(okey), value=raw_funcs[okey]
                )
    else:
        pruned += len(orphan_funcs) if prune else 0
        lines.extend(["", "functions: {}"])

    # Components
    raw_comps = _section_map("components")
    valid_comp_ids = {str(c["id"]) for c in source["components"]}
    orphan_comps = [k for k in sorted(raw_comps, key=str) if str(k) not in valid_comp_ids]
    if source["components"] or (orphan_comps and not prune):
        lines.extend(["", "components:"])
        for comp in source["components"]:
            key = str(comp["id"])
            existing = raw_comps.get(key) if isinstance(raw_comps.get(key), dict) else None
            was_added, is_stale = _render_simple_entry_lines(
                lines,
                indent="  ",
                key=key,
                primary_field="name",
                primary_source=str(comp["name"]),
                desc_source=comp.get("description"),
                existing=existing,
                expected_hash=compute_source_hash(str(comp["name"]), comp.get("description")),
            )
            added += int(was_added)
            stale += int(is_stale)
        for okey in orphan_comps:
            if prune:
                pruned += 1
            else:
                orphan += 1
                _render_orphan_mapping_lines(
                    lines, indent="  ", key=str(okey), value=raw_comps[okey]
                )
    else:
        pruned += len(orphan_comps) if prune else 0
        lines.extend(["", "components: {}"])

    # Activities
    raw_acts = _section_map("activities")
    valid_act_ids = {str(a["id"]) for a in source["activities"]}
    orphan_acts = [k for k in sorted(raw_acts, key=str) if str(k) not in valid_act_ids]
    if source["activities"] or (orphan_acts and not prune):
        lines.extend(["", "activities:"])
        for act in source["activities"]:
            key = str(act["id"])
            existing = raw_acts.get(key) if isinstance(raw_acts.get(key), dict) else None
            was_added, is_stale = _render_simple_entry_lines(
                lines,
                indent="  ",
                key=key,
                primary_field="name",
                primary_source=str(act["name"]),
                desc_source=act.get("description"),
                existing=existing,
                expected_hash=compute_source_hash(str(act["name"]), act.get("description")),
                extra_map_field="labels",
            )
            added += int(was_added)
            stale += int(is_stale)
        for okey in orphan_acts:
            if prune:
                pruned += 1
            else:
                orphan += 1
                _render_orphan_mapping_lines(
                    lines, indent="  ", key=str(okey), value=raw_acts[okey]
                )
    else:
        pruned += len(orphan_acts) if prune else 0
        lines.extend(["", "activities: {}"])

    # Behaviors
    raw_behs = _section_map("behaviors")
    valid_beh_ids = {str(b["id"]) for b in source["behaviors"]}
    orphan_behs = [k for k in sorted(raw_behs, key=str) if str(k) not in valid_beh_ids]
    if source["behaviors"] or (orphan_behs and not prune):
        lines.extend(["", "behaviors:"])
        for beh in source["behaviors"]:
            beh_key = str(beh["id"])
            base_name = _behavior_base_name(beh)
            expected_hash = compute_source_hash(base_name, None)
            existing = raw_behs.get(beh_key) if isinstance(raw_behs.get(beh_key), dict) else None
            existing_name = _clean_str(existing.get("name")) if existing else None
            existing_hash = _clean_str(existing.get("source_hash")) if existing else None
            is_missing = not existing_name
            is_stale = bool(
                existing_name
                and existing_hash is not None
                and existing_hash.lower() != expected_hash
            )
            if is_missing:
                lines.append(f"  # Source: {_single_line_preview(base_name)}")
                added += 1
            elif is_stale:
                lines.append(
                    f"  # STALE (expected source_hash: {expected_hash}) | "
                    f"Source: {_single_line_preview(base_name)}"
                )
                stale += 1

            lines.append(f"  {_yaml_key(beh_key)}:")
            hash_to_write = expected_hash if is_missing else (existing_hash or expected_hash)
            lines.append(f"    source_hash: {_yaml_scalar(hash_to_write)}")
            lines.append(f"    name: {_yaml_scalar(existing_name or '')}")

            raw_states = (
                existing.get("states")
                if existing and isinstance(existing.get("states"), dict)
                else {}
            )
            valid_state_ids = {str(st["id"]) for st in beh.get("states", [])}
            orphan_states = [
                k for k in sorted(raw_states, key=str) if str(k) not in valid_state_ids
            ]
            if beh.get("states") or (orphan_states and not prune):
                lines.append("    states:")
                for st in beh.get("states", []):
                    st_key = str(st["id"])
                    st_existing = (
                        raw_states.get(st_key) if isinstance(raw_states.get(st_key), dict) else None
                    )
                    st_added, st_stale = _render_simple_entry_lines(
                        lines,
                        indent="      ",
                        key=st_key,
                        primary_field="name",
                        primary_source=str(st["name"]),
                        desc_source=None,
                        existing=st_existing,
                        expected_hash=compute_source_hash(str(st["name"]), None),
                    )
                    added += int(st_added)
                    stale += int(st_stale)
                for os_key in orphan_states:
                    if prune:
                        pruned += 1
                    else:
                        orphan += 1
                        _render_orphan_mapping_lines(
                            lines, indent="      ", key=str(os_key), value=raw_states[os_key]
                        )
            else:
                pruned += len(orphan_states) if prune else 0

            transitions = _extract_string_map(existing.get("transitions")) if existing else {}
            if transitions:
                lines.append("    transitions:")
                for tk in sorted(transitions):
                    lines.append(f"      {_yaml_key(tk)}: {_yaml_scalar(transitions[tk])}")

        for okey in orphan_behs:
            if prune:
                pruned += 1
            else:
                orphan += 1
                _render_orphan_mapping_lines(
                    lines, indent="  ", key=str(okey), value=raw_behs[okey]
                )
    else:
        pruned += len(orphan_behs) if prune else 0
        lines.extend(["", "behaviors: {}"])

    # Decisions (ADRs)
    raw_decisions = _section_map("decisions")
    valid_decision_ids = {str(d["adr_id"]) for d in source["decisions"]}
    orphan_decisions = [
        k for k in sorted(raw_decisions, key=str) if str(k) not in valid_decision_ids
    ]
    if source["decisions"] or (orphan_decisions and not prune):
        lines.extend(["", "decisions:"])
        for adr in source["decisions"]:
            key = str(adr["adr_id"])
            base_title = str(adr["title"])
            base_ctx = adr.get("context")
            base_dec = adr.get("decision")
            base_cons = adr.get("consequences")
            expected_hash = compute_decision_source_hash(base_title, base_ctx, base_dec, base_cons)
            existing = raw_decisions.get(key) if isinstance(raw_decisions.get(key), dict) else None
            existing_title = _clean_str(existing.get("title")) if existing else None
            existing_hash = _clean_str(existing.get("source_hash")) if existing else None
            is_missing = not existing_title
            is_stale = bool(
                existing_title
                and existing_hash is not None
                and existing_hash.lower() != expected_hash
            )
            if is_missing:
                lines.append(f"  # Source: {_single_line_preview(base_title)}")
                added += 1
            elif is_stale:
                lines.append(
                    f"  # STALE (expected source_hash: {expected_hash}) | "
                    f"Source: {_single_line_preview(base_title)}"
                )
                stale += 1

            lines.append(f"  {_yaml_key(key)}:")
            hash_to_write = expected_hash if is_missing else (existing_hash or expected_hash)
            lines.append(f"    source_hash: {_yaml_scalar(hash_to_write)}")
            lines.append(f"    title: {_yaml_scalar(existing_title or '')}")

            for field_name, base_val in (
                ("context", base_ctx),
                ("decision", base_dec),
                ("consequences", base_cons),
            ):
                existing_val = _clean_multiline_str(existing.get(field_name)) if existing else None
                if base_val is not None or existing_val is not None:
                    if is_missing and base_val:
                        lines.append(
                            f"    # Source {field_name}: {_single_line_preview(str(base_val))}"
                        )
                    _yaml_block_field(
                        lines,
                        indent="    ",
                        field_name=field_name,
                        value=existing_val or "",
                    )

        for okey in orphan_decisions:
            if prune:
                pruned += 1
            else:
                orphan += 1
                _render_orphan_mapping_lines(
                    lines, indent="  ", key=str(okey), value=raw_decisions[okey]
                )
    else:
        pruned += len(orphan_decisions) if prune else 0
        lines.extend(["", "decisions: {}"])

    # Actors
    raw_actors = _section_map("actors")
    valid_actor_ids = {str(a["id"]) for a in source["actors"]}
    orphan_actors = [k for k in sorted(raw_actors, key=str) if str(k) not in valid_actor_ids]
    if source["actors"] or (orphan_actors and not prune):
        lines.extend(["", "actors:"])
        for actor in source["actors"]:
            key = str(actor["id"])
            expected_hash = compute_source_hash(str(actor["name"]), actor.get("description"))
            existing = raw_actors.get(key) if isinstance(raw_actors.get(key), dict) else None
            was_added, was_stale = _render_simple_entry_lines(
                lines,
                indent="  ",
                key=key,
                primary_field="name",
                primary_source=str(actor["name"]),
                desc_source=actor.get("description"),
                existing=existing,
                expected_hash=expected_hash,
            )
            added += int(was_added)
            stale += int(was_stale)
        for okey in orphan_actors:
            if prune:
                pruned += 1
            else:
                orphan += 1
                _render_orphan_mapping_lines(
                    lines, indent="  ", key=str(okey), value=raw_actors[okey]
                )
    else:
        pruned += len(orphan_actors) if prune else 0
        lines.extend(["", "actors: {}"])

    # UseCases
    raw_use_cases = _section_map("use_cases")
    valid_uc_ids = {str(u["uc_id"]) for u in source["use_cases"]}
    orphan_use_cases = [k for k in sorted(raw_use_cases, key=str) if str(k) not in valid_uc_ids]
    if source["use_cases"] or (orphan_use_cases and not prune):
        lines.extend(["", "use_cases:"])
        for uc in source["use_cases"]:
            key = str(uc["uc_id"])
            base_title = str(uc["title"])
            base_desc = uc.get("description")
            base_obj = uc.get("objective")
            expected_hash = compute_use_case_source_hash(base_title, base_desc, base_obj)
            existing = raw_use_cases.get(key) if isinstance(raw_use_cases.get(key), dict) else None
            existing_title = _clean_str(existing.get("title")) if existing else None
            existing_desc = _clean_str(existing.get("description")) if existing else None
            existing_obj = _clean_str(existing.get("objective")) if existing else None
            existing_hash = _clean_str(existing.get("source_hash")) if existing else None
            is_missing = not existing_title
            is_stale = bool(
                existing_title
                and existing_hash is not None
                and existing_hash.lower() != expected_hash
            )
            if is_missing:
                lines.append(f"  # Source: {_single_line_preview(base_title)}")
                added += 1
            elif is_stale:
                lines.append(
                    f"  # STALE (expected source_hash: {expected_hash}) | "
                    f"Source: {_single_line_preview(base_title)}"
                )
                stale += 1

            lines.append(f"  {_yaml_key(key)}:")
            hash_to_write = expected_hash if is_missing else (existing_hash or expected_hash)
            lines.append(f"    source_hash: {_yaml_scalar(hash_to_write)}")
            lines.append(f"    title: {_yaml_scalar(existing_title or '')}")
            if base_desc is not None or existing_desc is not None:
                if is_missing and base_desc:
                    lines.append(f"    # Source desc: {_single_line_preview(str(base_desc))}")
                lines.append(f"    description: {_yaml_scalar(existing_desc or '')}")
            if base_obj is not None or existing_obj is not None:
                if is_missing and base_obj:
                    lines.append(f"    # Source objective: {_single_line_preview(str(base_obj))}")
                lines.append(f"    objective: {_yaml_scalar(existing_obj or '')}")

        for okey in orphan_use_cases:
            if prune:
                pruned += 1
            else:
                orphan += 1
                _render_orphan_mapping_lines(
                    lines, indent="  ", key=str(okey), value=raw_use_cases[okey]
                )
    else:
        pruned += len(orphan_use_cases) if prune else 0
        lines.extend(["", "use_cases: {}"])

    return "\n".join(lines) + "\n", added, stale, orphan, pruned, total


# @func FUNC-MOD-0011
def sync_locale_files(
    workspace_root: Path | str,
    extracted: ModelExtractResult,
    *,
    base_language: str,
    target_locales: Sequence[str],
    locale_paths: Sequence[str] = DEFAULT_LOCALE_PATHS,
    dry_run: bool = False,
    prune: bool = False,
    decisions: Sequence[dict[str, Any]] | None = None,
) -> LocaleSyncReport:
    """Create or update sidecar `<lang>.yaml` files while preserving existing translations."""
    root = Path(workspace_root).resolve()
    base_norm = base_language.strip() or "en"
    source = _collect_source_items(extracted, decisions=decisions)
    report = LocaleSyncReport(dry_run=dry_run, prune=prune)

    seen_lower: set[str] = set()
    for raw_loc in target_locales:
        lang = raw_loc.strip()
        if not lang or lang.lower() == base_norm.lower() or lang.lower() in seen_lower:
            continue
        seen_lower.add(lang.lower())

        file_path, rel_file, exists = _resolve_locale_file(root, lang, locale_paths)
        existing_text: str | None = None
        existing_data: dict[str, Any] = {}
        if exists:
            existing_text = file_path.read_text(encoding="utf-8").lstrip("\ufeff")
            loaded, load_err = _load_yaml_catalog(file_path)
            if load_err is not None or loaded is None:
                raise ValueError(f"Cannot sync invalid locale file '{rel_file}': {load_err}")
            existing_data = loaded

        rendered, added, stale, orphan, pruned, total = _render_locale_yaml(
            locale=lang,
            base_language=base_norm,
            source=source,
            existing_data=existing_data,
            prune=prune,
        )

        if not exists:
            action = "created"
        elif existing_text is not None and rendered == existing_text.replace("\r\n", "\n"):
            action = "up_to_date"
        else:
            action = "updated"

        if not dry_run and action != "up_to_date":
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(rendered, encoding="utf-8")

        report.files.append(
            LocaleSyncFileResult(
                locale=lang,
                file=rel_file,
                action=action,
                added=added,
                stale=stale,
                orphan=orphan,
                pruned=pruned,
                total=total,
            )
        )

    return report


def build_starter_locale_yaml(
    *,
    base_language: str,
    target_locale: str,
) -> str:
    """Build deterministic starter `<locale>.yaml` matching bundled init templates without gRPC."""
    base_is_ja = base_language.strip().lower().startswith("ja")
    target_is_ja = target_locale.strip().lower().startswith("ja")
    target_is_en = target_locale.strip().lower().startswith("en")

    if base_is_ja:
        source_extract = ModelExtractResult(
            opensysml_version="template",
            model_files=[".spurolabe/model/system.sysml"],
            model_valid=True,
            structural_errors=0,
            requirements=[
                {
                    "req_id": "REQ-SYS-0001",
                    "title": "システム要求",
                    "description": "システム全体の最上位要求。",
                },
                {
                    "req_id": "REQ-APP-0001",
                    "title": "主要ワークフロー動作要求",
                    "description": "主要なアプリケーションワークフローが正常に完了すること。",
                },
            ],
            functions=[
                {
                    "func_id": "FUNC-APP-0001",
                    "title": "主要ワークフロー実行",
                    "description": "アプリケーションの主要ワークフローを実行する。",
                },
                {
                    "func_id": "FUNC-SYS-0001",
                    "title": "スターターアプリ",
                    "description": "スターターアプリケーション全体のルートシステム。",
                },
            ],
            architecture={
                "nodes": [
                    {
                        "id": "'スターターシステム'::'スターターアプリ'",
                        "name": "スターターアプリ",
                        "description": "スターターアプリケーション全体のルートシステム。",
                    }
                ],
                "connections": [],
                "mermaid": None,
            },
        )
        existing_data: dict[str, Any] = {}
        if target_is_en:
            existing_data = {
                "requirements": {
                    "REQ-SYS-0001": {
                        "source_hash": compute_source_hash(
                            "システム要求", "システム全体の最上位要求。"
                        ),
                        "title": "systemRequirements",
                        "description": "Top-level system requirements.",
                    },
                    "REQ-APP-0001": {
                        "source_hash": compute_source_hash(
                            "主要ワークフロー動作要求",
                            "主要なアプリケーションワークフローが正常に完了すること。",
                        ),
                        "title": "coreWorkflowAvailable",
                        "description": "The primary application workflow completes successfully.",
                    },
                },
                "functions": {
                    "FUNC-APP-0001": {
                        "source_hash": compute_source_hash(
                            "主要ワークフロー実行",
                            "アプリケーションの主要ワークフローを実行する。",
                        ),
                        "title": "runCoreWorkflow",
                        "description": "Execute the primary application workflow.",
                    },
                    "FUNC-SYS-0001": {
                        "source_hash": compute_source_hash(
                            "スターターアプリ",
                            "スターターアプリケーション全体のルートシステム。",
                        ),
                        "title": "starterApp",
                        "description": "Root starter application system.",
                    },
                },
                "components": {
                    "'スターターシステム'::'スターターアプリ'": {
                        "source_hash": compute_source_hash(
                            "スターターアプリ",
                            "スターターアプリケーション全体のルートシステム。",
                        ),
                        "name": "starterApp",
                        "description": "Root starter application system.",
                    }
                },
            }
    else:
        source_extract = ModelExtractResult(
            opensysml_version="template",
            model_files=[".spurolabe/model/system.sysml"],
            model_valid=True,
            structural_errors=0,
            requirements=[
                {
                    "req_id": "REQ-SYS-0001",
                    "title": "systemRequirements",
                    "description": "Top-level system requirements.",
                },
                {
                    "req_id": "REQ-APP-0001",
                    "title": "coreWorkflowAvailable",
                    "description": "The primary application workflow completes successfully.",
                },
            ],
            functions=[
                {
                    "func_id": "FUNC-APP-0001",
                    "title": "runCoreWorkflow",
                    "description": "Execute the primary application workflow.",
                },
                {
                    "func_id": "FUNC-SYS-0001",
                    "title": "starterApp",
                    "description": "Root starter application system.",
                },
            ],
            architecture={
                "nodes": [
                    {
                        "id": "StarterSystem::starterApp",
                        "name": "starterApp",
                        "description": "Root starter application system.",
                    }
                ],
                "connections": [],
                "mermaid": None,
            },
            actors=[
                {
                    "id": "StarterSystem::User",
                    "qname": "StarterSystem::User",
                    "name": "User",
                    "description": "Primary user interacting with the application.",
                }
            ],
            use_cases=[
                {
                    "uc_id": "UC-APP-0001",
                    "title": "executeCoreWorkflow",
                    "description": "Run the application's primary user workflow end-to-end.",
                    "objective": "Complete the user's primary goal reliably.",
                }
            ],
        )
        existing_data = {}
        if target_is_ja:
            existing_data = {
                "requirements": {
                    "REQ-SYS-0001": {
                        "source_hash": compute_source_hash(
                            "systemRequirements", "Top-level system requirements."
                        ),
                        "title": "システム要求",
                        "description": "システム全体の最上位要求。",
                    },
                    "REQ-APP-0001": {
                        "source_hash": compute_source_hash(
                            "coreWorkflowAvailable",
                            "The primary application workflow completes successfully.",
                        ),
                        "title": "主要ワークフロー動作要求",
                        "description": "主要なアプリケーションワークフローが正常に完了すること。",
                    },
                },
                "functions": {
                    "FUNC-APP-0001": {
                        "source_hash": compute_source_hash(
                            "runCoreWorkflow", "Execute the primary application workflow."
                        ),
                        "title": "主要ワークフロー実行",
                        "description": "アプリケーションの主要ワークフローを実行する。",
                    },
                    "FUNC-SYS-0001": {
                        "source_hash": compute_source_hash(
                            "starterApp", "Root starter application system."
                        ),
                        "title": "スターターアプリ",
                        "description": "スターターアプリケーション全体のルートシステム。",
                    },
                },
                "components": {
                    "StarterSystem::starterApp": {
                        "source_hash": compute_source_hash(
                            "starterApp", "Root starter application system."
                        ),
                        "name": "スターターアプリ",
                        "description": "スターターアプリケーション全体のルートシステム。",
                    }
                },
                "actors": {
                    "StarterSystem::User": {
                        "source_hash": compute_source_hash(
                            "User", "Primary user interacting with the application."
                        ),
                        "name": "利用者",
                        "description": "アプリケーションを利用する主要ユーザー。",
                    }
                },
                "use_cases": {
                    "UC-APP-0001": {
                        "source_hash": compute_use_case_source_hash(
                            "executeCoreWorkflow",
                            "Run the application's primary user workflow end-to-end.",
                            "Complete the user's primary goal reliably.",
                        ),
                        "title": "主要ワークフロー利用",
                        "description": "主要なユーザーワークフローを一通り実行する。",
                        "objective": "利用者の主な目的を確実に達成する。",
                    }
                },
            }

    rendered, *_ = _render_locale_yaml(
        locale=target_locale.strip(),
        base_language=base_language.strip() or "en",
        source=_collect_source_items(source_extract),
        existing_data=existing_data,
        prune=False,
    )
    return rendered
