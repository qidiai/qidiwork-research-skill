"""Write reproducibility evidence that belongs in the final output.

The official task contract asks for a raw snapshot, rules, logs, code and
versions in addition to the result JSON.  This module creates:

* ``source_snapshot.csv`` — the raw rows as read, with a source-row column;
* ``code/`` — a snapshot of the runtime scripts, cleaning config and manifest;
* ``reproduce.md`` — how to verify this run and rebuild it from the raw input;
* ``audit_trail.md`` — commands, stages, cleaning, QA and verification summary.

These files are intentionally generated at the end of a run so they describe
the same state as result.json.  They are evidence artifacts, not a substitute
for the independent verifier.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pandas as pd

from qidi_io import now_iso, sha256_file, write_csv, write_json
from qidi_logging import get_logger

LOG = get_logger("qidi.evidence")


def _unique_commands(commands: list[Any]) -> list[dict[str, Any]]:
    """Collapse stage-level duplicate command records while keeping counts."""

    seen: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for item in commands or []:
        if isinstance(item, dict):
            command = str(item.get("command") or "")
            at = item.get("at")
        else:
            command = str(item)
            at = None
        if not command:
            continue
        if command not in seen:
            seen[command] = {"command": command, "first_at": at, "last_at": at, "count": 1}
            order.append(command)
        else:
            seen[command]["last_at"] = at
            seen[command]["count"] += 1
    return [seen[key] for key in order]


def write_source_snapshot(frame: pd.DataFrame, out_dir: str | Path) -> dict[str, Any]:
    """Write all raw rows with a stable 1-based source-row column."""

    out = Path(out_dir)
    row_column = "_source_row"
    if row_column in frame.columns:
        row_column = "_qidi_source_row"
    snapshot = frame.copy()
    snapshot.insert(0, row_column, range(1, len(snapshot) + 1))
    path = write_csv(out / "source_snapshot.csv", snapshot)
    info = {
        "path": path.name,
        "sha256": sha256_file(path),
        "rows": int(len(snapshot)),
        "columns": int(snapshot.shape[1]),
        "row_column": row_column,
        "note": "Values are the parsed raw rows as read before cleaning; raw file bytes and hash remain authoritative. _source_row is 1-based.",
    }
    LOG.info("source snapshot written path=%s rows=%d columns=%d", path, info["rows"], info["columns"])
    return info


def _code_files(scripts_dir: Path) -> list[Path]:
    # build_skill_package.py is a release helper, not part of the runtime.
    return [p for p in sorted(scripts_dir.glob("*.py")) if p.name != "build_skill_package.py"]


def write_code_snapshot(
    run_dir: str | Path,
    *,
    scripts_dir: str | Path,
    version: str,
    cleaning: dict[str, Any] | None,
    provenance: dict[str, Any] | None,
    result_status: str | None = None,
) -> dict[str, Any]:
    """Copy runtime scripts, config and replay instructions into ``run_dir/code``."""

    out = Path(run_dir)
    code = out / "code"
    if code.exists():
        shutil.rmtree(code)
    code.mkdir(parents=True, exist_ok=True)
    manifest_entries: list[dict[str, Any]] = []
    for source in _code_files(Path(scripts_dir)):
        target = code / source.name
        shutil.copy2(source, target)
        manifest_entries.append({"path": f"code/{source.name}", "sha256": sha256_file(target), "bytes": target.stat().st_size})
    root = Path(scripts_dir).resolve().parent
    for name in ("requirements.txt", "SKILL.md"):
        source = root / name
        if source.exists():
            target = code / name
            shutil.copy2(source, target)
            manifest_entries.append({"path": f"code/{name}", "sha256": sha256_file(target), "bytes": target.stat().st_size})
    config = (cleaning or {}).get("config") if isinstance((cleaning or {}).get("config"), dict) else {"steps": []}
    config_path = write_json(code / "cleaning_config.json", config)
    manifest_entries.append({"path": "code/cleaning_config.json", "sha256": sha256_file(config_path), "bytes": config_path.stat().st_size})
    readme = "\n".join(
        [
            "# Code snapshot",
            "",
            f"- Skill version: `{version}`",
            f"- Sandbox result status: `{result_status}`",
            f"- Generated: {now_iso()}",
            "",
            "This directory is a snapshot copied at assemble time. It contains the runtime scripts,",
            "the installed requirements, SKILL.md and the exact cleaning config used for this run.",
            "See `reproduce.md` at the run root for the verify/rebuild commands.",
            "",
            "The authoritative list of files and SHA-256 hashes is `manifest.json`.",
            "",
        ]
    )
    (code / "README.md").write_text(readme, encoding="utf-8")
    manifest = {
        "schema_version": "1.0",
        "generated_at": now_iso(),
        "skill_version": version,
        "result_status": result_status,
        "source": "runtime script snapshot copied when result.json was assembled",
        "files": manifest_entries,
    }
    manifest_path = write_json(code / "manifest.json", manifest)
    LOG.info("code snapshot written dir=%s files=%d", code, len(manifest_entries))
    return {
        "dir": "code",
        "manifest": "code/manifest.json",
        "manifest_sha256": sha256_file(manifest_path),
        "files": len(manifest_entries),
    }


def write_reproduce_notes(
    run_dir: str | Path,
    *,
    version: str,
    cleaning: dict[str, Any] | None,
    provenance: dict[str, Any] | None,
    result_status: str | None = None,
) -> Path:
    """Write human-readable verify and rebuild instructions to reproduce.md."""

    out = Path(run_dir)
    prov = provenance or {}
    input_info = prov.get("input") or {}
    params = prov.get("parameters") or {}
    commands = prov.get("commands") or []
    lines = [
        "# Reproduce and verify this run",
        "",
        f"- Skill version: `{version}`",
        f"- Result status at write time: `{result_status}`",
        f"- Generated: {now_iso()}",
        f"- Dataset id: `{prov.get('dataset_id')}`",
        f"- Input: `{input_info.get('path')}`",
        f"- Input SHA-256: `{input_info.get('sha256')}`",
        f"- Input format / table: `{input_info.get('format')}` / `{input_info.get('table')}`",
    ]
    if input_info.get("sql"):
        lines.extend(["", "Recorded SQL query:", "", "```sql", str(input_info["sql"]), "```"])
    lines.extend(
        [
            "",
            "## Verify the existing output",
            "",
            "From this run directory, with the code snapshot next to it:",
            "",
            "```bash",
            "python code/analyze.py verify --run-dir .",
            "```",
            "",
            "`verify` re-reads the raw input, replays cleaning with `code/cleaning_config.json`,",
            "recomputes the statistics, checks `row_audit.csv` and audits every scatter point.",
            "",
            "## Rebuild from the original input",
            "",
            "Use the recorded input, SQL/table, target/group and cleaning config to run the pipeline into a **new** output directory:",
            "",
            "```bash",
            "python code/analyze.py pipeline \\",
            "  --input <ORIGINAL_INPUT> \\",
            "  --out <NEW_RUN_DIR> \\",
            "  --clean-config code/cleaning_config.json \\",
            "  --target <TARGET> --group <GROUP>",
            "  [--sql \"<RECORDED_SQL>\"]",
            "```",
            "",
            "Recorded parameters: target=`{target}`, group=`{group}`, alpha=`{alpha}`.".format(
                target=params.get("target"), group=params.get("group"), alpha=params.get("alpha")
            ),
            "The exact command history is recorded below and in `provenance.json`; adapt paths only when moving the bundle.",
            "",
            "## Recorded commands",
            "",
        ]
    )
    unique_commands = _unique_commands(commands)
    if unique_commands:
        for item in unique_commands:
            suffix = f" (recorded {item['count']} times; last {item['last_at']})" if item["count"] > 1 else ""
            lines.append(f"- {item['first_at']} — `{item['command']}`{suffix}")
    else:
        lines.append("- (no commands recorded)")
    lines.append("")
    path = out / "reproduce.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_audit_trail(
    run_dir: str | Path,
    *,
    version: str,
    profile: dict[str, Any] | None,
    cleaning: dict[str, Any] | None,
    stats: dict[str, Any] | None,
    qa: dict[str, Any] | None,
    verification: dict[str, Any] | None,
    provenance: dict[str, Any] | None,
    result_status: str | None,
    code_info: dict[str, Any] | None = None,
) -> Path:
    """Write a compact, human-readable audit trail covering the run's evidence."""

    out = Path(run_dir)
    prov = provenance or {}
    input_info = prov.get("input") or {}
    params = prov.get("parameters") or {}
    lines = [
        "# Audit trail",
        "",
        f"- Skill version: `{version}`",
        f"- Generated: {now_iso()}",
        f"- Final status: `{result_status}`",
        f"- Dataset id: `{prov.get('dataset_id')}`",
        f"- trace_id: `{prov.get('trace_id')}`",
        "",
        "## Input",
        "",
        f"- Path: `{input_info.get('path')}`",
        f"- SHA-256: `{input_info.get('sha256')}`",
        f"- Format / table: `{input_info.get('format')}` / `{input_info.get('table')}`",
        f"- Rows × columns: {input_info.get('n_rows')} × {input_info.get('n_columns')}",
        f"- Source snapshot: `source_snapshot.csv` (rows={((profile or {}).get('dataset') or {}).get('snapshot', {}).get('rows')})",
    ]
    if input_info.get("sql"):
        lines.extend(["", "SQL query:", "", "```sql", str(input_info["sql"]), "```"])
    lines.extend(["", "## Cleaning", ""])
    summary = (cleaning or {}).get("summary") or {}
    lines.append(
        f"- Steps: {summary.get('steps_executed', 0)}; rows {summary.get('original_rows')} → {summary.get('final_rows')}; "
        f"removed {summary.get('rows_removed', 0)}; missing cells {summary.get('original_missing_cells')} → {summary.get('final_missing_cells')}."
    )
    for step in (cleaning or {}).get("steps", []) or []:
        lines.append(
            f"- Step {step.get('step')}: `{step.get('op')}`; rows {step.get('rows_before')} → {step.get('rows_after')}; "
            f"removed source rows: {step.get('removed_source_rows', [])}"
        )
    lines.extend(["", "## Quality and independent verification", ""])
    if qa:
        lines.append(f"- QA passed: `{qa.get('passed')}`; summary: `{qa.get('summary')}`; failed: {qa.get('failed') or []}")
    if verification:
        lines.append(f"- Verification passed: `{verification.get('passed')}`; summary: `{verification.get('summary')}`")
        for check in verification.get("checks", []) or []:
            lines.append(f"  - `{check.get('id')}`: {check.get('status')} — {check.get('detail')}")
    if not qa:
        lines.append("- QA was not run.")
    if not verification:
        lines.append("- Independent verification was not run.")
    lines.extend(["", "## Code and reproduction", ""])
    lines.append(f"- Code snapshot: `{(code_info or {}).get('dir', 'code')}/`; manifest: `{(code_info or {}).get('manifest', 'code/manifest.json')}`")
    lines.append("- Rebuild/verify instructions: `reproduce.md`")
    lines.append("- Cleaning config: `code/cleaning_config.json`")
    lines.extend(["", "## Commands", ""])
    for item in _unique_commands(prov.get("commands", []) or []):
        suffix = f" (recorded {item['count']} times; last {item['last_at']})" if item["count"] > 1 else ""
        lines.append(f"- {item['first_at']} — `{item['command']}`{suffix}")
    lines.extend(["", "## Stages", ""])
    for item in prov.get("stages", []) or []:
        if isinstance(item, dict):
            lines.append(f"- {item.get('at')} — {item.get('stage')} ({item.get('status', 'ok')})")
    lines.extend(["", "## Versions", ""])
    for key, value in (prov.get("versions") or {}).items():
        lines.append(f"- {key}: {value}")
    lines.append("")
    lines.append("The structured evidence in `provenance.json`, `qa_report.json`, `verification_report.json`, `result.json` is authoritative; this file is an index for reviewers.")
    path = out / "audit_trail.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


__all__ = ["write_source_snapshot", "write_code_snapshot", "write_reproduce_notes", "write_audit_trail"]
