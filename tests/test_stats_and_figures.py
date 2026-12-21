from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eda_stats import analyze_stats_dataframe, stats_file
from make_figures import make_figures
from qidi_io import read_json


def test_welch_t_group_tests_and_effect_size():
    df = pd.DataFrame(
        {
            "group": ["A"] * 6 + ["B"] * 6,
            "value": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0],
            "other": [2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24],
        }
    )
    stats = analyze_stats_dataframe(df, dataset_id="toy_t", target="value", group="group")
    assert stats["parameters"]["target"] == "value"
    assert stats["parameters"]["group"] == "group"
    tests = {t["column"]: t for t in stats["group_tests"]}
    value = tests["value"]
    assert value["test"] == "welch_t"
    assert value["n_total"] == 12
    assert value["p_value"] < 0.001
    assert value["p_value_fdr"] >= value["p_value"] - 1e-15
    assert value["p_value_fdr"] <= 1.0
    assert value["effect_size_name"] == "cohen_d"
    assert value["effect_size"] is not None and value["effect_size"] > 0
    assert "levene_p_value" in value
    assert value["groups"][0]["n"] == 6
    assert value["mean_difference"] == 6.0
    assert len(value["normality_checks"]) == 2
    assert {item["method"] for item in value["normality_checks"]} <= {"shapiro_wilk", "not_tested", "failed"}
    ci = value["mean_difference_ci95"]
    assert ci[0] < value["mean_difference"] < ci[1]


def test_anova_three_groups():
    values = [1, 2, 3, 4, 10, 11, 12, 13, 20, 21, 22, 23]
    groups = ["low"] * 4 + ["mid"] * 4 + ["high"] * 4
    df = pd.DataFrame({"group": groups, "value": values})
    stats = analyze_stats_dataframe(df, dataset_id="toy_anova", target="value", group="group")
    test = stats["group_tests"][0]
    assert test["test"] == "one_way_anova"
    assert test["p_value"] < 0.001
    assert test["effect_size_name"] == "eta_squared"
    assert 0 < test["effect_size"] <= 1
    assert test["significant_after_fdr"] is True
    assert len(stats["group_summary"]) == 3


def test_correlation_target_and_edges():
    x = [1, 2, 3, 4, 5, 6]
    y = [2, 4, 5, 4, 5, 7]
    df = pd.DataFrame({"x": x, "y": y})
    stats = analyze_stats_dataframe(df, dataset_id="toy_corr", target="y", group=None)
    corr = stats["correlations"]["target_correlations"]
    assert corr is not None and len(corr) == 1
    item = corr[0]
    assert item["feature"] == "x"
    assert 0.8 < item["pearson_r"] < 1.0
    assert item["n"] == 6
    assert "pearson_p_fdr" in item
    assert item["pearson_r_ci95"][0] < item["pearson_r"] < item["pearson_r_ci95"][1]
    assert stats["correlations"]["top_pairs"][0]["a"] == "x"


def test_non_normal_group_is_flagged_but_test_still_runs():
    df = pd.DataFrame(
        {
            "group": ["A"] * 6 + ["B"] * 6,
            "value": [1.0, 1.0, 1.0, 1.0, 1.0, 1000.0, 2.0, 2.0, 2.0, 2.0, 2.0, 1002.0],
        }
    )
    stats = analyze_stats_dataframe(df, dataset_id="skew", target="value", group="group")
    test = stats["group_tests"][0]
    assert test["test"] == "welch_t"
    assert test["normality_warning"]
    assert any("Shapiro-Wilk" in warning for warning in stats["warnings"])
    assert "Shapiro-Wilk" in " ".join(stats["assumptions"])


def test_alpha_must_be_between_zero_and_one():
    df = pd.DataFrame({"x": [1.0, 2.0], "y": [2.0, 3.0]})
    with pytest.raises(ValueError, match="alpha"):
        analyze_stats_dataframe(df, dataset_id="bad_alpha", alpha=1.0)


def test_single_group_is_skipped_with_warning():
    df = pd.DataFrame({"group": ["A", "A", "A"], "value": [1.0, 2.0, 3.0]})
    stats = analyze_stats_dataframe(df, dataset_id="toy_one", group="group")
    assert stats["group_summary"] is None
    assert stats["group_tests"] == []
    assert any("fewer than two" in w for w in stats["warnings"])


def test_low_cardinality_integer_target_used_as_group_has_no_label_correlations():
    df = pd.DataFrame(
        {
            "wine_class": [1, 1, 1, 2, 2, 2, 3, 3, 3],
            "feature": [1.0, 2.0, 3.0, 5.0, 6.0, 7.0, 10.0, 11.0, 12.0],
        }
    )
    stats = analyze_stats_dataframe(df, dataset_id="wine_like", target="wine_class", group="wine_class")
    assert stats["correlations"]["target_correlations"] is None
    assert any("grouping column" in w for w in stats["warnings"])
    assert stats["group_tests"][0]["skipped"] is True  # class cannot be tested against itself


def test_constant_group_all_zero_variance_is_skipped():
    df = pd.DataFrame({"group": ["A", "A", "B", "B"], "value": [1.0, 1.0, 1.0, 1.0]})
    stats = analyze_stats_dataframe(df, dataset_id="toy_const", group="group")
    test = stats["group_tests"][0]
    assert test["skipped"] is True
    assert "zero variance" in test["reason"]


def test_stats_file_writes_artifacts(tmp_path: Path):
    df = pd.DataFrame({"group": ["A"] * 4 + ["B"] * 4, "value": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]})
    stats = stats_file(df, dataset_id="art", out_dir=str(tmp_path), target="value", group="group")
    assert (tmp_path / "stats.json").exists()
    assert (tmp_path / "correlation_pearson.csv").exists()
    reloaded = read_json(tmp_path / "stats.json")
    assert reloaded["group_tests"][0]["column"] == "value"
    assert stats["shape"]["n_rows"] == 8


def test_figures_generated_for_numeric_group_target(tmp_path: Path):
    df = pd.DataFrame(
        {
            "group": ["A", "A", "A", "B", "B", "B"],
            "target": [1.0, 2.0, 2.5, 5.0, 6.0, 7.0],
            "feature": [2.0, 3.0, 4.0, 5.0, 6.0, 8.0],
        }
    )
    out = tmp_path / "run"
    registry = make_figures(df, dataset_id="toy_fig", out_dir=out, target="target", group="group")
    ids = {f["id"] for f in registry["figures"]}
    assert "fig_distributions" in ids
    assert "fig_boxplots_by_group" in ids
    assert "fig_correlation_heatmap" in ids
    assert "fig_target_scatter" in ids
    for item in registry["figures"]:
        path = out / item["path"]
        assert path.exists() and path.stat().st_size > 1000
    assert (out / "figures.json").exists()


def test_figures_no_numeric_does_not_crash(tmp_path: Path):
    df = pd.DataFrame({"group": ["A", "B", "A"], "note": ["x", "y", "z"]})
    registry = make_figures(df, dataset_id="cats", out_dir=tmp_path / "run")
    assert registry["figures"] == []
    assert registry["warnings"]
