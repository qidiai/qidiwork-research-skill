"""Data profiling for tabular research datasets.

Produces a JSON profile (machine-readable) and a compact Markdown summary.  The
profile is descriptive: it never changes the input and never silently fills
missing values.  Type/group/target hints are suggestions for the Agent to
confirm against ``task.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from qidi_io import now_iso, read_table, slugify, write_json
from qidi_logging import get_logger

LOG = get_logger("qidi.profile")

TARGET_NAME_HINTS = ("target", "label", "class", "species", "quality", "strength", "price", "outcome", "response")
ID_NAME_HINTS = ("id", "index", "编号", "序号")
HIGH_MISSING_WARNING = 0.30


def _is_string_like(series: pd.Series) -> bool:
    return pd.api.types.is_string_dtype(series) or series.dtype == object or isinstance(series.dtype, pd.CategoricalDtype)


def infer_column_kind(series: pd.Series) -> str:
    """Return one of numeric / datetime / categorical / text / identifier."""

    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    non_null = series.dropna()
    n = int(len(non_null))
    if n == 0:
        return "categorical"
    unique = int(non_null.nunique(dropna=True))
    lengths = non_null.astype(str).str.len()
    mean_len = float(lengths.mean()) if len(lengths) else 0.0
    if unique <= max(20, int(0.05 * n)) and unique < max(n, 1):
        return "categorical"
    if unique >= 0.95 * n and mean_len > 32:
        return "text"
    if unique >= 0.95 * n and mean_len <= 32:
        return "identifier"
    if mean_len > 100:
        return "text"
    return "categorical"


def _numeric_summary(series: pd.Series) -> dict[str, Any]:
    numeric = pd.to_numeric(series, errors="coerce")
    n = int(numeric.notna().sum())
    result: dict[str, Any] = {
        "n": n,
        "mean": float(numeric.mean()) if n else None,
        "median": float(numeric.median()) if n else None,
        "std": float(numeric.std(ddof=1)) if n > 1 else None,
        "min": float(numeric.min()) if n else None,
        "q1": float(numeric.quantile(0.25)) if n else None,
        "q3": float(numeric.quantile(0.75)) if n else None,
        "max": float(numeric.max()) if n else None,
        "skew": float(numeric.skew()) if n > 2 else None,
    }
    q1, q3 = result["q1"], result["q3"]
    if n and q1 is not None and q3 is not None:
        iqr = q3 - q1
        if iqr > 0:
            low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            mask = (numeric < low) | (numeric > high)
            result["outlier_count_iqr"] = int(mask.sum())
            result["outlier_rate_iqr"] = float(mask.sum() / n)
            result["iqr_low_fence"] = float(low)
            result["iqr_high_fence"] = float(high)
        else:
            result["outlier_count_iqr"] = 0
            result["outlier_rate_iqr"] = 0.0
            result["iqr_low_fence"] = float(q1)
            result["iqr_high_fence"] = float(q3)
    else:
        result["outlier_count_iqr"] = 0
        result["outlier_rate_iqr"] = 0.0
    return result


def _top_values(series: pd.Series, k: int = 10) -> list[dict[str, Any]]:
    counts = series.value_counts(dropna=True).head(k)
    return [{"value": str(index), "count": int(count)} for index, count in counts.items()]


def profile_dataframe(frame: pd.DataFrame, meta: dict[str, Any], *, dataset_id: str = "dataset") -> dict[str, Any]:
    """Profile a DataFrame without modifying it."""

    n_rows, n_columns = int(frame.shape[0]), int(frame.shape[1])
    if n_columns == 0:
        raise ValueError("dataset has no columns")
    duplicate_columns = [str(c) for c in frame.columns[frame.columns.duplicated()].tolist()]
    duplicate_rows = int(frame.duplicated().sum())
    missing_cells = int(frame.isna().sum().sum())
    missing_cell_rate = float(missing_cells / (n_rows * n_columns)) if n_rows and n_columns else 0.0
    columns: list[dict[str, Any]] = []
    warnings: list[str] = []

    for column in frame.columns:
        series = frame[column]
        name = str(column)
        kind = infer_column_kind(series)
        non_null = int(series.notna().sum())
        missing = int(series.isna().sum())
        missing_rate = float(missing / n_rows) if n_rows else 0.0
        unique = int(series.nunique(dropna=True))
        info: dict[str, Any] = {
            "name": name,
            "dtype": str(series.dtype),
            "kind": kind,
            "non_null": non_null,
            "missing": missing,
            "missing_rate": missing_rate,
            "unique": unique,
            "flags": [],
        }
        if missing:
            info["flags"].append("has_missing")
        if missing_rate >= HIGH_MISSING_WARNING:
            info["flags"].append("high_missing")
            warnings.append(f"column {name!r} has {missing_rate:.1%} missing values (n={missing})")
        if unique <= 1 and non_null:
            info["flags"].append("constant")
        if n_rows > 1 and unique >= n_rows:
            info["flags"].append("unique_per_row")
        lowered = name.lower()
        if kind == "identifier" or (any(h in lowered for h in ID_NAME_HINTS) and unique >= 0.9 * max(n_rows, 1)):
            info["flags"].append("id_like")
        if kind == "numeric":
            info.update(_numeric_summary(series))
            if n_rows and unique == n_rows:
                info["flags"].append("possible_id_numeric")
        else:
            values = series.dropna()
            if len(values):
                info["top_values"] = _top_values(values)
                info["mean_length"] = float(values.astype(str).str.len().mean())
            if _is_string_like(series) and len(values):
                text_values = values.astype(str)
                numeric_like = float(pd.to_numeric(text_values, errors="coerce").notna().mean())
                info["numeric_like_ratio"] = numeric_like
                if numeric_like >= 0.8 and unique > 5:
                    info["flags"].append("looks_numeric_as_text")
                    warnings.append(
                        f"column {name!r} is text but {numeric_like:.0%} of values parse as numeric; consider coerce_numeric"
                    )
                stripped = text_values.str.strip()
                if int((stripped != text_values).sum()) > 0:
                    info["flags"].append("has_surrounding_whitespace")
                    warnings.append(f"column {name!r} has values with leading/trailing whitespace")
        columns.append(info)

    if duplicate_columns:
        warnings.append(f"duplicate column names detected: {duplicate_columns}")
    if duplicate_rows:
        warnings.append(f"{duplicate_rows} completely duplicated rows detected")
    if n_rows == 0:
        warnings.append("dataset has zero rows; descriptive statistics are unavailable")

    target_candidates: list[str] = []
    group_candidates: list[str] = []
    for info in columns:
        name = str(info["name"])
        lowered = name.lower()
        if info["kind"] == "numeric":
            if any(hint in lowered for hint in TARGET_NAME_HINTS):
                target_candidates.append(name)
        elif info["kind"] == "categorical":
            if any(hint in lowered for hint in TARGET_NAME_HINTS) and 2 <= info["unique"] <= 20:
                target_candidates.append(name)
            if 2 <= info["unique"] <= 12 and "id_like" not in info["flags"]:
                if name not in group_candidates:
                    group_candidates.append(name)

    if not target_candidates:
        for info in columns:
            if info["kind"] == "numeric" and "id_like" not in info["flags"] and info["unique"] > 5:
                target_candidates.append(str(info["name"]))
    target_candidates = list(dict.fromkeys(target_candidates))

    type_counts: dict[str, int] = {}
    for info in columns:
        type_counts[info["kind"]] = type_counts.get(info["kind"], 0) + 1

    profile = {
        "schema_version": "1.0",
        "generated_at": now_iso(),
        "dataset": {
            "id": dataset_id,
            "path": meta.get("path"),
            "format": meta.get("format"),
            "sha256": meta.get("sha256"),
            "size_bytes": meta.get("size_bytes"),
            "table": meta.get("table"),
            "sql": meta.get("sql"),
            "tables": meta.get("tables"),
            "table_row_counts": meta.get("table_row_counts"),
            "n_rows": n_rows,
            "n_columns": n_columns,
        },
        "shape": {"n_rows": n_rows, "n_columns": n_columns},
        "column_kind_counts": type_counts,
        "columns": columns,
        "duplicates": {
            "duplicate_rows": duplicate_rows,
            "duplicate_row_rate": float(duplicate_rows / n_rows) if n_rows else 0.0,
            "duplicate_columns": duplicate_columns,
        },
        "missing": {"cells": missing_cells, "rate": missing_cell_rate},
        "candidate_targets": target_candidates,
        "candidate_groups": group_candidates,
        "warnings": warnings,
        "suggestions": _build_suggestions(columns, n_rows),
        "note": "Type, target and group candidates are heuristic hints. Confirm them against task.md and the data dictionary.",
    }
    LOG.info(
        "profiled dataset id=%s rows=%d cols=%d warnings=%d target_candidates=%s group_candidates=%s",
        dataset_id,
        n_rows,
        n_columns,
        len(warnings),
        target_candidates[:3],
        group_candidates[:3],
    )
    return profile


def _build_suggestions(columns: list[dict[str, Any]], n_rows: int) -> list[str]:
    suggestions: list[str] = []
    if any("has_missing" in c.get("flags", []) for c in columns):
        suggestions.append("Missingness is present: decide per column on retain/flag/impute/drop and record the rule in clean config.")
    if any("looks_numeric_as_text" in c.get("flags", []) for c in columns):
        suggestions.append("Some text columns look numeric: coerce them explicitly and report how many values fail conversion.")
    if any("constant" in c.get("flags", []) for c in columns):
        suggestions.append("Constant columns carry no variance: check whether they should be excluded from correlation/tests.")
    if any("outlier_count_iqr" in c and c.get("outlier_count_iqr", 0) > 0 for c in columns):
        suggestions.append("IQR outliers exist: flag or cap them only with a stated rationale; never silently remove them.")
    if n_rows and n_rows < 30:
        suggestions.append("Small sample (n<30): interpret descriptive statistics and tests cautiously.")
    if not suggestions:
        suggestions.append("No structural red flags from the automatic profile; still confirm units, data dictionary and task requirements.")
    return suggestions


def profile_markdown(profile: dict[str, Any]) -> str:
    dataset = profile["dataset"]
    lines: list[str] = []
    lines.append(f"# Data profile — {dataset.get('id', 'dataset')}")
    lines.append("")
    lines.append(f"- Generated: {profile.get('generated_at')}")
    lines.append(f"- Source: `{dataset.get('path')}`")
    lines.append(f"- Format: {dataset.get('format')}; table: {dataset.get('table')}")
    lines.append(f"- SHA-256: `{dataset.get('sha256')}`")
    lines.append(f"- Shape: {dataset.get('n_rows')} rows × {dataset.get('n_columns')} columns")
    snapshot = dataset.get("snapshot")
    if isinstance(snapshot, dict) and snapshot.get("path"):
        lines.append(f"- Raw snapshot: `{snapshot.get('path')}` (rows={snapshot.get('rows')}, SHA-256 `{snapshot.get('sha256')}`)")
    lines.append(f"- Duplicate rows: {profile['duplicates']['duplicate_rows']} ({profile['duplicates']['duplicate_row_rate']:.1%})")
    if dataset.get("sql"):
        lines.append("- SQL query:")
        lines.append("")
        lines.append("```sql")
        lines.append(str(dataset["sql"]))
        lines.append("```")
    lines.append("")
    lines.append("## Columns")
    lines.append("")
    lines.append("| column | kind | dtype | non-null | missing | missing % | unique | flags |")
    lines.append("|---|---|---|---:|---:|---:|---:|---|")
    for column in profile["columns"]:
        flags = ", ".join(column.get("flags", [])) or "-"
        lines.append(
            f"| {column['name']} | {column['kind']} | {column['dtype']} | {column['non_null']} | "
            f"{column['missing']} | {column['missing_rate']:.1%} | {column['unique']} | {flags} |"
        )
    lines.append("")
    numeric_cols = [c for c in profile["columns"] if c["kind"] == "numeric"]
    if numeric_cols:
        lines.append("## Numeric summaries")
        lines.append("")
        lines.append("| column | n | mean | median | std | min | q1 | q3 | max | IQR outliers |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for c in numeric_cols:
            lines.append(
                f"| {c['name']} | {c['n']} | {_fmt(c.get('mean'))} | {_fmt(c.get('median'))} | "
                f"{_fmt(c.get('std'))} | {_fmt(c.get('min'))} | {_fmt(c.get('q1'))} | {_fmt(c.get('q3'))} | "
                f"{_fmt(c.get('max'))} | {c.get('outlier_count_iqr', 0)} |"
            )
        lines.append("")
    lines.append(f"- Candidate targets (heuristic): {', '.join(profile.get('candidate_targets', [])) or '—'}")
    lines.append(f"- Candidate groups (heuristic): {', '.join(profile.get('candidate_groups', [])) or '—'}")
    lines.append("")
    if profile.get("warnings"):
        lines.append("## Warnings")
        lines.append("")
        for warning in profile["warnings"]:
            lines.append(f"- {warning}")
        lines.append("")
    if profile.get("experience_hints"):
        lines.append("## Experience-bank hints (planning aid only)")
        lines.append("")
        for item in profile["experience_hints"]:
            lines.append(f"- `{item.get('record_id', '?')}`: {item.get('text', '')}")
        lines.append("")
    lines.append("## Suggestions")
    lines.append("")
    for suggestion in profile.get("suggestions", []):
        lines.append(f"- {suggestion}")
    lines.append("")
    lines.append("_Type, target and group hints are automatic suggestions; confirm against task.md and data dictionary._")
    lines.append("")
    return "\n".join(lines)


def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number) >= 1000:
        return f"{number:,.2f}"
    if abs(number) >= 1:
        return f"{number:.3f}"
    return f"{number:.4g}"


def profile_file(
    input_path: str | Path,
    *,
    dataset_id: str,
    out_dir: str | Path,
    table: str | None = None,
    sql: str | None = None,
) -> dict[str, Any]:
    """Read, profile and write ``profile.json`` / ``profile.md`` into out_dir."""

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    frame, meta = read_table(input_path, table=table, sql=sql)
    profile = profile_dataframe(frame, meta, dataset_id=dataset_id)
    write_json(out / "profile.json", profile)
    (out / "profile.md").write_text(profile_markdown(profile), encoding="utf-8")
    LOG.info("wrote profile artifacts dir=%s rows=%d cols=%d", out, meta["n_rows"], meta["n_columns"])
    return profile


__all__ = [
    "HIGH_MISSING_WARNING",
    "infer_column_kind",
    "profile_dataframe",
    "profile_file",
    "profile_markdown",
]
