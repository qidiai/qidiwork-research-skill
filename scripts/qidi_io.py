"""I/O, hashing and JSON helpers for the QidiWork research analysis skill."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
import os
import platform
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from qidi_logging import get_logger

LOG = get_logger("qidi.io")


def now_iso() -> str:
    """Return the current local time as an ISO-8601 string with offset."""

    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: str | os.PathLike[str], chunk_size: int = 1024 * 1024) -> str:
    """SHA-256 of a file, read in chunks."""

    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _json_default(value: Any) -> Any:
    if isinstance(value, (set, tuple)):
        return list(value)
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:  # noqa: BLE001
            pass
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (_dt.datetime, _dt.date)):
        return value.isoformat()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def clean_for_json(value: Any) -> Any:
    """Recursively convert numpy/pandas values and non-finite floats to JSON-safe."""

    if value is None:
        return None
    if isinstance(value, float):
        return None if (math.isnan(value) or math.isinf(value)) else value
    if isinstance(value, dict):
        return {str(k): clean_for_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [clean_for_json(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        try:
            return clean_for_json(value.item())
        except Exception:  # noqa: BLE001
            pass
    if isinstance(value, (_dt.datetime, _dt.date)):
        return value.isoformat()
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def write_json(path: str | os.PathLike[str], payload: Any) -> Path:
    """Write UTF-8 JSON atomically; returns the target path."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    cleaned = clean_for_json(payload)
    tmp = target.with_name(target.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(cleaned, handle, ensure_ascii=False, indent=2, sort_keys=False)
        handle.write("\n")
    os.replace(tmp, target)
    LOG.debug("wrote JSON path=%s bytes=%d", target, target.stat().st_size)
    return target


def read_json(path: str | os.PathLike[str]) -> Any:
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def slugify(text: str, fallback: str = "col") -> str:
    """ASCII-safe slug for figure file names."""

    slug = re.sub(r"[^0-9A-Za-z]+", "_", str(text)).strip("_").lower()
    slug = re.sub(r"_+", "_", slug)
    if not slug:
        slug = f"{fallback}_{sha256_text(str(text))[:8]}"
    return slug[:80]


def _sqlite_tables(connection: sqlite3.Connection) -> list[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table','view') "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [str(row[0]) for row in rows]


def _sqlite_table_counts(connection: sqlite3.Connection, tables: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for name in tables:
        quoted = '"' + name.replace('"', '""') + '"'
        try:
            counts[name] = int(connection.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0])
        except sqlite3.Error as exc:
            LOG.warning("could not count rows for sqlite table %r: %s", name, exc)
            counts[name] = -1
    return counts


def read_table(
    path: str | os.PathLike[str],
    *,
    table: str | None = None,
    sql: str | None = None,
    sheet_name: str | int | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Read a table and return ``(dataframe, metadata)``.

    Supported formats: CSV, TSV, JSON/JSONL, SQLite (``.sqlite``/``.sqlite3``/
    ``.db``) and Excel (``.xlsx``/``.xls`` when the optional engine is
    installed).  The metadata always includes the input path, SHA-256, size,
    format and row/column counts.
    """

    source = Path(path)
    if not source.exists() or not source.is_file():
        raise FileNotFoundError(f"input data file not found: {source}")
    suffix = source.suffix.lower()
    meta: dict[str, Any] = {
        "path": str(source),
        "file_name": source.name,
        "format": suffix.lstrip("."),
        "size_bytes": source.stat().st_size,
        "sha256": sha256_file(source),
    }
    if suffix in {".sqlite", ".sqlite3", ".db"}:
        connection = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)
        try:
            # Enforce read-only at the connection level as well: even an
            # accidental write statement or ATTACH must not create files.
            connection.execute("PRAGMA query_only = ON")
            tables = _sqlite_tables(connection)
            counts = _sqlite_table_counts(connection, tables)
            meta["tables"] = tables
            meta["table_row_counts"] = counts
            if sql and table:
                raise ValueError("pass either table or sql, not both")
            if sql:
                stripped_sql = sql.lstrip().lower()
                if not (stripped_sql.startswith("select") or stripped_sql.startswith("with")):
                    raise ValueError("--sql only accepts read-only SELECT/WITH queries")
                frame = pd.read_sql_query(sql, connection)
                meta["table"] = None
                meta["sql"] = sql
            else:
                if table is None:
                    if len(tables) == 1:
                        table = tables[0]
                    elif not tables:
                        raise ValueError(f"SQLite database has no user tables: {source}")
                    else:
                        raise ValueError(
                            f"SQLite database has {len(tables)} tables {tables}; pass --table to choose one"
                        )
                if table not in tables:
                    raise ValueError(f"table {table!r} not found in {source}; available: {tables}")
                quoted = '"' + table.replace('"', '""') + '"'
                frame = pd.read_sql_query(f"SELECT * FROM {quoted}", connection)
                meta["table"] = table
        finally:
            connection.close()
    elif suffix in {".csv", ".tsv", ".txt"}:
        separator = "\t" if suffix == ".tsv" else ("," if suffix == ".csv" else None)
        if separator is None:
            sample = source.read_text(encoding="utf-8-sig", errors="replace").splitlines()[:5]
            separator = "\t" if sample and sample[0].count("\t") > sample[0].count(",") else ","
        frame = _read_csv_with_encoding_fallback(source, sep=separator)
        meta["separator"] = separator
    elif suffix in {".json", ".jsonl", ".ndjson"}:
        if suffix in {".jsonl", ".ndjson"}:
            frame = pd.read_json(source, lines=True)
        else:
            payload = read_json(source)
            if isinstance(payload, list):
                frame = pd.DataFrame(payload)
            elif isinstance(payload, dict):
                # Prefer a dict of columns; otherwise wrap one record.
                if payload and all(isinstance(v, list) for v in payload.values()):
                    frame = pd.DataFrame(payload)
                else:
                    frame = pd.DataFrame([payload])
            else:
                raise ValueError(f"unsupported JSON top-level type in {source}: {type(payload).__name__}")
    elif suffix in {".xlsx", ".xls"}:
        frame = pd.read_excel(source, sheet_name=sheet_name if sheet_name is not None else 0)
    else:
        raise ValueError(f"unsupported input format {suffix!r}; supported: CSV/TSV/JSON/JSONL/SQLite/Excel")

    if not isinstance(frame, pd.DataFrame):
        raise TypeError(f"reader did not return a DataFrame for {source}")
    meta["n_rows"] = int(len(frame))
    meta["n_columns"] = int(frame.shape[1])
    meta["columns"] = [str(c) for c in frame.columns]
    LOG.info(
        "read input path=%s format=%s rows=%d cols=%d sha256=%s size_bytes=%d",
        source,
        meta.get("format"),
        meta["n_rows"],
        meta["n_columns"],
        meta["sha256"][:16] + "…",
        meta["size_bytes"],
    )
    return frame, meta


def _read_csv_with_encoding_fallback(source: Path, *, sep: str) -> pd.DataFrame:
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return pd.read_csv(source, sep=sep, encoding=encoding)
        except (UnicodeDecodeError, pd.errors.ParserError) as exc:
            last_error = exc
            LOG.warning("CSV read failed encoding=%s path=%s: %s", encoding, source, exc)
    assert last_error is not None
    raise ValueError(f"failed to parse CSV {source} with common encodings: {last_error}")


def write_csv(path: str | os.PathLike[str], frame: pd.DataFrame, *, index: bool = False) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(target, index=index, encoding="utf-8-sig")
    LOG.debug("wrote CSV path=%s rows=%d cols=%d", target, len(frame), frame.shape[1])
    return target


def get_versions() -> dict[str, Any]:
    """Capture runtime versions for provenance."""

    versions: dict[str, Any] = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "cwd": os.getcwd(),
    }
    for module_name in ("numpy", "pandas", "scipy", "matplotlib"):
        try:
            module = __import__(module_name)
            versions[module_name] = getattr(module, "__version__", "unknown")
        except Exception as exc:  # noqa: BLE001 - report, do not fail
            versions[module_name] = f"unavailable ({exc})"
    return versions


def list_numeric_leaves(obj: Any, prefix: str = "") -> list[tuple[str, float]]:
    """Collect finite numeric leaves for report number traceability."""

    found: list[tuple[str, float]] = []
    if isinstance(obj, bool) or obj is None:
        return found
    if isinstance(obj, (int, float)):
        number = float(obj)
        if math.isfinite(number):
            found.append((prefix or "value", number))
        return found
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in {"generated_at", "created_at", "timestamp", "sha256", "size_bytes", "mtime"}:
                continue
            found.extend(list_numeric_leaves(value, f"{prefix}.{key}" if prefix else str(key)))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            found.extend(list_numeric_leaves(value, f"{prefix}[{index}]"))
    return found


__all__ = [
    "clean_for_json",
    "get_versions",
    "list_numeric_leaves",
    "now_iso",
    "read_json",
    "read_table",
    "sha256_file",
    "sha256_text",
    "slugify",
    "write_csv",
    "write_json",
]
