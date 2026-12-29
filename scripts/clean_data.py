"""Rule-driven cleaning with an auditable log.

Every operation is explicit in a JSON config.  No cleaning happens by default.
The cleaner records row counts, affected columns and changed cells per step so
the report can explain exactly what was altered.  Unknown operations or missing
columns raise an error; they are never silently ignored.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from qidi_io import now_iso, read_json, read_table, sha256_file, write_csv, write_json
from qidi_logging import get_logger

LOG = get_logger("qidi.clean")

DEFAULT_MISSING_TOKENS = ["", "NA", "N/A", "NaN", "nan", "null", "None", "?"]
VALID_OPS = {
    "rename", "drop_columns", "strip_whitespace", "missing_tokens", "coerce_numeric",
    "convert_units", "drop_duplicates", "impute", "flag_outliers", "cap_outliers", "drop_outliers", "drop_missing",
}


class CleaningError(ValueError):
    """Invalid cleaning configuration or an operation that cannot be applied."""


def _restore_name(options: list[str], wanted: str) -> str:
    if wanted not in options:
        raise CleaningError(f"column {wanted!r} not found in {options}")
    return wanted


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def _outlier_mask(series: pd.Series, *, method: str, k: float) -> tuple[pd.Series, dict[str, Any]]:
    numeric = pd.to_numeric(series, errors="coerce")
    valid = numeric.dropna()
    if valid.empty:
        return pd.Series(False, index=series.index), {"warning": "column has no numeric values; no outlier fence computed"}
    if method == "iqr":
        q1, q3 = float(valid.quantile(0.25)), float(valid.quantile(0.75))
        iqr = q3 - q1
        if iqr == 0:
            return pd.Series(False, index=series.index), {"method": "iqr", "k": k, "q1": q1, "q3": q3, "lower": q1, "upper": q3, "warning": "IQR is zero; no outlier fence"}
        lower, upper = q1 - k * iqr, q3 + k * iqr
    elif method == "zscore":
        mean, std = float(valid.mean()), float(valid.std(ddof=1)) if len(valid) > 1 else 0.0
        if std == 0 or not np.isfinite(std):
            return pd.Series(False, index=series.index), {"method": "zscore", "k": k, "mean": mean, "std": std, "warning": "std is zero; no outlier fence"}
        lower, upper = mean - k * std, mean + k * std
    else:
        raise CleaningError(f"unsupported outlier method {method!r}; use iqr or zscore")
    mask = numeric.notna() & ((numeric < lower) | (numeric > upper))
    return mask, {"method": method, "k": k, "lower": lower, "upper": upper}


def _steps_as_list(config: Any) -> list[dict[str, Any]]:
    if config is None:
        return []
    if not isinstance(config, dict):
        raise CleaningError("cleaning config must be a JSON object")
    steps = config.get("steps", [])
    if not isinstance(steps, list):
        raise CleaningError("cleaning config 'steps' must be a list")
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise CleaningError(f"step {index} is not an object")
        op = step.get("op")
        if op not in VALID_OPS:
            raise CleaningError(f"step {index}: unknown op {op!r}; supported: {sorted(VALID_OPS)}")
    return steps


def clean_dataframe(frame: pd.DataFrame, config: dict[str, Any] | None) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Apply cleaning steps from ``config`` and return ``(cleaned, log)``."""

    data = frame.copy(deep=True)
    steps = _steps_as_list(config)
    original_columns = [str(c) for c in data.columns]
    original_rows = int(len(data))
    original_missing = int(data.isna().sum().sum())
    original_duplicates = int(data.duplicated().sum())
    records: list[dict[str, Any]] = []
    warnings: list[str] = []
    added_columns: list[str] = []
    removed_columns: list[str] = []

    for index, step in enumerate(steps):
        op = str(step.get("op"))
        before_index = list(data.index)
        rows_before = int(len(data))
        cells_before = int(data.isna().sum().sum())
        columns_before = [str(c) for c in data.columns]
        record: dict[str, Any] = {"step": index + 1, "op": op, "params": {k: v for k, v in step.items() if k != "op"}}
        detail: dict[str, Any] = {}
        changed_columns: list[str] = []
        cells_changed = 0
        try:
            if op == "rename":
                mapping = step.get("columns") or step.get("mapping") or {}
                if not isinstance(mapping, dict) or not mapping:
                    raise CleaningError("rename requires a non-empty 'columns' mapping")
                for old in mapping:
                    _restore_name(list(data.columns), old)
                data = data.rename(columns=mapping)
                if len(set(map(str, data.columns))) != len(data.columns):
                    raise CleaningError(f"rename produced duplicate column names: {list(data.columns)}")
                changed_columns = [str(v) for v in mapping.values()]
                detail = {"renamed": {str(k): str(v) for k, v in mapping.items()}}
            elif op == "drop_columns":
                target = step.get("columns")
                if not isinstance(target, list) or not target:
                    raise CleaningError("drop_columns requires a non-empty 'columns' list")
                for name in target:
                    _restore_name(list(data.columns), name)
                removed_columns.extend(str(name) for name in target)
                data = data.drop(columns=[str(name) for name in target])
                changed_columns = list(map(str, target))
                detail = {"dropped": changed_columns}
            elif op == "strip_whitespace":
                target = step.get("columns", "*")
                names = list(data.columns) if target == "*" else list(target)
                if not isinstance(names, list):
                    raise CleaningError("strip_whitespace 'columns' must be a list or '*'")
                for name in names:
                    _restore_name(list(data.columns), name)
                    if data[name].dtype == object or pd.api.types.is_string_dtype(data[name]):
                        original = data[name]
                        stripped = original.map(lambda v: v.strip() if isinstance(v, str) else v)
                        count = int((original.fillna("__NA__") != stripped.fillna("__NA__")).sum())
                        if count:
                            data[name] = stripped
                            cells_changed += count
                            changed_columns.append(str(name))
                detail = {"columns": [str(n) for n in names]}
            elif op == "missing_tokens":
                tokens = step.get("tokens") or DEFAULT_MISSING_TOKENS
                if not isinstance(tokens, list):
                    raise CleaningError("missing_tokens 'tokens' must be a list")
                token_set = {str(t) for t in tokens}
                for name in list(data.columns):
                    if data[name].dtype == object or pd.api.types.is_string_dtype(data[name]):
                        original = data[name]
                        mask = original.map(lambda v: isinstance(v, str) and v in token_set)
                        count = int(mask.sum())
                        if count:
                            data[name] = original.mask(mask, np.nan)
                            cells_changed += count
                            changed_columns.append(str(name))
                detail = {"tokens": sorted(token_set), "cells_masked": cells_changed}
            elif op == "coerce_numeric":
                target = step.get("columns")
                if not isinstance(target, list) or not target:
                    raise CleaningError("coerce_numeric requires a non-empty 'columns' list")
                for name in target:
                    _restore_name(list(data.columns), name)
                    original = data[name]
                    before_nonnull = original.notna()
                    was_numeric = pd.api.types.is_numeric_dtype(original) and not pd.api.types.is_bool_dtype(original)
                    converted = pd.to_numeric(original, errors="coerce")
                    failed = int((before_nonnull & converted.isna()).sum())
                    if not was_numeric:
                        # Always assign: an object column that already contains
                        # numeric-looking strings must still become a numeric
                        # dtype, or downstream stats silently drop the column.
                        data[name] = converted
                        converted_cells = int(before_nonnull.sum())
                        if converted_cells:
                            cells_changed += converted_cells
                            changed_columns.append(str(name))
                        if failed:
                            warnings.append(f"coerce_numeric column {name!r}: {failed} non-empty values could not be parsed and became NaN")
                    elif failed:
                        data[name] = converted
                        cells_changed += failed
                        changed_columns.append(str(name))
                        warnings.append(f"coerce_numeric column {name!r}: {failed} non-empty values could not be parsed and became NaN")
                detail = {"columns": [str(n) for n in target]}
            elif op == "convert_units":
                column = step.get("column")
                if not isinstance(column, str) or not column:
                    raise CleaningError("convert_units requires 'column'")
                _restore_name(list(data.columns), column)
                factors = step.get("factors")
                to_unit = step.get("to")
                if not isinstance(factors, dict) or not factors:
                    raise CleaningError("convert_units requires a non-empty 'factors' mapping")
                numeric_factors: dict[str, float] = {}
                for unit, factor in factors.items():
                    value = _num(factor)
                    if value is None or value <= 0:
                        raise CleaningError(f"convert_units factors must be positive finite numbers; got {unit!r}: {factor!r}")
                    numeric_factors[str(unit)] = value
                if to_unit is None or str(to_unit) not in numeric_factors:
                    raise CleaningError(f"convert_units target unit {to_unit!r} not found in factors {sorted(numeric_factors)}")
                target_unit = str(to_unit)
                target_scale = numeric_factors[target_unit]
                original = data[column]
                numeric = pd.to_numeric(original, errors="coerce")
                invalid = original.notna() & numeric.isna()
                if int(invalid.sum()):
                    raise CleaningError(f"convert_units column {column!r}: {int(invalid.sum())} non-numeric non-empty value(s) cannot be converted")
                if step.get("unit_col"):
                    unit_col = str(step["unit_col"])
                    _restore_name(list(data.columns), unit_col)
                    if unit_col == column:
                        raise CleaningError("convert_units 'unit_col' must differ from 'column'")
                    present = numeric.notna()
                    unit_values = data.loc[present, unit_col]
                    missing_units = unit_values.isna() | unit_values.astype(str).str.strip().eq("")
                    if int(missing_units.sum()):
                        raise CleaningError(f"convert_units column {column!r}: {int(missing_units.sum())} non-missing value(s) have missing units")
                    unit_strings = unit_values.astype(str).str.strip()
                    unknown_units = sorted(set(unit_strings) - set(numeric_factors))
                    if unknown_units:
                        raise CleaningError(f"convert_units column {column!r}: unknown unit(s) {unknown_units}; allowed: {sorted(numeric_factors)}")
                    converted_values = numeric.copy()
                    converted_values.loc[present] = numeric.loc[present] * unit_strings.map(lambda unit: numeric_factors[unit] / target_scale).astype(float)
                    data[column] = pd.to_numeric(converted_values, errors="coerce")
                    data.loc[present, unit_col] = target_unit
                    unit_counts = {str(unit): int(count) for unit, count in unit_strings.value_counts().sort_index().items()}
                    rows_converted = int(present.sum())
                    cells_changed += rows_converted
                    changed_columns.append(str(column))
                    if rows_converted:
                        changed_columns.append(unit_col)
                    detail = {
                        "column": str(column),
                        "unit_column": unit_col,
                        "to": target_unit,
                        "factors": numeric_factors,
                        "unit_counts_source": unit_counts,
                        "rows_converted": rows_converted,
                        "unit_column_updated": True,
                        "note": "values converted to target unit; source unit counts recorded",
                    }
                else:
                    from_unit = step.get("from")
                    if from_unit is None or str(from_unit) not in numeric_factors:
                        raise CleaningError(f"convert_units requires 'unit_col' or a 'from' unit in factors; got {from_unit!r}")
                    factor = numeric_factors[str(from_unit)] / target_scale
                    converted_values = numeric * factor
                    data[column] = pd.to_numeric(converted_values, errors="coerce")
                    rows_converted = int(numeric.notna().sum())
                    cells_changed += rows_converted
                    if rows_converted:
                        changed_columns.append(str(column))
                    detail = {
                        "column": str(column),
                        "from": str(from_unit),
                        "to": target_unit,
                        "factor": factor,
                        "rows_converted": rows_converted,
                        "note": "constant unit conversion; original unit not tracked in a column",
                    }
            elif op == "drop_duplicates":
                subset = step.get("subset")
                keep = step.get("keep", "first")
                if subset is not None:
                    subset = list(subset)
                    for name in subset:
                        _restore_name(list(data.columns), name)
                if keep not in ("first", "last", False):
                    raise CleaningError("drop_duplicates 'keep' must be first, last or false")
                before = len(data)
                data = data.drop_duplicates(subset=subset, keep=keep)
                detail = {"subset": subset, "keep": keep, "removed": before - len(data)}
            elif op == "impute":
                names = step.get("columns") if "columns" in step else [step.get("column")]
                if not names or any(n is None for n in names):
                    raise CleaningError("impute requires 'column' or 'columns'")
                if not isinstance(names, list):
                    names = [names]
                method = str(step.get("method", "median")).lower()
                constant = step.get("value")
                if method not in {"mean", "median", "mode", "constant"}:
                    raise CleaningError("impute method must be mean, median, mode or constant")
                for name in names:
                    _restore_name(list(data.columns), name)
                    missing_mask = data[name].isna()
                    count = int(missing_mask.sum())
                    if not count:
                        continue
                    if method in {"mean", "median"}:
                        numeric = pd.to_numeric(data[name], errors="coerce")
                        if numeric.notna().sum() == 0:
                            raise CleaningError(f"impute {method} impossible for non-numeric/empty column {name!r}")
                        fill = float(numeric.mean() if method == "mean" else numeric.median())
                    elif method == "mode":
                        modes = data[name].mode(dropna=True)
                        if modes.empty:
                            raise CleaningError(f"impute mode impossible for all-missing column {name!r}")
                        fill = modes.iloc[0]
                    else:
                        if constant is None:
                            raise CleaningError("impute constant requires 'value'")
                        fill = constant
                    data[name] = data[name].fillna(fill)
                    cells_changed += count
                    changed_columns.append(str(name))
                    detail.setdefault("imputed", {})[str(name)] = {"method": method, "value": fill.item() if hasattr(fill, "item") else fill, "count": count}
            elif op == "flag_outliers":
                target = step.get("columns")
                if not isinstance(target, list) or not target:
                    raise CleaningError("flag_outliers requires a non-empty 'columns' list")
                method = str(step.get("method", "iqr")).lower()
                k = float(step.get("k", 1.5))
                for name in target:
                    _restore_name(list(data.columns), name)
                    mask, info = _outlier_mask(data[name], method=method, k=k)
                    if info.get("warning"):
                        warnings.append(f"flag_outliers {name!r}: {info['warning']}")
                    flag_name = f"{name}_outlier_{method}"
                    if flag_name in data.columns:
                        warnings.append(f"flag_outliers overwrote existing column {flag_name!r}")
                    else:
                        added_columns.append(flag_name)
                    data[flag_name] = mask.astype(int)
                    cells_changed += int(mask.sum())
                    changed_columns.append(flag_name)
                    detail.setdefault("outliers", {})[str(name)] = {**info, "count": int(mask.sum())}
            elif op in {"cap_outliers", "drop_outliers"}:
                target = step.get("columns")
                if not isinstance(target, list) or not target:
                    raise CleaningError(f"{op} requires a non-empty 'columns' list")
                method = str(step.get("method", "iqr")).lower()
                k = float(step.get("k", 1.5))
                masks: dict[str, pd.Series] = {}
                bounds: dict[str, dict[str, Any]] = {}
                for name in target:
                    _restore_name(list(data.columns), name)
                    mask, info = _outlier_mask(data[name], method=method, k=k)
                    masks[name] = mask
                    bounds[str(name)] = info
                    if info.get("warning"):
                        warnings.append(f"{op} {name!r}: {info['warning']}")
                if op == "cap_outliers":
                    for name, mask in masks.items():
                        if not mask.any():
                            continue
                        numeric = pd.to_numeric(data[name], errors="coerce")
                        lower, upper = bounds[name].get("lower"), bounds[name].get("upper")
                        if lower is None or upper is None:
                            continue
                        capped = numeric.clip(lower=lower, upper=upper)
                        changed = int((numeric.fillna(0) != capped.fillna(0)).sum())
                        data[name] = capped
                        cells_changed += changed
                        changed_columns.append(str(name))
                    detail = {"bounds": bounds}
                else:
                    combined = pd.Series(False, index=data.index)
                    for mask in masks.values():
                        combined = combined | mask
                    removed = int(combined.sum())
                    data = data.loc[~combined]
                    detail = {"bounds": bounds, "removed": removed}
            elif op == "drop_missing":
                target = step.get("columns")
                if target is None:
                    target = list(data.columns)
                if not isinstance(target, list) or not target:
                    raise CleaningError("drop_missing requires 'columns' list or omitted for all columns")
                for name in target:
                    _restore_name(list(data.columns), name)
                how = str(step.get("how", "any")).lower()
                if how not in {"any", "all"}:
                    raise CleaningError("drop_missing 'how' must be any or all")
                before = len(data)
                data = data.dropna(subset=target, how=how)
                detail = {"columns": [str(n) for n in target], "how": how, "removed": before - len(data)}
            else:  # pragma: no cover - guarded by _steps_as_list
                raise CleaningError(f"unknown op {op!r}")
        except CleaningError as exc:
            LOG.error("cleaning step=%d op=%s failed columns_before=%s error=%s", index + 1, op, columns_before, exc)
            raise CleaningError(f"step {index + 1} ({op}) failed: {exc}") from exc

        record.update(
            {
                "rows_before": rows_before,
                "rows_after": int(len(data)),
                "rows_changed": int(len(data)) - rows_before,
                "missing_before": cells_before,
                "missing_after": int(data.isna().sum().sum()),
                "cells_changed": cells_changed,
                "columns_affected": changed_columns,
                "detail": detail,
                "removed_source_rows": [int(i) + 1 for i in before_index if i not in set(data.index)],
            }
        )
        records.append(record)
        LOG.info(
            "cleaning step=%d op=%s rows_before=%d rows_after=%d cells_changed=%d columns=%s",
            index + 1, op, rows_before, len(data), cells_changed, changed_columns,
        )

    cleaned = data
    final_missing = int(cleaned.isna().sum().sum())
    final_duplicates = int(cleaned.duplicated().sum())
    log: dict[str, Any] = {
        "schema_version": "1.0",
        "generated_at": now_iso(),
        "config": config if config is not None else {"steps": []},
        "steps": records,
        "summary": {
            "original_rows": original_rows,
            "final_rows": int(len(cleaned)),
            "rows_removed": original_rows - int(len(cleaned)),
            "original_columns": original_columns,
            "final_columns": [str(c) for c in cleaned.columns],
            "added_columns": added_columns,
            "removed_columns": removed_columns,
            "original_missing_cells": original_missing,
            "final_missing_cells": final_missing,
            "missing_delta": final_missing - original_missing,
            "original_duplicate_rows": original_duplicates,
            "final_duplicate_rows": final_duplicates,
            "steps_executed": len(records),
        },
        "warnings": warnings,
        "note": "No cleaning is performed unless listed in config.steps. Each entry above records the effect of one explicit rule.",
    }
    return cleaned, log


def clean_file(
    input_path: str | Path,
    *,
    dataset_id: str,
    out_dir: str | Path,
    config_path: str | Path | None = None,
    table: str | None = None,
    sql: str | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Read an input, clean by config, and write artifacts to out_dir."""

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    frame, meta = read_table(input_path, table=table, sql=sql)
    config: dict[str, Any] | None = None
    if config_path:
        config = read_json(config_path)
        if not isinstance(config, dict):
            raise CleaningError("cleaning config root must be a JSON object")
    cleaned, log = clean_dataframe(frame, config)
    cleaned_path = write_csv(out / "cleaned.csv", cleaned)
    removed_reason: dict[int, str] = {}
    for step in log.get("steps", []):
        for source_row in step.get("removed_source_rows", []):
            removed_reason.setdefault(int(source_row), f"step {step.get('step')}: {step.get('op')}")
    kept_rows = {int(i) + 1: pos + 1 for pos, i in enumerate(cleaned.index)}
    audit_rows = []
    for source_row in range(1, int(log["summary"]["original_rows"]) + 1):
        if source_row in kept_rows:
            audit_rows.append({"source_row": source_row, "outcome": "kept", "analysis_row": kept_rows[source_row], "reason": "kept after cleaning"})
        else:
            audit_rows.append({"source_row": source_row, "outcome": "removed", "analysis_row": None, "reason": removed_reason.get(source_row, "removed by cleaning step")})
    audit_path = write_csv(out / "row_audit.csv", pd.DataFrame(audit_rows, columns=["source_row", "outcome", "analysis_row", "reason"]))
    log.update(
        {
            "dataset_id": dataset_id,
            "input_path": str(Path(input_path)),
            "input_sha256": meta.get("sha256"),
            "output_path": str(cleaned_path),
            "output_sha256": sha256_file(cleaned_path),
            "row_audit": {"path": audit_path.name, "rows": len(audit_rows), "removed": len(removed_reason)},
            "table": meta.get("table"),
            "sql": meta.get("sql"),
        }
    )
    write_json(out / "cleaning_log.json", log)
    LOG.info(
        "cleaning written out=%s rows=%d→%d missing_cells=%d→%d steps=%d",
        out,
        log["summary"]["original_rows"],
        log["summary"]["final_rows"],
        log["summary"]["original_missing_cells"],
        log["summary"]["final_missing_cells"],
        log["summary"]["steps_executed"],
    )
    return cleaned, log


__all__ = ["CleaningError", "VALID_OPS", "clean_dataframe", "clean_file"]
