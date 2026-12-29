from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

import analyze
from qidi_io import read_json, read_table, write_csv, write_json


def _toy_csv(path: Path, n: int = 40) -> None:
    rng = np.random.default_rng(7)
    group = np.array(["control", "treatment"] * (n // 2))
    value = 10.0 + np.where(group == "treatment", 1.5, 0.0) + rng.normal(0, 1.0, n)
    frame = pd.DataFrame(
        {
            "sample_id": [f"S{i:03d}" for i in range(n)],
            "group": group,
            "value": np.round(value, 3),
            "score": np.round(value * 1.2 + rng.normal(0, 0.5, n), 3),
        }
    )
    frame.to_csv(path, index=False, encoding="utf-8-sig")


def _logs(tmp_path: Path) -> list[str]:
    return ["--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]


def _run_pipeline(tmp_path: Path, data: Path, run: Path) -> int:
    return analyze.main(
        [
            "pipeline",
            "--id",
            "verify-toy",
            "--input",
            str(data),
            "--out",
            str(run),
            "--target",
            "value",
            "--group",
            "group",
            "--contrast",
            "treatment:control",
            *_logs(tmp_path),
        ]
    )


def test_verify_passes_and_detects_stats_point_and_cleaned_tampering(tmp_path: Path):
    data = tmp_path / "toy.csv"
    _toy_csv(data)
    run = tmp_path / "run"
    assert _run_pipeline(tmp_path, data, run) == 0
    report = read_json(run / "verification_report.json")
    assert report["passed"] is True
    assert report["summary"] == {"pass": 7, "fail": 0}
    checks = {item["id"]: item for item in report["checks"]}
    assert set(checks) == {"required_artifacts", "input_integrity", "hash_chain", "clean_replay", "row_audit", "stats_recompute", "figure_points"}
    contrast = read_json(run / "stats.json")["contrasts"][0]
    assert contrast["left"] == "treatment" and contrast["right"] == "control"
    assert contrast["difference"] > 0 and contrast["ci95"][0] < contrast["difference"] < contrast["ci95"][1]
    result = read_json(run / "result.json")
    assert result["verification"]["passed"] is True
    assert result["summary"]["verification_passed"] is True
    assert "verification_report.json" in result["evidence"]["artifacts"]
    assert "figures/target_scatter_points.csv" in result["evidence"]["artifacts"]
    assert {"source_snapshot.csv", "audit_trail.md", "reproduce.md", "code/manifest.json"}.issubset(result["evidence"]["artifacts"])
    assert result["evidence"]["source_snapshot"] == "source_snapshot.csv"
    assert result["evidence"]["audit_trail"] == "audit_trail.md"
    assert result["evidence"]["code_manifest"] == "code/manifest.json"
    snapshot, _meta = read_table(run / "source_snapshot.csv")
    assert "_source_row" in snapshot.columns and snapshot["_source_row"].tolist() == list(range(1, 41))
    manifest = read_json(run / "code" / "manifest.json")
    assert manifest["skill_version"] and any(item["path"] == "code/analyze.py" for item in manifest["files"])
    assert (run / "code" / "cleaning_config.json").exists()
    stages = [item["stage"] for item in read_json(run / "provenance.json")["stages"]]
    assert stages[-2:] == ["verify", "assemble"]

    # Tamper with a reported statistic: the independent recomputation must catch it.
    stats_run = tmp_path / "run_stats_tamper"
    shutil.copytree(run, stats_run)
    stats = read_json(stats_run / "stats.json")
    stats["numeric_summary"][0]["mean"] += 1.0
    write_json(stats_run / "stats.json", stats)
    rc = analyze.main(["verify", "--run-dir", str(stats_run), *_logs(tmp_path)])
    assert rc == 2
    tampered = read_json(stats_run / "verification_report.json")
    failed = {item["id"] for item in tampered["checks"] if item["status"] == "fail"}
    assert "stats_recompute" in failed

    # Tamper with one plotted point: figure point audit must catch it.
    points_run = tmp_path / "run_points_tamper"
    shutil.copytree(run, points_run)
    points_path = points_run / "figures" / "target_scatter_points.csv"
    points = pd.read_csv(points_path)
    points.loc[0, "x"] = float(points.loc[0, "x"]) + 5.0
    write_csv(points_path, points)
    rc = analyze.main(["verify", "--run-dir", str(points_run), *_logs(tmp_path)])
    assert rc == 2
    tampered = read_json(points_run / "verification_report.json")
    failed = {item["id"] for item in tampered["checks"] if item["status"] == "fail"}
    assert "figure_points" in failed
    detail = next(item["detail"] for item in tampered["checks"] if item["id"] == "figure_points")
    assert "x values differ" in detail

    # Tamper with the cleaned analysis table: hashes, replay and stats must all flag it.
    cleaned_run = tmp_path / "run_cleaned_tamper"
    shutil.copytree(run, cleaned_run)
    cleaned, _meta = read_table(cleaned_run / "cleaned.csv")
    cleaned.loc[0, "value"] = float(cleaned.loc[0, "value"]) + 100.0
    write_csv(cleaned_run / "cleaned.csv", cleaned)
    rc = analyze.main(["verify", "--run-dir", str(cleaned_run), *_logs(tmp_path)])
    assert rc == 2
    tampered = read_json(cleaned_run / "verification_report.json")
    failed = {item["id"] for item in tampered["checks"] if item["status"] == "fail"}
    assert {"hash_chain", "clean_replay"}.issubset(failed)

    # Tamper with the source-row audit: the mapping must no longer match the replay.
    audit_run = tmp_path / "run_audit_tamper"
    shutil.copytree(run, audit_run)
    audit = pd.read_csv(audit_run / "row_audit.csv")
    audit.loc[0, "analysis_row"] = 2
    write_csv(audit_run / "row_audit.csv", audit)
    rc = analyze.main(["verify", "--run-dir", str(audit_run), *_logs(tmp_path)])
    assert rc == 2
    tampered = read_json(audit_run / "verification_report.json")
    failed = {item["id"] for item in tampered["checks"] if item["status"] == "fail"}
    assert "row_audit" in failed

    # Tamper with the raw snapshot: input integrity must catch the divergence.
    snapshot_run = tmp_path / "run_snapshot_tamper"
    shutil.copytree(run, snapshot_run)
    snapshot = pd.read_csv(snapshot_run / "source_snapshot.csv")
    snapshot.loc[0, "value"] = float(snapshot.loc[0, "value"]) + 9.0
    write_csv(snapshot_run / "source_snapshot.csv", snapshot)
    rc = analyze.main(["verify", "--run-dir", str(snapshot_run), *_logs(tmp_path)])
    assert rc == 2
    tampered = read_json(snapshot_run / "verification_report.json")
    failed = {item["id"] for item in tampered["checks"] if item["status"] == "fail"}
    assert "input_integrity" in failed


def test_sql_pipeline_keeps_query_lineage_and_verifies(tmp_path: Path):
    db = tmp_path / "joined.sqlite"
    connection = sqlite3.connect(db)
    pd.DataFrame(
        {
            "sample_id": ["S1", "S2", "S3", "S4", "S5"],
            "batch": ["A", "A", "B", "B", "C"],
        }
    ).to_sql("samples", connection, index=False)
    pd.DataFrame(
        {
            "sample_id": ["S1", "S2", "S3", "S4", "S5", "S6"],
            "value": [1.0, 2.5, 3.0, 4.5, 5.0, 6.0],
        }
    ).to_sql("measurements", connection, index=False)
    connection.close()

    sql = (
        "SELECT m.sample_id AS sample_id, s.batch AS batch, m.value AS value "
        "FROM measurements m LEFT JOIN samples s ON s.sample_id = m.sample_id "
        "ORDER BY m.sample_id"
    )
    run = tmp_path / "sql_run"
    rc = analyze.main(
        [
            "pipeline",
            "--id",
            "sql-join",
            "--input",
            str(db),
            "--sql",
            sql,
            "--out",
            str(run),
            "--target",
            "value",
            "--group",
            "batch",
            *_logs(tmp_path),
        ]
    )
    assert rc == 0

    provenance = read_json(run / "provenance.json")
    cleaning = read_json(run / "cleaning_log.json")
    profile = read_json(run / "profile.json")
    stats = read_json(run / "stats.json")
    assert provenance["input"]["sql"] == sql
    assert cleaning["sql"] == sql
    assert profile["dataset"]["sql"] == sql
    cleaned, _meta = read_table(run / "cleaned.csv")
    assert list(cleaned.columns) == ["sample_id", "batch", "value"]
    assert len(cleaned) == 6
    assert cleaned.loc[cleaned["sample_id"] == "S6", "batch"].isna().all()
    assert stats["shape"]["n_rows"] == 6
    verification = read_json(run / "verification_report.json")
    assert verification["passed"] is True
    assert verification["checks"][1]["evidence"]["sql_used"] is True
    assert (run / "verification_report.md").exists()
    result = read_json(run / "result.json")
    assert result["verification"]["passed"] is True
    assert result["evidence"]["artifacts"]["verification_report.md"]["sha256"]
