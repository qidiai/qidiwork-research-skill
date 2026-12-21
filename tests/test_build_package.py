from __future__ import annotations

import build_skill_package as builder


def test_skill_package_selection_is_hygienic_and_within_limits():
    files = builder._select_files()
    builder.validate(files)
    relative = {path.relative_to(builder.ROOT).as_posix() for path in files}
    assert "SKILL.md" in relative
    assert "scripts/analyze.py" in relative
    assert "scripts/input_discovery.py" in relative
    assert "tests/test_cli_and_qa.py" not in relative
    assert not any(path.startswith("examples/") for path in relative)


def test_local_drive_path_pattern_detects_examples():
    assert builder.LOCAL_DRIVE_PATH_RE.findall(r"cd G:\qidiwork_research_skill")
    assert builder.LOCAL_DRIVE_PATH_RE.findall("open C:/Users/me/data.csv")
    assert not builder.LOCAL_DRIVE_PATH_RE.findall("https://github.com/qidiai/qidiwork-research-skill")
    assert not builder.LOCAL_DRIVE_PATH_RE.findall("/input/task.md and /app/output")
