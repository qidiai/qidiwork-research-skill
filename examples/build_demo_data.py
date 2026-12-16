#!/usr/bin/env python3
"""Build local demo datasets from public UCI sources.

This script is a development tool, not part of the analysis runtime.  It
downloads the raw files explicitly (network access), normalises column names,
writes CSV and SQLite copies under ``examples/data/`` and records raw/built
SHA-256 hashes in ``examples/data/sources.json``.

The local copies are NOT the official Bohrium fixed cases.  They are public
UCI datasets used for local validation only; see examples/data/README.md.
"""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DATA.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT.parent / "scripts"))
from qidi_logging import configure_logging, get_logger, new_trace_id  # noqa: E402
from qidi_io import now_iso, sha256_file, write_json  # noqa: E402

LOG = get_logger("examples.build_demo_data")
USER_AGENT = "QidiWorkResearchSkill-demo-builder/0.1 (+local validation)"

CONCRETE_URL = "https://archive.ics.uci.edu/ml/machine-learning-databases/concrete/compressive/Concrete_Data.xls"
IRIS_URL = "https://archive.ics.uci.edu/ml/machine-learning-databases/iris/bezdekIris.data"
WINE_URL = "https://archive.ics.uci.edu/ml/machine-learning-databases/wine/wine.data"

CONCRETE_COLUMNS = [
    "cement", "blast_furnace_slag", "fly_ash", "water", "superplasticizer",
    "coarse_aggregate", "fine_aggregate", "age_days", "compressive_strength",
]
IRIS_COLUMNS = ["sepal_length_cm", "sepal_width_cm", "petal_length_cm", "petal_width_cm", "species"]
WINE_COLUMNS = [
    "wine_class", "alcohol", "malic_acid", "ash", "alcalinity_of_ash", "magnesium",
    "total_phenols", "flavanoids", "nonflavanoid_phenols", "proanthocyanins",
    "color_intensity", "hue", "od280_od315_of_diluted_wines", "proline",
]


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        data = response.read()
    LOG.info("downloaded url=%s bytes=%d sha256=%s", url, len(data), hashlib.sha256(data).hexdigest()[:16])
    return data


def _write_sqlite(df: pd.DataFrame, path: Path, table: str) -> None:
    if path.exists():
        path.unlink()
    connection = sqlite3.connect(path)
    try:
        df.to_sql(table, connection, if_exists="replace", index=False)
        connection.commit()
    finally:
        connection.close()
    LOG.info("wrote sqlite path=%s table=%s rows=%d", path, table, len(df))


def build_concrete() -> dict[str, Any]:
    raw = _download(CONCRETE_URL)
    df = pd.read_excel(io.BytesIO(raw))
    if len(df) != 1030 or df.shape[1] != 9:
        raise ValueError(f"unexpected Concrete shape {df.shape}; expected (1030, 9)")
    df.columns = CONCRETE_COLUMNS
    csv_path = DATA / "concrete.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    _write_sqlite(df, DATA / "concrete.sqlite", "concrete")
    return {"name": "concrete", "raw_url": CONCRETE_URL, "raw_sha256": hashlib.sha256(raw).hexdigest(), "n_rows": len(df), "n_columns": df.shape[1], "csv_sha256": sha256_file(csv_path), "sqlite_sha256": sha256_file(DATA / "concrete.sqlite"), "target_hint": "compressive_strength"}


def build_iris() -> dict[str, Any]:
    raw = _download(IRIS_URL)
    text = raw.decode("utf-8")
    df = pd.read_csv(io.StringIO(text), header=None, names=IRIS_COLUMNS)
    if len(df) != 150 or df.shape[1] != 5:
        raise ValueError(f"unexpected Iris shape {df.shape}; expected (150, 5)")
    csv_path = DATA / "iris.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    _write_sqlite(df, DATA / "iris.sqlite", "iris")
    return {"name": "iris", "raw_url": IRIS_URL, "raw_sha256": hashlib.sha256(raw).hexdigest(), "n_rows": len(df), "n_columns": df.shape[1], "csv_sha256": sha256_file(csv_path), "sqlite_sha256": sha256_file(DATA / "iris.sqlite"), "target_hint": "species", "variant": "UCI bezdekIris.data (corrected variant)"}


def build_wine() -> dict[str, Any]:
    raw = _download(WINE_URL)
    text = raw.decode("utf-8")
    df = pd.read_csv(io.StringIO(text), header=None, names=WINE_COLUMNS)
    if len(df) != 178 or df.shape[1] != 14:
        raise ValueError(f"unexpected Wine shape {df.shape}; expected (178, 14)")
    df["wine_class"] = df["wine_class"].astype(int)
    csv_path = DATA / "wine.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    _write_sqlite(df, DATA / "wine.sqlite", "wine")
    return {"name": "wine", "raw_url": WINE_URL, "raw_sha256": hashlib.sha256(raw).hexdigest(), "n_rows": len(df), "n_columns": df.shape[1], "csv_sha256": sha256_file(csv_path), "sqlite_sha256": sha256_file(DATA / "wine.sqlite"), "target_hint": "wine_class"}


def build_messy_demo() -> dict[str, Any]:
    """Create a clearly synthetic messy table for cleaning demonstrations."""

    rows = []
    groups = ["control", "treatment"]
    for i in range(24):
        group = groups[i % 2]
        base = 40 + 3 * (i % 7)
        value: Any = round(base + (1.5 if group == "treatment" else 0.0) + (i % 3 - 1) * 0.4, 2)
        note = "batch-A" if group == "control" else " batch-B "
        if i in {3, 17}:
            value = ""  # missing numeric string
        if i == 9:
            value = "?"  # missing token that keeps the column as text until cleaning
        if i == 12:
            value = "999"  # extreme value to be flagged/capped
        rows.append({"sample_id": f"S{i + 1:03d}", "group": group, "value": value, "note": note})
    # Add two exact duplicates and whitespace noise in a categorical label.
    rows.append(dict(rows[0]))
    rows.append(dict(rows[1]))
    df = pd.DataFrame(rows)
    df["group"] = df["group"].str.title()
    csv_path = DATA / "messy_demo.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    _write_sqlite(df, DATA / "messy_demo.sqlite", "measurements")
    return {"name": "messy_demo", "raw_url": None, "raw_sha256": None, "n_rows": len(df), "n_columns": df.shape[1], "csv_sha256": sha256_file(csv_path), "sqlite_sha256": sha256_file(DATA / "messy_demo.sqlite"), "note": "Synthetic messy data for cleaning demos; not real research data.", "target_hint": "value", "group_hint": "group"}


def write_readme(sources: dict[str, Any]) -> None:
    lines = [
        "# 示例数据说明",
        "",
        "本目录是 **本地验证与演示** 用公开数据副本，**不是**玻尔固定案例的官方数据；正式提交时不得把这些示例产物冒充官方测试结果。",
        "",
        "## 数据来源",
        "",
        "| 数据 | 行×列 | 来源 | 说明 |",
        "|---|---:|---|---|",
        f"| concrete | {sources['concrete']['n_rows']}×{sources['concrete']['n_columns']} | UCI Concrete Compressive Strength（原始 XLS） | 列名规范为 snake_case；目标 `compressive_strength`（MPa） |",
        f"| iris | {sources['iris']['n_rows']}×{sources['iris']['n_columns']} | UCI Iris 的 `bezdekIris.data` 修正版 | 目标 `species`；保留 Bezdek 来源变体；列名规范为 snake_case |",
        f"| wine | {sources['wine']['n_rows']}×{sources['wine']['n_columns']} | UCI Wine | 目标 `wine_class`；列名规范为 snake_case |",
        f"| messy_demo | {sources['messy_demo']['n_rows']}×{sources['messy_demo']['n_columns']} | **合成演示数据** | 用于展示缺失、重复、空白、异常值的清洗；不是真实研究数据 |",
        "",
        "原始文件 URL、原始 SHA-256、构建后的 CSV/SQLite SHA-256 见 `sources.json`。",
        "",
        "## 列名映射",
        "",
        "- Concrete: `cement`（Cement）、`blast_furnace_slag`（Blast Furnace Slag）、`fly_ash`（Fly Ash）、`water`（Water）、`superplasticizer`（Superplasticizer）、`coarse_aggregate`（Coarse Aggregate）、`fine_aggregate`（Fine Aggregate）、`age_days`（Age, day）、`compressive_strength`（Concrete compressive strength, MPa）。",
        "- Iris: `sepal_length_cm`, `sepal_width_cm`, `petal_length_cm`, `petal_width_cm`, `species`。",
        "- Wine: `wine_class`（原第 1 列 Class）, `alcohol`, `malic_acid`, `ash`, `alcalinity_of_ash`, `magnesium`, `total_phenols`, `flavanoids`, `nonflavanoid_phenols`, `proanthocyanins`, `color_intensity`, `hue`, `od280_od315_of_diluted_wines`, `proline`。",
        "",
        "## 复现",
        "",
        "```powershell",
        "python examples\\build_demo_data.py",
        "```",
        "",
        "需要网络与 `xlrd`（读取 Concrete 原始 XLS）。分析运行本身不联网。",
        "",
        "## 引用",
        "",
        "- Concrete: Yeh, I-C. (1998), Modeling of strength of high-performance concrete using artificial neural networks, Cement and Concrete Research 28(12):1797–1808；UCI Machine Learning Repository, https://archive.ics.uci.edu/dataset/165/concrete+compressive+strength 。",
        "- Iris: Fisher, R. A. (1936), The use of multiple measurements in taxonomic problems, Annals of Eugenics 7(2):179–188；UCI Machine Learning Repository, https://archive.ics.uci.edu/dataset/53/iris 。本地采用 UCI `bezdekIris.data` 修正版。",
        "- Wine: Aeberhard, S., Coomans, D., de Vel, O. (1994), Comparative analysis of statistical pattern recognition methods in high dimensional settings, Pattern Recognition 27(8):1065–1077；UCI Machine Learning Repository, https://archive.ics.uci.edu/dataset/109/wine 。",
        "",
    ]
    (DATA / "README.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    trace_id = new_trace_id()
    configure_logging(ROOT.parent / "logs", trace_id=trace_id)
    LOG.info("building demo data trace_id=%s", trace_id)
    sources: dict[str, Any] = {
        "schema_version": "1.0",
        "built_at": now_iso(),
        "note": "Public UCI data copies for local validation only; not the official Bohrium fixed cases.",
        "concrete": build_concrete(),
        "iris": build_iris(),
        "wine": build_wine(),
        "messy_demo": build_messy_demo(),
    }
    write_json(DATA / "sources.json", sources)
    write_readme(sources)
    print("Built demo data in", DATA)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
