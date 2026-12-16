from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import analyze
from qidi_io import read_json, read_table, write_json
from report_quality import check_report


def _make_dataset(path: Path, n: int = 48) -> None:
    rng = np.random.default_rng(42)
    group = np.array(["control", "treatment"] * (n // 2))
    value = 10.0 + np.where(group == "treatment", 1.8, 0.0) + rng.normal(0, 1.0, n)
    df = pd.DataFrame(
        {
            "sample_id": [f"S{i:03d}" for i in range(n)],
            "group": group,
            "value": np.round(value, 3),
            "score": np.round(value * 1.1 + rng.normal(0, 0.5, n), 3),
            "note": ["batch-A" if g == "control" else "batch-B" for g in group],
        }
    )
    df.to_csv(path, index=False, encoding="utf-8-sig")


def test_pipeline_creates_all_artifacts_and_qa_passes(tmp_path: Path):
    data = tmp_path / "toy.csv"
    _make_dataset(data)
    run = tmp_path / "run"
    rc = analyze.main(["pipeline", "--id", "toy", "--input", str(data), "--out", str(run), "--target", "value", "--group", "group", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"])
    assert rc == 0
    for name in ["profile.json", "profile.md", "cleaned.csv", "cleaning_log.json", "stats.json", "figures.json", "report.md", "provenance.json", "qa_report.json", "result.json"]:
        assert (run / name).exists(), name
    qa = read_json(run / "qa_report.json")
    assert qa["passed"] is True
    result = read_json(run / "result.json")
    assert result["status"] == "partial"
    assert result["case_id"] == "toy"
    assert result["results"]["headline"]["target"] == "value"
    assert result["results"]["headline"]["group"] == "group"
    assert result["results"]["headline"]["group_tests_performed"] >= 2
    assert result["evidence"]["artifacts"]["report.md"]["sha256"]
    assert "profile.json" in result["evidence"]["artifacts"]

    # A final report may be marked success only after the Agent verifies the task answer.
    rc2 = analyze.main(["assemble", "--run-dir", str(run), "--status", "success", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"])
    assert rc2 == 0
    final = read_json(run / "result.json")
    assert final["status"] == "success"


def test_qa_detects_missing_section_placeholder_and_fake_number(tmp_path: Path):
    data = tmp_path / "toy.csv"
    _make_dataset(data)
    run = tmp_path / "run"
    assert analyze.main(["pipeline", "--id", "toy", "--input", str(data), "--out", str(run), "--target", "value", "--group", "group", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]) == 0
    text = (run / "report.md").read_text(encoding="utf-8")
    bad = text.replace("## 摘要", "## Overview removed")
    bad = bad.replace("## 数据质量", "## Data Quality\n\nTODO: fill this section")
    bad += "\nA number not in evidence: 98765.4321.\n"
    bad_path = run / "bad_report.md"
    bad_path.write_text(bad, encoding="utf-8")
    qa = check_report(run, report_path=bad_path)
    assert qa["passed"] is False
    by_id = {c["id"]: c for c in qa["checks"]}
    assert by_id["required_sections"]["status"] == "fail"
    assert by_id["placeholders"]["status"] == "fail"
    assert by_id["numeric_traceability"]["status"] == "warn"
    unmatched = [item["number"] for item in by_id["numeric_traceability"]["evidence"]["unmatched_sample"]]
    assert "98765.4321" in unmatched


def test_qa_reports_missing_report(tmp_path: Path):
    qa = check_report(tmp_path / "does-not-exist", report_path=tmp_path / "nope.md")
    assert qa["passed"] is False
    assert qa["checks"][0]["id"] == "report_exists"


def test_qa_missing_evidence_file_fails(tmp_path: Path):
    data = tmp_path / "toy.csv"
    _make_dataset(data)
    run = tmp_path / "run"
    assert analyze.main(["pipeline", "--id", "toy", "--input", str(data), "--out", str(run), "--target", "value", "--group", "group", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]) == 0
    (run / "stats.json").unlink()
    qa = check_report(run)
    assert qa["passed"] is False
    by_id = {c["id"]: c for c in qa["checks"]}
    assert by_id["evidence_files"]["status"] == "fail"
    assert by_id["stats_available"]["status"] == "fail"


def test_cli_returns_nonzero_for_missing_input(tmp_path: Path):
    rc = analyze.main(["profile", "--id", "missing", "--input", str(tmp_path / "none.csv"), "--out", str(tmp_path / "run"), "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"])
    assert rc == 1


def test_read_table_csv_and_sqlite(tmp_path: Path):
    data = tmp_path / "toy.csv"
    _make_dataset(data, n=12)
    frame, meta = read_table(data)
    assert frame.shape == (12, 5)
    assert meta["sha256"] and meta["n_rows"] == 12
    db = tmp_path / "toy.sqlite"
    connection = sqlite3.connect(db)
    frame.to_sql("measurements", connection, index=False)
    connection.close()
    frame2, meta2 = read_table(db)
    assert frame2.shape == frame.shape
    assert meta2["table"] == "measurements"
    with pytest.raises(ValueError):
        read_table(db, table="missing_table")


def test_clean_config_from_examples_messy(tmp_path: Path):
    repo = Path(__file__).resolve().parents[1]
    data = repo / "examples" / "data" / "messy_demo.csv"
    cfg = repo / "examples" / "configs" / "messy_clean.json"
    if not data.exists() or not cfg.exists():
        # Examples are committed with the repo; if stripped, skip this integration check.
        import pytest

        pytest.skip("examples data/config not present")
    run = tmp_path / "messy"
    assert analyze.main(["pipeline", "--id", "messy", "--input", str(data), "--out", str(run), "--target", "value", "--group", "group", "--clean-config", str(cfg), "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]) == 0
    log = read_json(run / "cleaning_log.json")
    assert log["summary"]["steps_executed"] == 7
    assert log["summary"]["rows_removed"] == 2
    assert log["summary"]["final_missing_cells"] == 0
    assert read_json(run / "result.json")["change_records"][3]["op"] == "drop_duplicates"
