#!/usr/bin/env python3
"""Build the text-only Skill submission bundle.

Copies only files that belong to the Agent-callable skill (plus docs/submission
notes) into ``dist/qidiwork-research-analysis-skill`` and validates the Bohrium
SkillCo resource limits: <=50 UTF-8 text files, <=500 KB per file, <=2 MB total,
no symlinks.  Tests, example datasets, run outputs and screenshots are excluded.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from qidi_io import now_iso, sha256_file, write_json  # noqa: E402
from qidi_logging import configure_logging, get_logger, new_trace_id  # noqa: E402

LOG = get_logger("qidi.package")
DEST = ROOT / "dist" / "qidiwork-research-analysis-skill"
MANIFEST = ROOT / "dist" / "skill_manifest.json"
MAX_FILES = 50
MAX_FILE_BYTES = 500 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024
ROOT_FILES = ["SKILL.md", "README.md", "SUBMISSION.md", "GITHUB_URL.txt", "LICENSE", "THIRD_PARTY_NOTICES.md", "requirements.txt"]
REQUIRED_FILES = [*ROOT_FILES, "scripts/analyze.py"]
TEXT_SUFFIXES = {".md", ".py", ".json", ".txt", ".yml", ".yaml", ".csv"}
LOCAL_DRIVE_PATH_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/][^\s`'\"<>)\]]+")
WIN_LAUNCHER_RE = re.compile(r"\bpy\s+-3\b")


def _select_files() -> list[Path]:
    files: list[Path] = []
    for name in ROOT_FILES:
        path = ROOT / name
        if path.exists():
            files.append(path)
        else:
            LOG.warning("root file missing from package: %s", name)
    for directory, pattern in [("docs", "*.md"), ("references", "*.md"), ("templates", "*")]:
        for path in sorted((ROOT / directory).glob(pattern)):
            if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
                files.append(path)
    for path in sorted((ROOT / "scripts").glob("*")):
        if path.is_file() and path.suffix.lower() in {".py", ".json"} and path.name != "build_skill_package.py":
            files.append(path)
    return files


def validate(files: list[Path]) -> None:
    present = {path.relative_to(ROOT).as_posix() for path in files}
    missing_required = [name for name in REQUIRED_FILES if name not in present]
    if missing_required:
        raise ValueError(f"required file(s) missing from skill package: {missing_required}")
    github_lines = [line.strip() for line in (ROOT / "GITHUB_URL.txt").read_text(encoding="utf-8").splitlines() if line.strip()]
    github_url = github_lines[0] if github_lines else ""
    if not re.match(r"^https://github\.com/[^/\s]+/[^/\s]+/?$", github_url):
        raise ValueError(f"GITHUB_URL.txt must contain a public GitHub repository URL, got: {github_url!r}")
    if len(github_lines) > 2:
        raise ValueError("GITHUB_URL.txt may contain at most a URL and one relative entry file path")
    if len(github_lines) == 2:
        entry_rel = github_lines[1]
        entry_parts = entry_rel.replace("\\", "/").split("/")
        if entry_rel.startswith(("/", "\\")) or ":" in entry_rel or ".." in entry_parts:
            raise ValueError(f"GITHUB_URL.txt second line must be a safe relative file path, got: {entry_rel!r}")
        entry_path = (ROOT / entry_rel).resolve()
        try:
            entry_path.relative_to(ROOT.resolve())
            entry_inside = True
        except (OSError, ValueError):
            entry_inside = False
        if not entry_inside or not entry_path.is_file():
            raise ValueError(f"GITHUB_URL.txt second line does not name a file in the submission: {entry_rel!r}")
    if len(files) > MAX_FILES:
        raise ValueError(f"skill package has {len(files)} files > {MAX_FILES}")
    total = 0
    for path in files:
        if path.is_symlink():
            raise ValueError(f"symlink not allowed in skill package: {path}")
        suffix = path.suffix.lower()
        if suffix not in TEXT_SUFFIXES and path.name != "LICENSE":
            raise ValueError(f"non-text file not allowed: {path}")
        data = path.read_bytes()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"file is not valid UTF-8: {path}: {exc}") from exc
        rel = path.relative_to(ROOT).as_posix()
        drive_hits = LOCAL_DRIVE_PATH_RE.findall(text)
        if drive_hits:
            raise ValueError(f"local absolute path not allowed in skill package ({rel}): {drive_hits[:3]}")
        if WIN_LAUNCHER_RE.search(text):
            raise ValueError(f"Windows-only launcher not allowed in skill package ({rel}): use 'python'")
        if len(data) > MAX_FILE_BYTES:
            raise ValueError(f"file {path} is {len(data)} bytes > {MAX_FILE_BYTES}")
        total += len(data)
    if total > MAX_TOTAL_BYTES:
        raise ValueError(f"skill package total {total} bytes > {MAX_TOTAL_BYTES}")


def build() -> dict:
    files = _select_files()
    validate(files)
    if DEST.exists():
        shutil.rmtree(DEST)
    DEST.mkdir(parents=True)
    manifest_files = []
    for src in files:
        rel = src.relative_to(ROOT)
        target = DEST / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        manifest_files.append({"path": rel.as_posix(), "bytes": target.stat().st_size, "sha256": sha256_file(target)})
    total = sum(item["bytes"] for item in manifest_files)
    manifest = {
        "schema_version": "1.0",
        "built_at": now_iso(),
        "destination": DEST.relative_to(ROOT).as_posix(),
        "file_count": len(manifest_files),
        "total_bytes": total,
        "limits": {"max_files": MAX_FILES, "max_file_bytes": MAX_FILE_BYTES, "max_total_bytes": MAX_TOTAL_BYTES},
        "checks": {
            "file_count_ok": len(manifest_files) <= MAX_FILES,
            "total_bytes_ok": total <= MAX_TOTAL_BYTES,
            "all_utf8_text": True,
            "no_symlinks": True,
            "required_files_present": True,
            "no_local_absolute_paths": True,
            "no_windows_only_launcher": True,
        },
        "files": manifest_files,
        "note": "Text-only Skill submission bundle. Examples, tests, run outputs and PNG/PPT/PDF/ZIP files are excluded. Public repository URL is recorded in GITHUB_URL.txt.",
    }
    write_json(MANIFEST, manifest)
    LOG.info("built skill package dest=%s files=%d bytes=%d", DEST, len(manifest_files), total)
    return manifest


def main() -> int:
    configure_logging(ROOT / "logs", trace_id=new_trace_id())
    manifest = build()
    print(f"Built {manifest['destination']}: {manifest['file_count']} files, {manifest['total_bytes']} bytes")
    print("Manifest:", MANIFEST)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
