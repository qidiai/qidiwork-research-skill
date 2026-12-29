# Adapted from the paper-quality rail idea in openJiuwen/jiuwenswarm PR !7492
# (feature/sci-paper-agent, commit 47c74a8).
# Original paper_quality_rails.py: Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
# Licensed under the Apache License 2.0; see LICENSE and THIRD_PARTY_NOTICES.md.
"""Report quality rail for research data analysis reports.

This is a structural and traceability gate, not a truth oracle.  It checks that
a report has the required sections, avoids placeholders, cites existing figures,
has evidence files, and that numeric literals in the report can be traced to
the JSON evidence.  Missing sections/files fail; numeric mismatches are
warnings unless ``strict=True``.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from qidi_io import list_numeric_leaves, now_iso, read_json, read_table, sha256_file
from qidi_logging import get_logger

LOG = get_logger("qidi.qa")

REQUIRED_SECTIONS: dict[str, list[str]] = {
    "summary": ["摘要", "结论摘要", "执行摘要", "executive summary", "abstract", "summary"],
    "task_answers": ["任务回答", "任务问题回答", "问题回答", "task answers", "task-specific answers"],
    "methods": ["数据与方法", "数据和方法", "方法", "data and methods", "methods", "methodology"],
    "data_quality": ["数据质量", "质量", "data quality"],
    "results": ["结果", "分析结果", "results", "findings"],
    "figures": ["图表", "图与表", "figures"],
    "evidence": ["复现证据", "可复现证据", "复现", "reproducib"],
    "limitations": ["异常与限制", "异常说明", "限制", "局限", "limitations", "anomalies"],
    "uncertainty": ["不确定性", "uncertainty"],
}
DRAFT_MARKERS = (
    "自动 EDA 草稿",
    "通用 EDA 草稿",
    "任务特定结论需结合",
    "Automatic EDA draft",
    "generic EDA draft",
    "task-specific conclusions must be added after reading",
    "This report was generated from evidence artifacts",
)
TASK_ANSWER_DRAFT_MARKERS = (
    "任务回答草稿",
    "本节尚未回答",
    "Task-answer draft",
    "has not yet answered the specific questions",
)
PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX)\b|待补|待填|待确认|占位符?|lorem ipsum", re.IGNORECASE)
NUM_RE = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?%?")
ISO_DATETIME_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:[+-]\d{2}:\d{2})?")
SEMVER_RE = re.compile(r"\b\d+\.\d+\.\d+\b")
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", re.MULTILINE)
HEADING_LINE_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$")
IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
LINK_RE = re.compile(r"\]\(([^)]+)\)")
CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
URL_RE = re.compile(r"https?://\S+")
EVIDENCE_REF_RE = re.compile(
    r"(?:stats|profile|cleaned|cleaning_log|row_audit|source_snapshot|figures|result|verification_report|qa_report|provenance)\.(?:json|csv|md)"
    r"|figures/[\w./-]+|图\s*\d+|表\s*\d+|figure\s+\d+|table\s+\d+",
    re.IGNORECASE,
)
REQUIRED_EVIDENCE = ["profile.json", "stats.json", "provenance.json"]


def _load(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        payload = read_json(path)
        return payload if isinstance(payload, dict) else None
    except Exception as exc:  # noqa: BLE001
        LOG.warning("qa could not read json path=%s error=%s", path, exc)
        return None


def _headings(text: str) -> list[str]:
    return [m.group(1).strip().lower() for m in HEADING_RE.finditer(text)]


def _section_body(text: str, patterns: list[str]) -> str | None:
    """Return the body under the first heading matching any pattern."""

    active_level: int | None = None
    body: list[str] = []
    for line in text.splitlines():
        match = HEADING_LINE_RE.match(line)
        if active_level is None:
            if match and any(pattern.lower() in match.group(2).lower() for pattern in patterns):
                active_level = len(match.group(1))
            continue
        if match and len(match.group(1)) <= active_level:
            break
        body.append(line)
    return "\n".join(body) if active_level is not None else None


def task_answer_body(text: str) -> str | None:
    """Return the body of the task-answer section, or None when absent."""

    body = _section_body(text, REQUIRED_SECTIONS["task_answers"])
    return body.strip() if body is not None else None


def _check_sections(text: str) -> dict[str, Any]:
    headings = _headings(text)
    missing: list[str] = []
    matched: dict[str, str] = {}
    for section, patterns in REQUIRED_SECTIONS.items():
        found = None
        for heading in headings:
            if any(pattern.lower() in heading for pattern in patterns):
                found = heading
                break
        if found is None:
            missing.append(section)
        else:
            matched[section] = found
    status = "pass" if not missing else "fail"
    detail = "all required sections found" if not missing else f"missing report sections: {missing}"
    return {"id": "required_sections", "status": status, "detail": detail, "evidence": {"missing": missing, "matched_heading": matched}}


def _strip_for_numbers(text: str) -> str:
    cleaned = CODE_BLOCK_RE.sub(" ", text)
    cleaned = INLINE_CODE_RE.sub(" ", cleaned)
    cleaned = URL_RE.sub(" ", cleaned)
    cleaned = IMAGE_RE.sub(" ", cleaned)
    cleaned = LINK_RE.sub(" ", cleaned)
    cleaned = ISO_DATETIME_RE.sub(" ", cleaned)
    cleaned = SEMVER_RE.sub(" ", cleaned)
    cleaned = cleaned.replace("SHA-256", "SHA")
    # Normalise thousands separators before extracting numeric literals.
    cleaned = re.sub(r"(?<=\d),(?=\d{3}\b)", "", cleaned)
    return cleaned


def _build_evidence_values(run: Path) -> tuple[list[float], list[str]]:
    values: list[float] = []
    sources: list[str] = []
    standard = ["profile.json", "stats.json", "cleaning_log.json", "figures.json", "provenance.json"]
    for name in standard:
        path = run / name
        payload = _load(path)
        if payload is None:
            continue
        for key, value in list_numeric_leaves(payload):
            values.append(value)
            if len(sources) < 200000:
                sources.append(f"{name}:{key}={value}")
    # Custom evidence written by the Agent (for example supplementary_results.json,
    # task_brief.json or result_extra.json) is also evidence for report numbers.
    # Generated audit envelopes are excluded so their derived counters do not
    # silently validate arbitrary report numbers.
    excluded = {"result.json", "qa_report.json", "verification_report.json", "result_extra.json"}
    for path in sorted(run.glob("*.json")):
        if path.name in standard or path.name in excluded:
            continue
        payload = _load(path)
        if payload is None:
            continue
        for key, value in list_numeric_leaves(payload):
            values.append(value)
            if len(sources) < 200000:
                sources.append(f"{path.name}:{key}={value}")
    # Task-specified constants (thresholds, target sample sizes, group cutoffs)
    # are legitimate report numbers even when they are not computed statistics.
    task_path = run / "task_brief.json"
    task_payload = _load(task_path)
    if isinstance(task_payload, dict):
        task_text = str(task_payload.get("task_excerpt") or "")
        for token in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", task_text):
            try:
                value = float(token)
            except ValueError:
                continue
            values.append(value)
            if len(sources) < 200000:
                sources.append(f"task_brief.json:number={value}")
    # Add percent-transformed values for rates (0..1) and raw percents.
    transformed: list[float] = []
    for value in values:
        if 0.0 <= abs(value) <= 1.0:
            transformed.append(value * 100.0)
        if abs(value) >= 1.0:
            transformed.append(value / 100.0)
    return values + transformed, sources


def _tolerance(token: str) -> float:
    raw = token.rstrip("%")
    mantissa, _, exponent = raw.lower().partition("e")
    decimals = len(mantissa.split(".", 1)[1]) if "." in mantissa else 0
    exp = int(exponent) if exponent else 0
    return 0.5 * (10.0 ** (exp - decimals)) + 1e-12


def _trace_numbers(text: str, evidence: list[float]) -> dict[str, Any]:
    stripped = _strip_for_numbers(text)
    unmatched: list[dict[str, Any]] = []
    checked = 0
    methodological_constants = {0.05, 0.95, 1.5, 30.0, 95.0, 100.0, 1000.0, 5000.0}  # alpha, confidence level, IQR multiplier, n<30/Shapiro limit heuristics, unit bases
    for match in NUM_RE.finditer(stripped):
        token = match.group(0)
        raw = token.rstrip("%")
        try:
            value = float(raw)
        except ValueError:
            continue
        if abs(value) <= 12 and float(value).is_integer():
            continue  # small structural integers: section, figure index, group count
        if 1900 <= value <= 2100 and float(value).is_integer():
            continue  # calendar years
        if value in methodological_constants:
            continue  # explicit thresholds stated in methods/limitations
        checked += 1
        tol = _tolerance(token)
        candidates = [value]
        if token.endswith("%"):
            candidates.append(value / 100.0)
        if not any(abs(value - ev) <= tol for ev in evidence):
            context = stripped[max(0, match.start() - 50): match.end() + 50].replace("\n", " ").strip()
            unmatched.append({"number": token, "context": context})
    status = "pass" if not unmatched else "warn"
    return {
        "id": "numeric_traceability",
        "status": status,
        "detail": f"checked {checked} numeric literal(s); {len(unmatched)} could not be matched to evidence values (format/rounding or prose numbers may account for some). Persist derived values in evidence (for example stats.json/custom JSON) or reuse an existing evidence value; use --contrast LEFT:RIGHT so signed differences and CIs are stored in the requested direction.",
        "evidence": {"checked": checked, "unmatched_count": len(unmatched), "unmatched_sample": unmatched[:25]},
    }


def _check_placeholders(text: str) -> dict[str, Any]:
    matches = []
    for match in PLACEHOLDER_RE.finditer(text):
        matches.append({"token": match.group(0), "context": text[max(0, match.start() - 40): match.end() + 40].replace("\n", " ").strip()})
    status = "pass" if not matches else "fail"
    return {"id": "placeholders", "status": status, "detail": "no placeholder tokens" if not matches else f"{len(matches)} placeholder token(s) found", "evidence": {"matches": matches[:20]}}


def _check_task_completion(text: str) -> dict[str, Any]:
    """Warn while the report still says it is a generic draft without answers."""

    body = _section_body(text, REQUIRED_SECTIONS["task_answers"])
    if body is None:
        return {
            "id": "task_completion",
            "status": "fail",
            "detail": "missing task-answer section; add '## 任务回答' or '## Task answers'",
            "evidence": {},
        }
    lower_text = text.lower()
    lower_body = body.lower()
    draft_hits = [marker for marker in DRAFT_MARKERS if marker.lower() in lower_text]
    answer_hits = [marker for marker in TASK_ANSWER_DRAFT_MARKERS if marker.lower() in lower_body]
    compact = re.sub(r"[\s#>*_`|\-:]+", "", body)
    issues: list[str] = []
    if draft_hits:
        issues.append("report still contains generic-draft markers")
    if answer_hits:
        issues.append("task-answer section is still the draft placeholder")
    if len(compact) < 20:
        issues.append("task-answer section has too little content")
    if not EVIDENCE_REF_RE.search(body):
        issues.append("task answers do not cite a specific evidence file, figure or table")
    if issues:
        return {
            "id": "task_completion",
            "status": "warn",
            "detail": "task answers are not final: " + "; ".join(issues),
            "evidence": {
                "draft_markers": draft_hits,
                "answer_draft_markers": answer_hits,
                "answer_chars": len(compact),
            },
        }
    return {
        "id": "task_completion",
        "status": "pass",
        "detail": "task answers are present and the report no longer contains draft markers",
        "evidence": {"answer_chars": len(compact)},
    }


def _check_content_substance(text: str) -> dict[str, Any]:
    """Reject reports whose Summary/Results/Task answers are only empty headings."""

    too_short: list[dict[str, Any]] = []
    for key in ("summary", "task_answers", "results"):
        body = _section_body(text, REQUIRED_SECTIONS[key])
        if body is None:
            continue  # required_sections reports the missing heading
        compact = re.sub(r"[\s#>*_`|\-:]+", "", body)
        if len(compact) < 20:
            too_short.append({"section": key, "chars": len(compact)})
    status = "fail" if too_short else "pass"
    return {
        "id": "content_substance",
        "status": status,
        "detail": "summary/task answers/results contain substantive text" if not too_short else f"section(s) too short or empty: {too_short}",
        "evidence": {"too_short": too_short},
    }


def _check_figures(text: str, run: Path, figures: dict[str, Any] | None) -> dict[str, Any]:
    refs = IMAGE_RE.findall(text)
    registered = {str(item.get("path")): item for item in (figures or {}).get("figures", [])}
    missing: list[str] = []
    unregistered: list[str] = []
    for ref in refs:
        if re.match(r"^[a-z]+://", ref):
            continue
        try:
            target = (run / ref).resolve()
            target.relative_to(run.resolve())
            inside_run = True
        except (OSError, ValueError):
            inside_run = False
        if not inside_run or not target.exists():
            missing.append(ref)
        if ref not in registered:
            unregistered.append(ref)
    unreferenced = sorted(set(registered) - set(refs))
    if missing:
        status = "fail"
    elif unregistered or unreferenced or not refs:
        status = "warn"
    else:
        status = "pass"
    return {
        "id": "figure_references",
        "status": status,
        "detail": f"{len(refs)} image reference(s); {len(missing)} missing file(s); {len(unregistered)} unregistered; {len(unreferenced)} registered but unreferenced",
        "evidence": {"references": refs, "missing_files": missing, "unregistered": unregistered, "unreferenced": unreferenced},
    }


def _check_evidence_files(run: Path, figures: dict[str, Any] | None) -> dict[str, Any]:
    missing = [name for name in REQUIRED_EVIDENCE if not (run / name).exists()]
    optional_missing = [name for name in ["cleaning_log.json", "figures.json"] if not (run / name).exists()]
    missing_figures: list[Any] = []
    for item in (figures or {}).get("figures", []):
        rel = item.get("path")
        if not rel:
            continue
        try:
            target = (run / str(rel)).resolve()
            target.relative_to(run.resolve())
            inside_run = True
        except (OSError, ValueError):
            inside_run = False
        if not inside_run or not target.exists():
            missing_figures.append(rel)
    status = "fail" if missing or missing_figures else ("warn" if optional_missing else "pass")
    return {
        "id": "evidence_files",
        "status": status,
        "detail": f"missing required={missing}; missing optional={optional_missing}; missing figure files={missing_figures}",
        "evidence": {"required_present": [n for n in REQUIRED_EVIDENCE if (run / n).exists()], "missing_required": missing, "missing_optional": optional_missing, "missing_figure_files": missing_figures},
    }


def _check_status_and_uncertainty(text: str, run: Path) -> dict[str, Any]:
    result = _load(run / "result.json") or {}
    status = str(result.get("status") or "unknown")
    uncertainty_ok = any(token in text for token in ["不确定性", "uncertainty", "局限", "limitation", "未完成", "部分结果", "partial"])
    if status in {"failed", "partial"} and not uncertainty_ok:
        return {"id": "status_disclosure", "status": "fail", "detail": f"result status={status} but report does not disclose uncertainty/limitations", "evidence": {"status": status}}
    return {"id": "status_disclosure", "status": "pass", "detail": f"result status={status}; uncertainty/limitation disclosure found" if uncertainty_ok else f"result status={status}; no failure state to disclose", "evidence": {"status": status}}


def _resolve_evidence_path(run: Path, value: Any) -> Path | None:
    """Resolve a path recorded in evidence, preferring the run directory."""

    if not value:
        return None
    raw = Path(str(value))
    candidates = [raw] if raw.is_absolute() else [run / raw, Path.cwd() / raw, raw]
    for candidate in candidates:
        try:
            if candidate.exists() and candidate.is_file():
                return candidate.resolve()
        except OSError:
            continue
    return None


def _check_hashes(run: Path, profile: dict[str, Any] | None, provenance: dict[str, Any] | None, cleaning: dict[str, Any] | None) -> dict[str, Any]:
    """Verify the evidence chain input -> profile/cleaning -> stats -> cleaned.csv.

    A data change after a successful run (for example re-running ``clean`` but
    not ``stats``) must not leave stale numbers eligible for ``success``.
    Hash mismatches are blocking failures, not soft warnings.
    """

    issues: list[str] = []
    stats = _load(run / "stats.json")
    psha = str(((provenance or {}).get("input") or {}).get("sha256") or "")
    dsha = str(((profile or {}).get("dataset") or {}).get("sha256") or "")
    if psha and dsha and psha != dsha:
        issues.append(f"provenance input sha256 != profile dataset sha256 ({psha[:12]} vs {dsha[:12]})")
    expected_input_sha = psha or dsha

    if cleaning and expected_input_sha:
        csha = str(cleaning.get("input_sha256") or "")
        if csha and csha != expected_input_sha:
            issues.append(f"cleaning input_sha256 != profile/provenance input sha256 ({csha[:12]} vs {expected_input_sha[:12]})")
    if stats and expected_input_sha:
        ssha = str((stats.get("dataset") or {}).get("input_sha256") or "")
        if ssha and ssha != expected_input_sha:
            issues.append(f"stats input_sha256 != profile/provenance input sha256 ({ssha[:12]} vs {expected_input_sha[:12]})")

    input_path = _resolve_evidence_path(run, ((provenance or {}).get("input") or {}).get("path"))
    if input_path is not None and expected_input_sha:
        actual_input = sha256_file(input_path)
        if actual_input != expected_input_sha:
            issues.append(f"input file sha256 changed since profile: expected {expected_input_sha[:12]}, actual {actual_input[:12]}")

    cleaned_path = run / "cleaned.csv"
    if cleaning:
        expected_output = str(cleaning.get("output_sha256") or "")
        if expected_output:
            target = cleaned_path if cleaned_path.exists() else _resolve_evidence_path(run, cleaning.get("output_path"))
            if target is None:
                issues.append("cleaned.csv not found for the recorded cleaning_log output hash")
            else:
                actual_output = sha256_file(target)
                if actual_output != expected_output:
                    issues.append(f"cleaned.csv sha256 mismatch: expected {expected_output[:12]}, actual {actual_output[:12]}")

    if stats:
        ds = stats.get("dataset") or {}
        expected_analysis = str(ds.get("analysis_sha256") or "")
        if not expected_analysis:
            issues.append("stats.json is missing dataset.analysis_sha256")
        else:
            target = cleaned_path if cleaned_path.exists() else _resolve_evidence_path(run, ds.get("analysis_path"))
            if target is None:
                issues.append("analysis artifact referenced by stats.json was not found")
            else:
                actual_analysis = sha256_file(target)
                if actual_analysis != expected_analysis:
                    issues.append(
                        f"stats analysis_sha256 mismatch: stats used {expected_analysis[:12]}, current analysis artifact is {actual_analysis[:12]}; re-run stats (and report/qa) after cleaning"
                    )
                elif cleaned_path.exists() and target == cleaned_path.resolve():
                    shape = stats.get("shape") or {}
                    try:
                        frame, _meta = read_table(cleaned_path)
                        actual_shape = (int(len(frame)), int(frame.shape[1]))
                        expected_shape = (shape.get("n_rows"), shape.get("n_columns"))
                        if shape and actual_shape != expected_shape:
                            issues.append(f"stats shape mismatch: stats says {expected_shape}, cleaned.csv is {actual_shape}")
                    except Exception as exc:  # noqa: BLE001
                        issues.append(f"could not verify stats shape against cleaned.csv: {type(exc).__name__}: {exc}")

    status = "pass" if not issues else "fail"
    return {
        "id": "hash_consistency",
        "status": status,
        "detail": "input -> cleaning -> stats -> cleaned.csv hash chain consistent" if not issues else "; ".join(issues),
        "evidence": {"issues": issues, "stats_checked": stats is not None},
    }


def check_report(
    run_dir: str | Path,
    *,
    report_path: str | Path | None = None,
    strict: bool = False,
) -> dict[str, Any]:
    """Run all QA checks and return a structured report."""

    run = Path(run_dir)
    report = Path(report_path) if report_path is not None else run / "report.md"
    if not report.exists():
        result = {
            "schema_version": "1.0",
            "generated_at": now_iso(),
            "report": str(report),
            "passed": False,
            "strict": strict,
            "summary": {"pass": 0, "warn": 0, "fail": 1},
            "checks": [{"id": "report_exists", "status": "fail", "detail": f"report not found: {report}", "evidence": {}}],
            "warnings": ["report missing"],
            "failed": ["report_exists: report missing"],
        }
        return result
    text = report.read_text(encoding="utf-8")
    profile = _load(run / "profile.json")
    stats = _load(run / "stats.json")
    figures = _load(run / "figures.json")
    provenance = _load(run / "provenance.json")
    cleaning = _load(run / "cleaning_log.json")
    evidence_values, _sources = _build_evidence_values(run)
    checks = [
        _check_sections(text),
        _check_placeholders(text),
        _check_content_substance(text),
        _check_task_completion(text),
        _check_figures(text, run, figures),
        _check_evidence_files(run, figures),
        _check_hashes(run, profile, provenance, cleaning),
        _check_status_and_uncertainty(text, run),
        _trace_numbers(text, evidence_values),
    ]
    if not stats:
        checks.append({"id": "stats_available", "status": "fail", "detail": "stats.json is missing or unreadable", "evidence": {}})
    if strict:
        for check in checks:
            if check.get("status") == "warn":
                check["status"] = "fail"
    counts = {"pass": sum(1 for c in checks if c["status"] == "pass"), "warn": sum(1 for c in checks if c["status"] == "warn"), "fail": sum(1 for c in checks if c["status"] == "fail")}
    passed = counts["fail"] == 0
    warnings = [f"{c['id']}: {c['detail']}" for c in checks if c["status"] == "warn"]
    failed = [f"{c['id']}: {c['detail']}" for c in checks if c["status"] == "fail"]
    result = {
        "schema_version": "1.0",
        "generated_at": now_iso(),
        "report": str(report),
        "report_sha256": __import__("hashlib").sha256(text.encode("utf-8")).hexdigest(),
        "passed": passed,
        "strict": strict,
        "summary": counts,
        "checks": checks,
        "warnings": warnings,
        "failed": failed,
        "note": "pass=no blocking structural issue found; this gate does not prove scientific correctness.",
    }
    LOG.info("qa report=%s passed=%s counts=%s", report, passed, counts)
    return result


def write_qa(run_dir: str | Path, *, report_path: str | Path | None = None, strict: bool = False) -> dict[str, Any]:
    from qidi_io import write_json

    run = Path(run_dir)
    qa = check_report(run, report_path=report_path, strict=strict)
    write_json(run / "qa_report.json", qa)
    return qa


__all__ = ["REQUIRED_SECTIONS", "check_report", "task_answer_body", "write_qa"]
