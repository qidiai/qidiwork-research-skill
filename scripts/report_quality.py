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

from qidi_io import list_numeric_leaves, now_iso, read_json
from qidi_logging import get_logger

LOG = get_logger("qidi.qa")

REQUIRED_SECTIONS: dict[str, list[str]] = {
    "summary": ["摘要", "结论摘要", "执行摘要", "executive summary", "abstract", "summary"],
    "methods": ["数据与方法", "数据和方法", "方法", "data and methods", "methods", "methodology"],
    "data_quality": ["数据质量", "质量", "data quality"],
    "results": ["结果", "分析结果", "results", "findings"],
    "figures": ["图表", "图与表", "figures"],
    "evidence": ["复现证据", "可复现证据", "复现", "reproducib"],
    "limitations": ["异常与限制", "异常说明", "限制", "局限", "limitations", "anomalies"],
    "uncertainty": ["不确定性", "uncertainty"],
}
PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX)\b|待补|待填|待确认|占位符?|lorem ipsum", re.IGNORECASE)
NUM_RE = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?%?")
ISO_DATETIME_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:[+-]\d{2}:\d{2})?")
SEMVER_RE = re.compile(r"\b\d+\.\d+\.\d+\b")
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", re.MULTILINE)
IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
LINK_RE = re.compile(r"\]\(([^)]+)\)")
CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
URL_RE = re.compile(r"https?://\S+")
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
    for name in ["profile.json", "stats.json", "cleaning_log.json", "figures.json", "provenance.json"]:
        path = run / name
        payload = _load(path)
        if payload is None:
            continue
        for key, value in list_numeric_leaves(payload):
            values.append(value)
            if len(sources) < 200000:
                sources.append(f"{name}:{key}={value}")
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
    methodological_constants = {0.05, 0.95, 1.5, 30.0, 100.0, 1000.0}  # alpha, IQR multiplier, n<30 heuristic, unit bases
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
        "detail": f"checked {checked} numeric literal(s); {len(unmatched)} could not be matched to evidence values (format/rounding or prose numbers may account for some)",
        "evidence": {"checked": checked, "unmatched_count": len(unmatched), "unmatched_sample": unmatched[:25]},
    }


def _check_placeholders(text: str) -> dict[str, Any]:
    matches = []
    for match in PLACEHOLDER_RE.finditer(text):
        matches.append({"token": match.group(0), "context": text[max(0, match.start() - 40): match.end() + 40].replace("\n", " ").strip()})
    status = "pass" if not matches else "fail"
    return {"id": "placeholders", "status": status, "detail": "no placeholder tokens" if not matches else f"{len(matches)} placeholder token(s) found", "evidence": {"matches": matches[:20]}}


def _check_figures(text: str, run: Path, figures: dict[str, Any] | None) -> dict[str, Any]:
    refs = IMAGE_RE.findall(text)
    registered = {str(item.get("path")): item for item in (figures or {}).get("figures", [])}
    missing: list[str] = []
    unregistered: list[str] = []
    for ref in refs:
        if re.match(r"^[a-z]+://", ref):
            continue
        target = (run / ref).resolve()
        if not target.exists():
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
    missing_figures = [item.get("path") for item in (figures or {}).get("figures", []) if item.get("path") and not (run / str(item["path"])).exists()]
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


def _check_hashes(run: Path, profile: dict[str, Any] | None, provenance: dict[str, Any] | None, cleaning: dict[str, Any] | None) -> dict[str, Any]:
    issues: list[str] = []
    if profile and provenance:
        psha = str((provenance.get("input") or {}).get("sha256") or "")
        dsha = str((profile.get("dataset") or {}).get("sha256") or "")
        if psha and dsha and psha != dsha:
            issues.append(f"provenance input sha256 != profile dataset sha256 ({psha[:12]} vs {dsha[:12]})")
    if cleaning:
        out = cleaning.get("output_path")
        expected = cleaning.get("output_sha256")
        if out and expected:
            path = Path(out)
            if path.exists():
                from qidi_io import sha256_file

                actual = sha256_file(path)
                if actual != expected:
                    issues.append(f"cleaned.csv sha256 mismatch: expected {expected[:12]}, actual {actual[:12]}")
            elif (run / "cleaned.csv").exists():
                from qidi_io import sha256_file

                actual = sha256_file(run / "cleaned.csv")
                if actual != expected:
                    issues.append(f"cleaned.csv sha256 mismatch: expected {expected[:12]}, actual {actual[:12]}")
    return {"id": "hash_consistency", "status": "pass" if not issues else "warn", "detail": "input/output hashes consistent" if not issues else "; ".join(issues), "evidence": {"issues": issues}}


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
        _check_figures(text, run, figures),
        _check_evidence_files(run, figures),
        _check_hashes(run, profile, provenance, cleaning),
        _check_status_and_uncertainty(text, run),
        _trace_numbers(text, evidence_values),
    ]
    if not stats:
        checks.append({"id": "stats_available", "status": "fail", "detail": "stats.json is missing or unreadable", "evidence": {}})
    counts = {"pass": sum(1 for c in checks if c["status"] == "pass"), "warn": sum(1 for c in checks if c["status"] == "warn"), "fail": sum(1 for c in checks if c["status"] == "fail")}
    if strict:
        counts["fail"] += counts["warn"]
        counts["warn"] = 0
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


__all__ = ["REQUIRED_SECTIONS", "check_report", "write_qa"]
