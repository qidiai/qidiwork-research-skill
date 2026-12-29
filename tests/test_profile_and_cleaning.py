from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from clean_data import CleaningError, clean_dataframe
from profile_data import infer_column_kind, profile_dataframe, profile_markdown


def test_infer_column_kind_basic():
    df = pd.DataFrame(
        {
            "x": [1.0, 2.0, 3.0],
            "group": ["a", "a", "b"],
            "name": ["one", "two", "three"],
            "when": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03"]),
        }
    )
    assert infer_column_kind(df["x"]) == "numeric"
    assert infer_column_kind(df["group"]) == "categorical"
    assert infer_column_kind(df["name"]) == "identifier"
    assert infer_column_kind(df["when"]) == "datetime"


def test_profile_reports_missing_duplicates_outliers_and_candidates():
    df = pd.DataFrame(
        {
            "sample_id": [f"S{i}" for i in range(9)],
            "group": ["A", "B"] * 4 + ["A"],
            "value": [1.0, 2.0, np.nan, 4.0, 5.0, 6.0, 7.0, 8.0, 1000.0],
            "label": ["x", "x", "x", "x", "x", "x", "x", "x", "x"],
        }
    )
    profile = profile_dataframe(df, {"path": "toy.csv", "format": "csv", "sha256": "abc", "n_rows": len(df), "n_columns": df.shape[1]}, dataset_id="toy")
    assert profile["dataset"]["n_rows"] == 9
    assert profile["dataset"]["n_columns"] == 4
    cols = {c["name"]: c for c in profile["columns"]}
    assert cols["value"]["kind"] == "numeric"
    assert cols["value"]["missing"] == 1
    assert "has_missing" in cols["value"]["flags"]
    assert cols["value"]["outlier_count_iqr"] >= 1
    assert "constant" in cols["label"]["flags"]
    assert profile["duplicates"]["duplicate_rows"] == 0
    assert profile["missing"]["cells"] == 1
    assert profile["candidate_groups"] == ["group"]
    md = profile_markdown(profile)
    assert "value" in md and "Data profile" in md and "Suggestions" in md


def test_profile_empty_frame_is_reported_not_crashed():
    df = pd.DataFrame({"x": [], "y": []})
    profile = profile_dataframe(df, {"path": "empty.csv", "format": "csv", "sha256": "e", "n_rows": 0, "n_columns": 2}, dataset_id="empty")
    assert profile["dataset"]["n_rows"] == 0
    assert any("zero rows" in w for w in profile["warnings"])


def _messy_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "sample_id": ["S1", "S2", "S3", "S3", "S4", "S5", "S6"],
            "group": ["A", " B ", "A", "A", "B", "A", "B"],
            "value": ["1", " 2 ", "?", "3", "999", "4", ""],
            "note": [" x ", "y", "z", "z", "w", "v", "u"],
        }
    )


def _messy_config() -> dict:
    return {
        "steps": [
            {"op": "strip_whitespace", "columns": "*"},
            {"op": "missing_tokens", "tokens": ["", "?", "NA"]},
            {"op": "coerce_numeric", "columns": ["value"]},
            {"op": "drop_duplicates", "subset": ["sample_id"], "keep": "first"},
            {"op": "impute", "column": "value", "method": "median"},
            {"op": "flag_outliers", "columns": ["value"], "method": "iqr", "k": 1.5},
            {"op": "cap_outliers", "columns": ["value"], "method": "iqr", "k": 1.5},
        ]
    }


def test_cleaning_records_every_step_and_changes():
    df = _messy_df()
    cleaned, log = clean_dataframe(df, _messy_config())
    assert len(cleaned) == 6  # one duplicate sample_id row removed
    assert int(cleaned["value"].isna().sum()) == 0
    assert "value_outlier_iqr" in cleaned.columns
    assert int(cleaned["value_outlier_iqr"].sum()) == 1
    assert cleaned["group"].tolist() == ["A", "B", "A", "B", "A", "B"]
    assert cleaned["note"].iloc[0] == "x"
    assert log["summary"]["steps_executed"] == 7
    assert log["summary"]["original_rows"] == 7
    assert log["summary"]["final_rows"] == 6
    assert log["summary"]["rows_removed"] == 1
    assert log["summary"]["final_missing_cells"] == 0
    ops = [s["op"] for s in log["steps"]]
    assert ops == ["strip_whitespace", "missing_tokens", "coerce_numeric", "drop_duplicates", "impute", "flag_outliers", "cap_outliers"]
    assert log["steps"][4]["detail"]["imputed"]["value"]["count"] >= 1
    assert log["steps"][5]["detail"]["outliers"]["value"]["count"] == 1


def test_cleaning_no_config_is_noop():
    df = _messy_df()
    cleaned, log = clean_dataframe(df, None)
    pd.testing.assert_frame_equal(cleaned, df)
    assert log["summary"]["steps_executed"] == 0
    assert log["summary"]["rows_removed"] == 0


def test_cleaning_rejects_unknown_op_and_missing_column():
    with pytest.raises(CleaningError, match="unknown op"):
        clean_dataframe(_messy_df(), {"steps": [{"op": "magic"}]})
    with pytest.raises(CleaningError, match="not found"):
        clean_dataframe(_messy_df(), {"steps": [{"op": "drop_columns", "columns": ["nope"]}]})
    with pytest.raises(CleaningError, match="requires"):
        clean_dataframe(_messy_df(), {"steps": [{"op": "drop_columns", "columns": []}]})


def test_coerce_numeric_always_assigns_numeric_dtype():
    df = pd.DataFrame({"value": ["1", "2", "3"]})
    cleaned, log = clean_dataframe(df, {"steps": [{"op": "coerce_numeric", "columns": ["value"]}]})
    assert pd.api.types.is_numeric_dtype(cleaned["value"])
    assert cleaned["value"].tolist() == [1, 2, 3]
    assert log["steps"][0]["cells_changed"] == 3

    with_bad = pd.DataFrame({"value": ["1", "2", "bad"]})
    cleaned2, log2 = clean_dataframe(with_bad, {"steps": [{"op": "coerce_numeric", "columns": ["value"]}]})
    assert pd.api.types.is_numeric_dtype(cleaned2["value"])
    assert cleaned2["value"].isna().sum() == 1
    assert log2["steps"][0]["cells_changed"] == 3
    assert log2["warnings"]

    # Mixed-unit conversion to a target unit, preserving row order and auditing
    # source units. The unit column is rewritten to the target unit.
    units = pd.DataFrame({"density": [1000.0, 2.5, 500.0], "unit": ["mg/mL", "g/mL", "mg/mL"]})
    cleaned_units, units_log = clean_dataframe(
        units,
        {
            "steps": [
                {
                    "op": "convert_units",
                    "column": "density",
                    "unit_col": "unit",
                    "to": "g/mL",
                    "factors": {"g/mL": 1, "mg/mL": 0.001},
                }
            ]
        },
    )
    assert cleaned_units["density"].tolist() == [1.0, 2.5, 0.5]
    assert cleaned_units["unit"].tolist() == ["g/mL", "g/mL", "g/mL"]
    unit_step = units_log["steps"][0]
    assert unit_step["rows_after"] == 3 and unit_step["detail"]["rows_converted"] == 3
    assert unit_step["detail"]["unit_counts_source"] == {"g/mL": 1, "mg/mL": 2}

    constant = pd.DataFrame({"density": [1000.0, 2000.0]})
    cleaned_constant, constant_log = clean_dataframe(
        constant,
        {
            "steps": [
                {
                    "op": "convert_units",
                    "column": "density",
                    "from": "mg/mL",
                    "to": "g/mL",
                    "factors": {"g/mL": 1, "mg/mL": 0.001},
                }
            ]
        },
    )
    assert cleaned_constant["density"].tolist() == [1.0, 2.0]
    assert constant_log["steps"][0]["detail"]["factor"] == 0.001

    with pytest.raises(CleaningError, match="unknown unit"):
        clean_dataframe(
            pd.DataFrame({"density": [1.0], "unit": ["kg/L"]}),
            {
                "steps": [
                    {
                        "op": "convert_units",
                        "column": "density",
                        "unit_col": "unit",
                        "to": "g/mL",
                        "factors": {"g/mL": 1, "mg/mL": 0.001},
                    }
                ]
            },
        )


def test_drop_missing_and_flag_outliers_zero_iqr():
    df = pd.DataFrame({"a": [1.0, None, 3.0], "b": [2, 2, 2]})
    cleaned, log = clean_dataframe(df, {"steps": [{"op": "drop_missing", "columns": ["a"], "how": "any"}, {"op": "flag_outliers", "columns": ["b"], "method": "iqr"}]})
    assert len(cleaned) == 2
    assert "b_outlier_iqr" in cleaned.columns
    assert int(cleaned["b_outlier_iqr"].sum()) == 0
    assert log["steps"][0]["detail"]["removed"] == 1
