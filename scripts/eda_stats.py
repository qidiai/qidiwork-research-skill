"""Descriptive statistics, group comparisons and correlations for tabular data.

The module is intentionally explicit about what it does and does not verify:
group tests are exploratory, per-group Shapiro-Wilk checks are reported when
eligible (3 <= n <= 5000), and multiple comparisons are BH-FDR adjusted.
Approximate 95% CIs are added for two-group mean differences and Pearson
correlations where applicable.  Every statistic is written to JSON together
with sample sizes and assumptions so a report can cite the evidence.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

try:  # scipy is a declared dependency; degrade gracefully if missing
    from scipy import stats as _st
except Exception:  # noqa: BLE001
    _st = None

from qidi_io import now_iso, write_csv, write_json, clean_for_json
from qidi_logging import get_logger

LOG = get_logger("qidi.stats")

ALPHA_DEFAULT = 0.05
MAX_GROUP_LEVELS_FOR_TESTS = 12
OUTLIER_FLAG_SUFFIXES = ("_outlier_iqr", "_outlier_zscore")


def _f(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _bh_fdr(p_values: list[float | None]) -> list[float | None]:
    """Benjamini-Hochberg adjusted p-values (None stays None)."""

    indexed = [(i, p) for i, p in enumerate(p_values) if p is not None and math.isfinite(p)]
    result: list[float | None] = [None] * len(p_values)
    if not indexed:
        return result
    indexed.sort(key=lambda x: x[1])
    m = len(indexed)
    prev = 1.0
    for rank in range(m, 0, -1):
        i, p = indexed[rank - 1]
        adjusted = min(prev, p * m / rank)
        prev = adjusted
        result[i] = min(1.0, max(0.0, adjusted))
    return result


def _numeric_columns(frame: pd.DataFrame) -> list[str]:
    columns: list[str] = []
    for column in frame.columns:
        name = str(column)
        if any(name.endswith(suffix) for suffix in OUTLIER_FLAG_SUFFIXES):
            continue
        if pd.api.types.is_numeric_dtype(frame[column]) and not pd.api.types.is_bool_dtype(frame[column]):
            columns.append(name)
    return columns


def _categorical_columns(frame: pd.DataFrame, numeric: list[str]) -> list[str]:
    numeric_set = set(numeric)
    columns = []
    for column in frame.columns:
        name = str(column)
        if name in numeric_set or any(name.endswith(s) for s in OUTLIER_FLAG_SUFFIXES):
            continue
        columns.append(name)
    return columns


def _numeric_summary(series: pd.Series) -> dict[str, Any]:
    numeric = pd.to_numeric(series, errors="coerce")
    n = int(numeric.notna().sum())
    missing = int(series.isna().sum())
    return {
        "column": str(series.name),
        "n": n,
        "missing": missing,
        "mean": _f(numeric.mean()) if n else None,
        "median": _f(numeric.median()) if n else None,
        "std": _f(numeric.std(ddof=1)) if n > 1 else None,
        "min": _f(numeric.min()) if n else None,
        "q1": _f(numeric.quantile(0.25)) if n else None,
        "q3": _f(numeric.quantile(0.75)) if n else None,
        "max": _f(numeric.max()) if n else None,
        "skew": _f(numeric.skew()) if n > 2 else None,
    }


def _normality_checks_for_groups(levels: list[str], arrays: list[np.ndarray]) -> list[dict[str, Any]]:
    """Descriptive Shapiro-Wilk checks per group; never used as a hard filter."""

    checks: list[dict[str, Any]] = []
    for level, values in zip(levels, arrays):
        n = int(len(values))
        entry: dict[str, Any] = {"group": level, "n": n}
        if n < 3:
            entry.update({"method": "not_tested", "reason": "n<3"})
        elif n > 5000:
            entry.update({"method": "not_tested", "reason": "n>5000 (Shapiro-Wilk limit)"})
        elif float(np.ptp(values)) == 0.0:
            entry.update({"method": "not_tested", "reason": "constant values"})
        else:
            try:
                result = _st.shapiro(values)
                entry.update({"method": "shapiro_wilk", "statistic": _f(result.statistic), "p_value": _f(result.pvalue)})
            except Exception as exc:  # noqa: BLE001
                LOG.warning("Shapiro-Wilk failed group=%s n=%d: %s", level, n, exc)
                entry.update({"method": "failed", "reason": f"{type(exc).__name__}: {exc}"})
        checks.append(entry)
    return checks


def _fisher_ci95(r: float | None, n: int | None) -> list[float] | None:
    """Approximate 95% CI for Pearson r via Fisher z (requires n > 3, |r| < 1)."""

    if r is None or n is None or n <= 3 or abs(r) >= 0.999999:
        return None
    z = math.atanh(r)
    se = 1.0 / math.sqrt(n - 3)
    zcrit = 1.959963984540054
    return [_f(math.tanh(z - zcrit * se)), _f(math.tanh(z + zcrit * se))]


def _group_test_one(column: str, series: pd.Series, group_series: pd.Series) -> dict[str, Any]:
    """Run Welch t or one-way ANOVA for one numeric column by group."""

    combined = pd.DataFrame({"value": pd.to_numeric(series, errors="coerce"), "group": group_series})
    combined = combined.dropna(subset=["value", "group"])
    levels = [str(v) for v in pd.unique(combined["group"].astype(str))]
    levels.sort()
    arrays = [combined.loc[combined["group"].astype(str) == level, "value"].to_numpy(dtype=float) for level in levels]
    groups_info = [{"group": level, "n": int(len(arr)), "mean": _f(arr.mean()) if len(arr) else None, "std": _f(arr.std(ddof=1)) if len(arr) > 1 else None} for level, arr in zip(levels, arrays)]
    result: dict[str, Any] = {
        "column": column,
        "group_column": str(group_series.name),
        "groups": groups_info,
        "n_total": int(sum(len(a) for a in arrays)),
        "alpha": ALPHA_DEFAULT,
        "assumptions": ["exploratory; per-group Shapiro-Wilk checks are reported when 3<=n<=5000; tests assume approximate normality or adequate sample size"],
    }
    if _st is None:
        result.update({"test": "skipped", "skipped": True, "reason": "scipy unavailable"})
        return result
    result["normality_checks"] = _normality_checks_for_groups(levels, arrays)
    flagged_normality = [
        str(check.get("group"))
        for check in result["normality_checks"]
        if check.get("p_value") is not None and float(check["p_value"]) < ALPHA_DEFAULT
    ]
    if flagged_normality:
        result["normality_warning"] = (
            f"Shapiro-Wilk p<{ALPHA_DEFAULT} in group(s) {flagged_normality}; parametric inference may be sensitive to non-normality"
        )
    if len(levels) < 2:
        result.update({"test": "skipped", "skipped": True, "reason": "fewer than two groups after removing missing values"})
        return result
    if any(len(a) < 2 for a in arrays):
        result.update({"test": "skipped", "skipped": True, "reason": "at least one group has <2 observations"})
        return result
    if any(float(np.std(a)) == 0.0 for a in arrays) and all(float(np.std(a)) == 0.0 for a in arrays):
        result.update({"test": "skipped", "skipped": True, "reason": "all groups have zero variance"})
        return result
    try:
        if len(levels) == 2:
            a, b = arrays
            test = _st.ttest_ind(a, b, equal_var=False, nan_policy="omit")
            result["test"] = "welch_t"
            result["statistic"] = _f(test.statistic)
            result["p_value"] = _f(test.pvalue)
            result["df"] = _f(getattr(test, "df", None))
            pooled_num = (len(a) - 1) * np.var(a, ddof=1) + (len(b) - 1) * np.var(b, ddof=1)
            pooled_den = len(a) + len(b) - 2
            pooled = math.sqrt(pooled_num / pooled_den) if pooled_den > 0 and pooled_num > 0 else 0.0
            difference = float(np.mean(b) - np.mean(a))
            result["mean_difference"] = _f(difference)
            result["effect_size_name"] = "cohen_d"
            result["effect_size"] = _f(difference / pooled) if pooled > 0 else None
            result["group_order_for_difference"] = [levels[0], levels[1]]
            try:
                se = math.sqrt(float(np.var(a, ddof=1)) / len(a) + float(np.var(b, ddof=1)) / len(b))
                degrees = _f(getattr(test, "df", None))
                if se > 0 and degrees is not None and degrees > 0:
                    tcrit = float(_st.t.ppf(0.975, degrees))
                    result["mean_difference_ci95"] = [_f(difference - tcrit * se), _f(difference + tcrit * se)]
            except Exception as exc:  # noqa: BLE001
                result["mean_difference_ci_warning"] = f"{type(exc).__name__}: {exc}"
        else:
            test = _st.f_oneway(*arrays)
            result["test"] = "one_way_anova"
            result["statistic"] = _f(test.statistic)
            result["p_value"] = _f(test.pvalue)
            all_values = np.concatenate(arrays)
            grand = float(np.mean(all_values))
            ss_between = float(sum(len(a) * (float(np.mean(a)) - grand) ** 2 for a in arrays))
            ss_total = float(np.sum((all_values - grand) ** 2))
            result["effect_size_name"] = "eta_squared"
            result["effect_size"] = _f(ss_between / ss_total) if ss_total > 0 else None
        try:
            levene = _st.levene(*arrays, center="median")
            result["levene_statistic"] = _f(levene.statistic)
            result["levene_p_value"] = _f(levene.pvalue)
        except Exception as exc:  # noqa: BLE001
            result["levene_warning"] = f"Levene test failed: {exc}"
        try:
            kw = _st.kruskal(*arrays)
            result["kruskal_statistic"] = _f(kw.statistic)
            result["kruskal_p_value"] = _f(kw.pvalue)
        except Exception as exc:  # noqa: BLE001
            result["kruskal_warning"] = f"Kruskal-Wallis failed: {exc}"
    except Exception as exc:  # noqa: BLE001
        LOG.warning("group test failed column=%s groups=%s: %s", column, levels, exc)
        result.update({"test": "failed", "skipped": True, "reason": f"{type(exc).__name__}: {exc}"})
    return result


def _correlation_stats(numeric_frame: pd.DataFrame, target: str | None) -> dict[str, Any]:
    if numeric_frame.shape[1] < 2:
        return {"pearson_matrix": {}, "spearman_matrix": {}, "top_pairs": [], "target_correlations": None}
    pearson = numeric_frame.corr(method="pearson")
    spearman = numeric_frame.corr(method="spearman")
    top_pairs: list[dict[str, Any]] = []
    cols = list(numeric_frame.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            r = _f(pearson.iloc[i, j])
            if r is None:
                continue
            top_pairs.append(
                {
                    "a": cols[i],
                    "b": cols[j],
                    "pearson_r": r,
                    "spearman_r": _f(spearman.iloc[i, j]),
                    "n_pairwise": int(numeric_frame[[cols[i], cols[j]]].dropna().shape[0]),
                }
            )
    top_pairs.sort(key=lambda item: abs(item["pearson_r"]), reverse=True)
    target_correlations: list[dict[str, Any]] | None = None
    if target and target in cols and _st is not None:
        target_correlations = []
        for other in cols:
            if other == target:
                continue
            pair = numeric_frame[[target, other]].dropna()
            n = int(len(pair))
            if n < 3:
                continue
            try:
                pearson_res = _st.pearsonr(pair[target], pair[other])
                spearman_res = _st.spearmanr(pair[target], pair[other])
                item = {
                    "feature": other,
                    "n": n,
                    "pearson_r": _f(pearson_res.statistic),
                    "pearson_p": _f(pearson_res.pvalue),
                    "spearman_r": _f(spearman_res.statistic),
                    "spearman_p": _f(spearman_res.pvalue),
                }
                ci = _fisher_ci95(item["pearson_r"], n)
                if ci is not None:
                    item["pearson_r_ci95"] = ci
                target_correlations.append(item)
            except Exception as exc:  # noqa: BLE001
                LOG.warning("correlation failed target=%s feature=%s: %s", target, other, exc)
        target_correlations.sort(key=lambda item: abs(item["pearson_r"] or 0.0), reverse=True)
        fdr = _bh_fdr([item["pearson_p"] for item in target_correlations])
        for item, adjusted in zip(target_correlations, fdr):
            item["pearson_p_fdr"] = adjusted
    return {
        "pearson_matrix": clean_for_json(pearson.to_dict()),
        "spearman_matrix": clean_for_json(spearman.to_dict()),
        "top_pairs": top_pairs[:15],
        "target_correlations": target_correlations,
    }


def analyze_stats_dataframe(
    frame: pd.DataFrame,
    *,
    dataset_id: str,
    target: str | None = None,
    group: str | None = None,
    alpha: float = ALPHA_DEFAULT,
    source: dict[str, Any] | None = None,
    contrasts: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Compute descriptive stats, group tests and correlations."""

    global ALPHA_DEFAULT
    if not isinstance(alpha, (int, float)) or not (0.0 < float(alpha) < 1.0):
        raise ValueError("alpha must be a number strictly between 0 and 1")
    previous_alpha = ALPHA_DEFAULT
    ALPHA_DEFAULT = float(alpha)
    try:
        if frame.shape[1] == 0:
            raise ValueError("dataset has no columns")
        if target is not None and str(target) not in frame.columns:
            raise ValueError(f"target column {target!r} not found; available: {list(frame.columns)}")
        if group is not None and str(group) not in frame.columns:
            raise ValueError(f"group column {group!r} not found; available: {list(frame.columns)}")
        target = str(target) if target is not None else None
        group = str(group) if group is not None else None
        numeric = _numeric_columns(frame)
        categorical = _categorical_columns(frame, numeric)
        warnings: list[str] = []
        assumptions: list[str] = [
            "Group comparisons are exploratory. Per-group Shapiro-Wilk checks are reported when 3<=n<=5000; low power in small samples means non-normality cannot be ruled out. Inspect distributions before formal inference.",
            "Welch t-test (two groups) does not assume equal variance; one-way ANOVA assumes independent groups and approximately normal residuals.",
            "p-values are adjusted for multiple comparisons using Benjamini-Hochberg FDR across tested numeric columns.",
            "Correlation does not establish causation; outliers and confounding were not automatically ruled out.",
        ]
        numeric_summary = [_numeric_summary(frame[name]) for name in numeric]
        categorical_summary: list[dict[str, Any]] = []
        for name in categorical:
            values = frame[name].dropna()
            counts = values.value_counts(dropna=True).head(10)
            categorical_summary.append(
                {
                    "column": name,
                    "n": int(len(values)),
                    "missing": int(frame[name].isna().sum()),
                    "unique": int(values.nunique()),
                    "top_values": [{"value": str(k), "count": int(v)} for k, v in counts.items()],
                }
            )

        group_summary: list[dict[str, Any]] | None = None
        group_tests: list[dict[str, Any]] = []
        if group is not None:
            group_values = frame[group].dropna()
            n_levels = int(group_values.astype(str).nunique())
            if n_levels < 2:
                warnings.append(f"group column {group!r} has fewer than two observed levels; group summary/tests skipped")
            elif n_levels > MAX_GROUP_LEVELS_FOR_TESTS:
                warnings.append(
                    f"group column {group!r} has {n_levels} levels (> {MAX_GROUP_LEVELS_FOR_TESTS}); group tests skipped to avoid unstable tiny groups"
                )
            else:
                group_summary = []
                for level, subset in frame.groupby(frame[group].astype(str), dropna=True, observed=False):
                    entry: dict[str, Any] = {"group": str(level), "n": int(len(subset)), "stats": {}}
                    for name in numeric:
                        values = pd.to_numeric(subset[name], errors="coerce").dropna()
                        entry["stats"][name] = {
                            "n": int(len(values)),
                            "mean": _f(values.mean()) if len(values) else None,
                            "std": _f(values.std(ddof=1)) if len(values) > 1 else None,
                            "median": _f(values.median()) if len(values) else None,
                        }
                    group_summary.append(entry)
                group_tests = [_group_test_one(name, frame[name], frame[group]) for name in numeric]
                tested = [t for t in group_tests if not t.get("skipped") and t.get("p_value") is not None]
                fdr = _bh_fdr([t.get("p_value") for t in group_tests])
                for test, adjusted in zip(group_tests, fdr):
                    test["p_value_fdr"] = adjusted
                    test["alpha"] = float(alpha)
                    test["significant_after_fdr"] = bool(adjusted is not None and adjusted < alpha)
                if len(tested) > 1:
                    warnings.append(
                        f"{len(tested)} group comparisons performed; BH-FDR p-values are reported. Treat unadjusted p-values as exploratory."
                    )
                flagged_normality = [t for t in group_tests if t.get("normality_warning")]
                if flagged_normality:
                    warnings.append(
                        f"{len(flagged_normality)} group comparison(s) show Shapiro-Wilk p<{alpha} in at least one group; parametric tests may be sensitive to non-normality; consider the Kruskal-Wallis reference or rank-based checks."
                    )

        correlations = _correlation_stats(frame[numeric] if numeric else pd.DataFrame(index=frame.index), target)
        if group is not None and target is not None and target == group:
            # A low-cardinality integer label used as the grouping column is a
            # category, not a continuous outcome; do not report correlations
            # between the label codes and its own features as target effects.
            correlations["target_correlations"] = None
        small = [s for s in numeric_summary if s["n"] < 30]
        if small:
            warnings.append(f"{len(small)} numeric column(s) have n<30; descriptive statistics may be unstable")
        if group is not None and target is not None and target == group:
            warnings.append("target is being used as the grouping column; no numeric target correlations are computed")

        contrast_results: list[dict[str, Any]] = []
        contrast_warnings: list[str] = []
        if contrasts:
            if group is None or str(group) not in frame.columns:
                raise ValueError("--contrast requires an existing --group column")
            if target is None or str(target) not in numeric:
                raise ValueError("--contrast requires a numeric --target column")
            group_series = frame.groupby(frame[str(group)].astype(str), dropna=True, observed=False)
            available_levels = [str(level) for level in group_series.groups.keys()]
            for pair in contrasts:
                left, right = str(pair[0]), str(pair[1])
                for label in (left, right):
                    if label not in available_levels:
                        raise ValueError(f"contrast group {label!r} not found in {group!r}; available: {available_levels}")
                left_values = pd.to_numeric(frame.loc[frame[str(group)].astype(str) == left, str(target)], errors="coerce").dropna().to_numpy(dtype=float)
                right_values = pd.to_numeric(frame.loc[frame[str(group)].astype(str) == right, str(target)], errors="coerce").dropna().to_numpy(dtype=float)
                item: dict[str, Any] = {
                    "column": str(target),
                    "group_column": str(group),
                    "left": left,
                    "right": right,
                    "direction": "left - right",
                    "n_left": int(len(left_values)),
                    "n_right": int(len(right_values)),
                    "mean_left": _f(left_values.mean()) if len(left_values) else None,
                    "mean_right": _f(right_values.mean()) if len(right_values) else None,
                    "difference": _f(left_values.mean() - right_values.mean()) if len(left_values) and len(right_values) else None,
                    "test": "welch_t",
                    "alpha": float(alpha),
                    "assumptions": ["planned contrast; two-sided Welch t-test; unadjusted for multiple outcomes except across the supplied contrast list (BH-FDR ref)"],
                }
                if _st is None:
                    item.update({"test": "skipped", "skipped": True, "reason": "scipy unavailable"})
                elif len(left_values) < 2 or len(right_values) < 2:
                    item.update({"test": "skipped", "skipped": True, "reason": "each contrast group needs at least 2 observations"})
                elif float(np.std(left_values)) == 0.0 and float(np.std(right_values)) == 0.0:
                    item.update({"test": "skipped", "skipped": True, "reason": "both contrast groups have zero variance"})
                else:
                    try:
                        test = _st.ttest_ind(left_values, right_values, equal_var=False, nan_policy="omit")
                        item["statistic"] = _f(test.statistic)
                        item["p_value"] = _f(test.pvalue)
                        item["df"] = _f(getattr(test, "df", None))
                        pooled_num = (len(left_values) - 1) * np.var(left_values, ddof=1) + (len(right_values) - 1) * np.var(right_values, ddof=1)
                        pooled_den = len(left_values) + len(right_values) - 2
                        pooled = math.sqrt(pooled_num / pooled_den) if pooled_den > 0 and pooled_num > 0 else 0.0
                        difference = float(np.mean(left_values) - np.mean(right_values))
                        item["difference"] = _f(difference)
                        item["effect_size_name"] = "cohen_d"
                        item["effect_size"] = _f(difference / pooled) if pooled > 0 else None
                        try:
                            se = math.sqrt(float(np.var(left_values, ddof=1)) / len(left_values) + float(np.var(right_values, ddof=1)) / len(right_values))
                            degrees = _f(getattr(test, "df", None))
                            if se > 0 and degrees is not None and degrees > 0:
                                tcrit = float(_st.t.ppf(0.975, degrees))
                                ci = [_f(difference - tcrit * se), _f(difference + tcrit * se)]
                                item["ci95"] = ci
                                item["mean_difference_ci95"] = ci
                        except Exception as exc:  # noqa: BLE001
                            item["mean_difference_ci_warning"] = f"{type(exc).__name__}: {exc}"
                    except Exception as exc:  # noqa: BLE001
                        item.update({"test": "failed", "skipped": True, "reason": f"{type(exc).__name__}: {exc}"})
                contrast_results.append(item)
            contrast_p = [item.get("p_value") if not item.get("skipped") else None for item in contrast_results]
            contrast_fdr = _bh_fdr(contrast_p)
            for item, adjusted in zip(contrast_results, contrast_fdr):
                item["p_value_fdr"] = adjusted
                item["significant_after_fdr"] = bool(adjusted is not None and adjusted < float(alpha))
            if any(item.get("skipped") for item in contrast_results):
                contrast_warnings.append("one or more requested contrasts were skipped; see stats.json contrasts")
            warnings.extend(contrast_warnings)

        result: dict[str, Any] = {
            "schema_version": "1.0",
            "generated_at": now_iso(),
            "dataset": {"id": dataset_id, **(source or {})},
            "parameters": {"target": target, "group": group, "alpha": float(alpha), "contrasts": [[str(pair[0]), str(pair[1])] for pair in (contrasts or [])]},
            "shape": {"n_rows": int(frame.shape[0]), "n_columns": int(frame.shape[1])},
            "numeric_columns": numeric,
            "categorical_columns": categorical,
            "numeric_summary": numeric_summary,
            "categorical_summary": categorical_summary,
            "group_summary": group_summary,
            "group_tests": group_tests,
            "contrasts": contrast_results,
            "correlations": correlations,
            "warnings": warnings,
            "assumptions": assumptions,
            "notes": {
                "two_group_effect_size": "Cohen's d uses pooled SD; difference is mean(second sorted group) - mean(first sorted group).",
                "multi_group_effect_size": "eta squared = SS_between / SS_total for the one-way ANOVA.",
                "p_adjustment": "Benjamini-Hochberg FDR across tested numeric columns.",
                "outlier_flag_columns": "Columns ending in _outlier_iqr/_outlier_zscore are excluded from numeric summaries and tests.",
                "normality": "Per-group Shapiro-Wilk checks are descriptive; eligibility is 3<=n<=5000. Non-significance does not prove normality.",
                "two_group_confidence_interval": "95% CI for mean(second sorted group)-mean(first sorted group) uses Welch df and t critical value; no multiplicity adjustment.",
                "correlation_confidence_interval": "95% CI for Pearson r uses Fisher z approximation when n>3 and |r|<1; unadjusted for multiple comparisons.",
            },
        }
        LOG.info(
            "stats dataset=%s rows=%d numeric=%d categorical=%d group_tests=%d target=%s group=%s",
            dataset_id,
            len(frame),
            len(numeric),
            len(categorical),
            len(group_tests),
            target,
            group,
        )
        return result
    finally:
        ALPHA_DEFAULT = previous_alpha


def stats_file(
    frame: pd.DataFrame,
    *,
    dataset_id: str,
    out_dir: str,
    target: str | None = None,
    group: str | None = None,
    alpha: float = ALPHA_DEFAULT,
    source: dict[str, Any] | None = None,
    contrasts: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Compute, write stats.json and correlation CSV matrices into out_dir."""

    from pathlib import Path

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stats = analyze_stats_dataframe(frame, dataset_id=dataset_id, target=target, group=group, alpha=alpha, source=source, contrasts=contrasts)
    numeric = stats["numeric_columns"]
    if numeric:
        numeric_frame = frame[numeric]
        pearson = numeric_frame.corr(method="pearson")
        spearman = numeric_frame.corr(method="spearman")
        write_csv(out / "correlation_pearson.csv", pearson, index=True)
        write_csv(out / "correlation_spearman.csv", spearman, index=True)
    write_json(out / "stats.json", stats)
    LOG.info("wrote stats artifacts dir=%s numeric=%d", out, len(numeric))
    return stats


__all__ = ["analyze_stats_dataframe", "stats_file"]
