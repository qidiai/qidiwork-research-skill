"""Independent verification for a completed QidiWork analysis run.

The verifier re-reads the original input, replays cleaning, recomputes the
reported statistics with independent formulas, checks the source-row audit and
validates every plotted target-scatter point against ``cleaned.csv``.  It is a
consistency check, not a scientific peer review.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from clean_data import clean_dataframe
from qidi_io import now_iso, read_json, read_table, sha256_file, write_json
from qidi_logging import get_logger

LOG = get_logger("qidi.verify")

REL_TOL = 1e-7
ABS_TOL = 1e-9
MAX_ISSUES = 25
REQUIRED_FILES = [
    "profile.json",
    "source_snapshot.csv",
    "task_brief.json",
    "cleaning_log.json",
    "cleaned.csv",
    "row_audit.csv",
    "stats.json",
    "figures.json",
    "provenance.json",
]


def _read_optional(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return read_json(path)
    except Exception as exc:  # noqa: BLE001
        LOG.warning("verify could not read %s: %s", path, exc)
        return None


def _resolve_input_path(run: Path, raw: Any) -> Path | None:
    if not raw:
        return None
    value = Path(str(raw))
    candidates = [value] if value.is_absolute() else [run / value, Path.cwd() / value, value]
    for candidate in candidates:
        try:
            if candidate.exists() and candidate.is_file():
                return candidate.resolve()
        except OSError:
            continue
    return None


def _close(expected: Any, actual: Any, *, rtol: float = REL_TOL, atol: float = ABS_TOL) -> bool:
    if expected is None or actual is None:
        return expected is None and actual is None
    try:
        a = float(expected)
        b = float(actual)
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(a) and math.isfinite(b)):
        return a == b
    return math.isclose(a, b, rel_tol=rtol, abs_tol=atol)


def _cap(issues: list[str]) -> list[str]:
    return issues[:MAX_ISSUES]


def _compare_frames(actual: pd.DataFrame, replay: pd.DataFrame) -> list[str]:
    issues: list[str] = []
    a = actual.reset_index(drop=True)
    b = replay.reset_index(drop=True)
    if list(a.columns) != list(b.columns):
        return [f"cleaned.csv columns {list(a.columns)} != replayed columns {list(b.columns)}"]
    if a.shape != b.shape:
        return [f"cleaned.csv shape {a.shape} != replayed shape {b.shape}"]
    for column in a.columns:
        left = a[column]
        right = b[column]
        if pd.api.types.is_numeric_dtype(left) and pd.api.types.is_numeric_dtype(right):
            x = pd.to_numeric(left, errors="coerce").to_numpy(dtype=float)
            y = pd.to_numeric(right, errors="coerce").to_numpy(dtype=float)
            if not np.allclose(x, y, rtol=REL_TOL, atol=ABS_TOL, equal_nan=True):
                bad = int(np.sum(~np.isclose(x, y, rtol=REL_TOL, atol=ABS_TOL, equal_nan=True)))
                issues.append(f"column {column!r}: {bad} replayed value(s) differ")
        else:
            left_values = ["<NA>" if pd.isna(v) else str(v) for v in left.tolist()]
            right_values = ["<NA>" if pd.isna(v) else str(v) for v in right.tolist()]
            if left_values != right_values:
                bad = sum(1 for x, y in zip(left_values, right_values) if x != y)
                issues.append(f"column {column!r}: {bad} replayed value(s) differ")
        if len(issues) >= MAX_ISSUES:
            break
    return issues


def _numeric_facts(series: pd.Series) -> dict[str, Any]:
    values = pd.to_numeric(series, errors="coerce")
    n = int(values.notna().sum())
    return {
        "n": n,
        "mean": float(values.mean()) if n else None,
        "median": float(values.median()) if n else None,
        "std": float(values.std(ddof=1)) if n > 1 else None,
        "min": float(values.min()) if n else None,
        "q1": float(values.quantile(0.25)) if n else None,
        "q3": float(values.quantile(0.75)) if n else None,
        "max": float(values.max()) if n else None,
    }


def _compare_numeric(label: str, expected: dict[str, Any], actual: dict[str, Any], issues: list[str]) -> None:
    for key in ("n", "mean", "median", "std", "min", "q1", "q3", "max"):
        if key in actual and key in expected and not _close(expected[key], actual[key]):
            issues.append(f"{label}.{key}: reported {actual[key]!r}, recomputed {expected[key]!r}")


def _bh_adjust(values: list[float | None]) -> list[float | None]:
    indexed = [(i, float(v)) for i, v in enumerate(values) if v is not None and math.isfinite(float(v))]
    adjusted: list[float | None] = [None] * len(values)
    if not indexed:
        return adjusted
    ordered = sorted(indexed, key=lambda item: item[1])
    m = len(ordered)
    running = 1.0
    for rank in range(m, 0, -1):
        index, value = ordered[rank - 1]
        running = min(running, value * m / rank)
        adjusted[index] = min(1.0, running)
    return adjusted


def _row_audit_issues(run: Path, cleaning: dict[str, Any], final_rows: int, expected_kept: dict[int, int] | None) -> list[str]:
    issues: list[str] = []
    audit_path = run / "row_audit.csv"
    if not audit_path.exists():
        return ["row_audit.csv is missing"]
    audit, _meta = read_table(audit_path)
    required = ["source_row", "outcome", "analysis_row", "reason"]
    missing = [name for name in required if name not in audit.columns]
    if missing:
        return [f"row_audit.csv missing columns {missing}"]
    original_rows = int(cleaning.get("summary", {}).get("original_rows") or 0)
    if len(audit) != original_rows:
        issues.append(f"row_audit rows={len(audit)} but original_rows={original_rows}")
    source_rows = audit["source_row"].tolist()
    if source_rows != list(range(1, original_rows + 1)):
        issues.append("row_audit source_row is not 1..original_rows in order")
    outcomes = set(audit["outcome"].astype(str))
    if not outcomes <= {"kept", "removed"}:
        issues.append(f"row_audit has unknown outcomes {sorted(outcomes)}")
    kept = audit[audit["outcome"].astype(str) == "kept"]
    removed = audit[audit["outcome"].astype(str) == "removed"]
    if len(kept) != final_rows:
        issues.append(f"row_audit kept rows={len(kept)} but cleaning summary final_rows={final_rows}")
    if removed["reason"].isna().any() or (removed["reason"].astype(str).str.strip() == "").any():
        issues.append("row_audit removed rows must have a reason")
    if kept["analysis_row"].isna().any():
        issues.append("row_audit kept rows must have analysis_row")
    else:
        analysis_rows = [int(v) for v in kept["analysis_row"].tolist()]
        if analysis_rows != list(range(1, final_rows + 1)):
            issues.append("row_audit analysis_row is not 1..final_rows for kept rows")
        actual_map = {int(source): int(analysis) for source, analysis in zip(kept["source_row"], kept["analysis_row"])}
        if expected_kept is not None and actual_map != expected_kept:
            issues.append("row_audit kept mapping does not match the replayed cleaning")
    removed_expected: set[int] = set()
    for step in cleaning.get("steps", []) or []:
        if not isinstance(step, dict):
            continue
        rows = step.get("removed_source_rows")
        if rows is None:
            continue
        for row in rows:
            removed_expected.add(int(row))
            reason = str(step.get("step")) + ": " + str(step.get("op"))
            matching = audit[(audit["source_row"] == int(row)) & (audit["outcome"].astype(str) == "removed")]
            if matching.empty:
                issues.append(f"step {step.get('step')} removed source_row {row} is missing from row_audit")
            elif reason not in str(matching.iloc[0]["reason"]):
                issues.append(f"source_row {row} reason does not name {reason}")
    actual_removed = set(int(v) for v in removed["source_row"].tolist())
    if actual_removed != removed_expected:
        issues.append(f"row_audit removed rows {sorted(actual_removed)} != cleaning_log removed rows {sorted(removed_expected)}")
    meta = cleaning.get("row_audit") or {}
    if meta:
        if int(meta.get("rows", -1)) != len(audit):
            issues.append(f"cleaning_log.row_audit.rows={meta.get('rows')} != {len(audit)}")
        if int(meta.get("removed", -1)) != len(removed):
            issues.append(f"cleaning_log.row_audit.removed={meta.get('removed')} != {len(removed)}")
    return issues


def _stats_issues(frame: pd.DataFrame, stats: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    params = stats.get("parameters") or {}
    numeric = [str(c) for c in stats.get("numeric_columns") or [] if str(c) in frame.columns]
    # 1. Numeric summaries.
    for item in stats.get("numeric_summary") or []:
        column = str(item.get("column"))
        if column not in frame.columns:
            issues.append(f"numeric_summary column {column!r} is absent from cleaned.csv")
            continue
        _compare_numeric(f"numeric_summary[{column}]", _numeric_facts(frame[column]), item, issues)
    # 2. Group summaries.
    group = params.get("group")
    if group and str(group) in frame.columns:
        group_series = frame[str(group)].astype(str)
        for entry in stats.get("group_summary") or []:
            level = str(entry.get("group"))
            subset = frame[group_series == level]
            if len(subset) != int(entry.get("n", -1)):
                issues.append(f"group_summary[{level}].n: reported {entry.get('n')}, recomputed {len(subset)}")
            for column, reported in (entry.get("stats") or {}).items():
                if str(column) not in subset.columns:
                    issues.append(f"group_summary[{level}] column {column!r} absent from cleaned.csv")
                    continue
                _compare_numeric(f"group_summary[{level}].{column}", _numeric_facts(subset[str(column)]), reported, issues)
    # 3. Group tests.
    try:
        from scipy import stats as _st  # type: ignore
    except Exception as exc:  # noqa: BLE001
        _st = None
        issues.append(f"scipy unavailable; cannot independently recompute group tests ({type(exc).__name__}: {exc})")
    for test in stats.get("group_tests") or []:
        if test.get("skipped") or test.get("test") not in {"welch_t", "one_way_anova"}:
            continue
        column = str(test.get("column"))
        group_column = str(test.get("group_column"))
        if column not in frame.columns or group_column not in frame.columns:
            issues.append(f"group test references missing columns {column!r}, {group_column!r}")
            continue
        combined = pd.DataFrame({"value": pd.to_numeric(frame[column], errors="coerce"), "group": frame[group_column]}).dropna(subset=["value", "group"])
        combined["group"] = combined["group"].astype(str)
        levels = sorted([str(v) for v in pd.unique(combined["group"])])
        arrays = [combined.loc[combined["group"] == level, "value"].to_numpy(dtype=float) for level in levels]
        if int(test.get("n_total", -1)) != int(len(combined)):
            issues.append(f"group test {column}: n_total={test.get('n_total')} but cleaned.csv yields {len(combined)}")
        if _st is None:
            continue
        try:
            if test.get("test") == "welch_t" and len(arrays) == 2:
                result = _st.ttest_ind(arrays[0], arrays[1], equal_var=False, nan_policy="omit")
                expected_stat = float(result.statistic)
                expected_p = float(result.pvalue)
                pooled_num = (len(arrays[0]) - 1) * np.var(arrays[0], ddof=1) + (len(arrays[1]) - 1) * np.var(arrays[1], ddof=1)
                pooled_den = len(arrays[0]) + len(arrays[1]) - 2
                pooled = math.sqrt(pooled_num / pooled_den) if pooled_den > 0 and pooled_num > 0 else 0.0
                difference = float(np.mean(arrays[1]) - np.mean(arrays[0]))
                expected_effect = difference / pooled if pooled > 0 else None
                for key, expected in (("statistic", expected_stat), ("p_value", expected_p), ("mean_difference", difference), ("effect_size", expected_effect)):
                    if key in test and not _close(expected, test.get(key)):
                        issues.append(f"group test {column}.{key}: reported {test.get(key)!r}, recomputed {expected!r}")
                se = math.sqrt(float(np.var(arrays[0], ddof=1)) / len(arrays[0]) + float(np.var(arrays[1], ddof=1)) / len(arrays[1]))
                df = getattr(result, "df", None)
                if se > 0 and df is not None and float(df) > 0 and "mean_difference_ci95" in test:
                    tcrit = float(_st.t.ppf(0.975, float(df)))
                    expected_ci = [difference - tcrit * se, difference + tcrit * se]
                    actual_ci = test.get("mean_difference_ci95") or []
                    if len(actual_ci) != 2 or not all(_close(a, b) for a, b in zip(expected_ci, actual_ci)):
                        issues.append(f"group test {column}.mean_difference_ci95: reported {actual_ci}, recomputed {expected_ci}")
            elif test.get("test") == "one_way_anova" and len(arrays) >= 2:
                result = _st.f_oneway(*arrays)
                all_values = np.concatenate(arrays)
                grand = float(np.mean(all_values))
                ss_between = float(sum(len(a) * (float(np.mean(a)) - grand) ** 2 for a in arrays))
                ss_total = float(np.sum((all_values - grand) ** 2))
                expected_effect = ss_between / ss_total if ss_total > 0 else None
                for key, expected in (("statistic", float(result.statistic)), ("p_value", float(result.pvalue)), ("effect_size", expected_effect)):
                    if key in test and not _close(expected, test.get(key)):
                        issues.append(f"group test {column}.{key}: reported {test.get(key)!r}, recomputed {expected!r}")
            else:
                issues.append(f"group test {column}: unexpected test/group combination {test.get('test')!r}, {len(arrays)} groups")
        except Exception as exc:  # noqa: BLE001
            issues.append(f"group test {column}: recomputation raised {type(exc).__name__}: {exc}")
    # 4. Correlations.
    for pair in ((stats.get("correlations") or {}).get("top_pairs") or []):
        a, b = str(pair.get("a")), str(pair.get("b"))
        if a not in frame.columns or b not in frame.columns:
            issues.append(f"correlation pair references missing columns {a!r}, {b!r}")
            continue
        values = frame[[a, b]].apply(pd.to_numeric, errors="coerce").dropna()
        if int(pair.get("n_pairwise", -1)) != len(values):
            issues.append(f"correlation {a}/{b}: n_pairwise={pair.get('n_pairwise')}, recomputed {len(values)}")
        try:
            expected_pearson = float(values[a].corr(values[b], method="pearson"))
            expected_spearman = float(values[a].corr(values[b], method="spearman"))
            for key, expected in (("pearson_r", expected_pearson), ("spearman_r", expected_spearman)):
                if key in pair and not _close(expected, pair.get(key)):
                    issues.append(f"correlation {a}/{b}.{key}: reported {pair.get(key)!r}, recomputed {expected!r}")
        except Exception as exc:  # noqa: BLE001
            issues.append(f"correlation {a}/{b}: recomputation raised {type(exc).__name__}: {exc}")
    target = params.get("target")
    for item in ((stats.get("correlations") or {}).get("target_correlations") or []):
        feature = str(item.get("feature"))
        if not target or str(target) not in frame.columns or feature not in frame.columns:
            issues.append(f"target correlation references missing columns {target!r}, {feature!r}")
            continue
        values = frame[[str(target), feature]].apply(pd.to_numeric, errors="coerce").dropna()
        if int(item.get("n", -1)) != len(values):
            issues.append(f"target correlation {feature}: n={item.get('n')}, recomputed {len(values)}")
        try:
            if _st is not None and len(values) >= 3:
                pr = _st.pearsonr(values[str(target)], values[feature])
                sr = _st.spearmanr(values[str(target)], values[feature])
                for key, expected in (("pearson_r", float(pr.statistic)), ("spearman_r", float(sr.statistic))):
                    if key in item and not _close(expected, item.get(key)):
                        issues.append(f"target correlation {feature}.{key}: reported {item.get(key)!r}, recomputed {expected!r}")
        except Exception as exc:  # noqa: BLE001
            issues.append(f"target correlation {feature}: recomputation raised {type(exc).__name__}: {exc}")
    # 5. BH-FDR group-test values.
    contrast_p: list[float | None] = []
    for item in stats.get("contrasts") or []:
        if item.get("skipped"):
            contrast_p.append(None)
            continue
        column = str(item.get("column"))
        group_column = str(item.get("group_column"))
        left = str(item.get("left"))
        right = str(item.get("right"))
        if column not in frame.columns or group_column not in frame.columns:
            issues.append(f"contrast {left}/{right} references missing columns {column!r}, {group_column!r}")
            contrast_p.append(item.get("p_value"))
            continue
        group_series = frame[group_column]
        left_values = pd.to_numeric(frame.loc[group_series.astype(str) == left, column], errors="coerce").dropna().to_numpy(dtype=float)
        right_values = pd.to_numeric(frame.loc[group_series.astype(str) == right, column], errors="coerce").dropna().to_numpy(dtype=float)
        if int(item.get("n_left", -1)) != len(left_values):
            issues.append(f"contrast {left}/{right}.n_left: reported {item.get('n_left')}, recomputed {len(left_values)}")
        if int(item.get("n_right", -1)) != len(right_values):
            issues.append(f"contrast {left}/{right}.n_right: reported {item.get('n_right')}, recomputed {len(right_values)}")
        try:
            expected_difference = float(np.mean(left_values) - np.mean(right_values))
            expected_mean_left = float(np.mean(left_values))
            expected_mean_right = float(np.mean(right_values))
            for key, expected in (("mean_left", expected_mean_left), ("mean_right", expected_mean_right), ("difference", expected_difference)):
                if key in item and not _close(expected, item.get(key)):
                    issues.append(f"contrast {left}/{right}.{key}: reported {item.get(key)!r}, recomputed {expected!r}")
            if _st is not None and len(left_values) >= 2 and len(right_values) >= 2:
                result = _st.ttest_ind(left_values, right_values, equal_var=False, nan_policy="omit")
                pooled_num = (len(left_values) - 1) * np.var(left_values, ddof=1) + (len(right_values) - 1) * np.var(right_values, ddof=1)
                pooled_den = len(left_values) + len(right_values) - 2
                pooled = math.sqrt(pooled_num / pooled_den) if pooled_den > 0 and pooled_num > 0 else 0.0
                expected_effect = expected_difference / pooled if pooled > 0 else None
                for key, expected in (("statistic", float(result.statistic)), ("p_value", float(result.pvalue)), ("effect_size", expected_effect)):
                    if key in item and not _close(expected, item.get(key)):
                        issues.append(f"contrast {left}/{right}.{key}: reported {item.get(key)!r}, recomputed {expected!r}")
                se = math.sqrt(float(np.var(left_values, ddof=1)) / len(left_values) + float(np.var(right_values, ddof=1)) / len(right_values))
                df = getattr(result, "df", None)
                expected_ci = item.get("ci95")
                if se > 0 and df is not None and float(df) > 0 and expected_ci:
                    tcrit = float(_st.t.ppf(0.975, float(df)))
                    recomputed_ci = [expected_difference - tcrit * se, expected_difference + tcrit * se]
                    if len(expected_ci) != 2 or not all(_close(a, b) for a, b in zip(recomputed_ci, expected_ci)):
                        issues.append(f"contrast {left}/{right}.ci95: reported {expected_ci}, recomputed {recomputed_ci}")
        except Exception as exc:  # noqa: BLE001
            issues.append(f"contrast {left}/{right}: recomputation raised {type(exc).__name__}: {exc}")
        contrast_p.append(item.get("p_value"))
    contrast_fdr = _bh_adjust(contrast_p)
    for item, expected in zip(stats.get("contrasts") or [], contrast_fdr):
        if "p_value_fdr" in item and not _close(expected, item.get("p_value_fdr")):
            issues.append(f"contrast {item.get('left')}/{item.get('right')}.p_value_fdr: reported {item.get('p_value_fdr')!r}, recomputed {expected!r}")

    # 6. BH-FDR group-test values.
    p_values = [t.get("p_value") for t in (stats.get("group_tests") or [])]
    adjusted = _bh_adjust(p_values)
    for test, expected in zip(stats.get("group_tests") or [], adjusted):
        if "p_value_fdr" in test and not _close(expected, test.get("p_value_fdr")):
            issues.append(f"group test {test.get('column')}.p_value_fdr: reported {test.get('p_value_fdr')!r}, recomputed {expected!r}")
    return issues


def _figure_issues(run: Path, figures: dict[str, Any], cleaned: pd.DataFrame | None, stats: dict[str, Any] | None) -> list[str]:
    issues: list[str] = []
    cleaned_sha = sha256_file(run / "cleaned.csv") if (run / "cleaned.csv").exists() else None
    group_column = ((stats or {}).get("parameters") or {}).get("group")
    for item in figures.get("figures", []) or []:
        rel = str(item.get("path") or "")
        if rel:
            target_path = (run / rel).resolve()
            try:
                target_path.relative_to(run.resolve())
                inside = True
            except (OSError, ValueError):
                inside = False
            if not inside or not target_path.exists():
                issues.append(f"figure file missing or outside run: {rel}")
        if item.get("source_sha256") and cleaned_sha and str(item.get("source_sha256")) != cleaned_sha:
            issues.append(f"figure {item.get('id')} source_sha256 does not match cleaned.csv")
        points_rel = item.get("point_data")
        if not points_rel:
            if item.get("type") == "scatter_target":
                issues.append(f"figure {item.get('id')} is missing point_data")
            continue
        if cleaned is None:
            issues.append(f"figure {item.get('id')}: cleaned.csv unavailable for point verification")
            continue
        points_path = (run / str(points_rel)).resolve()
        try:
            points_path.relative_to(run.resolve())
            inside = True
        except (OSError, ValueError):
            inside = False
        if not inside or not points_path.exists():
            issues.append(f"figure point data missing or outside run: {points_rel}")
            continue
        try:
            points, _meta = read_table(points_path)
        except Exception as exc:  # noqa: BLE001
            issues.append(f"could not read {points_rel}: {type(exc).__name__}: {exc}")
            continue
        required = ["panel", "feature", "target", "analysis_row", "group", "x", "y"]
        if any(c not in points.columns for c in required):
            issues.append(f"{points_rel} missing columns {[c for c in required if c not in points.columns]}")
            continue
        target = str(item.get("target") or "")
        features = [str(c) for c in (item.get("features") or points["feature"].dropna().astype(str).unique().tolist())]
        if "point_count" in item and int(item["point_count"]) != len(points):
            issues.append(f"{points_rel}: registry point_count={item.get('point_count')} but CSV has {len(points)}")
        if target not in cleaned.columns:
            issues.append(f"scatter target {target!r} absent from cleaned.csv")
            continue
        for feature in features:
            if feature not in cleaned.columns:
                issues.append(f"scatter feature {feature!r} absent from cleaned.csv")
                continue
            pairs = pd.DataFrame(
                {
                    "analysis_row": np.arange(len(cleaned)) + 1,
                    "x": pd.to_numeric(cleaned[feature], errors="coerce"),
                    "y": pd.to_numeric(cleaned[target], errors="coerce"),
                    "group": cleaned[group_column].astype(str) if group_column and group_column in cleaned.columns else "all",
                }
            ).dropna(subset=["x", "y"])
            actual = points[points["feature"].astype(str) == feature].copy()
            if len(actual) != len(pairs):
                issues.append(f"{points_rel}[{feature}]: {len(actual)} points but cleaned.csv yields {len(pairs)} complete pairs")
                continue
            actual["analysis_row"] = pd.to_numeric(actual["analysis_row"], errors="coerce")
            expected_sorted = pairs.sort_values("analysis_row")
            actual_sorted = actual.sort_values("analysis_row")
            if actual_sorted["analysis_row"].tolist() != expected_sorted["analysis_row"].tolist():
                issues.append(f"{points_rel}[{feature}]: analysis_row set differs from complete pairs in cleaned.csv")
                continue
            for axis in ("x", "y"):
                if not np.allclose(
                    actual_sorted[axis].to_numpy(dtype=float),
                    expected_sorted[axis].to_numpy(dtype=float),
                    rtol=REL_TOL,
                    atol=ABS_TOL,
                    equal_nan=False,
                ):
                    issues.append(f"{points_rel}[{feature}]: {axis} values differ from cleaned.csv")
            if actual_sorted["group"].astype(str).tolist() != expected_sorted["group"].astype(str).tolist():
                issues.append(f"{points_rel}[{feature}]: group values differ from cleaned.csv")
    return issues


def verify_run(run_dir: str | Path) -> dict[str, Any]:
    """Re-read and verify a run directory; writes verification_report.json/.md."""

    run = Path(run_dir)
    checks: list[dict[str, Any]] = []

    def add(check_id: str, status: str, detail: str, evidence: dict[str, Any] | None = None) -> None:
        checks.append({"id": check_id, "status": status, "detail": detail, "evidence": evidence or {}})

    missing = [name for name in REQUIRED_FILES if not (run / name).exists()]
    add("required_artifacts", "pass" if not missing else "fail", "all required artifacts present" if not missing else f"missing: {missing}", {"missing": missing})

    profile = _read_optional(run / "profile.json")
    cleaning = _read_optional(run / "cleaning_log.json")
    stats = _read_optional(run / "stats.json")
    figures = _read_optional(run / "figures.json")
    provenance = _read_optional(run / "provenance.json")

    input_info = (provenance or {}).get("input") or {}
    input_path = _resolve_input_path(run, input_info.get("path"))
    raw_frame: pd.DataFrame | None = None
    raw_error: str | None = None
    if input_path is None:
        raw_error = f"input file not found: {input_info.get('path')!r}"
    else:
        try:
            raw_frame, _raw_meta = read_table(input_path, table=input_info.get("table"), sql=input_info.get("sql"))
        except Exception as exc:  # noqa: BLE001
            raw_error = f"{type(exc).__name__}: {exc}"

    cleaned_frame: pd.DataFrame | None = None
    if (run / "cleaned.csv").exists():
        try:
            cleaned_frame, _clean_meta = read_table(run / "cleaned.csv")
        except Exception as exc:  # noqa: BLE001
            cleaned_frame = None
            cleaned_read_error = f"{type(exc).__name__}: {exc}"
        else:
            cleaned_read_error = None
    else:
        cleaned_read_error = "cleaned.csv is missing"

    # Input integrity: raw file hash, re-read shape/columns, SQL/table provenance.
    def input_check() -> dict[str, Any]:
        issues: list[str] = []
        if profile is None or provenance is None:
            return {"id": "input_integrity", "status": "fail", "detail": "profile.json or provenance.json missing", "evidence": {}}
        expected_sha = str(input_info.get("sha256") or "")
        profile_sha = str(((profile.get("dataset") or {}).get("sha256")) or "")
        if expected_sha and profile_sha and expected_sha != profile_sha:
            issues.append("provenance input sha256 != profile dataset sha256")
        if input_path is None:
            issues.append(str(raw_error))
        else:
            actual_sha = sha256_file(input_path)
            if expected_sha and actual_sha != expected_sha:
                issues.append(f"input file sha256 changed: expected {expected_sha[:12]}, actual {actual_sha[:12]}")
        if raw_frame is None:
            issues.append(str(raw_error or "input could not be re-read"))
        else:
            dataset = profile.get("dataset") or {}
            if int(dataset.get("n_rows", -1)) != len(raw_frame):
                issues.append(f"profile n_rows={dataset.get('n_rows')} but re-read input has {len(raw_frame)}")
            if int(dataset.get("n_columns", -1)) != raw_frame.shape[1]:
                issues.append(f"profile n_columns={dataset.get('n_columns')} but re-read input has {raw_frame.shape[1]}")
            expected_columns = [str(c.get("name")) for c in (profile.get("columns") or []) if isinstance(c, dict)]
            if expected_columns and expected_columns != [str(c) for c in raw_frame.columns]:
                issues.append("profile columns do not match re-read input columns")
            profile_sql = dataset.get("sql")
            if input_info.get("sql") and profile_sql and str(profile_sql) != str(input_info.get("sql")):
                issues.append("profile SQL differs from provenance input SQL")
            if cleaning is not None and input_info.get("sql") and cleaning.get("sql") and str(cleaning.get("sql")) != str(input_info.get("sql")):
                issues.append("cleaning_log SQL differs from provenance input SQL")
            snapshot_meta = dataset.get("snapshot")
            if not isinstance(snapshot_meta, dict) or not snapshot_meta.get("path"):
                issues.append("profile.dataset.snapshot metadata is missing")
            else:
                snapshot_path = (run / str(snapshot_meta["path"])).resolve()
                try:
                    snapshot_path.relative_to(run.resolve())
                    snapshot_inside = True
                except (OSError, ValueError):
                    snapshot_inside = False
                if not snapshot_inside or not snapshot_path.exists():
                    issues.append(f"raw snapshot missing or outside run: {snapshot_meta.get('path')}")
                else:
                    if snapshot_meta.get("sha256") and sha256_file(snapshot_path) != str(snapshot_meta.get("sha256")):
                        issues.append("source_snapshot.csv sha256 differs from profile dataset snapshot metadata")
                    try:
                        snapshot, _snapshot_meta = read_table(snapshot_path)
                    except Exception as exc:  # noqa: BLE001
                        issues.append(f"could not read raw snapshot: {type(exc).__name__}: {exc}")
                    else:
                        row_column = str(snapshot_meta.get("row_column") or "_source_row")
                        if row_column not in snapshot.columns:
                            issues.append(f"raw snapshot is missing its row column {row_column!r}")
                        else:
                            if snapshot[row_column].tolist() != list(range(1, len(snapshot) + 1)):
                                issues.append("raw snapshot row column is not 1..N")
                            snapshot_values = snapshot.drop(columns=[row_column])
                            issues.extend(f"raw snapshot: {item}" for item in _compare_frames(snapshot_values, raw_frame))
        return {
            "id": "input_integrity",
            "status": "pass" if not issues else "fail",
            "detail": "input hash/shape/columns and raw snapshot match; SQL/table provenance preserved" if not issues else "; ".join(_cap(issues)),
            "evidence": {"input": str(input_path) if input_path else None, "issues": _cap(issues), "sql_used": bool(input_info.get("sql"))},
        }

    input_result = input_check()
    add(input_result["id"], input_result["status"], input_result["detail"], input_result.get("evidence"))

    # Hash chain.
    hash_issues: list[str] = []
    expected_input_sha = str(input_info.get("sha256") or "")
    profile_sha = str(((profile or {}).get("dataset") or {}).get("sha256") or "")
    cleaning_input = str((cleaning or {}).get("input_sha256") or "")
    cleaning_output = str((cleaning or {}).get("output_sha256") or "")
    stats_ds = (stats or {}).get("dataset") or {}
    stats_input = str(stats_ds.get("input_sha256") or "")
    stats_analysis = str(stats_ds.get("analysis_sha256") or "")
    if not expected_input_sha:
        hash_issues.append("provenance input.sha256 is missing")
    for name, value in (("profile.dataset.sha256", profile_sha), ("cleaning_log.input_sha256", cleaning_input), ("stats.dataset.input_sha256", stats_input)):
        if value and value != expected_input_sha:
            hash_issues.append(f"{name} does not equal provenance input sha256")
    if input_path is not None and expected_input_sha and sha256_file(input_path) != expected_input_sha:
        hash_issues.append("raw input file sha256 differs from provenance")
    cleaned_path = run / "cleaned.csv"
    if cleaned_path.exists():
        actual_cleaned_sha = sha256_file(cleaned_path)
        if not cleaning_output:
            hash_issues.append("cleaning_log.output_sha256 is missing")
        elif cleaning_output != actual_cleaned_sha:
            hash_issues.append("cleaned.csv sha256 differs from cleaning_log.output_sha256")
        if not stats_analysis:
            hash_issues.append("stats.dataset.analysis_sha256 is missing")
        elif stats_analysis != actual_cleaned_sha:
            hash_issues.append("cleaned.csv sha256 differs from stats.dataset.analysis_sha256")
    else:
        hash_issues.append("cleaned.csv is missing")
    add(
        "hash_chain",
        "pass" if not hash_issues else "fail",
        "input → cleaned → stats hash chain consistent" if not hash_issues else "; ".join(_cap(hash_issues)),
        {"issues": _cap(hash_issues)},
    )

    # Replay cleaning from the original input.
    replay_frame: pd.DataFrame | None = None
    replay_issues: list[str] = []
    expected_kept: dict[int, int] | None = None
    if raw_frame is None:
        replay_issues.append(str(raw_error or "raw input unavailable"))
    elif cleaning is None:
        replay_issues.append("cleaning_log.json missing")
    else:
        try:
            config = cleaning.get("config") if isinstance(cleaning.get("config"), dict) else {"steps": []}
            replay_frame, _replay_log = clean_dataframe(raw_frame.copy(), config)
            expected_kept = {int(i) + 1: pos + 1 for pos, i in enumerate(replay_frame.index)}
            if cleaned_frame is None:
                replay_issues.append(str(cleaned_read_error or "cleaned.csv unavailable"))
            else:
                replay_issues.extend(_compare_frames(cleaned_frame, replay_frame))
        except Exception as exc:  # noqa: BLE001
            replay_issues.append(f"cleaning replay raised {type(exc).__name__}: {exc}")
    add(
        "clean_replay",
        "pass" if not replay_issues else "fail",
        "cleaned.csv reproduces from raw input plus recorded cleaning config" if not replay_issues else "; ".join(_cap(replay_issues)),
        {"issues": _cap(replay_issues)},
    )

    # Source-row audit.
    audit_issues: list[str] = []
    if cleaning is None or cleaned_frame is None:
        audit_issues.append("cleaning_log.json or cleaned.csv missing")
    else:
        try:
            audit_issues.extend(_row_audit_issues(run, cleaning, int(len(cleaned_frame)), expected_kept))
        except Exception as exc:  # noqa: BLE001
            audit_issues.append(f"row audit check raised {type(exc).__name__}: {exc}")
    add(
        "row_audit",
        "pass" if not audit_issues else "fail",
        "every source row is accounted for and mapped to the replayed analysis row" if not audit_issues else "; ".join(_cap(audit_issues)),
        {"issues": _cap(audit_issues)},
    )

    # Independent statistical recomputation.
    stat_issues: list[str] = []
    if cleaned_frame is None:
        stat_issues.append(str(cleaned_read_error or "cleaned.csv unavailable"))
    elif stats is None:
        stat_issues.append("stats.json missing")
    else:
        try:
            stat_issues.extend(_stats_issues(cleaned_frame, stats))
        except Exception as exc:  # noqa: BLE001
            stat_issues.append(f"stats verification raised {type(exc).__name__}: {exc}")
    add(
        "stats_recompute",
        "pass" if not stat_issues else "fail",
        "numeric summaries, group tests, correlations and FDR adjusted values reproduce from cleaned.csv" if not stat_issues else "; ".join(_cap(stat_issues)),
        {"issues": _cap(stat_issues)},
    )

    # Figure files and point-level data audit.
    figure_issues: list[str] = []
    if figures is None:
        figure_issues.append("figures.json missing")
    else:
        try:
            figure_issues.extend(_figure_issues(run, figures, cleaned_frame, stats))
        except Exception as exc:  # noqa: BLE001
            figure_issues.append(f"figure verification raised {type(exc).__name__}: {exc}")
    add(
        "figure_points",
        "pass" if not figure_issues else "fail",
        "figure files and every plotted scatter point match cleaned.csv source rows" if not figure_issues else "; ".join(_cap(figure_issues)),
        {"issues": _cap(figure_issues)},
    )

    passed = all(c.get("status") == "pass" for c in checks)
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "generated_at": now_iso(),
        "run_dir": str(run),
        "passed": passed,
        "summary": {"pass": sum(1 for c in checks if c["status"] == "pass"), "fail": sum(1 for c in checks if c["status"] == "fail")},
        "checks": checks,
        "failed": [f"{c['id']}: {c['detail']}" for c in checks if c["status"] != "pass"],
        "note": "Consistency verification only; it does not establish that the chosen scientific method is appropriate or that conclusions are causally valid.",
    }
    write_json(run / "verification_report.json", report)
    lines = [
        "# Independent verification report",
        "",
        f"- Status: **{'PASS' if passed else 'FAIL'}**",
        f"- Generated: {report['generated_at']}",
        f"- Run directory: `{run}`",
        f"- Checks: {report['summary']['pass']} pass, {report['summary']['fail']} fail",
        "",
        "| check | status | detail |",
        "|---|---|---|",
    ]
    for check in checks:
        detail = str(check.get("detail") or "").replace("|", "\\|").replace("\n", " ")
        if len(detail) > 700:
            detail = detail[:700] + "…"
        lines.append(f"| {check['id']} | {check['status']} | {detail} |")
    lines.append("")
    lines.append(report["note"])
    (run / "verification_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    LOG.info("verification run=%s passed=%s checks=%d failed=%d", run, passed, len(checks), len(report["failed"]))
    return report


__all__ = ["verify_run"]
