"""Extract a compact, non-authoritative task brief from ``task.md``.

The brief is a reading aid for the Agent and a checklist for reviewers. It
never supplies answers, and a mechanical extract must always be checked
against the full task file. When no task file is available, the brief still
exists with an explicit note so downstream evidence has a stable shape.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from qidi_io import now_iso, sha256_file, write_json
from qidi_logging import get_logger

LOG = get_logger("qidi.task")

_ACTION_PREFIXES = (
    "请",
    "需要",
    "必须",
    "要求",
    "输出",
    "报告",
    "计算",
    "比较",
    "分析",
    "说明",
    "写出",
    "给出",
    "回答",
    "report",
    "must",
    "should",
    "output",
    "calculate",
    "compare",
    "analyze",
    "analyse",
    "provide",
    "include",
    "explain",
    "describe",
)
_MAX_QUESTIONS = 8
_MAX_QUESTION_CHARS = 260
_MAX_EXCERPT_CHARS = 3000


def _resolve_task_file(raw: Any) -> Path | None:
    if not raw:
        return None
    value = Path(str(raw))
    candidates = [value] if value.is_absolute() else [Path.cwd() / value, value]
    for candidate in candidates:
        try:
            if candidate.exists() and candidate.is_file():
                return candidate.resolve()
        except OSError:
            continue
    return None


def _strip_code_fences(text: str) -> list[str]:
    lines: list[str] = []
    in_code = False
    for raw in text.splitlines():
        stripped = raw.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if not in_code:
            lines.append(raw.rstrip())
    return lines


def extract_task_requirements(text: str, *, limit: int = _MAX_QUESTIONS) -> list[str]:
    """Mechanically collect likely questions/requirements, preserving order."""

    candidates: list[str] = []
    for raw in _strip_code_fences(text):
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("|") or line.startswith("<"):
            continue
        line = re.sub(r"^(?:[-*+]|\d+[.)、])\s+", "", line)
        line = re.sub(r"^>\s*", "", line).strip()
        if len(line) < 4:
            continue
        lowered = line.lower()
        is_question = "?" in line or "？" in line
        starts_action = lowered.startswith(_ACTION_PREFIXES)
        is_list_item = bool(re.match(r"^(?:[-*+]|\d+[.)、])\s+", raw.strip()))
        if not (is_question or starts_action or is_list_item):
            continue
        if is_question or starts_action or len(line) >= 24:
            candidates.append(line)
    if not candidates:
        for raw in _strip_code_fences(text):
            line = raw.strip()
            if line and not line.startswith(("#", "|", "<")) and len(line) >= 24:
                candidates.append(line)
                if len(candidates) >= limit:
                    break
    result: list[str] = []
    seen: set[str] = set()
    for item in candidates:
        cleaned = re.sub(r"\s+", " ", item).strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        result.append(cleaned[:_MAX_QUESTION_CHARS] + ("…" if len(cleaned) > _MAX_QUESTION_CHARS else ""))
        if len(result) >= limit:
            break
    return result


def build_task_brief(
    discovery: dict[str, Any] | None,
    *,
    case_id: str | None = None,
) -> dict[str, Any]:
    """Build a JSON-safe brief without writing files."""

    discovery = discovery or {}
    raw_path = discovery.get("task_file")
    task_path = _resolve_task_file(raw_path)
    text: str | None = None
    error: str | None = None
    if task_path is not None:
        try:
            text = task_path.read_text(encoding="utf-8-sig", errors="replace")
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
    questions = extract_task_requirements(text) if text else []
    required_fields: list[str] = []
    contract = discovery.get("output_contract") if isinstance(discovery.get("output_contract"), dict) else {}
    for key in ("required_fields", "fields", "field_names"):
        values = contract.get(key) if isinstance(contract, dict) else None
        if isinstance(values, list):
            required_fields = [str(value) for value in values if str(value).strip()]
            break
    compact = re.sub(r"[ \t]+", " ", text or "").strip()
    return {
        "schema_version": "1.0",
        "generated_at": now_iso(),
        "case_id": discovery.get("case_id") or case_id,
        "task_file": str(task_path) if task_path else raw_path,
        "task_found": task_path is not None,
        "task_sha256": sha256_file(task_path) if task_path else None,
        "task_excerpt": compact[:_MAX_EXCERPT_CHARS] + ("…" if len(compact) > _MAX_EXCERPT_CHARS else "") if compact else "",
        "questions": questions,
        "output_contract_required_fields": required_fields,
        "materials": discovery.get("materials") or [],
        "error": error,
        "note": "Mechanical extract only; read the full task.md and verify every requirement. It contains no answers.",
    }


def write_task_brief(
    run_dir: str | Path,
    *,
    discovery: dict[str, Any] | None,
    case_id: str | None = None,
) -> dict[str, Any]:
    out = Path(run_dir)
    brief = build_task_brief(discovery, case_id=case_id)
    write_json(out / "task_brief.json", brief)
    lines = [
        "# Task brief (mechanical extract)",
        "",
        f"- Case id: `{brief.get('case_id')}`",
        f"- Task file: `{brief.get('task_file')}`",
        f"- Task found: `{brief.get('task_found')}`",
        f"- Generated: {brief.get('generated_at')}",
        "",
        "> This is an aid, not an answer key. Read the full task.md and check each item.",
        "",
        "## Extracted questions / requirements",
        "",
    ]
    if brief.get("questions"):
        for index, question in enumerate(brief["questions"], 1):
            lines.append(f"{index}. {question}")
    else:
        lines.append("- No question-like lines were extracted; read task.md directly.")
    if brief.get("output_contract_required_fields"):
        lines.extend(["", "## output_contract required fields", ""])
        lines.extend(f"- `{field}`" for field in brief["output_contract_required_fields"])
    materials = brief.get("materials") or []
    lines.extend(["", "## Other input materials (read before analysis)", ""])
    if materials:
        for item in materials:
            lines.append(f"- `{item.get('relative_path')}` ({item.get('format')}, {item.get('bytes')} bytes)")
    else:
        lines.append("- None listed beyond task/case/data.")
    if brief.get("error"):
        lines.extend(["", f"- Extraction warning: {brief['error']}"])
    lines.extend(["", "## Task excerpt (first 3000 characters)", "", "```text", brief.get("task_excerpt") or "", "```", ""])
    (out / "task_brief.md").write_text("\n".join(lines), encoding="utf-8")
    LOG.info("task brief written dir=%s found=%s questions=%d", out, brief.get("task_found"), len(brief.get("questions") or []))
    return brief


def format_task_brief(brief: dict[str, Any], *, max_questions: int = 4) -> str:
    """Compact text for the ``discover`` command (never the full task)."""

    if not brief:
        return ""
    lines = [f"task_brief: found={brief.get('task_found')} questions={len(brief.get('questions') or [])}"]
    for index, question in enumerate((brief.get("questions") or [])[:max_questions], 1):
        lines.append(f"  {index}. {question}")
    fields = brief.get("output_contract_required_fields") or []
    if fields:
        lines.append("  output_contract_required_fields: " + ", ".join(fields))
    materials = brief.get("materials") or []
    if materials:
        lines.append("  materials: " + ", ".join(str(item.get("relative_path")) for item in materials[:8]))
    return "\n".join(lines)


__all__ = ["build_task_brief", "write_task_brief", "extract_task_requirements", "format_task_brief"]
