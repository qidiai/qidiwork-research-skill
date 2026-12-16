from __future__ import annotations

import re
from pathlib import Path

from qidi_logging import configure_logging, get_logger, new_trace_id


def test_log_file_has_trace_id_iso_time_and_location(tmp_path: Path):
    trace = new_trace_id()
    logs = tmp_path / "logs"
    logger = configure_logging(logs, level="INFO", trace_id=trace, console=False)
    child = get_logger("qidi.unit")
    child.info("unit logging smoke")
    files = list(logs.glob("app-*.log"))
    assert len(files) == 1
    text = files[0].read_text(encoding="utf-8")
    assert "[%s]" % trace in text
    assert "INFO qidi.unit" in text
    assert "test_logging.py" in text
    # ISO-8601 with numeric offset (e.g. +08:00)
    assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2} ", text)
    assert "unit logging smoke" in text


def test_log_retention_removes_old_daily_files(tmp_path: Path):
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "app-20200101.log").write_text("old\n", encoding="utf-8")
    (logs / "app-99991231.log").write_text("future\n", encoding="utf-8")
    configure_logging(logs, level="ERROR", console=False, retention_days=1, trace_id="t")
    assert not (logs / "app-20200101.log").exists()
    assert (logs / "app-99991231.log").exists()
