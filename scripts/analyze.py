#!/usr/bin/env python3
"""Command line entry point for the QidiWork Research Analysis Skill.

Examples (from the repository root)::

    python scripts/analyze.py pipeline --id iris_demo --input examples/data/iris.csv \
        --out examples/runs/iris_demo --target species
    python scripts/analyze.py profile --id concrete_demo --input examples/data/concrete.csv \
        --out examples/runs/concrete_demo
    python scripts/analyze.py stats --run-dir examples/runs/concrete_demo --target compressive_strength
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

# Allow running as `python scripts/analyze.py` from any working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd

from clean_data import CleaningError, clean_file
from eda_stats import analyze_stats_dataframe, stats_file
from evidence_bundle import write_audit_trail, write_code_snapshot, write_reproduce_notes, write_source_snapshot
from experience_bank import suggest_for_profile
from input_discovery import InputDiscoveryError, discover_inputs, format_discovery
from make_figures import make_figures
from profile_data import profile_dataframe, profile_file, profile_markdown
from qidi_io import get_versions, now_iso, read_json, read_table, sha256_file, write_json
from qidi_logging import configure_logging, get_logger, get_trace_id, log_environment, new_trace_id
from report_builder import build_report
from report_quality import task_answer_body, write_qa
from task_brief import build_task_brief, format_task_brief, write_task_brief
from verify_run import verify_run

VERSION = "0.10.0"
LOG = get_logger("qidi.analyze")

APP_OUTPUT = Path("/app/output")
APP_WORK = Path("/app/work")


# ---------------------------------------------------------------------------
# helpers


def _ensure_dir(path: str | Path) -> Path:
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _merge_missing(target: dict[str, Any], source: dict[str, Any]) -> None:
    """Preserve Agent-added fields from an existing result without overriding computed values."""

    for key, value in source.items():
        if key not in target:
            target[key] = value
        elif isinstance(target[key], dict) and isinstance(value, dict):
            _merge_missing(target[key], value)


def _deep_update(target: dict[str, Any], incoming: dict[str, Any]) -> None:
    for key, value in incoming.items():
        if isinstance(target.get(key), dict) and isinstance(value, dict):
            _deep_update(target[key], value)
        else:
            target[key] = value


def _resolve_pointer(pointer: str, roots: dict[str, Any]) -> Any:
    """Resolve a ``$.root.path[0]`` pointer in extra-result bindings."""

    parts = [part for part in re.split(r"\.|\[|\]", pointer[2:]) if part]
    if not parts or parts[0] not in roots:
        raise ValueError(f"unresolved extra-result reference {pointer!r}; roots={sorted(roots)}")
    current = roots[parts[0]]
    for part in parts[1:]:
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            raise ValueError(f"unresolved extra-result reference {pointer!r} at {part!r}")
    return current


def _column_value(item: Any, key: str) -> Any:
    """Read a column from a mapped row, allowing dotted nested paths."""

    if not isinstance(item, dict):
        raise ValueError(f"$map row must be an object when columns are used; got {type(item).__name__}")
    if key in item:
        return item[key]
    current: Any = item
    for part in key.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            raise ValueError(f"$map column {key!r} not found in row keys {sorted(item)}")
    return current


def _resolve_refs(value: Any, roots: dict[str, Any]) -> Any:
    """Resolve ``$.root.path`` references and ``$map`` row projections."""

    if isinstance(value, str) and value.startswith("$."):
        return _resolve_pointer(value, roots)
    if isinstance(value, dict) and "$map" in value:
        pointer = value.get("$map")
        if not isinstance(pointer, str) or not pointer.startswith("$."):
            raise ValueError(f"$map requires a $. pointer, got {pointer!r}")
        source = _resolve_pointer(pointer, roots)
        if not isinstance(source, list):
            raise ValueError(f"$map source {pointer!r} is not a list")
        columns = value.get("columns")
        if columns is None:
            return [_resolve_refs(item, roots) for item in source]
        if not isinstance(columns, dict) or not columns:
            raise ValueError("$map columns must be a non-empty object")
        return [{str(out_key): _column_value(item, str(src_key)) for out_key, src_key in columns.items()} for item in source]
    if isinstance(value, dict):
        return {key: _resolve_refs(child, roots) for key, child in value.items()}
    if isinstance(value, list):
        return [_resolve_refs(child, roots) for child in value]
    return value


def _parse_contrast_args(values: list[str] | None) -> list[tuple[str, str]] | None:
    """Parse repeatable ``LEFT:RIGHT`` directional contrast arguments."""

    if not values:
        return None
    contrasts: list[tuple[str, str]] = []
    for item in values:
        raw = str(item)
        if ":" not in raw:
            raise ValueError(f"--contrast must be LEFT:RIGHT, got {raw!r}")
        left, right = raw.split(":", 1)
        left, right = left.strip(), right.strip()
        if not left or not right:
            raise ValueError(f"--contrast must name both groups, got {raw!r}")
        contrasts.append((left, right))
    return contrasts


def _default_out_dir(dataset_id: str) -> Path:
    """Prefer the platform result directory, then work dir, then local runs/."""

    if APP_OUTPUT.is_dir():
        return APP_OUTPUT
    if APP_WORK.is_dir():
        return APP_WORK / dataset_id
    return Path.cwd() / "runs" / dataset_id


def _discovery_for_provenance(discovery: dict[str, Any] | None) -> dict[str, Any] | None:
    if not discovery:
        return None
    keys = (
        "input_root",
        "task_file",
        "case_file",
        "case_id",
        "selection",
        "table_selection",
        "tables",
        "materials",
        "output_contract",
    )
    result = {key: discovery.get(key) for key in keys if key in discovery}

    def _portable(path_value: Any) -> Any:
        if not isinstance(path_value, str) or not path_value:
            return path_value
        try:
            return Path(path_value).resolve().relative_to(Path.cwd().resolve()).as_posix()
        except (OSError, ValueError):
            return path_value

    for key in ("input_root", "task_file", "case_file"):
        if key in result:
            result[key] = _portable(result[key])
    return result


def _resolve_run_context(args: argparse.Namespace) -> dict[str, Any]:
    """Resolve input file/id/table/out with explicit flags taking precedence."""

    discovery = discover_inputs(
        explicit_input=getattr(args, "input", None),
        input_dir=getattr(args, "input_dir", None),
        explicit_table=getattr(args, "table", None),
        has_sql=bool(getattr(args, "sql", None)),
    )
    data_file = discovery.get("data_file")
    if not data_file:
        raise InputDiscoveryError("未能解析到输入数据文件")
    raw_id = getattr(args, "id", None) or discovery.get("case_id") or Path(str(data_file)).stem
    dataset_id = str(raw_id).strip() or Path(str(data_file)).stem
    out_arg = getattr(args, "out", None)
    out = str(out_arg) if out_arg else str(_default_out_dir(dataset_id))
    table = getattr(args, "table", None) or discovery.get("table")
    explicit_arg = getattr(args, "input", None)
    if explicit_arg and str(explicit_arg).strip().lower() != "auto" and Path(str(explicit_arg)).is_file():
        # Preserve a user-supplied relative input path so locally generated
        # reports and cleaning logs stay portable rather than embedding cwd.
        data_file = str(explicit_arg)
    LOG.info(
        "run context resolved input=%s dataset_id=%s out=%s table=%s selection=%s",
        data_file,
        dataset_id,
        out,
        table,
        discovery.get("selection"),
    )
    return {
        "discovery": discovery,
        "data_file": str(data_file),
        "dataset_id": dataset_id,
        "out": out,
        "table": table,
    }


def _prov_path(run_dir: Path) -> Path:
    return run_dir / "provenance.json"


def _load_prov(run_dir: Path) -> dict[str, Any] | None:
    path = _prov_path(run_dir)
    if not path.exists():
        return None
    payload = read_json(path)
    return payload if isinstance(payload, dict) else None


def _save_prov(run_dir: Path, prov: dict[str, Any]) -> None:
    write_json(_prov_path(run_dir), prov)


def _stage(prov: dict[str, Any], name: str, *, extra: dict[str, Any] | None = None) -> None:
    entry = {"stage": name, "at": now_iso(), "trace_id": get_trace_id()}
    if extra:
        entry.update(extra)
    prov.setdefault("stages", []).append(entry)
    prov["updated_at"] = now_iso()


def _input_from_meta(meta: dict[str, Any]) -> dict[str, Any]:
    keys = ["path", "file_name", "format", "table", "sql", "tables", "table_row_counts", "sha256", "size_bytes", "n_rows", "n_columns", "columns"]
    return {k: meta.get(k) for k in keys if k in meta}


def _input_from_profile(profile: dict[str, Any]) -> dict[str, Any]:
    ds = profile.get("dataset", {})
    return {
        "path": ds.get("path"),
        "format": ds.get("format"),
        "table": ds.get("table"),
        "sql": ds.get("sql"),
        "tables": ds.get("tables"),
        "table_row_counts": ds.get("table_row_counts"),
        "sha256": ds.get("sha256"),
        "size_bytes": ds.get("size_bytes"),
        "n_rows": ds.get("n_rows"),
        "n_columns": ds.get("n_columns"),
        "columns": [c["name"] for c in profile.get("columns", [])],
    }


def _read_provenance_or_error(run_dir: Path) -> dict[str, Any]:
    prov = _load_prov(run_dir)
    if prov is None:
        raise FileNotFoundError(f"provenance.json not found in {run_dir}; run `profile` first")
    return prov


def _analysis_frame(run_dir: Path, prov: dict[str, Any]) -> tuple[pd.DataFrame, str, str]:
    """Return (frame, analysis_path, input_sha256) preferring cleaned.csv."""

    cleaned = run_dir / "cleaned.csv"
    if cleaned.exists():
        frame, _meta = read_table(cleaned)
        return frame, str(cleaned), str((prov.get("input") or {}).get("sha256") or "")
    input_info = prov.get("input") or {}
    path = input_info.get("path")
    if not path:
        raise FileNotFoundError("provenance has no input path; rerun profile with --input")
    frame, _meta = read_table(path, table=input_info.get("table"), sql=input_info.get("sql"))
    return frame, str(path), str(input_info.get("sha256") or "")


def _auto_stats_choices(run_dir: Path, frame: pd.DataFrame, target: str | None, group: str | None) -> tuple[str | None, str | None]:
    """Use profile candidate hints only when the caller did not specify them."""

    profile_path = run_dir / "profile.json"
    profile = read_json(profile_path) if profile_path.exists() else {}
    if target is None:
        candidates = [c for c in profile.get("candidate_targets", []) if c in frame.columns]
        if candidates:
            target = candidates[0]
            LOG.info("auto-selected target=%s from profile hint", target)
    if group is None:
        categorical_target = False
        if target is not None and target in frame.columns:
            series = frame[target]
            categorical_target = not pd.api.types.is_numeric_dtype(series)
            # Integer-coded labels such as wine_class (1/2/3) are categorical in
            # meaning even though the CSV reader inferred an integer dtype.
            if pd.api.types.is_integer_dtype(series) and int(series.nunique()) <= 12:
                lowered = target.lower()
                if any(hint in lowered for hint in ("class", "label", "group", "category", "type", "code", "status", "stage", "outcome")):
                    categorical_target = True
        if categorical_target:
            group = target
            LOG.info("target=%s is categorical; using it as group", target)
        else:
            candidates = [c for c in profile.get("candidate_groups", []) if c in frame.columns and c != target]
            if candidates:
                group = candidates[0]
                LOG.info("auto-selected group=%s from profile hint", group)
    return target, group


# ---------------------------------------------------------------------------
# stage functions


def do_profile(
    run_dir: str | Path,
    *,
    dataset_id: str,
    input_path: str | Path,
    table: str | None = None,
    sql: str | None = None,
    citation: str | None = None,
    trace_id: str | None = None,
    discovery: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out = _ensure_dir(run_dir)
    started = time.perf_counter()
    frame, meta = read_table(input_path, table=table, sql=sql)
    profile = profile_dataframe(frame, meta, dataset_id=dataset_id)
    hints = suggest_for_profile(profile)
    profile["experience_hints"] = hints
    profile["dataset"]["snapshot"] = write_source_snapshot(frame, out)
    brief = write_task_brief(out, discovery=discovery, case_id=str(profile["dataset"].get("id") or dataset_id))
    profile["dataset"]["task_brief"] = {
        "path": "task_brief.json",
        "task_found": brief.get("task_found"),
        "questions": len(brief.get("questions") or []),
        "output_contract_required_fields": brief.get("output_contract_required_fields") or [],
    }
    write_json(out / "profile.json", profile)
    (out / "profile.md").write_text(profile_markdown(profile), encoding="utf-8")
    prov = {
        "schema_version": "1.0",
        "dataset_id": dataset_id,
        "trace_id": trace_id or get_trace_id(),
        "started_at": now_iso(),
        "updated_at": now_iso(),
        "commands": [{"command": " ".join(sys.argv), "at": now_iso(), "trace_id": trace_id or get_trace_id()}],
        "stages": [{"stage": "profile", "at": now_iso(), "trace_id": get_trace_id()}],
        "versions": get_versions(),
        "input": _input_from_meta(meta),
        "parameters": {"dataset_id": dataset_id},
        "clean_config": None,
        "citation": citation,
        "discovery": _discovery_for_provenance(discovery),
        "task_brief": {"path": "task_brief.json", "task_found": brief.get("task_found"), "questions": len(brief.get("questions") or [])},
    }
    _save_prov(out, prov)
    LOG.info("profile stage done dir=%s elapsed_s=%.3f hints=%d", out, time.perf_counter() - started, len(hints))
    return profile


def do_clean(run_dir: str | Path, *, config_path: str | Path | None = None) -> dict[str, Any]:
    out = _ensure_dir(run_dir)
    prov = _read_provenance_or_error(out)
    input_info = prov.get("input") or {}
    if not input_info.get("path"):
        raise FileNotFoundError("provenance has no input path")
    started = time.perf_counter()
    _clean, log = clean_file(
        input_info["path"],
        dataset_id=str(prov.get("dataset_id") or out.name),
        out_dir=out,
        config_path=config_path,
        table=input_info.get("table"),
        sql=input_info.get("sql"),
    )
    prov["clean_config"] = {
        "path": str(config_path) if config_path else None,
        "sha256": sha256_file(config_path) if config_path and Path(config_path).exists() else None,
        "steps_executed": log["summary"]["steps_executed"],
    }
    prov.setdefault("parameters", {})["cleaning"] = {
        "steps_executed": log["summary"]["steps_executed"],
        "rows_removed": log["summary"]["rows_removed"],
        "original_rows": log["summary"]["original_rows"],
        "final_rows": log["summary"]["final_rows"],
    }
    prov.setdefault("commands", []).append({"command": " ".join(sys.argv), "at": now_iso(), "trace_id": get_trace_id()})
    _stage(prov, "clean", extra={"steps": log["summary"]["steps_executed"]})
    _save_prov(out, prov)
    LOG.info("clean stage done dir=%s elapsed_s=%.3f", out, time.perf_counter() - started)
    return log


def do_stats(
    run_dir: str | Path,
    *,
    target: str | None = None,
    group: str | None = None,
    alpha: float = 0.05,
    contrasts: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    out = _ensure_dir(run_dir)
    prov = _read_provenance_or_error(out)
    started = time.perf_counter()
    frame, analysis_path, input_sha = _analysis_frame(out, prov)
    target, group = _auto_stats_choices(out, frame, target, group)
    source = {
        "input_sha256": input_sha,
        "analysis_path": analysis_path,
        "analysis_sha256": sha256_file(analysis_path),
    }
    stats = stats_file(
        frame,
        dataset_id=str(prov.get("dataset_id") or out.name),
        out_dir=str(out),
        target=target,
        group=group,
        alpha=alpha,
        source=source,
        contrasts=contrasts,
    )
    prov.setdefault("parameters", {}).update(
        {"target": target, "group": group, "alpha": alpha, "contrasts": [[left, right] for left, right in (contrasts or [])]}
    )
    prov.setdefault("commands", []).append({"command": " ".join(sys.argv), "at": now_iso(), "trace_id": get_trace_id()})
    _stage(prov, "stats", extra={"target": target, "group": group, "alpha": alpha})
    _save_prov(out, prov)
    LOG.info("stats stage done dir=%s elapsed_s=%.3f target=%s group=%s", out, time.perf_counter() - started, target, group)
    return stats


def do_figures(
    run_dir: str | Path,
    *,
    target: str | None = None,
    group: str | None = None,
) -> dict[str, Any]:
    out = _ensure_dir(run_dir)
    prov = _read_provenance_or_error(out)
    started = time.perf_counter()
    frame, analysis_path, input_sha = _analysis_frame(out, prov)
    params = prov.get("parameters") or {}
    target = target if target is not None else params.get("target")
    group = group if group is not None else params.get("group")
    registry = make_figures(
        frame,
        dataset_id=str(prov.get("dataset_id") or out.name),
        out_dir=out,
        target=target,
        group=group,
        source_sha256=sha256_file(analysis_path),
    )
    prov.setdefault("parameters", {}).update({"figures_target": target, "figures_group": group})
    prov.setdefault("commands", []).append({"command": " ".join(sys.argv), "at": now_iso(), "trace_id": get_trace_id()})
    _stage(prov, "figures", extra={"count": len(registry.get("figures", []))})
    _save_prov(out, prov)
    LOG.info("figures stage done dir=%s elapsed_s=%.3f count=%d", out, time.perf_counter() - started, len(registry.get("figures", [])))
    return registry


def do_report(
    run_dir: str | Path,
    *,
    language: str = "zh",
    title: str | None = None,
    citation: str | None = None,
    task_goal: str | None = None,
    report_name: str = "report.md",
) -> str:
    out = _ensure_dir(run_dir)
    prov = _read_provenance_or_error(out)
    started = time.perf_counter()
    citation = citation if citation is not None else prov.get("citation")
    text = build_report(
        out,
        dataset_id=str(prov.get("dataset_id") or out.name),
        language=language,
        title=title,
        citation=citation,
        task_goal=task_goal,
        report_name=report_name,
    )
    prov.setdefault("parameters", {}).update({"language": language, "report_name": report_name, "task_goal": task_goal})
    prov.setdefault("commands", []).append({"command": " ".join(sys.argv), "at": now_iso(), "trace_id": get_trace_id()})
    _stage(prov, "report", extra={"report": report_name, "chars": len(text)})
    _save_prov(out, prov)
    LOG.info("report stage done dir=%s elapsed_s=%.3f chars=%d", out, time.perf_counter() - started, len(text))
    return text


def do_qa(run_dir: str | Path, *, report_path: str | Path | None = None, strict: bool = False) -> dict[str, Any]:
    out = _ensure_dir(run_dir)
    prov = _read_provenance_or_error(out)
    started = time.perf_counter()
    if report_path is None:
        report_path = out / str((prov.get("parameters") or {}).get("report_name") or "report.md")
    qa = write_qa(out, report_path=report_path, strict=strict)
    prov.setdefault("commands", []).append({"command": " ".join(sys.argv), "at": now_iso(), "trace_id": get_trace_id()})
    _stage(prov, "qa", extra={"passed": qa.get("passed"), "summary": qa.get("summary")})
    _save_prov(out, prov)
    LOG.info("qa stage done dir=%s elapsed_s=%.3f passed=%s counts=%s", out, time.perf_counter() - started, qa.get("passed"), qa.get("summary"))
    return qa


def do_verify(run_dir: str | Path) -> dict[str, Any]:
    """Independently replay and verify a run, writing verification_report.*."""

    out = _ensure_dir(run_dir)
    prov = _read_provenance_or_error(out)
    started = time.perf_counter()
    report = verify_run(out)
    prov.setdefault("commands", []).append({"command": " ".join(sys.argv), "at": now_iso(), "trace_id": get_trace_id()})
    _stage(prov, "verify", extra={"passed": report.get("passed"), "summary": report.get("summary"), "failed": len(report.get("failed", []))})
    _save_prov(out, prov)
    LOG.info(
        "verify stage done dir=%s elapsed_s=%.3f passed=%s summary=%s",
        out,
        time.perf_counter() - started,
        report.get("passed"),
        report.get("summary"),
    )
    return report


def _artifact_evidence(run_dir: Path, *, report_name: str = "report.md") -> dict[str, dict[str, Any]]:
    roles = {
        "profile.md": "human-readable data profile",
        "profile.json": "machine-readable data profile",
        "source_snapshot.csv": "raw input rows with 1-based _source_row (parsed values; raw file hash is authoritative)",
        "task_brief.json": "mechanical extract of task.md questions/requirements and contract fields",
        "task_brief.md": "human-readable task brief",
        "cleaning_log.json": "cleaning rules and step-by-step changes",
        "cleaned.csv": "cleaned analysis table",
        "row_audit.csv": "source row -> analysis row audit (kept/removed and reason)",
        "stats.json": "descriptive statistics, tests and correlations",
        "correlation_pearson.csv": "Pearson correlation matrix",
        "correlation_spearman.csv": "Spearman correlation matrix",
        "figures.json": "figure registry",
        "qa_report.json": "report quality checks",
        "verification_report.json": "independent verification checks",
        "verification_report.md": "human-readable verification report",
        "audit_trail.md": "commands, stages, cleaning, QA and verification index",
        "reproduce.md": "reproduction and verification instructions",
        "code/manifest.json": "runtime code snapshot manifest",
        "provenance.json": "commands, versions, input/output hashes",
        "result.json": "machine-readable result envelope",
    }
    if report_name != "report.md":
        roles[report_name] = "report"
    else:
        roles["report.md"] = "report"
    artifacts: dict[str, dict[str, Any]] = {}
    for name, role in roles.items():
        path = run_dir / name
        if path.exists():
            artifacts[name] = {"path": name, "role": role, "sha256": sha256_file(path), "bytes": path.stat().st_size}
    fig_registry_path = run_dir / "figures.json"
    if fig_registry_path.exists():
        try:
            registry = read_json(fig_registry_path)
            for item in registry.get("figures", []):
                rel = str(item.get("path") or "")
                if not rel:
                    continue
                path = (run_dir / rel).resolve()
                try:
                    path.relative_to(run_dir.resolve())
                    inside_run = True
                except (OSError, ValueError):
                    inside_run = False
                if inside_run and path.exists():
                    artifacts[rel] = {"path": rel, "role": f"figure ({item.get('type')})", "sha256": sha256_file(path), "bytes": path.stat().st_size}
                points_rel = str(item.get("point_data") or "")
                if points_rel:
                    points_path = (run_dir / points_rel).resolve()
                    try:
                        points_path.relative_to(run_dir.resolve())
                        points_inside = True
                    except (OSError, ValueError):
                        points_inside = False
                    if points_inside and points_path.exists():
                        artifacts[points_rel] = {"path": points_rel, "role": "figure point-data audit", "sha256": sha256_file(points_path), "bytes": points_path.stat().st_size}
        except Exception as exc:  # noqa: BLE001
            LOG.warning("could not register figure artifacts: %s", exc)
    return artifacts


def do_assemble(
    run_dir: str | Path,
    *,
    status: str | None = None,
    note: str | None = None,
    case_id: str | None = None,
    result_name: str = "result.json",
    report_name: str | None = None,
    strict: bool = False,
    extra_result: str | Path | None = None,
) -> dict[str, Any]:
    """Assemble result.json from the evidence artifacts."""

    out = _ensure_dir(run_dir)
    prov = _read_provenance_or_error(out)
    profile = read_json(out / "profile.json") if (out / "profile.json").exists() else None
    stats = read_json(out / "stats.json") if (out / "stats.json").exists() else None
    cleaning = read_json(out / "cleaning_log.json") if (out / "cleaning_log.json").exists() else None
    params = prov.get("parameters") or {}
    resolved_report_name = report_name or str(params.get("report_name") or "report.md")
    report_path = out / resolved_report_name
    has_report = report_path.exists()

    # Re-run QA against the current report instead of trusting a potentially
    # stale qa_report.json. Missing QA files are never treated as passing.
    qa = write_qa(out, report_path=report_path, strict=False) if has_report else None

    if status is None:
        if profile and stats and has_report and qa and qa.get("passed"):
            status = "success"
        elif profile:
            status = "partial"
        else:
            status = "failed"
    if status not in {"success", "partial", "failed"}:
        raise ValueError("status must be success, partial or failed")

    if status == "success":
        # A final successful delivery must pass strict QA: draft markers,
        # unresolved numeric-traceability warnings and missing evidence all
        # block the gate. This also re-checks the report after any edits.
        if not has_report:
            status = "partial"
            note = ((note + " ") if note else "") + f"Final QA failed: {resolved_report_name} is missing."
        else:
            qa = write_qa(out, report_path=report_path, strict=True)
            if not qa.get("passed"):
                failed = "; ".join(str(item) for item in qa.get("failed", [])[:4])
                LOG.warning("requested status=success but strict QA failed; downgrading to partial: %s", failed)
                status = "partial"
                note = ((note + " ") if note else "") + f"Final QA (strict) failed: {failed}"
    elif strict and has_report:
        qa = write_qa(out, report_path=report_path, strict=True)

    # Independent replay: re-read the raw input, replay cleaning, recompute the
    # statistics and check every plotted scatter point. A final success must
    # pass both strict QA and this verifier.
    verification: dict[str, Any] | None = None
    if profile and stats and has_report and (out / "cleaned.csv").exists():
        try:
            verification = do_verify(out)
        except Exception as exc:  # noqa: BLE001
            LOG.exception("independent verification crashed")
            verification = {
                "passed": False,
                "summary": {},
                "checks": [],
                "failed": [f"verify crashed: {type(exc).__name__}: {exc}"],
            }
        if status == "success" and not verification.get("passed"):
            failed_verification = "; ".join(str(item) for item in verification.get("failed", [])[:4])
            LOG.warning("requested status=success but independent verification failed; downgrading to partial: %s", failed_verification)
            status = "partial"
            note = ((note + " ") if note else "") + f"Independent verification failed: {failed_verification}"
    elif status == "success":
        status = "partial"
        note = ((note + " ") if note else "") + "Independent verification skipped: profile, stats, cleaned.csv or report is missing."

    # do_verify writes its stage and command to disk. Reload so the final
    # assemble stage and audit trail do not overwrite that history.
    if verification is not None and (out / "provenance.json").exists():
        prov = _read_provenance_or_error(out)

    task_answer_record: dict[str, Any] = {"status": "missing", "source": resolved_report_name if has_report else None, "text": None}
    if has_report:
        try:
            report_text_now = report_path.read_text(encoding="utf-8")
            answer_body = task_answer_body(report_text_now)
            if answer_body:
                answer_check = next((check for check in (qa or {}).get("checks", []) if check.get("id") == "task_completion"), None)
                task_answer_record = {
                    "status": "final" if answer_check and answer_check.get("status") == "pass" else "draft",
                    "source": resolved_report_name,
                    "text": answer_body[:12000] + ("…" if len(answer_body) > 12000 else ""),
                }
        except Exception as exc:  # noqa: BLE001
            LOG.warning("could not extract task answers from report: %s", exc)

    source: dict[str, Any] = {"input": dict(prov.get("input") or {})}
    if prov.get("citation"):
        source["citation"] = prov.get("citation")
    input_info = prov.get("input") or {}
    raw_n_rows = (profile or {}).get("dataset", {}).get("n_rows", input_info.get("n_rows"))
    raw_n_columns = (profile or {}).get("dataset", {}).get("n_columns", input_info.get("n_columns"))
    analysis_shape = (stats or {}).get("shape") or {}
    n_rows = analysis_shape.get("n_rows", raw_n_rows)
    n_columns = analysis_shape.get("n_columns", raw_n_columns)
    headline: dict[str, Any] = {}
    if profile:
        headline["missing_cells"] = int(sum(c.get("missing", 0) for c in profile.get("columns", [])))
        headline["duplicate_rows"] = profile.get("duplicates", {}).get("duplicate_rows", 0)
        headline["numeric_columns"] = int(profile.get("column_kind_counts", {}).get("numeric", 0))
    if cleaning:
        headline["cleaning_steps"] = cleaning.get("summary", {}).get("steps_executed", 0)
        headline["rows_removed_by_cleaning"] = cleaning.get("summary", {}).get("rows_removed", 0)
    if stats:
        tests = [t for t in stats.get("group_tests", []) if not t.get("skipped")]
        headline["group_tests_performed"] = len(tests)
        headline["significant_after_fdr"] = [
            {"column": t.get("column"), "group": t.get("group_column"), "test": t.get("test"), "p_fdr": t.get("p_value_fdr"), "effect_size": t.get("effect_size")}
            for t in tests if t.get("significant_after_fdr")
        ]
        headline["top_correlations"] = (stats.get("correlations", {}).get("top_pairs") or [])[:5]
        headline["target"] = (stats.get("parameters") or {}).get("target")
        headline["group"] = (stats.get("parameters") or {}).get("group")
        if stats.get("contrasts"):
            headline["contrasts"] = [
                {key: item.get(key) for key in ("column", "left", "right", "difference", "ci95", "p_value", "p_value_fdr", "effect_size", "effect_size_name")}
                for item in stats["contrasts"]
            ]
        if stats.get("correlations", {}).get("target_correlations"):
            headline["top_target_correlations"] = stats["correlations"]["target_correlations"][:5]

    change_records = []
    if cleaning:
        for step in cleaning.get("steps", []):
            change_records.append(
                {
                    "step": step.get("step"),
                    "op": step.get("op"),
                    "params": step.get("params"),
                    "rows_before": step.get("rows_before"),
                    "rows_after": step.get("rows_after"),
                    "cells_changed": step.get("cells_changed"),
                    "columns_affected": step.get("columns_affected", []),
                    "detail": step.get("detail", {}),
                }
            )

    exceptions: list[str] = []
    if cleaning and cleaning.get("summary", {}).get("steps_executed", 0) == 0:
        exceptions.append("No cleaning rules were applied; cleaned.csv is a copy of the input.")
    if status == "partial":
        exceptions.append(note or "Generic EDA artifacts produced; task-specific analysis/interpretation has not been verified.")
    if qa and not qa.get("passed"):
        exceptions.extend(qa.get("failed", []))
    if verification and not verification.get("passed"):
        exceptions.extend(f"verification: {item}" for item in verification.get("failed", [])[:10])
    if status == "failed":
        exceptions.append(note or "Analysis failed before a complete result was produced.")

    assumptions = list((stats or {}).get("assumptions", []))
    warnings = list((stats or {}).get("warnings", [])) + list((profile or {}).get("warnings", []))
    uncertainty = {
        "level": "exploratory",
        "assumptions": assumptions,
        "warnings": warnings,
        "note": "Group tests and correlations are exploratory; no causal claim is made. Task-specific uncertainty must be added by the Agent.",
    }

    extensions: dict[str, Any] = {
        "experience_hints": [
            {"record_id": h.get("record_id"), "tier": h.get("tier"), "text": h.get("text"), "disclaimer": h.get("disclaimer")}
            for h in (profile or {}).get("experience_hints", [])
        ],
        "hypothesis_evaluator": "not_run_by_pipeline",
        "trajectory_compressor": "not_run_by_pipeline",
        "note": "These extensions are optional planning aids; they are not evidence about the data.",
    }
    result: dict[str, Any] = {
        "schema_version": "1.0",
        "case_id": case_id or str(prov.get("dataset_id") or out.name),
        "generated_at": now_iso(),
        "status": status,
        "source": source,
        "summary": {
            "n_rows": n_rows,
            "n_columns": n_columns,
            "raw_n_rows": raw_n_rows,
            "raw_n_columns": raw_n_columns,
            "language": params.get("language", "zh"),
            "report": resolved_report_name if has_report else None,
            "qa_passed": bool(qa.get("passed")) if qa else False,
            "verification_passed": bool(verification.get("passed")) if verification else False,
            "note": note,
        },
        "results": {
            "analysis_type": "exploratory_data_analysis",
            "parameters": {"target": params.get("target"), "group": params.get("group"), "alpha": params.get("alpha")},
            "headline": headline,
            "statistics_ref": "stats.json" if stats else None,
            "report_ref": resolved_report_name if has_report else None,
            "task_answers": task_answer_record,
        },
        "evidence": {},
        "uncertainty": uncertainty,
        "exceptions": exceptions,
        "change_records": change_records,
        "qa": {"passed": bool(qa.get("passed")) if qa else False, "summary": (qa or {}).get("summary"), "warnings": (qa or {}).get("warnings", []), "failed": (qa or {}).get("failed", [])},
        "verification": {
            "passed": bool(verification.get("passed")) if verification else False,
            "summary": (verification or {}).get("summary") or {},
            "failed": (verification or {}).get("failed", []),
            "report": "verification_report.json" if verification else None,
        },
        "extensions": extensions,
        "trace_id": prov.get("trace_id"),
    }

    # Preserve explicitly required output_contract top-level fields that the
    # Agent added to an existing result.json. The built-in envelope is rebuilt
    # on every assemble, so without this a re-run would drop those fields.
    contract = ((prov.get("discovery") or {}).get("output_contract") or {})
    required_contract_fields = list(
        dict.fromkeys(
            [
                str(field)
                for field in (
                    contract.get("required_fields")
                    or contract.get("fields")
                    or contract.get("field_names")
                    or []
                )
            ]
        )
    )
    existing_result = read_json(out / result_name) if (out / result_name).exists() else {}
    if isinstance(existing_result, dict):
        # Preserve all Agent-added fields, not only the ones this parser knew
        # about. Computed built-in values win on conflicting paths.
        _merge_missing(result, existing_result)
    if extra_result is not None:
        extra_path = Path(extra_result)
        if not extra_path.is_file():
            raise FileNotFoundError(f"extra-result file not found: {extra_path}")
        extra_payload = read_json(extra_path)
        if not isinstance(extra_payload, dict):
            raise ValueError("extra-result must be a JSON object")
        protected = sorted({"status", "qa", "verification", "evidence", "trace_id"} & set(extra_payload))
        if protected:
            raise ValueError(f"extra-result may not override protected fields: {protected}")
        resolved_extra = _resolve_refs(
            extra_payload,
            {"result": result, "stats": stats, "profile": profile, "cleaning": cleaning, "provenance": prov},
        )
        _deep_update(result, resolved_extra)
    missing_contract = [field for field in required_contract_fields if field not in result]
    if status == "success" and missing_contract:
        status = "partial"
        closure_note = "Output contract required fields missing: " + ", ".join(missing_contract)
        note = ((note + " ") if note else "") + closure_note
        result["status"] = "partial"
        result["summary"]["note"] = note
        result["exceptions"].append(closure_note)

    # Record the final assemble status before writing the evidence bundle so
    # provenance, audit trail and the result describe the same final state.
    _stage(prov, "assemble", extra={"status": status, "result": result_name})
    _save_prov(out, prov)

    # Reproducibility bundle: raw snapshot is written during profile; here we
    # add the runtime code snapshot, replay instructions and readable audit
    # trail. These satisfy the task contract's "raw snapshot, rules, logs,
    # code and versions" evidence requirement.
    code_info: dict[str, Any] | None = None
    try:
        code_info = write_code_snapshot(
            out,
            scripts_dir=Path(__file__).resolve().parent,
            version=VERSION,
            cleaning=cleaning,
            provenance=prov,
            result_status=status,
        )
        write_reproduce_notes(out, version=VERSION, cleaning=cleaning, provenance=prov, result_status=status)
        write_audit_trail(
            out,
            version=VERSION,
            profile=profile,
            cleaning=cleaning,
            stats=stats,
            qa=qa,
            verification=verification,
            provenance=prov,
            result_status=status,
            code_info=code_info,
        )
    except Exception as exc:  # noqa: BLE001
        bundle_error = f"Reproducibility bundle failed: {type(exc).__name__}: {exc}"
        LOG.exception("could not write reproducibility evidence bundle")
        result["exceptions"].append(bundle_error)
        if status == "success":
            status = "partial"
            note = ((note + " ") if note else "") + bundle_error
            result["status"] = "partial"
            result["summary"]["note"] = note
        if prov.get("stages"):
            prov["stages"][-1]["status"] = status
            _save_prov(out, prov)

    artifacts = _artifact_evidence(out, report_name=resolved_report_name)
    # Result file is not hashed inside itself; drop it from the evidence map.
    artifacts.pop(result_name, None)
    result["evidence"] = {
        "artifacts": artifacts,
        "provenance": "provenance.json",
        "cleaning_log": "cleaning_log.json" if cleaning else None,
        "report": resolved_report_name if has_report else None,
        "qa_report": "qa_report.json" if qa else None,
        "verification_report": "verification_report.json" if (out / "verification_report.json").exists() else None,
        "source_snapshot": "source_snapshot.csv" if (out / "source_snapshot.csv").exists() else None,
        "task_brief": "task_brief.json" if (out / "task_brief.json").exists() else None,
        "audit_trail": "audit_trail.md" if (out / "audit_trail.md").exists() else None,
        "reproduce": "reproduce.md" if (out / "reproduce.md").exists() else None,
        "code_manifest": "code/manifest.json" if (out / "code" / "manifest.json").exists() else None,
    }

    write_json(out / result_name, result)
    LOG.info("assembled result dir=%s status=%s rows=%s cols=%s", out, status, n_rows, n_columns)
    return result


# ---------------------------------------------------------------------------
# argparse


def _common_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--log-dir", default=os.environ.get("QIDI_LOG_DIR", "logs"), help="directory for daily log files (default: logs)")
    common.add_argument("--log-level", default=os.environ.get("QIDI_LOG_LEVEL", "INFO"), help="DEBUG/INFO/WARNING/ERROR")
    common.add_argument("--trace-id", default=os.environ.get("QIDI_TRACE_ID") or None, help="trace id shared by this run")
    return common


def build_parser() -> argparse.ArgumentParser:
    common = _common_parser()
    parser = argparse.ArgumentParser(prog="analyze.py", description="QidiWork Research Analysis Skill CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("discover", parents=[common], help="locate task.md/case.json/data under /input or ./input")
    p.add_argument("--input", default=None, help="data file, data directory, or 'auto' (default: auto-discover)")
    p.add_argument("--input-dir", default=None, help="directory to scan (default: /input, then ./input)")
    p.add_argument("--json", action="store_true", help="print the full discovery record as JSON")

    p = sub.add_parser("profile", parents=[common], help="profile input data and write profile.json/md")
    p.add_argument("--id", default=None, help="dataset id (default: case.json case_id, else data file stem)")
    p.add_argument("--input", default=None, help="input CSV/TSV/JSON/SQLite/Excel path; omit or 'auto' to discover /input or ./input")
    p.add_argument("--input-dir", default=None, help="directory to scan when --input is auto")
    p.add_argument("--out", default=None, help="run directory (default: /app/output, /app/work/<id>, or ./runs/<id>)")
    p.add_argument("--table", default=None, help="SQLite table name (required when DB has multiple tables)")
    p.add_argument("--sql", default=None, help="optional SQL query for SQLite input")
    p.add_argument("--citation", default=None, help="dataset citation included in report")

    p = sub.add_parser("clean", parents=[common], help="apply rule-driven cleaning")
    p.add_argument("--run-dir", required=True)
    p.add_argument("--config", default=None, help="JSON cleaning config path; omit for zero cleaning steps")

    p = sub.add_parser("stats", parents=[common], help="descriptive stats, group tests and correlations")
    p.add_argument("--run-dir", required=True)
    p.add_argument("--target", default=None)
    p.add_argument("--group", default=None)
    p.add_argument("--alpha", type=float, default=0.05)
    p.add_argument("--contrast", action="append", default=None, metavar="LEFT:RIGHT", help="directional group contrast left-right for the target; repeatable")

    p = sub.add_parser("figures", parents=[common], help="generate EDA figures")
    p.add_argument("--run-dir", required=True)
    p.add_argument("--target", default=None)
    p.add_argument("--group", default=None)

    p = sub.add_parser("report", parents=[common], help="build report.md draft from artifacts")
    p.add_argument("--run-dir", required=True)
    p.add_argument("--language", choices=["zh", "en"], default="zh")
    p.add_argument("--title", default=None)
    p.add_argument("--citation", default=None)
    p.add_argument("--task-goal", default=None)
    p.add_argument("--report-name", default="report.md")

    p = sub.add_parser("qa", parents=[common], help="run report quality checks")
    p.add_argument("--run-dir", required=True)
    p.add_argument("--report", default=None, help="report path (default: <run-dir>/report.md)")
    p.add_argument("--strict", action="store_true", help="treat warnings as failures")

    p = sub.add_parser("verify", parents=[common], help="independently replay cleaning, recompute stats and audit plotted points")
    p.add_argument("--run-dir", required=True)

    p = sub.add_parser("assemble", parents=[common], help="assemble result.json")
    p.add_argument("--run-dir", required=True)
    p.add_argument("--status", choices=["success", "partial", "failed"], default=None)
    p.add_argument("--note", default=None)
    p.add_argument("--case-id", default=None)
    p.add_argument("--report-name", default=None, help="report filename (default: value from the report stage, else report.md)")
    p.add_argument("--strict", action="store_true", help="run QA in strict mode; success always requires strict QA")
    p.add_argument("--extra-result", default=None, help="JSON object of contract/task fields to deep-merge into result.json (cannot override status/qa/verification/evidence/trace_id)")

    p = sub.add_parser("pipeline", parents=[common], help="run profile→clean→stats→figures→report→qa→result")
    p.add_argument("--id", default=None, help="dataset id (default: case.json case_id, else data file stem)")
    p.add_argument("--input", default=None, help="data file, directory, or 'auto'; omit to discover /input or ./input")
    p.add_argument("--input-dir", default=None, help="directory to scan when --input is auto")
    p.add_argument("--out", default=None, help="run directory (default: /app/output, /app/work/<id>, or ./runs/<id>)")
    p.add_argument("--table", default=None)
    p.add_argument("--sql", default=None)
    p.add_argument("--target", default=None)
    p.add_argument("--group", default=None)
    p.add_argument("--alpha", type=float, default=0.05)
    p.add_argument("--contrast", action="append", default=None, metavar="LEFT:RIGHT", help="directional group contrast left-right for the target; repeatable")
    p.add_argument("--clean-config", default=None)
    p.add_argument("--language", choices=["zh", "en"], default="zh")
    p.add_argument("--title", default=None)
    p.add_argument("--citation", default=None)
    p.add_argument("--task-goal", default=None)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--status", choices=["success", "partial", "failed"], default="partial", help="result status for the generic EDA pipeline (default: partial)")

    p = sub.add_parser("hypotheses", parents=[common], help="score candidate hypotheses (optional planning aid)")
    p.add_argument("--input", required=True, help="JSON list or {'hypotheses': [...]}")
    p.add_argument("--out", required=True, help="output JSON path")

    p = sub.add_parser("compress-trace", parents=[common], help="compress an OTLP-like trajectory JSON (optional tool)")
    p.add_argument("--input", required=True, help="OTLP JSON mapping or list of points")
    p.add_argument("--out", required=True, help="output JSON path")
    p.add_argument("--threshold", type=float, default=None)
    p.add_argument("--max-ratio", type=float, default=None)

    return parser


# ---------------------------------------------------------------------------
# command handlers


def _args_dict(args: argparse.Namespace) -> dict[str, Any]:
    return {k: v for k, v in vars(args).items() if k not in {"command", "log_dir", "log_level", "trace_id"}}


def cmd_discover(args: argparse.Namespace) -> int:
    discovery = discover_inputs(explicit_input=args.input, input_dir=args.input_dir)
    brief = build_task_brief(discovery)
    if args.json:
        payload = dict(discovery)
        payload["task_brief"] = {
            "task_file": brief.get("task_file"),
            "task_found": brief.get("task_found"),
            "questions": brief.get("questions") or [],
            "output_contract_required_fields": brief.get("output_contract_required_fields") or [],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(format_discovery(discovery))
        compact = format_task_brief(brief)
        if compact:
            print(compact)
    return 0


def cmd_profile(args: argparse.Namespace) -> int:
    ctx = _resolve_run_context(args)
    do_profile(
        ctx["out"],
        dataset_id=ctx["dataset_id"],
        input_path=ctx["data_file"],
        table=ctx["table"],
        sql=args.sql,
        citation=args.citation,
        trace_id=args.trace_id,
        discovery=ctx["discovery"],
    )
    return 0


def cmd_clean(args: argparse.Namespace) -> int:
    do_clean(args.run_dir, config_path=args.config)
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    do_stats(args.run_dir, target=args.target, group=args.group, alpha=args.alpha, contrasts=_parse_contrast_args(args.contrast))
    return 0


def cmd_figures(args: argparse.Namespace) -> int:
    do_figures(args.run_dir, target=args.target, group=args.group)
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    do_report(args.run_dir, language=args.language, title=args.title, citation=args.citation, task_goal=args.task_goal, report_name=args.report_name)
    return 0


def cmd_qa(args: argparse.Namespace) -> int:
    qa = do_qa(args.run_dir, report_path=args.report, strict=args.strict)
    return 0 if qa.get("passed") else 2


def cmd_verify(args: argparse.Namespace) -> int:
    report = do_verify(args.run_dir)
    print(json.dumps({"passed": report.get("passed"), "summary": report.get("summary"), "failed": report.get("failed", [])}, ensure_ascii=False))
    return 0 if report.get("passed") else 2


def cmd_assemble(args: argparse.Namespace) -> int:
    result = do_assemble(
        args.run_dir,
        status=args.status,
        note=args.note,
        case_id=args.case_id,
        report_name=args.report_name,
        strict=args.strict,
        extra_result=args.extra_result,
    )
    if args.status == "success" and result.get("status") != "success":
        return 2
    return 0


def cmd_pipeline(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    ctx = _resolve_run_context(args)
    out = Path(ctx["out"])
    dataset_id = ctx["dataset_id"]
    LOG.info("pipeline start id=%s input=%s out=%s", dataset_id, ctx["data_file"], out)
    do_profile(
        out,
        dataset_id=dataset_id,
        input_path=ctx["data_file"],
        table=ctx["table"],
        sql=args.sql,
        citation=args.citation,
        trace_id=args.trace_id,
        discovery=ctx["discovery"],
    )
    if args.clean_config:
        do_clean(out, config_path=args.clean_config)
    else:
        # Still record an explicit zero-step cleaning log and a cleaned copy.
        do_clean(out, config_path=None)
    do_stats(out, target=args.target, group=args.group, alpha=args.alpha, contrasts=_parse_contrast_args(args.contrast))
    do_figures(out)
    do_report(out, language=args.language, title=args.title, citation=args.citation, task_goal=args.task_goal)
    qa = do_qa(out, strict=args.strict)
    result = do_assemble(
        out,
        status=args.status,
        note="Generic EDA pipeline output; task-specific analysis is still required.",
        strict=args.strict,
    )
    LOG.info(
        "pipeline done id=%s elapsed_s=%.3f qa_passed=%s result_status=%s",
        dataset_id,
        time.perf_counter() - started,
        qa.get("passed"),
        result.get("status"),
    )
    if args.status == "success" and result.get("status") != "success":
        return 2
    return 0 if qa.get("passed") else 2


def cmd_hypotheses(args: argparse.Namespace) -> int:
    from hypothesis_evaluator import HypothesisEvaluator

    payload = read_json(args.input)
    hypotheses = payload.get("hypotheses", []) if isinstance(payload, dict) else payload
    if not isinstance(hypotheses, list):
        raise ValueError("hypotheses input must be a list or {'hypotheses': [...]}")
    evaluator = HypothesisEvaluator()
    ranked = evaluator.evaluate_batch(hypotheses)
    results = []
    for hypothesis, score in ranked:
        item = dict(hypothesis)
        item["_score"] = score.to_dict()
        results.append(item)
    write_json(args.out, {"schema_version": "1.0", "generated_at": now_iso(), "scale": "1-10 per dimension; total 3-30", "candidates": results, "note": "Heuristic decision aid; not empirical evidence."})
    LOG.info("hypotheses scored n=%d out=%s", len(results), args.out)
    return 0


def cmd_compress_trace(args: argparse.Namespace) -> int:
    from trajectory_compressor import TrajectoryCompressor

    payload = read_json(args.input)
    compressor = TrajectoryCompressor(
        **{k: v for k, v in {"turning_threshold": args.threshold, "max_ratio": args.max_ratio}.items() if v is not None}
    )
    result = compressor.compress(payload)
    out = {"schema_version": "1.0", "generated_at": now_iso(), "input": args.input, "result": result.to_dict()}
    write_json(args.out, out)
    LOG.info("trajectory compressed input=%s out=%s original=%d compressed=%d", args.input, args.out, result.original_points, result.compressed_points)
    return 0


HANDLERS = {
    "discover": cmd_discover,
    "profile": cmd_profile,
    "clean": cmd_clean,
    "stats": cmd_stats,
    "figures": cmd_figures,
    "report": cmd_report,
    "qa": cmd_qa,
    "verify": cmd_verify,
    "assemble": cmd_assemble,
    "pipeline": cmd_pipeline,
    "hypotheses": cmd_hypotheses,
    "compress-trace": cmd_compress_trace,
}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    trace_id = args.trace_id or new_trace_id()
    os.environ["QIDI_TRACE_ID"] = trace_id
    logger = configure_logging(args.log_dir, level=args.log_level, trace_id=trace_id)
    log_environment(logger, version=VERSION, args=sys.argv[1:])
    handler = HANDLERS[args.command]
    try:
        return int(handler(args))
    except Exception as exc:  # noqa: BLE001 - top-level error boundary logs and exits non-zero
        logger.exception(
            "command failed command=%s inputs=%s error_type=%s error=%s",
            args.command,
            json.dumps(_args_dict(args), ensure_ascii=False)[:1000],
            type(exc).__name__,
            exc,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
