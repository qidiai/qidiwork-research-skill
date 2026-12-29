"""Build a Markdown EDA report draft from the evidence artifacts.

The draft is deliberately conservative: it states what was computed, cites the
evidence files, and distinguishes exploratory associations from causal claims.
Task-specific findings (e.g. answering a particular research question) must be
added by the Agent after reading ``task.md``.  Both Chinese (``zh``) and English
(``en``) report bodies are generated.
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
    "task_answers": "任务回答",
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
    "task_answers": "Task answers",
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


def _t(is_zh: bool, zh: str, en: str) -> str:
    return zh if is_zh else en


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


def _summary_findings(
    profile: dict[str, Any] | None,
    stats: dict[str, Any] | None,
    cleaning: dict[str, Any] | None,
    *,
    is_zh: bool,
) -> list[str]:
    findings: list[str] = []
    if profile:
        ds = profile.get("dataset", {})
        n_rows, n_cols = ds.get("n_rows", 0), ds.get("n_columns", 0)
        missing_info = profile.get("missing") or {}
        missing = int(missing_info.get("cells", sum(int(c.get("missing", 0)) for c in profile.get("columns", []))))
        missing_rate = float(missing_info.get("rate", missing / (n_rows * n_cols) if n_rows and n_cols else 0.0))
        dup = profile.get("duplicates", {}).get("duplicate_rows", 0)
        findings.append(
            _t(
                is_zh,
                f"数据包含 {n_rows} 行、{n_cols} 列；缺失单元格 {missing} 个（{missing_rate:.1%}），完全重复行 {dup} 行。",
                f"The dataset has {n_rows} rows x {n_cols} columns; {missing} missing cells ({missing_rate:.1%}); {dup} exact duplicate rows.",
            )
        )
        if cleaning:
            summary = cleaning.get("summary", {})
            steps = summary.get("steps_executed", 0)
            if steps:
                findings.append(
                    _t(
                        is_zh,
                        f"执行了 {steps} 个显式清洗步骤；行数 {summary.get('original_rows')} → {summary.get('final_rows')}，删除 {summary.get('rows_removed', 0)} 行；规则与逐步变化见 cleaning_log.json。",
                        f"{steps} explicit cleaning step(s) were applied; rows {summary.get('original_rows')} -> {summary.get('final_rows')}, {summary.get('rows_removed', 0)} removed; see cleaning_log.json for each rule.",
                    )
                )
            else:
                findings.append(
                    _t(
                        is_zh,
                        "未执行额外清洗步骤；分析使用输入数据的直接副本。",
                        "No additional cleaning steps were applied; the analysis uses a direct copy of the input.",
                    )
                )
    if stats:
        alpha = (stats.get("parameters") or {}).get("alpha", 0.05)
        tests = [t for t in stats.get("group_tests", []) if t.get("significant_after_fdr")]
        if tests:
            t = sorted(tests, key=lambda item: (item.get("p_value_fdr") if item.get("p_value_fdr") is not None else 1.0))[0]
            effect = _fmt(t.get("effect_size"), 3)
            findings.append(
                _t(
                    is_zh,
                    f"分组检验中，{t.get('column')} 在 {t.get('group_column')} 各组间的探索性差异经 BH-FDR 校正后显著（{t.get('test')}，p_fdr={_fmt_p(t.get('p_value_fdr'))}，效应量={effect}）。",
                    f"Among group tests, {t.get('column')} differed across {t.get('group_column')} groups after BH-FDR (exploratory; {t.get('test')}, p_fdr={_fmt_p(t.get('p_value_fdr'))}, effect={effect}).",
                )
            )
        elif stats.get("group_tests"):
            alpha_label = f"{float(alpha):g}" if isinstance(alpha, (int, float)) else str(alpha)
            findings.append(
                _t(
                    is_zh,
                    f"在 BH-FDR {alpha_label} 阈值下未观察到显著的组间差异；不显著不等于没有差异，需结合样本量与效应量判断。",
                    f"No group difference was significant at the BH-FDR {alpha_label} threshold; non-significance is not evidence of no difference. Consider sample size and effect size.",
                )
            )
        tc = stats.get("correlations", {}).get("target_correlations")
        target = stats.get("parameters", {}).get("target")
        if tc:
            top = sorted(tc, key=lambda item: abs(item.get("pearson_r") or 0), reverse=True)[:3]
            pieces = [
                _t(
                    is_zh,
                    f"{item['feature']}（r={_fmt(item.get('pearson_r'), 3)}，p_fdr={_fmt_p(item.get('pearson_p_fdr'))}，n={item.get('n')}）",
                    f"{item['feature']} (r={_fmt(item.get('pearson_r'), 3)}, p_fdr={_fmt_p(item.get('pearson_p_fdr'))}, n={item.get('n')})",
                )
                for item in top
            ]
            findings.append(
                _t(
                    is_zh,
                    "与目标变量 " + str(target) + " 的 Pearson 相关最强的是：" + "；".join(pieces) + "。",
                    "Strongest Pearson correlations with target " + str(target) + ": " + "; ".join(pieces) + ".",
                )
            )
        elif stats.get("correlations", {}).get("top_pairs"):
            pairs = stats["correlations"]["top_pairs"][:3]
            pieces = [f"{p['a']}–{p['b']} (r={_fmt(p['pearson_r'], 3)})" for p in pairs]
            findings.append(
                _t(
                    is_zh,
                    "最强的数值变量相关为：" + "；".join(pieces) + "。相关不代表因果。",
                    "Strongest numeric correlations: " + "; ".join(pieces) + ". Correlation does not imply causation.",
                )
            )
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
    is_zh = language.lower().startswith("zh")
    labels = ZH_LABELS if is_zh else EN_LABELS
    profile = _read_if_exists(run / "profile.json")
    cleaning = _read_if_exists(run / "cleaning_log.json")
    stats = _read_if_exists(run / "stats.json")
    figures = _read_if_exists(run / "figures.json")
    provenance = _read_if_exists(run / "provenance.json")
    task_brief = _read_if_exists(run / "task_brief.json")
    if dataset_id is None:
        dataset_id = (profile or {}).get("dataset", {}).get("id") or run.name
    heading = title or f"{dataset_id} — {labels['title']}"

    lines: list[str] = []
    lines.append(f"# {heading}")
    lines.append("")
    lines.append(
        _t(
            is_zh,
            f"> 状态：**{labels['draft']}**。本报告由 QidiWork Research Analysis Skill 根据证据文件自动生成；任务特定结论需结合 `task.md` 补充。",
            f"> Status: **{labels['draft']}**. This report was generated from evidence artifacts by QidiWork Research Analysis Skill; task-specific conclusions must be added after reading `task.md`.",
        )
    )
    if task_goal:
        lines.append(_t(is_zh, f"> 任务目标：{task_goal}", f"> Task goal: {task_goal}"))
    lines.append("")
    lines.append(f"## {labels['summary']}")
    lines.append("")
    findings = _summary_findings(profile, stats, cleaning, is_zh=is_zh)
    if findings:
        for finding in findings:
            lines.append(f"- {finding}")
    else:
        lines.append(_t(is_zh, "- 尚未生成剖析或统计结果；请先执行 profile / stats。", "- No profile or statistics yet; run profile / stats first."))
    lines.append("")

    # Task answers: the generic pipeline cannot know what task.md asks. This
    # explicit draft must be replaced before the strict final gate can pass.
    lines.append(f"## {labels['task_answers']}")
    lines.append("")
    lines.append(
        _t(
            is_zh,
            "> 任务回答草稿：本节尚未回答 `task.md` 的具体问题。请逐项写出问题、结论、对应证据与限制，并替换本段。",
            "> Task-answer draft: this section has not yet answered the specific questions in `task.md`. Replace this paragraph with question-by-question answers, evidence and limitations.",
        )
    )
    lines.append("")
    if isinstance(task_brief, dict) and (task_brief.get("questions") or task_brief.get("output_contract_required_fields")):
        if task_brief.get("questions"):
            lines.append(
                _t(
                    is_zh,
                    "**`task.md` 中待核对的问题/要求（机械摘录，不是答案）**",
                    "**Questions/requirements extracted from `task.md` (mechanical extract, not answers)**",
                )
            )
            lines.append("")
            for index, question in enumerate(task_brief.get("questions", [])[:8], 1):
                lines.append(f"{index}. {question}")
            lines.append("")
        fields = task_brief.get("output_contract_required_fields") or []
        if fields:
            lines.append(
                _t(
                    is_zh,
                    "**`output_contract` 必填顶层字段**：" + "、".join(f"`{field}`" for field in fields),
                    "**Required top-level `output_contract` fields**: " + ", ".join(f"`{field}`" for field in fields),
                )
            )
            lines.append("")

    # Data and methods
    lines.append(f"## {labels['methods']}")
    lines.append("")
    if profile:
        ds = profile.get("dataset", {})
        content = [
            (_t(is_zh, "数据集 ID", "Dataset ID"), str(dataset_id)),
            (_t(is_zh, "文件", "File"), f"`{ds.get('path')}`"),
            (_t(is_zh, "格式/表", "Format / table"), f"{ds.get('format')} / {ds.get('table')}"),
            ("SHA-256", f"`{ds.get('sha256')}`"),
            (_t(is_zh, "规模", "Shape"), _t(is_zh, f"{ds.get('n_rows')} 行 × {ds.get('n_columns')} 列", f"{ds.get('n_rows')} rows x {ds.get('n_columns')} columns")),
            (_t(is_zh, "生成时间", "Generated at"), str(profile.get("generated_at"))),
        ]
        for key, value in content:
            lines.append(f"- {key}: {value}")
        params = (stats or {}).get("parameters", {})
        if stats and stats.get("shape"):
            shape = stats["shape"]
            lines.append(
                _t(
                    is_zh,
                    f"- 分析样本：{shape.get('n_rows')} 行 × {shape.get('n_columns')} 列；清洗前为 {ds.get('n_rows')} 行 × {ds.get('n_columns')} 列。",
                    f"- Analysis sample: {shape.get('n_rows')} rows x {shape.get('n_columns')} columns; before cleaning: {ds.get('n_rows')} rows x {ds.get('n_columns')} columns.",
                )
            )
        lines.append(_t(is_zh, f"- 分析参数：target={params.get('target')}；group={params.get('group')}；alpha={params.get('alpha')}。", f"- Analysis parameters: target={params.get('target')}; group={params.get('group')}; alpha={params.get('alpha')}."))
        materials = ((provenance or {}).get("discovery") or {}).get("materials") or []
        if materials:
            names = "、".join(f"`{item.get('relative_path')}`" for item in materials[:12])
            lines.append(
                _t(
                    is_zh,
                    f"- 参考材料（分析前须核对原文）：{names}。字段语义、单位或纳排约束以材料原文为准。",
                    f"- Reference materials (read and verify before analysis): {names}. Field semantics, units and inclusion rules follow the source materials.",
                )
            )
        lines.append(_t(is_zh, "- 显著性阈值与多重比较：alpha 见分析参数；组间检验与目标相关采用 BH-FDR 校正，效应量、样本量与不确定性一并报告。", "- Significance threshold: alpha is shown in analysis parameters; group tests and target correlations use BH-FDR adjustment, with effect sizes, sample sizes and uncertainty reported."))
        lines.append(_t(is_zh, "- 方法：数值摘要、分组检验（两组 Welch t，三组及以上单因素 ANOVA；效应量、Levene 方差齐性、Kruskal-Wallis 参考与分组 Shapiro-Wilk 正态性检查）与 Pearson/Spearman 相关；p 值做 BH-FDR 校正；两组均值差与 Pearson r 在适用时给出近似 95% CI。", "- Methods: numeric summaries; group tests (Welch t for two groups, one-way ANOVA for 3+ groups; effect sizes, Levene variance check, Kruskal-Wallis reference and per-group Shapiro-Wilk normality checks); Pearson/Spearman correlations; BH-FDR adjusted p-values; approximate 95% CIs for two-group mean differences and Pearson r where applicable."))
        lines.append(_t(is_zh, "- 工具：`scripts/analyze.py`（pandas / scipy / matplotlib）；运行环境见 `provenance.json`。", "- Tools: `scripts/analyze.py` (pandas / scipy / matplotlib); runtime versions are recorded in `provenance.json`."))
    else:
        lines.append(_t(is_zh, "- 未找到 profile.json，无法记录数据来源与方法。", "- profile.json was not found; data source and methods cannot be recorded."))
    lines.append("")

    # Data quality
    lines.append(f"## {labels['quality']}")
    lines.append("")
    if profile:
        cols = profile.get("columns", [])
        missing_cols = [c for c in cols if c.get("missing")]
        if missing_cols:
            lines.append(
                _t(
                    is_zh,
                    "含有缺失值的列：" + "；".join(f"{c['name']}={c['missing']}（{c['missing_rate']:.1%}）" for c in missing_cols) + "。",
                    "Columns with missing values: " + "; ".join(f"{c['name']}={c['missing']} ({c['missing_rate']:.1%})" for c in missing_cols) + ".",
                )
            )
        else:
            lines.append(_t(is_zh, "未检测到缺失值。", "No missing values were detected."))
        lines.append(_t(is_zh, f"完全重复行：{profile.get('duplicates', {}).get('duplicate_rows', 0)}。", f"Exact duplicate rows: {profile.get('duplicates', {}).get('duplicate_rows', 0)}."))
        outliers = [c for c in cols if c.get("outlier_count_iqr") and c["outlier_count_iqr"] > 0]
        if outliers:
            lines.append(
                _t(
                    is_zh,
                    "IQR 异常值（1.5×IQR 规则，仅标记，未自动删除）：" + "；".join(f"{c['name']}={c['outlier_count_iqr']}（{c['outlier_rate_iqr']:.1%}）" for c in outliers) + "。",
                    "IQR outliers (1.5xIQR rule, flagged only, not automatically removed): " + "; ".join(f"{c['name']}={c['outlier_count_iqr']} ({c['outlier_rate_iqr']:.1%})" for c in outliers) + ".",
                )
            )
        else:
            lines.append(_t(is_zh, "按 1.5×IQR 规则未检测到异常值。", "No outliers were detected under the 1.5xIQR rule."))
    else:
        lines.append(_t(is_zh, "未找到数据质量剖析。", "Data quality profile was not found."))
    lines.append("")
    if cleaning:
        summary = cleaning.get("summary", {})
        lines.append(f"{labels['clean_table']}:")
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
            lines.append(_t(is_zh, "未配置清洗步骤；`cleaning_log.json` 记录了原始行数与列数，`cleaned.csv` 为输入的直接副本。", "No cleaning steps were configured; `cleaning_log.json` records original row/column counts and `cleaned.csv` is a direct copy of the input."))
        lines.append("")
    if profile and profile.get("warnings"):
        lines.append(_t(is_zh, "数据剖析警告：", "Profiling warnings:"))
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
            lines.append(_t(is_zh, "没有数值列。", "No numeric columns."))
        lines.append("")
        if stats.get("categorical_summary"):
            lines.append(_t(is_zh, "类别变量概览：", "Categorical overview:"))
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
                lines.append(_t(is_zh, f"分组样本量（{group}）：{sizes}。", f"Group sizes ({group}): {sizes}."))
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
                ci_items = [t for t in tests if not t.get("skipped") and t.get("mean_difference_ci95")]
                if ci_items:
                    pieces = []
                    for t in ci_items[:8]:
                        ci = t.get("mean_difference_ci95") or [None, None]
                        pieces.append(
                            f"{t.get('column')}: {_fmt(t.get('mean_difference'))} "
                            f"[{_fmt(ci[0])}, {_fmt(ci[1])}]"
                        )
                    more = "" if len(ci_items) <= 8 else _t(is_zh, f" 等 {len(ci_items)} 项", f" ({len(ci_items)} items)")
                    lines.append(
                        _t(
                            is_zh,
                            "- 两组均值差（第二组 − 第一组）及近似 95% CI：" + "；".join(pieces) + more + "。",
                            "- Two-group mean differences (second - first) with approximate 95% CIs: " + "; ".join(pieces) + more + ".",
                        )
                    )
                    lines.append("")
                contrasts = [item for item in (stats.get("contrasts") or []) if not item.get("skipped")]
                if contrasts:
                    lines.append(
                        _t(
                            is_zh,
                            "**定向对比（left − right，按 `--contrast` 指定顺序；双侧 Welch t；p 值未校正，多重对比另见 BH-FDR）**",
                            "**Directional contrasts (left − right, in the order supplied to `--contrast`; two-sided Welch t; unadjusted p; BH-FDR also reported)**",
                        )
                    )
                    lines.append("")
                    lines.append("| contrast | n_left | n_right | mean_left | mean_right | difference | 95% CI | Welch p | p_fdr | Cohen's d |")
                    lines.append("|---|---:|---:|---:|---:|---:|---|---:|---:|---:|")
                    for item in contrasts[:12]:
                        ci = item.get("ci95") or item.get("mean_difference_ci95") or [None, None]
                        ci_text = f"[{_fmt(ci[0])}, {_fmt(ci[1])}]" if len(ci) == 2 else "—"
                        lines.append(
                            f"| {item.get('left')} − {item.get('right')} | {item.get('n_left')} | {item.get('n_right')} | "
                            f"{_fmt(item.get('mean_left'))} | {_fmt(item.get('mean_right'))} | {_fmt(item.get('difference'))} | "
                            f"{ci_text} | {_fmt_p(item.get('p_value'))} | {_fmt_p(item.get('p_value_fdr'))} | {_fmt(item.get('effect_size'))} |"
                        )
                    lines.append("")
                lines.append(_t(is_zh, "_分组检验为探索性；分组 Shapiro-Wilk 结果见 `stats.json` 的 `normality_checks`，p 值为 BH-FDR 校正后结果；显著不等于因果。_", "_Group tests are exploratory; per-group Shapiro-Wilk results are in `stats.json` under `normality_checks`; p-values are BH-FDR adjusted; significance is not causation._"))
                lines.append("")
            else:
                lines.append(_t(is_zh, "未执行分组检验（组数不足、组内样本过少或组数过多）。", "No group tests were run (fewer than two groups, groups too small, or too many levels)."))
                lines.append("")
        corr = stats.get("correlations", {})
        tc = corr.get("target_correlations")
        if tc:
            lines.append(f"### {labels['target_corr']}")
            lines.append("")
            if any(item.get("pearson_r_ci95") for item in tc):
                lines.append("| feature | n | Pearson r (95% CI) | p | p_fdr | Spearman rho |")
                lines.append("|---|---:|---:|---:|---:|---:|")
                for item in tc[:15]:
                    ci = item.get("pearson_r_ci95") or [None, None]
                    r_text = f"{_fmt(item.get('pearson_r'))} [{_fmt(ci[0])}, {_fmt(ci[1])}]"
                    lines.append(f"| {item['feature']} | {item.get('n')} | {r_text} | {_fmt_p(item.get('pearson_p'))} | {_fmt_p(item.get('pearson_p_fdr'))} | {_fmt(item.get('spearman_r'))} |")
            else:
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
        lines.append(_t(is_zh, "_描述性统计与探索性检验的完整数值见 `stats.json`；相关矩阵见 `correlation_pearson.csv` / `correlation_spearman.csv`。_", "_Full values are in `stats.json`; correlation matrices are in `correlation_pearson.csv` / `correlation_spearman.csv`._"))
        lines.append("")
    else:
        lines.append(_t(is_zh, "未找到 stats.json；请先执行 stats。", "stats.json was not found; run stats first."))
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
            lines.append(_t(is_zh, f"_图源：`{path}`；类型：{item.get('type')}。_", f"_Source: `{path}`; type: {item.get('type')}._"))
            lines.append("")
    else:
        lines.append(_t(is_zh, "未生成图表（没有数值列或图表工具不可用）。", "No figures were generated (no numeric columns or plotting unavailable)."))
        lines.append("")
    if figures and figures.get("warnings"):
        for warning in figures["warnings"]:
            lines.append(_t(is_zh, f"- 图表警告：{warning}", f"- Figure warning: {warning}"))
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
            lines.append(_t(is_zh, f"- 清洗：{warning}", f"- Cleaning: {warning}"))
    if not (stats or {}).get("group_tests"):
        lines.append(_t(is_zh, "- 未进行组间检验或未指定 group；不得据此声称组间差异显著或不显著。", "- No group test was run or no group was specified; do not claim group differences are significant or absent."))
    lines.append(_t(is_zh, "- 未执行回归/因果建模；所有相关与组间差异均为观察性证据，不能直接解释为因果。", "- No regression or causal model was fitted; all correlations and group differences are observational and must not be interpreted as causal."))
    lines.append("")

    # Uncertainty
    lines.append(f"## {labels['uncertainty']}")
    lines.append("")
    lines.append(_t(is_zh, "- 本报告为通用 EDA 草稿；针对 `task.md` 的具体问题、阈值与业务口径仍待 Agent 逐项确认和补充。", "- This is a generic EDA draft; task-specific questions, thresholds and definitions in `task.md` still need to be confirmed and added by the Agent."))
    lines.append(_t(is_zh, "- 仅对两组均值差与 Pearson 相关给出近似 95% 置信区间；其余统计量、测量误差模型与敏感性分析仍不完整，结论需结合领域知识与额外验证。", "- Approximate 95% CIs are reported only for two-group mean differences and Pearson correlations; other statistics, measurement-error models and sensitivity analyses remain incomplete, so conclusions need domain knowledge and further validation."))
    lines.append(_t(is_zh, "- 异常值仅是 IQR 规则下的统计标记，不代表错误值；其处理规则需结合数据字典与研究设计。", "- IQR outliers are statistical flags, not proven errors; handling rules must consider the data dictionary and study design."))
    lines.append("")
    if citation:
        lines.append("## 数据来源与引用" if is_zh else "## Data source and citation")
        lines.append("")
        lines.append(citation)
        lines.append("")

    # Reproducibility evidence
    lines.append(f"## {labels['evidence']}")
    lines.append("")
    lines.append(_t(is_zh, "| 文件 | 作用 | SHA-256 |", "| File | Role | SHA-256 |"))
    lines.append("|---|---|---|")
    role_rows = [
        ("profile.json", _t(is_zh, "数据剖析、来源与哈希", "data profile, source and hashes")),
        ("source_snapshot.csv", _t(is_zh, "原始数据快照（含 _source_row）", "raw data snapshot with _source_row")),
        ("cleaning_log.json", _t(is_zh, "清洗规则与逐步变化", "cleaning rules and step-by-step changes")),
        ("row_audit.csv", _t(is_zh, "逐行来源与排除审计", "source-row and removal audit")),
        ("stats.json", _t(is_zh, "描述统计、检验与相关结果", "descriptive statistics, tests and correlations")),
        ("figures.json", _t(is_zh, "图表登记", "figure registry")),
        ("provenance.json", _t(is_zh, "命令、trace_id、软件版本、参数", "commands, trace_id, versions, parameters")),
    ]
    for name, role in role_rows:
        path = run / name
        if path.exists():
            lines.append(f"| `{name}` | {role} | `{sha256_file(path)}` |")
        else:
            lines.append(f"| `{name}` | {role} | {_t(is_zh, '缺失', 'missing')} |")
    points_path = run / "figures" / "target_scatter_points.csv"
    if points_path.exists():
        lines.append(
            f"| `figures/target_scatter_points.csv` | {_t(is_zh, '散点图逐点数据与源行映射', 'scatter point data with source rows')} | `{sha256_file(points_path)}` |"
        )
    lines.append("")
    lines.append(
        _t(
            is_zh,
            "- 独立核验：`assemble` 会自动重读原始输入、重放清洗、复算统计并逐点核对散点；`success` 要求严格 QA 与独立核验同时通过，结果见 `verification_report.json` / `.md`。同一次封装还会写入 `audit_trail.md`、`reproduce.md` 和 `code/` 代码快照。",
            "- Independent verification: `assemble` re-reads raw input, replays cleaning, recomputes statistics and audits plotted points; `success` requires both strict QA and this verifier, recorded in `verification_report.json`/`.md`. The same assembly also writes `audit_trail.md`, `reproduce.md` and the `code/` snapshot.",
        )
    )
    if provenance:
        lines.append("")
        commands = provenance.get("commands") or []
        command_text = commands[-1].get("command") if commands and isinstance(commands[-1], dict) else provenance.get("command")
        lines.append(
            _t(
                is_zh,
                f"- 报告生成时的运行 trace_id：`{provenance.get('trace_id')}`；报告生成时最近命令：`{command_text}`；开始时间：{provenance.get('started_at')}。后续封装命令与完整历史以 `provenance.json` 为准，无需为更新此处而改动报告。",
                f"- Trace id at report generation: `{provenance.get('trace_id')}`; last command at report generation: `{command_text}`; started_at: {provenance.get('started_at')}. Later assembly commands and full history are authoritative in `provenance.json`; do not edit the report just to update this line.",
            )
        )
        versions = provenance.get("versions", {})
        if versions:
            lines.append(_t(is_zh, "- 软件版本：", "- Software versions: ") + "; ".join(f"{k}={v}" for k, v in versions.items() if k != "cwd") + ".")
    lines.append(_t(is_zh, "- 日志：项目 `logs/app-YYYYMMDD.log`（或运行指定 `--log-dir`）；按 trace_id 可检索全流程。", "- Logs: `logs/app-YYYYMMDD.log` (or the run's `--log-dir`); search by trace_id for the full trail."))
    lines.append("")
    lines.append(_t(is_zh, "_本报告由脚本从证据文件生成；请勿手工修改报告中的数字而不更新对应统计结果。_", "_This report was generated from evidence files; do not edit numbers without updating the corresponding results._"))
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
    if op == "convert_units":
        return f"{detail.get('column')}: {detail.get('rows_converted', 0)} value(s) converted to {detail.get('to')}"[:120]
    if op in {"strip_whitespace", "missing_tokens"}:
        return f"{step.get('cells_changed', 0)} cells changed"
    return ""


__all__ = ["build_report"]
