from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import analyze
from qidi_io import read_json, read_table, write_json
from report_quality import check_report


def _complete_report(run: Path, name: str = "report.md") -> None:
    """Simulate the Agent replacing the generic draft with a task answer."""

    path = run / name
    text = path.read_text(encoding="utf-8")
    text = text.replace("自动 EDA 草稿", "最终报告")
    text = text.replace(
        "本报告由 QidiWork Research Analysis Skill 根据证据文件自动生成；任务特定结论需结合 `task.md` 补充。",
        "本报告已结合 `task.md` 完成任务特定分析。",
    )
    text = re.sub(
        r"(?ms)^## 任务回答\n.*?(?=^## )",
        "## 任务回答\n\n"
        "1. **问题**：value 在 group 两组之间是否存在差异？"
        "**回答**：分组比较结果见统计表，差异具有统计学意义；这是观察性差异，不能解释为因果。"
        "**证据**：stats.json 的分组检验与报告结果表。\n\n",
        text,
    )
    text = text.replace(
        "本报告为通用 EDA 草稿；针对 `task.md` 的具体问题、阈值与业务口径仍待 Agent 逐项确认和补充。",
        "任务问题作答与限制见“任务回答”“异常与限制”和“不确定性”章节。",
    )
    path.write_text(text, encoding="utf-8")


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
    checks = {c["id"]: c for c in qa["checks"]}
    assert checks["task_completion"]["status"] == "warn"
    assert checks["content_substance"]["status"] == "pass"
    result = read_json(run / "result.json")
    assert result["status"] == "partial"
    assert result["case_id"] == "toy"
    assert result["results"]["headline"]["target"] == "value"
    assert result["results"]["headline"]["group"] == "group"
    assert result["results"]["headline"]["group_tests_performed"] >= 2
    assert result["evidence"]["artifacts"]["report.md"]["sha256"]
    assert "profile.json" in result["evidence"]["artifacts"]

    # A generic draft must not become success: the first attempt is blocked.
    rc2 = analyze.main(["assemble", "--run-dir", str(run), "--status", "success", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"])
    assert rc2 == 2
    downgraded = read_json(run / "result.json")
    assert downgraded["status"] == "partial"
    assert downgraded["qa"]["passed"] is False

    # After the Agent fills task answers and removes draft markers, strict QA
    # passes and the final result may be marked success.
    _complete_report(run)
    rc3 = analyze.main(["assemble", "--run-dir", str(run), "--status", "success", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"])
    assert rc3 == 0
    final = read_json(run / "result.json")
    assert final["status"] == "success"
    assert final["qa"]["passed"] is True
    assert final["summary"]["n_rows"] == 48
    assert final["summary"]["raw_n_rows"] == 48
    assert final["summary"]["report"] == "report.md"
    assert "report.md" in final["evidence"]["artifacts"]
    text = (run / "report.md").read_text(encoding="utf-8")
    assert "自动 EDA 草稿" not in text
    assert "任务回答草稿" not in text


def test_success_gate_rechecks_report_and_missing_qa_cannot_bypass(tmp_path: Path):
    data = tmp_path / "toy.csv"
    _make_dataset(data)
    run = tmp_path / "run"
    common = ["pipeline", "--id", "toy", "--input", str(data), "--out", str(run), "--target", "value", "--group", "group", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]
    # Even an explicit --status success cannot turn the fresh generic draft into success.
    assert analyze.main([*common, "--status", "success"]) == 2
    assert read_json(run / "result.json")["status"] == "partial"
    assert read_json(run / "qa_report.json")["passed"] is False

    # Removing qa_report.json must not allow a draft success.
    (run / "qa_report.json").unlink()
    assert analyze.main(["assemble", "--run-dir", str(run), "--status", "success", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]) == 2
    assert read_json(run / "result.json")["status"] == "partial"
    assert (run / "qa_report.json").exists()

    # A complete report passes; editing it afterward invalidates stale QA.
    _complete_report(run)
    assert analyze.main(["assemble", "--run-dir", str(run), "--status", "success", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]) == 0
    assert read_json(run / "result.json")["status"] == "success"
    with (run / "report.md").open("a", encoding="utf-8") as handle:
        handle.write("\n\nA fabricated result: 98765.4321.\n")
    assert analyze.main(["assemble", "--run-dir", str(run), "--status", "success", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]) == 2
    final = read_json(run / "result.json")
    assert final["status"] == "partial"
    qa = read_json(run / "qa_report.json")
    assert qa["passed"] is False
    numeric = {c["id"]: c for c in qa["checks"]}["numeric_traceability"]
    assert numeric["status"] == "fail"
    assert any("98765.4321" in item["number"] for item in numeric["evidence"]["unmatched_sample"])

    # Re-cleaning changes cleaned.csv; stale stats/report must block success
    # until stats, report and QA are recomputed against the new analysis data.
    data2 = tmp_path / "toy_after_clean.csv"
    _make_dataset(data2)
    run2 = tmp_path / "run2"
    logs = ["--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]
    common2 = ["pipeline", "--id", "toy2", "--input", str(data2), "--out", str(run2), "--target", "value", "--group", "group", *logs]
    assert analyze.main(common2) == 0
    _complete_report(run2)
    assert analyze.main(["assemble", "--run-dir", str(run2), "--status", "success", *logs]) == 0
    clean_cfg = tmp_path / "clean_after_success.json"
    clean_cfg.write_text(json.dumps({"steps": [{"op": "drop_columns", "columns": ["note"]}]}), encoding="utf-8")
    assert analyze.main(["clean", "--run-dir", str(run2), "--config", str(clean_cfg), *logs]) == 0
    assert analyze.main(["assemble", "--run-dir", str(run2), "--status", "success", *logs]) == 2
    stale = read_json(run2 / "result.json")
    assert stale["status"] == "partial"
    qa2 = read_json(run2 / "qa_report.json")
    by_id2 = {c["id"]: c for c in qa2["checks"]}
    assert qa2["passed"] is False
    assert by_id2["hash_consistency"]["status"] == "fail"
    assert any("stats analysis_sha256 mismatch" in item for item in by_id2["hash_consistency"]["evidence"]["issues"])


def test_strict_qa_accounting_and_skeleton_rejected(tmp_path: Path):
    data = tmp_path / "toy.csv"
    _make_dataset(data)
    run = tmp_path / "run"
    assert analyze.main(["pipeline", "--id", "toy", "--input", str(data), "--out", str(run), "--target", "value", "--group", "group", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]) == 0
    skeleton = "# Empty report\n\n" + "\n\n".join(
        f"## {heading}\n"
        for heading in ["摘要", "任务回答", "数据与方法", "数据质量", "结果", "图表", "异常与限制", "不确定性", "复现证据"]
    )
    (run / "report.md").write_text(skeleton, encoding="utf-8")
    qa = check_report(run, strict=True)
    assert qa["passed"] is False
    by_id = {c["id"]: c for c in qa["checks"]}
    assert by_id["content_substance"]["status"] == "fail"
    assert by_id["task_completion"]["status"] == "fail"
    assert qa["warnings"] == []
    assert any(item.startswith("content_substance:") for item in qa["failed"])
    assert any(item.startswith("task_completion:") for item in qa["failed"])

    # A report/figure path that escapes run_dir is not accepted as evidence.
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"\x89PNG\r\n\x1a\n")
    (run / "report.md").write_text(skeleton + "\n![outside](../outside.png)\n", encoding="utf-8")
    qa2 = check_report(run)
    figures = {c["id"]: c for c in qa2["checks"]}["figure_references"]
    assert figures["status"] == "fail"
    assert "../outside.png" in figures["evidence"]["missing_files"]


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

    # A number recorded in custom JSON evidence is traceable; generated QA
    # envelopes and result_extra are deliberately excluded from that evidence.
    write_json(run / "supplementary_results.json", {"derived": 98765.4321})
    qa_custom = check_report(run, report_path=bad_path)
    unmatched_custom = [item["number"] for item in {c["id"]: c for c in qa_custom["checks"]}["numeric_traceability"]["evidence"]["unmatched_sample"]]
    assert "98765.4321" not in unmatched_custom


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


def test_report_uses_actual_alpha_and_latest_command(tmp_path: Path):
    data = tmp_path / "toy.csv"
    _make_dataset(data)
    run = tmp_path / "run"
    assert analyze.main(["pipeline", "--id", "toy", "--input", str(data), "--out", str(run), "--target", "value", "--group", "group", "--alpha", "0.01", "--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]) == 0
    report = (run / "report.md").read_text(encoding="utf-8")
    assert "alpha=0.01" in report
    assert "alpha=0.05" not in report
    assert "BH-FDR 0.05" not in report
    assert "最近命令" in report
    assert "命令：`None`" not in report
    assert read_json(run / "result.json")["results"]["parameters"]["alpha"] == 0.01


def test_custom_report_name_survives_qa_and_assemble(tmp_path: Path):
    data = tmp_path / "toy.csv"
    _make_dataset(data)
    run = tmp_path / "run"
    logs = ["--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]
    assert analyze.main(["pipeline", "--id", "toy", "--input", str(data), "--out", str(run), "--target", "value", "--group", "group", *logs]) == 0
    assert analyze.main(["report", "--run-dir", str(run), "--report-name", "final_report.md", *logs]) == 0
    _complete_report(run, "final_report.md")
    assert analyze.main(["qa", "--run-dir", str(run), "--strict", *logs]) == 0
    assert analyze.main(["assemble", "--run-dir", str(run), "--status", "success", *logs]) == 0
    final = read_json(run / "result.json")
    assert final["status"] == "success"
    assert final["summary"]["report"] == "final_report.md"
    assert final["evidence"]["report"] == "final_report.md"
    assert "final_report.md" in final["evidence"]["artifacts"]
    assert "report.md" not in final["evidence"]["artifacts"]


def test_output_contract_required_fields_gate_and_preservation(tmp_path: Path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    data = input_dir / "toy.csv"
    _make_dataset(data)
    (input_dir / "task.md").write_text("# Task\nCompare value between groups.", encoding="utf-8")
    (input_dir / "case.json").write_text(
        json.dumps({"case_id": "contract-case", "dataset_file": "toy.csv", "output_contract": {"required": ["answer", "status"]}}),
        encoding="utf-8",
    )
    run = tmp_path / "run"
    logs = ["--log-dir", str(tmp_path / "logs"), "--log-level", "ERROR"]
    assert analyze.main(["pipeline", "--input-dir", str(input_dir), "--out", str(run), "--target", "value", "--group", "group", "--contrast", "treatment:control", *logs]) == 0
    contrast = read_json(run / "stats.json")["contrasts"][0]
    assert contrast["difference"] > 0 and contrast["effect_size"] > 0
    brief = read_json(run / "task_brief.json")
    assert brief["task_found"] is True
    assert any("Compare value between groups" in item for item in brief["questions"])
    assert "Compare value between groups" in (run / "report.md").read_text(encoding="utf-8")
    assert read_json(run / "result.json")["results"]["task_answers"]["status"] == "draft"
    _complete_report(run)

    # Strict QA and task answers pass, but the missing contract field blocks success.
    assert analyze.main(["assemble", "--run-dir", str(run), "--status", "success", *logs]) == 2
    blocked = read_json(run / "result.json")
    assert blocked["status"] == "partial"
    assert any("answer" in item for item in blocked["exceptions"])
    assert read_json(run / "provenance.json")["stages"][-1]["status"] == "partial"

    # Provide the contract field via --extra-result (not by mutating the envelope).
    extra = tmp_path / "extra.json"
    write_json(
        extra,
        {
            "answer": "Treatment group mean is higher than control.",
            "primary_p": "$.stats.group_tests[0].p_value_fdr",
            "group_rows": {"$map": "$.stats.group_summary", "columns": {"batch": "group", "count": "n"}},
        },
    )
    assert analyze.main(["assemble", "--run-dir", str(run), "--status", "success", "--extra-result", str(extra), *logs]) == 0
    final = read_json(run / "result.json")
    assert final["status"] == "success"
    assert final["answer"] == "Treatment group mean is higher than control."
    assert final["primary_p"] == read_json(run / "stats.json")["group_tests"][0]["p_value_fdr"]
    assert final["group_rows"] == [{"batch": "control", "count": 24}, {"batch": "treatment", "count": 24}]
    assert final["results"]["task_answers"]["status"] == "final"
    assert "stats.json" in final["results"]["task_answers"]["text"]
    assert read_json(run / "provenance.json")["stages"][-1]["status"] == "success"

    # Agent-added task fields survive a later assemble (deep preservation).
    final["task_details"] = {"direction": "treatment > control", "note": "observational"}
    write_json(run / "result.json", final)
    assert analyze.main(["assemble", "--run-dir", str(run), "--status", "success", *logs]) == 0
    again = read_json(run / "result.json")
    assert again["answer"] == "Treatment group mean is higher than control."
    assert again["task_details"]["direction"] == "treatment > control"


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


def test_sqlite_sql_is_read_only(tmp_path: Path):
    db = tmp_path / "toy.sqlite"
    connection = sqlite3.connect(db)
    pd.DataFrame({"x": [1, 2], "y": ["a", "b"]}).to_sql("measurements", connection, index=False)
    connection.close()
    frame, meta = read_table(db, sql="SELECT x FROM measurements ORDER BY x")
    assert frame["x"].tolist() == [1, 2]
    assert meta["format"] == "sqlite"

    side = tmp_path / "side.sqlite"
    with pytest.raises(ValueError, match="read-only"):
        read_table(db, sql=f"ATTACH DATABASE '{side.as_posix()}' AS side")
    with pytest.raises(ValueError, match="read-only"):
        read_table(db, sql="DELETE FROM measurements")
    assert not side.exists()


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
    result = read_json(run / "result.json")
    assert result["change_records"][3]["op"] == "drop_duplicates"
    assert result["summary"]["raw_n_rows"] == 26
    assert result["summary"]["n_rows"] == 24
    assert result["summary"]["raw_n_columns"] == 4
    assert result["summary"]["n_columns"] == 5
    audit = pd.read_csv(run / "row_audit.csv")
    assert len(audit) == 26
    assert (audit["outcome"] == "kept").sum() == 24
    assert (audit["outcome"] == "removed").sum() == 2
    assert audit.loc[audit["outcome"] == "removed", "reason"].notna().all()
    assert audit.loc[audit["analysis_row"].notna(), "analysis_row"].astype(int).tolist() == list(range(1, 25))
