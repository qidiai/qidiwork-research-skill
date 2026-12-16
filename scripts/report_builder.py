"""Build a Markdown EDA report draft from the evidence artifacts.

The draft is deliberately conservative: it states what was computed, cites the
evidence files, and distinguishes exploratory associations from causal claims.
Task-specific findings (e.g. answering a particular research question) must be
added by the Agent after reading ``task.md``.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from qidi_io import now_iso, read_json, sha256_file
from qidi_logging import get_logger

LOG = get_logger("qidi.report")

ZH_LABELS = {
    "title": "科研数据分析报告",
    "draft": "自动 EDA 草稿",
    "summary": "摘要",
    "methods": "数据与方法",
    "quality": "数据质量",
    "results": "结果",
    "figures": "图表",
    "limits": "异常与限制",
    "uncertainty": "不确定性",
    "evidence": "复现证据",
    "desc": "描述性统计",
    "group": "组间比较",
    "corr": "相关分析",
    "clean_table": "清洗步骤",
    "numeric_table": "数值变量描述统计",
    "test_table": "分组检验（探索性，BH-FDR 校正）",
    "top_pairs": "最强相关变量对",
    "target_corr": "与目标变量的相关",
    "artifacts": "证据文件与哈希",
    "versions": "运行环境",
}
EN_LABELS = {
    "title": "Research Data Analysis Report",
    "draft": "Automatic EDA draft",
    "summary": "Executive Summary",
    "methods": "Data and Methods",
    "quality": "Data Quality",
    "results": "Results",
    "figures": "Figures",
    "limits": "Anomalies and Limitations",
    "uncertainty": "Uncertainty",
    "evidence": "Reproducibility Evidence",
    "desc": "Descriptive statistics",
    "group": "Group comparisons",
    "corr": "Correlation analysis",
    "clean_table": "Cleaning steps",
    "numeric_table": "Numeric variable summary",
    "test_table": "Group tests (exploratory, BH-FDR adjusted)",
    "top_pairs": "Strongest correlated pairs",
    "target_corr": "Correlations with the target",
    "artifacts": "Evidence files and hashes",
    "versions": "Runtime versions",
}


def _fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return "—"
    if number == 0:
        return "0"
    if abs(number) >= 1_000_000 or abs(number) < 0.001:
        return f"{number:.3e}"
    if abs(number) >= 1000:
        return f"{number:,.2f}"
    return f"{number:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{number:.0f}"


def _fmt_p(value: Any) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number == 0:
        return "<1e-300"
    if number < 0.001:
        return f"{number:.3e}"
    return f"{number:.4f}".rstrip("0").rstrip(".")


def _read_if_exists(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        payload = read_json(path)
        return payload if isinstance(payload, dict) else None
    except Exception as exc:  # noqa: BLE001
        LOG.warning("could not read artifact %s: %s", path, exc)
        return None


def _summary_findings(profile: dict[str, Any] | None, stats: dict[str, Any] | None, cleaning: dict[str, Any] | None, labels: dict[str, str]) -> list[str]:
    findings: list[str] = []
    if profile:
        ds = profile.get("dataset", {})
        n_rows, n_cols = ds.get("n_rows", 0), ds.get("n_columns", 0)
        missing = sum(int(c.get("missing", 0)) for c in profile.get("columns", []))
        missing_rate = missing / (n_rows * n_cols) if n_rows and n_cols else 0.0
        dup = profile.get("duplicates", {}).get("duplicate_rows", 0)
        findings.append(f"数据包含 {n_rows} 行、{n_cols} 列；缺失单元格 {missing} 个（{missing_rate:.1%}），完全重复行 {dup} 行。")
        if cleaning:
            summary = cleaning.get("summary", {})
            steps = summary.get("steps_executed", 0)
            if steps:
                findings.append(f"执行了 {steps} 个显式清洗步骤；行数 {summary.get('original_rows')} → {summary.get('final_rows')}，删除 {summary.get('rows_removed', 0)} 行；规则与逐步变化见 cleaning_log.json。")
            else:
                findings.append("未执行额外清洗步骤；分析使用输入数据的直接副本。")
    if stats:
        tests = [t for t in stats.get("group_tests", []) if t.get("significant_after_fdr")]
        if tests:
            t = sorted(tests, key=lambda item: (item.get("p_value_fdr") if item.get("p_value_fdr") is not None else 1.0))[0]
            effect = _fmt(t.get("effect_size"), 3)
            findings.append(
                f"分组检验中，{t.get('column')} 在 {t.get('group_column')} 各组间的探索性差异经 BH-FDR 校正后显著"
                f"（{t.get('test')}，p_fdr={_fmt_p(t.get('p_value_fdr'))}，效应量={effect}）。"
            )
        elif stats.get("group_tests"):
            findings.append("在 BH-FDR 0.05 阈值下未观察到显著的组间差异；不显著不等于没有差异，需结合样本量与效应量判断。")
        tc = stats.get("correlations", {}).get("target_correlations")
        target = stats.get("parameters", {}).get("target")
        if tc:
            top = sorted(tc, key=lambda item: abs(item.get("pearson_r") or 0), reverse=True)[:3]
            pieces = [f"{item['feature']}（r={_fmt(item.get('pearson_r'), 3)}，p_fdr={_fmt_p(item.get('pearson_p_fdr'))}，n={item.get('n')}）" for item in top]
            findings.append("与目标变量 " + str(target) + " 的 Pearson 相关最强的是：" + "；".join(pieces) + "。")
        elif stats.get("correlations", {}).get("top_pairs"):
            pairs = stats["correlations"]["top_pairs"][:3]
            pieces = [f"{p['a']}–{p['b']}（r={_fmt(p['pearson_r'], 3)}）" for p in pairs]
            findings.append("最强的数值变量相关为：" + "；".join(pieces) + "。相关不代表因果。")
    return findings


def build_report(
    run_dir: str | Path,
    *,
    dataset_id: str | None = None,
    language: str = "zh",
    title: str | None = None,
    citation: str | None = None,
    task_goal: str | None = None,
    report_name: str = "report.md",
) -> str:
    """Write ``report.md`` from artifacts in run_dir and return the Markdown text."""

    run = Path(run_dir)
    labels = ZH_LABELS if language.lower().startswith("zh") else EN_LABELS
    profile = _read_if_exists(run / "profile.json")
    cleaning = _read_if_exists(run / "cleaning_log.json")
    stats = _read_if_exists(run / "stats.json")
    figures = _read_if_exists(run / "figures.json")
    provenance = _read_if_exists(run / "provenance.json")
    if dataset_id is None:
        dataset_id = (profile or {}).get("dataset", {}).get("id") or run.name
    heading = title or f"{dataset_id} — {labels['title']}"

    lines: list[str] = []
    lines.append(f"# {heading}")
    lines.append("")
    lines.append(f"> 状态：**{labels['draft']}**。本报告由 QidiWork Research Analysis Skill 根据证据文件自动生成；任务特定结论需结合 `task.md` 补充。")
    if task_goal:
        lines.append(f"> 任务目标：{task_goal}")
    lines.append("")
    lines.append(f"## {labels['summary']}")
    lines.append("")
    findings = _summary_findings(profile, stats, cleaning, labels)
    if findings:
        for finding in findings:
            lines.append(f"- {finding}")
    else:
        lines.append("- 尚未生成剖析或统计结果；请先执行 profile / stats。")
    lines.append("")

    # Data and methods
    lines.append(f"## {labels['methods']}")
    lines.append("")
    if profile:
        ds = profile.get("dataset", {})
        content = [
            ("数据集 ID", str(dataset_id)),
            ("文件", f"`{ds.get('path')}`"),
            ("格式/表", f"{ds.get('format')} / {ds.get('table')}"),
            ("SHA-256", f"`{ds.get('sha256')}`"),
            ("规模", f"{ds.get('n_rows')} 行 × {ds.get('n_columns')} 列"),
            ("生成时间", str(profile.get("generated_at"))),
        ]
        for key, value in content:
            lines.append(f"- {key}：{value}")
        params = (stats or {}).get("parameters", {})
        lines.append(f"- 分析参数：target={params.get('target')}；group={params.get('group')}；alpha={params.get('alpha')}。")
        lines.append("- 方法：数值摘要、分组检验（两组 Welch t，三组及以上单因素 ANOVA；效应量 + Levene + Kruskal-Wallis 参考）与 Pearson/Spearman 相关；p 值做 BH-FDR 校正。")
        lines.append("- 工具：`scripts/analyze.py`（pandas / scipy / matplotlib）；运行环境见 `provenance.json`。")
    else:
        lines.append("- 未找到 profile.json，无法记录数据来源与方法。")
        lines.append("")
    lines.append("")

    # Data quality
    lines.append(f"## {labels['quality']}")
    lines.append("")
    if profile:
        cols = profile.get("columns", [])
        missing_cols = [c for c in cols if c.get("missing")]
        if missing_cols:
            lines.append("含有缺失值的列：" + "；".join(f"{c['name']}={c['missing']}（{c['missing_rate']:.1%}）" for c in missing_cols) + "。")
        else:
            lines.append("未检测到缺失值。")
        lines.append(f"完全重复行：{profile.get('duplicates', {}).get('duplicate_rows', 0)}。")
        outliers = [c for c in cols if c.get("outlier_count_iqr") and c["outlier_count_iqr"] > 0]
        if outliers:
            lines.append("IQR 异常值（1.5×IQR 规则，仅标记，未自动删除）：" + "；".join(f"{c['name']}={c['outlier_count_iqr']}（{c['outlier_rate_iqr']:.1%}）" for c in outliers) + "。")
        else:
            lines.append("按 1.5×IQR 规则未检测到异常值。")
    else:
        lines.append("未找到数据质量剖析。")
    lines.append("")
    if cleaning:
        summary = cleaning.get("summary", {})
        lines.append(f"{labels['clean_table']}：" if language.lower().startswith("zh") else f"{labels['clean_table']}:")
        lines.append("")
        if cleaning.get("steps"):
            lines.append("| step | op | rows before | rows after | cells changed | main effect |")
            lines.append("|---:|---|---:|---:|---:|---|")
            for step in cleaning["steps"]:
                lines.append(
                    f"| {step.get('step')} | {step.get('op')} | {step.get('rows_before')} | {step.get('rows_after')} | "
                    f"{step.get('cells_changed')} | {_step_effect(step)} |"
                )
        else:
            lines.append("未配置清洗步骤；`cleaning_log.json` 记录了原始行数与列数，`cleaned.csv` 为输入的直接副本。")
        lines.append("")
    if profile and profile.get("warnings"):
        lines.append("数据剖析警告：" if language.lower().startswith("zh") else "Profiling warnings:")
        lines.append("")
        for warning in profile["warnings"]:
            lines.append(f"- {warning}")
        lines.append("")

    # Results
    lines.append(f"## {labels['results']}")
    lines.append("")
    if stats:
        lines.append(f"### {labels['numeric_table']}")
        lines.append("")
        rows = stats.get("numeric_summary", [])
        if rows:
            lines.append("| variable | n | missing | mean | median | sd | min | q1 | q3 | max |")
            lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
            for item in rows:
                lines.append(
                    f"| {item['column']} | {item['n']} | {item['missing']} | {_fmt(item.get('mean'))} | "
                    f"{_fmt(item.get('median'))} | {_fmt(item.get('std'))} | {_fmt(item.get('min'))} | "
                    f"{_fmt(item.get('q1'))} | {_fmt(item.get('q3'))} | {_fmt(item.get('max'))} |"
                )
        else:
            lines.append("没有数值列。")
        lines.append("")
        if stats.get("categorical_summary"):
            lines.append("类别变量概览：" if language.lower().startswith("zh") else "Categorical overview:")
            lines.append("")
            lines.append("| variable | n | unique | top values (count) |")
            lines.append("|---|---:|---:|---|")
            for item in stats["categorical_summary"]:
                tops = "; ".join(f"{v['value']}={v['count']}" for v in item.get("top_values", [])[:5])
                lines.append(f"| {item['column']} | {item['n']} | {item['unique']} | {tops} |")
            lines.append("")
        group = (stats.get("parameters", {}) or {}).get("group")
        if group:
            lines.append(f"### {labels['group']}")
            lines.append("")
            if stats.get("group_summary"):
                sizes = ", ".join(f"{entry['group']}={entry['n']}" for entry in stats["group_summary"])
                lines.append(f"分组样本量（{group}）：{sizes}。")
                lines.append("")
            tests = stats.get("group_tests", [])
            if tests:
                lines.append("| variable | test | n | groups | statistic | p | p_fdr | effect | sig (FDR) |")
                lines.append("|---|---|---:|---:|---:|---:|---:|---:|---|")
                for t in tests:
                    if t.get("skipped"):
                        lines.append(f"| {t.get('column')} | skipped | {t.get('n_total')} | — | — | — | — | — | {t.get('reason', '')} |")
                        continue
                    effect = f"{t.get('effect_size_name', '')}={_fmt(t.get('effect_size'))}"
                    lines.append(
                        f"| {t.get('column')} | {t.get('test')} | {t.get('n_total')} | {len(t.get('groups', []))} | "
                        f"{_fmt(t.get('statistic'))} | {_fmt_p(t.get('p_value'))} | {_fmt_p(t.get('p_value_fdr'))} | {effect} | "
                        f"{'yes' if t.get('significant_after_fdr') else 'no'} |"
                    )
                lines.append("")
                lines.append("_分组检验为探索性；正态性未自动检验，p 值为 BH-FDR 校正后结果；显著不等于因果。_")
                lines.append("")
            else:
                lines.append("未执行分组检验（组数不足、组内样本过少或组数过多）。")
                lines.append("")
        corr = stats.get("correlations", {})
        tc = corr.get("target_correlations")
        if tc:
            lines.append(f"### {labels['target_corr']}")
            lines.append("")
            lines.append("| feature | n | Pearson r | p | p_fdr | Spearman rho |")
            lines.append("|---|---:|---:|---:|---:|---:|")
            for item in tc[:15]:
                lines.append(f"| {item['feature']} | {item.get('n')} | {_fmt(item.get('pearson_r'))} | {_fmt_p(item.get('pearson_p'))} | {_fmt_p(item.get('pearson_p_fdr'))} | {_fmt(item.get('spearman_r'))} |")
            lines.append("")
        pairs = corr.get("top_pairs")
        if pairs:
            lines.append(f"### {labels['top_pairs']}")
            lines.append("")
            lines.append("| a | b | Pearson r | Spearman rho | n |")
            lines.append("|---|---|---:|---:|---:|")
            for item in pairs[:10]:
                lines.append(f"| {item['a']} | {item['b']} | {_fmt(item.get('pearson_r'))} | {_fmt(item.get('spearman_r'))} | {item.get('n_pairwise')} |")
            lines.append("")
        lines.append("_描述性统计与探索性检验的完整数值见 `stats.json`；相关矩阵见 `correlation_pearson.csv` / `correlation_spearman.csv`。_")
        lines.append("")
    else:
        lines.append("未找到 stats.json；请先执行 stats。")
        lines.append("")

    # Figures
    lines.append(f"## {labels['figures']}")
    lines.append("")
    fg = (figures or {}).get("figures", [])
    if fg:
        for index, item in enumerate(fg, start=1):
            path = item.get("path")
            caption = item.get("title", "figure")
            lines.append(f"### Figure {index}: {caption}")
            lines.append("")
            if path:
                lines.append(f"![{caption}]({path})")
            lines.append("")
            lines.append(f"_图源：`{path}`；类型：{item.get('type')}。_")
            lines.append("")
    else:
        lines.append("未生成图表（没有数值列或图表工具不可用）。")
        lines.append("")
    if figures and figures.get("warnings"):
        for warning in figures["warnings"]:
            lines.append(f"- 图表警告：{warning}")
        lines.append("")

    # Limitations
    lines.append(f"## {labels['limits']}")
    lines.append("")
    for assertion in (stats or {}).get("assumptions", []):
        lines.append(f"- {assertion}")
    for warning in (stats or {}).get("warnings", []):
        lines.append(f"- {warning}")
    if cleaning and cleaning.get("warnings"):
        for warning in cleaning["warnings"]:
            lines.append(f"- 清洗：{warning}")
    if not (stats or {}).get("group_tests"):
        lines.append("- 未进行组间检验或未指定 group；不得据此声称组间差异显著或不显著。")
    lines.append("- 未执行回归/因果建模；所有相关与组间差异均为观察性证据，不能直接解释为因果。")
    lines.append("")

    # Uncertainty
    lines.append(f"## {labels['uncertainty']}")
    lines.append("")
    lines.append("- 本报告为通用 EDA 草稿；针对 `task.md` 的具体问题、阈值与业务口径仍待 Agent 逐项确认和补充。")
    lines.append("- 未报告置信区间、测量误差模型或敏感性分析；研究结论需结合领域知识与额外验证。")
    lines.append("- 异常值仅是 IQR 规则下的统计标记，不代表错误值；其处理规则需结合数据字典与研究设计。")
    lines.append("")
    if citation:
        lines.append("## 数据来源与引用" if language.lower().startswith("zh") else "## Data source and citation")
        lines.append("")
        lines.append(citation)
        lines.append("")

    # Reproducibility evidence
    lines.append(f"## {labels['evidence']}")
    lines.append("")
    lines.append("| 文件 | 作用 | SHA-256 |")
    lines.append("|---|---|---|")
    for name, role in [
        ("profile.json", "数据剖析、来源与哈希"),
        ("cleaning_log.json", "清洗规则与逐步变化"),
        ("stats.json", "描述统计、检验与相关结果"),
        ("figures.json", "图表登记"),
        ("provenance.json", "命令、trace_id、软件版本、参数"),
    ]:
        path = run / name
        if path.exists():
            lines.append(f"| `{name}` | {role} | `{sha256_file(path)}` |")
        else:
            lines.append(f"| `{name}` | {role} | 缺失 |")
    if provenance:
        lines.append("")
        lines.append(f"- 运行 trace_id：`{provenance.get('trace_id')}`；命令：`{provenance.get('command')}`；开始时间：{provenance.get('started_at')}。")
        versions = provenance.get("versions", {})
        if versions:
            lines.append("- 软件版本：" + "；".join(f"{k}={v}" for k, v in versions.items() if k != "cwd") + "。")
    lines.append("- 日志：项目 `logs/app-YYYYMMDD.log`（或运行指定 `--log-dir`）；按 trace_id 可检索全流程。")
    lines.append("")
    lines.append("_本报告由脚本从证据文件生成；请勿手工修改报告中的数字而不更新对应统计结果。_")
    lines.append("")

    text = "\n".join(lines)
    target = run / report_name
    target.write_text(text, encoding="utf-8")
    LOG.info("report written path=%s chars=%d language=%s", target, len(text), language)
    return text


def _step_effect(step: dict[str, Any]) -> str:
    op = step.get("op")
    detail = step.get("detail", {})
    if op == "drop_duplicates":
        return f"removed {detail.get('removed', 0)} duplicate rows"
    if op == "impute":
        imputed = detail.get("imputed", {})
        return "; ".join(f"{k}: {v.get('method')}={v.get('value')} ×{v.get('count')}" for k, v in imputed.items())
    if op == "drop_missing":
        return f"removed {detail.get('removed', 0)} rows with missing values"
    if op == "drop_outliers":
        return f"removed {detail.get('removed', 0)} outlier rows"
    if op in {"flag_outliers", "cap_outliers"}:
        out = detail.get("outliers") or detail.get("bounds") or {}
        pieces = []
        for k, v in out.items():
            if isinstance(v, dict):
                pieces.append(f"{k}: {v.get('count', '')}".strip())
        return "; ".join(pieces)[:120]
    if op in {"rename", "drop_columns"}:
        return ", ".join(str(v) for v in step.get("columns_affected", []))[:120]
    if op == "coerce_numeric":
        return "numeric coercion (see detail)"
    if op in {"strip_whitespace", "missing_tokens"}:
        return f"{step.get('cells_changed', 0)} cells changed"
    return ""


__all__ = ["build_report"]
