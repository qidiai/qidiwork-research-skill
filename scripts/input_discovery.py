"""Deterministic input discovery for first-run Agent workflows.

The official environment normally mounts task files under ``/input`` (locally
``./input`` is also supported).  This module resolves the data file, task/case
metadata and an unambiguous dataset id before any statistical work starts.  It
does not read task prose into the model context or guess an output contract;
it only records where those files are and which tabular input is unambiguous.
"""

from __future__ import annotations

import json
import os
import sqlite3
from hashlib import sha256
from pathlib import Path
from typing import Any

from qidi_logging import get_logger

LOG = get_logger("qidi.discovery")

DATA_SUFFIXES = {".csv", ".tsv", ".json", ".jsonl", ".ndjson", ".sqlite", ".sqlite3", ".db", ".xlsx", ".xls"}
META_JSON_NAMES = {
    "case.json",
    "task.json",
    "manifest.json",
    "package.json",
    "package-lock.json",
    "skill_manifest.json",
    "output_contract.json",
    "output_contract.schema.json",
}
SKIP_DIR_NAMES = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "logs",
    "dist",
    "outputs",
    "output",
    "runs",
    "work",
}
INPUT_KEY_HINTS = {
    "input",
    "inputs",
    "data",
    "dataset",
    "datasets",
    "file",
    "files",
    "path",
    "paths",
    "source",
    "sources",
    "attachment",
    "attachments",
    "resource",
    "resources",
    "table",
    "tables",
}
CASE_ID_KEYS = ("case_id", "caseId", "task_id", "taskId", "id", "name", "slug")


class InputDiscoveryError(ValueError):
    """Raised when the input data cannot be chosen unambiguously."""


def _relative_posix(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return path.as_posix()


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _iter_files(root: Path, *, max_depth: int = 4) -> list[Path]:
    """Walk a small input tree deterministically, skipping known write/cache dirs."""

    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        try:
            depth = len(current.resolve().relative_to(root.resolve()).parts)
        except (OSError, ValueError):
            depth = 0
        if depth >= max_depth:
            dirnames[:] = []
        else:
            dirnames[:] = sorted(name for name in dirnames if name not in SKIP_DIR_NAMES and not name.startswith("."))
        for name in sorted(filenames):
            found.append(current / name)
    return found


def _find_named(root: Path, name: str) -> Path | None:
    lowered = name.lower()
    exact: list[Path] = []
    for path in _iter_files(root, max_depth=3):
        if path.name.lower() == lowered and path.is_file():
            exact.append(path)
    if not exact:
        return None
    # Prefer the shallowest occurrence, then lexicographic order for determinism.
    exact.sort(key=lambda p: (len(p.relative_to(root).parts), p.as_posix()))
    return exact[0].resolve()


def _is_tabular_json(path: Path) -> bool:
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        LOG.warning("candidate JSON is unreadable path=%s error=%s", path, exc)
        return False
    if isinstance(payload, list):
        return True
    if isinstance(payload, dict) and payload:
        return all(isinstance(value, list) for value in payload.values())
    return False


def _is_candidate_data(path: Path) -> bool:
    name = path.name.lower()
    suffix = path.suffix.lower()
    if suffix not in DATA_SUFFIXES or name in META_JSON_NAMES:
        return False
    if suffix == ".json":
        if any(token in name for token in ("config", "contract", "schema", "manifest", "hypotheses", "metadata", "dictionary")):
            return False
        return _is_tabular_json(path)
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _read_case_payload(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        LOG.warning("case metadata is unreadable path=%s error=%s", path, exc)
        return {}
    return payload if isinstance(payload, dict) else {}


def _collect_path_hints(payload: Any) -> list[str]:
    """Collect file-like strings from input-looking keys, never from output_contract."""

    hints: list[str] = []

    def walk(value: Any, trail: tuple[str, ...]) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                lowered = str(key).lower()
                if any(token in lowered for token in ("output", "contract", "expected", "required")):
                    continue
                walk(child, trail + (lowered,))
        elif isinstance(value, list):
            for child in value:
                walk(child, trail)
        elif isinstance(value, str):
            text = value.strip()
            if not text or text.lower().startswith(("http://", "https://")):
                return
            suffix = Path(text.split("?", 1)[0]).suffix.lower()
            if suffix in DATA_SUFFIXES and any(any(hint in part for hint in INPUT_KEY_HINTS) for part in trail):
                hints.append(text)

    walk(payload, ())
    deduped: list[str] = []
    for hint in hints:
        if hint not in deduped:
            deduped.append(hint)
    return deduped


def _resolve_case_hint(hint: str, *, root: Path, case_dir: Path) -> Path | None:
    raw = hint.strip().split("#", 1)[0]
    candidates: list[Path] = []
    direct = Path(raw)
    if direct.is_absolute():
        candidates.append(direct)
    else:
        candidates.extend([case_dir / raw, root / raw])
    # Some platform manifests use /input/file.csv while the local root is an
    # extracted directory; also try the path relative to the discovered root.
    if raw.startswith(("/", "\\")):
        stripped = raw.lstrip("/\\")
        candidates.extend([root / stripped, root.parent / stripped])
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
            resolved.relative_to(root.resolve())
        except (OSError, ValueError):
            continue
        if resolved.is_file():
            return resolved
    return None


def _find_table_hints(payload: Any) -> list[str]:
    found: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                lowered = str(key).lower()
                if lowered in {"table", "table_name", "sqlite_table"} and isinstance(child, str) and child.strip():
                    found.append(child.strip())
                elif "output" not in lowered and "contract" not in lowered:
                    walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(payload)
    return found


def _sqlite_tables(path: Path) -> list[str]:
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        return [str(row[0]) for row in rows]
    finally:
        connection.close()


def _sqlite_selection(
    path: Path,
    table_hints: list[str],
    chosen: str,
    explicit_table: str | None = None,
    has_sql: bool = False,
) -> tuple[str | None, list[str], str]:
    tables = _sqlite_tables(path)
    if explicit_table:
        if explicit_table not in tables:
            raise InputDiscoveryError(f"SQLite 表 {explicit_table!r} 不存在；可用表：{tables}")
        return explicit_table, tables, "explicit"
    if has_sql:
        # A read-only SELECT/WITH query defines its own inputs (including JOINs).
        return None, tables, "sql_query"
    if chosen == "case_reference":
        # For a referenced SQLite file, prefer a table hint; a single-table DB
        # needs no flag, while multiple tables stay ambiguous.
        for hint in table_hints:
            if hint in tables:
                return hint, tables, "table_hint"
    if len(tables) == 1:
        return tables[0], tables, "single_table"
    if not tables:
        raise InputDiscoveryError(f"SQLite 数据文件没有用户表：{path}")
    raise InputDiscoveryError(
        f"SQLite 数据文件包含多个表 {tables}，无法自动决定；请用 --table <表名> 指定（文件：{path}）"
    )


def _field_names(value: Any) -> list[str]:
    """Normalize field-list entries: strings or objects with name/key/field."""

    if isinstance(value, str):
        return [value]
    if not isinstance(value, list):
        return []
    names: list[str] = []
    for item in value:
        if isinstance(item, str):
            names.append(item)
        elif isinstance(item, dict):
            for key in ("name", "key", "field", "id"):
                if isinstance(item.get(key), str):
                    names.append(item[key])
                    break
    return list(dict.fromkeys(name for name in names if name))


def _contract_required_fields(contract: Any) -> list[str]:
    """Extract top-level contract fields from common wrappers."""

    if isinstance(contract, list):
        return _field_names(contract)[:50]
    if not isinstance(contract, dict):
        return []
    for key in ("required_fields", "requiredFields"):
        if key in contract:
            names = _field_names(contract[key])
            if names:
                return names[:50]
    if "fields" in contract:
        names = _field_names(contract["fields"])
        if names:
            return names[:50]
    for key in ("schema", "output_schema"):
        if isinstance(contract.get(key), dict):
            names = _contract_required_fields(contract[key])
            if names:
                return names[:50]
    props = contract.get("properties")
    required = contract.get("required")
    if isinstance(props, dict):
        if isinstance(required, list):
            return [str(item) for item in required if str(item) in props][:50]
        return list(props.keys())[:50]
    if isinstance(required, list):
        return [str(item) for item in required][:50]
    # Plain mapping such as {"case_id":"...", "density_difference":"..."}
    # names the required top-level result fields directly.
    return list(contract.keys())[:50]


def _output_contract_summary(payload: dict[str, Any], case_dir: Path) -> dict[str, Any]:
    contract = payload.get("output_contract", payload.get("outputContract"))
    if contract is None:
        return {"present": False}
    info: dict[str, Any] = {"present": True}
    if isinstance(contract, str):
        info["kind"] = "reference"
        ref = contract.strip()
        info["reference"] = ref
        candidate = (case_dir / ref).resolve()
        try:
            candidate.relative_to(case_dir.resolve())
            in_root = True
        except (OSError, ValueError):
            in_root = False
        if in_root and candidate.is_file():
            try:
                loaded = json.loads(candidate.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                info["error"] = f"{type(exc).__name__}: {exc}"
                return info
            required = _contract_required_fields(loaded)
            if required:
                info["required_fields"] = required
            if isinstance(loaded, dict):
                info["reference_keys"] = list(loaded.keys())[:20]
            elif isinstance(loaded, list):
                info["reference_items"] = len(loaded)
        return info
    info["required_fields"] = _contract_required_fields(contract)
    if isinstance(contract, list):
        info["kind"] = "field_list"
        info["fields"] = _field_names(contract)[:50]
        return info
    if isinstance(contract, dict):
        info["kind"] = "object"
        info["keys"] = list(contract.keys())[:30]
        props = contract.get("properties")
        if isinstance(props, dict):
            info["property_fields"] = list(props.keys())[:50]
        if not any(k in contract for k in ("required", "properties", "fields", "required_fields", "schema")):
            info["field_names"] = list(contract.keys())[:50]
        # Useful nested hints for schema-shaped contracts.
        schema = contract.get("schema") if isinstance(contract.get("schema"), dict) else None
        if schema and isinstance(schema.get("properties"), dict):
            info["property_fields"] = list(schema["properties"].keys())[:50]
        return info
    info["kind"] = type(contract).__name__
    return info


def _resolve_root(input_dir: str | os.PathLike[str] | None) -> Path:
    if input_dir is not None:
        root = Path(input_dir).expanduser()
        if not root.is_dir():
            raise InputDiscoveryError(f"输入目录不存在或不是目录：{root}")
        return root.resolve()
    env_dir = os.environ.get("QIDI_INPUT_DIR")
    if env_dir:
        root = Path(env_dir).expanduser()
        if not root.is_dir():
            raise InputDiscoveryError(f"QIDI_INPUT_DIR 不存在或不是目录：{root}")
        return root.resolve()
    for candidate in (Path("/input"), Path.cwd() / "input"):
        if candidate.is_dir():
            return candidate.resolve()
    raise InputDiscoveryError(
        "没有发现 /input 或 ./input 目录。请用 --input <数据文件> 或 --input-dir <目录> 指定输入位置。"
    )


def discover_inputs(
    *,
    explicit_input: str | os.PathLike[str] | None = None,
    input_dir: str | os.PathLike[str] | None = None,
    explicit_table: str | None = None,
    has_sql: bool = False,
) -> dict[str, Any]:
    """Return the chosen data file and related input metadata.

    Resolution order: explicit file/directory, ``--input-dir`` / ``QIDI_INPUT_DIR``,
    then ``/input`` and ``./input``.  A single unambiguous data candidate is
    selected automatically; ambiguous directories raise :class:`InputDiscoveryError`
    with an explicit candidate list instead of silently guessing.
    """

    explicit_text = str(explicit_input).strip() if explicit_input is not None else None
    if explicit_text and explicit_text.lower() == "auto":
        explicit_text = None

    chosen_mode = "single_candidate"
    explicit_file: Path | None = None
    if explicit_text:
        candidate = Path(explicit_text).expanduser()
        if candidate.is_dir():
            input_dir = candidate
        elif candidate.is_file():
            explicit_file = candidate.resolve()
        else:
            raise FileNotFoundError(f"输入数据文件不存在：{candidate}")

    if explicit_file is not None and input_dir is None:
        # A direct --input file is the primary contract; don't require an
        # /input directory merely to discover its siblings for task/case files.
        platform_root = Path("/input")
        if platform_root.is_dir():
            try:
                explicit_file.relative_to(platform_root.resolve())
                root = platform_root.resolve()
            except (OSError, ValueError):
                root = explicit_file.parent.resolve()
        else:
            root = explicit_file.parent.resolve()
    else:
        root = _resolve_root(input_dir)
    task_file = _find_named(root, "task.md")
    case_file = _find_named(root, "case.json")
    case_payload = _read_case_payload(case_file)
    case_dir = case_file.parent if case_file else root

    candidates: list[dict[str, Any]] = []
    candidate_paths: list[Path] = []
    for path in _iter_files(root, max_depth=4):
        if not _is_candidate_data(path):
            continue
        resolved = path.resolve()
        candidate_paths.append(resolved)
        candidates.append(
            {
                "path": str(resolved),
                "relative_path": _relative_posix(resolved, root),
                "format": resolved.suffix.lower().lstrip("."),
                "bytes": resolved.stat().st_size,
            }
        )
    candidates.sort(key=lambda item: item["relative_path"])

    if explicit_file is not None and explicit_file not in candidate_paths:
        # Explicit inputs may live outside the inferred root; still record them
        # as a candidate so discovery output stays self-consistent.
        candidates.insert(
            0,
            {
                "path": str(explicit_file),
                "relative_path": _relative_posix(explicit_file, root),
                "format": explicit_file.suffix.lower().lstrip("."),
                "bytes": explicit_file.stat().st_size,
            },
        )
        candidate_paths.insert(0, explicit_file)
        chosen_mode = "explicit"

    selected: Path | None = None
    if explicit_file is not None:
        selected = explicit_file
        chosen_mode = "explicit"
    else:
        resolved_hints: list[Path] = []
        for hint in _collect_path_hints(case_payload):
            resolved = _resolve_case_hint(hint, root=root, case_dir=case_dir)
            if resolved is not None and resolved in candidate_paths and resolved not in resolved_hints:
                resolved_hints.append(resolved)
        if len(resolved_hints) == 1:
            selected = resolved_hints[0]
            chosen_mode = "case_reference"
        elif len(resolved_hints) > 1:
            rels = [item["relative_path"] for item in candidates if Path(item["path"]) in resolved_hints]
            raise InputDiscoveryError(
                "case.json 引用了多个数据文件，无法自动选择："
                + ", ".join(rels)
                + "。请用 --input <数据文件> 明确指定。"
            )
        elif len(candidate_paths) == 1:
            selected = candidate_paths[0]
            chosen_mode = "single_candidate"
        elif not candidate_paths:
            raise InputDiscoveryError(
                f"输入目录 {root} 中没有发现可读取的数据文件（支持 CSV/TSV/JSON/JSONL/SQLite/Excel）。"
            )
        else:
            rels = ", ".join(item["relative_path"] for item in candidates[:20])
            more = "" if len(candidates) <= 20 else f" 等 {len(candidates)} 个"
            raise InputDiscoveryError(
                f"输入目录 {root} 中有多个数据候选文件：{rels}{more}。请用 --input <数据文件> 或 --table 明确指定（如为 JSON 元数据请排除）。"
            )

    chosen = chosen_mode
    table_hints = _find_table_hints(case_payload)
    table: str | None = None
    tables: list[str] = []
    table_mode: str | None = None
    if selected is not None and selected.suffix.lower() in {".sqlite", ".sqlite3", ".db"}:
        table, tables, table_mode = _sqlite_selection(selected, table_hints, chosen, explicit_table, has_sql)

    known_paths = {p.resolve() for p in [task_file, case_file, *candidate_paths] if p is not None}
    materials: list[dict[str, Any]] = []
    for path in _iter_files(root, max_depth=4):
        try:
            resolved = path.resolve()
            if resolved in known_paths or not resolved.is_file() or path.name.startswith("."):
                continue
            stat = resolved.stat()
            materials.append(
                {
                    "path": str(resolved),
                    "relative_path": _relative_posix(resolved, root),
                    "format": resolved.suffix.lower().lstrip(".") or "text",
                    "bytes": int(stat.st_size),
                    "sha256": _file_sha256(resolved),
                }
            )
        except OSError as exc:
            LOG.warning("could not inventory reference material path=%s error=%s", path, exc)
    materials.sort(key=lambda item: item["relative_path"])

    case_id: str | None = None
    for key in CASE_ID_KEYS:
        value = case_payload.get(key)
        if isinstance(value, (str, int, float)) and str(value).strip():
            case_id = str(value).strip()
            break

    result: dict[str, Any] = {
        "input_root": str(root),
        "task_file": str(task_file) if task_file else None,
        "case_file": str(case_file) if case_file else None,
        "case_id": case_id,
        "data_file": str(selected) if selected else None,
        "data_candidates": candidates,
        "materials": materials,
        "selection": chosen,
        "table": table,
        "tables": tables,
        "table_selection": table_mode,
        "output_contract": _output_contract_summary(case_payload, case_dir),
    }
    LOG.info(
        "input discovery root=%s selected=%s mode=%s candidates=%d table=%s",
        root,
        selected,
        chosen,
        len(candidates),
        table,
    )
    return result


def format_discovery(result: dict[str, Any]) -> str:
    """Render a compact human/Agent-readable discovery summary (no task prose)."""

    lines = [
        f"input_root: {result.get('input_root')}",
        f"task_file: {result.get('task_file') or '(not found)'}",
        f"case_file: {result.get('case_file') or '(not found)'}",
        f"case_id: {result.get('case_id') or '(not in case.json)'}",
        f"selected_data: {result.get('data_file') or '(none)'}",
        f"selection: {result.get('selection')}",
    ]
    if result.get("table"):
        lines.append(f"table: {result['table']} (selection={result.get('table_selection')})")
    elif result.get("tables"):
        lines.append(f"tables: {', '.join(result['tables'])}")
    lines.append(f"data_candidates ({len(result.get('data_candidates', []))}):")
    for item in result.get("data_candidates", []):
        lines.append(f"  - {item['relative_path']} ({item['format']}, {item['bytes']} bytes)")
    materials = result.get("materials") or []
    if materials:
        lines.append(f"reference_materials ({len(materials)}; read before analysis):")
        for item in materials:
            lines.append(f"  - {item['relative_path']} ({item['format']}, {item['bytes']} bytes)")
    contract = result.get("output_contract") or {}
    if not contract.get("present"):
        lines.append("output_contract: not present in case.json")
    else:
        lines.append(f"output_contract: present ({contract.get('kind')})")
        for key in ("required_fields", "fields", "field_names", "property_fields", "reference_keys", "reference"):
            value = contract.get(key)
            if value:
                if isinstance(value, list):
                    lines.append(f"  {key}: {', '.join(str(v) for v in value)}")
                else:
                    lines.append(f"  {key}: {value}")
    return "\n".join(lines)


__all__ = [
    "DATA_SUFFIXES",
    "InputDiscoveryError",
    "discover_inputs",
    "format_discovery",
]
