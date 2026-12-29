# Minimal example（最小调用示例）

> **这是用合成数据演示调用方式与输出结构的最小示例，不是正式案例结果，也不是科研真实数据。** 正式测试由平台提供固定案例；本示例只用于验证接口和完整流程。

## 1. 输入（示例）

`templates/minimal_example.csv`（12 行、4 列；合成）：

```csv
sample_id,group,value,score
S001,control,10.1,21.0
...
S006,control,10.9,22.7
S007,treatment,12.4,26.1
...
S012,treatment,12.9,27.0
```

## 2. 调用

在 Skill 根目录（平台通常为 `/skills/weekly-skill`）执行：

```bash
python scripts/analyze.py pipeline \
  --id minimal_example \
  --input templates/minimal_example.csv \
  --out /app/work/minimal_example \
  --target value --group group \
  --language zh \
  --citation "Synthetic minimal example for Skill demonstration; not research data"
```

本地仓库中可把 `--out` 换成 `examples/runs/minimal_example`（需先有写权限；平台建议写 `/app/work` 或 `/app/output`）。

## 3. 示意输出（示例）

退出码 0；产物目录含 `profile.json/md`、`source_snapshot.csv`、`task_brief.json/md`、`cleaned.csv`、`cleaning_log.json`（0 步清洗）、`row_audit.csv`、`stats.json`、`correlation_*.csv`、`figures/*.png`、`figures.json`、`figures/target_scatter_points.csv`、`report.md`、`qa_report.json`、`verification_report.json/md`、`audit_trail.md`、`reproduce.md`、`code/`、`provenance.json`、`result.json`。

`result.json` 的关键值（示例；实际数值由输入数据计算）：

```json
{
  "case_id": "minimal_example",
  "status": "partial",
  "summary": {"n_rows": 12, "n_columns": 4, "raw_n_rows": 12, "raw_n_columns": 4, "language": "zh", "report": "report.md", "qa_passed": true},
  "results": {
    "parameters": {"target": "value", "group": "group", "alpha": 0.05},
    "headline": {
      "missing_cells": 0,
      "duplicate_rows": 0,
      "cleaning_steps": 0,
      "group_tests_performed": 2,
      "significant_after_fdr": [
        {"column": "value", "group": "group", "test": "welch_t", "p_fdr": 0.00048, "effect_size": 3.017},
        {"column": "score", "group": "group", "test": "welch_t", "p_fdr": 0.00039, "effect_size": 3.443}
      ],
      "top_target_correlations": [{"feature": "score", "n": 12, "pearson_r": 0.995}]
    }
  },
  "qa": {"passed": true, "summary": {"pass": 8, "warn": 1, "fail": 0}},
  "uncertainty": {"level": "exploratory", "note": "Group tests and correlations are exploratory; no causal claim is made. ..."}
}
```

`report.md` 会报告：`control` n=6，`value` 均值 11.133（SD 0.739）；`treatment` n=6，均值 13.117（SD 0.564）；Welch t = -5.226，p_fdr = 0.000483，Cohen's d = 3.017（示例数据仅为演示，n 很小，不作为研究结论）。
`qa_report.json` 为 `passed=true`（8 pass / 1 warn / 0 fail；唯一 warn 是 `task_completion`，提示还是草稿），`verification_report.json` 为 7/7 通过；`status=partial` 是因为它只完成通用 EDA，还没有任务特定的研究结论。正式使用时由 Agent 按 task.md 填写「任务回答」、清理草稿标记，再通过 `verify`、`qa --strict` 与 `assemble --status success`。

## 4. 如何按任务修改

1. 将 `templates/minimal_example.csv` 换成真实输入（CSV 或 SQLite；SQLite 加 `--table`）。
2. 改 `task.md` 相关问题、target/group、单位和语言；不要照搬本示例的参数。
3. 依据 `profile` 判断是否需要清洗，写自己的清洗配置；不要照搬示例（示例是 0 步清洗）。
4. 按 `SKILL.md` 第 3–5 节补任务特定分析、填写「任务回答」与 QA，最后通过 `verify`、`qa --strict` 与 `assemble --status success`，并按 `/input/case.json` 的 `output_contract` 补齐 result 字段。

> 示意输出不是正式评分或白板对照结果；本 Skill 的三组增益需按 `SUBMISSION.md` 的对照协议实测后填写。
