from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

import analyze
from input_discovery import InputDiscoveryError, discover_inputs, format_discovery
from qidi_io import read_json


def _write_basic_input(root: Path) -> Path:
    input_dir = root / "input"
    (input_dir / "sub").mkdir(parents=True)
    (input_dir / "task.md").write_text("# Task\n\nCompare value between group A and B.", encoding="utf-8")
    (input_dir / "case.json").write_text(
        json.dumps(
            {
                "case_id": "case-123",
                "dataset": {"file": "sub/real.csv"},
                "output_contract": {"required": ["answer", "status"]},
            }
        ),
        encoding="utf-8",
    )
    (input_dir / "sub" / "real.csv").write_text(
        "group,value\nA,1\nA,2\nA,3\nB,4\nB,5\nB,6\n",
        encoding="utf-8",
    )
    (input_dir / "noise.csv").write_text("unused\n1\n", encoding="utf-8")
    (input_dir / "data_dictionary.md").write_text("# Dictionary\n`value` is measured in mmol/L; group A is control.\n", encoding="utf-8")
    return input_dir


def test_discover_prefers_case_reference_and_reports_contract(tmp_path: Path):
    input_dir = _write_basic_input(tmp_path)
    result = discover_inputs(input_dir=input_dir)
    assert Path(result["data_file"]) == (input_dir / "sub" / "real.csv").resolve()
    assert result["selection"] == "case_reference"
    assert result["case_id"] == "case-123"
    assert result["task_file"] == str((input_dir / "task.md").resolve())
    assert result["output_contract"]["required_fields"] == ["answer", "status"]
    assert [item["relative_path"] for item in result["materials"]] == ["data_dictionary.md"]
    assert result["materials"][0]["format"] == "md" and result["materials"][0]["sha256"]
    text = format_discovery(result)
    assert "selected_data:" in text
    assert "required_fields: answer, status" in text
    assert "reference_materials (1; read before analysis):" in text
    assert "data_dictionary.md" in text
    from input_discovery import _output_contract_summary

    assert _output_contract_summary({"output_contract": {"required_fields": ["answer", "status"]}}, tmp_path)["required_fields"] == ["answer", "status"]
    assert _output_contract_summary({"output_contract": {"fields": [{"name": "answer"}, {"key": "status"}]}}, tmp_path)["required_fields"] == ["answer", "status"]
    assert _output_contract_summary({"output_contract": {"schema": {"properties": {"answer": {}, "status": {}}}}}, tmp_path)["required_fields"] == ["answer", "status"]
    assert _output_contract_summary({"output_contract": {"answer": "答案", "status": "状态"}}, tmp_path)["required_fields"] == ["answer", "status"]


def test_discover_ambiguous_candidates_raise_instead_of_guessing(tmp_path: Path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "a.csv").write_text("a\n1\n", encoding="utf-8")
    (input_dir / "b.csv").write_text("b\n2\n", encoding="utf-8")
    with pytest.raises(InputDiscoveryError, match="多个数据候选"):
        discover_inputs(input_dir=input_dir)


def test_discover_explicit_file_uses_parent_root(tmp_path: Path):
    data = tmp_path / "alone.csv"
    data.write_text("x\n1\n2\n", encoding="utf-8")
    result = discover_inputs(explicit_input=data)
    assert result["selection"] == "explicit"
    assert Path(result["data_file"]) == data.resolve()
    assert Path(result["input_root"]) == tmp_path.resolve()


def test_discover_sqlite_single_table_and_ambiguous_tables(tmp_path: Path):
    single = tmp_path / "single.sqlite"
    connection = sqlite3.connect(single)
    pd.DataFrame({"group": ["A", "B"], "value": [1, 2]}).to_sql("measurements", connection, index=False)
    connection.close()
    result = discover_inputs(explicit_input=single)
    assert result["table"] == "measurements"
    assert result["table_selection"] == "single_table"

    multi = tmp_path / "multi.sqlite"
    connection = sqlite3.connect(multi)
    pd.DataFrame({"x": [1]}).to_sql("one", connection, index=False)
    pd.DataFrame({"x": [2]}).to_sql("two", connection, index=False)
    connection.close()
    with pytest.raises(InputDiscoveryError, match="多个表"):
        discover_inputs(explicit_input=multi)
    query_result = discover_inputs(explicit_input=multi, has_sql=True)
    assert query_result["table"] is None
    assert query_result["table_selection"] == "sql_query"


def test_pipeline_auto_discovers_input_and_group(tmp_path: Path, capsys):
    input_dir = _write_basic_input(tmp_path)
    run = tmp_path / "run"
    rc = analyze.main(
        [
            "discover",
            "--input-dir",
            str(input_dir),
            "--json",
            "--log-dir",
            str(tmp_path / "logs"),
            "--log-level",
            "ERROR",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert Path(payload["data_file"]).name == "real.csv"

    rc = analyze.main(
        [
            "pipeline",
            "--input-dir",
            str(input_dir),
            "--out",
            str(run),
            "--target",
            "value",
            "--log-dir",
            str(tmp_path / "logs"),
            "--log-level",
            "ERROR",
        ]
    )
    assert rc == 0
    result = read_json(run / "result.json")
    assert result["case_id"] == "case-123"
    assert result["results"]["headline"]["group"] == "group"
    assert result["results"]["headline"]["group_tests_performed"] >= 1
    provenance = read_json(run / "provenance.json")
    assert provenance["discovery"]["case_file"].endswith("case.json")
    assert provenance["discovery"]["output_contract"]["required_fields"] == ["answer", "status"]
    assert provenance["discovery"]["materials"][0]["relative_path"] == "data_dictionary.md"
    task_brief = read_json(run / "task_brief.json")
    assert task_brief["materials"][0]["relative_path"] == "data_dictionary.md"
    report = (run / "report.md").read_text(encoding="utf-8")
    assert "data_dictionary.md" in report
