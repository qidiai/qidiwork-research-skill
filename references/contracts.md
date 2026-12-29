# 数据与产物契约

本文件补充 `SKILL.md` 的输出字段定义，方便 Agent 或下游程序核对。`scripts/analyze.py` 生成的文件均用 UTF-8；JSON 中的非有限浮点会写为 `null`。

## 1. 输入

`profile`/`pipeline` 支持省略 `--input`（或传 `--input auto`）自动发现输入：优先显式文件，其次 `--input-dir` / `QIDI_INPUT_DIR` / `/input` / `./input`。`case.json` 的输入类路径引用优先；唯一候选自动选中；多候选且无引用时报错并列出候选。`--id` 省略时取 `case_id` 或数据文件名；`--out` 省略时依次取 `/app/output`、`/app/work/<id>`、`./runs/<id>`。`discover` 只输出输入与契约摘要。支持的数据格式：

- `.csv` / `.tsv`：UTF-8（含 BOM）优先，回退 utf-8、gb18030、latin-1。
- `.json`（记录数组或列字典）、`.jsonl` / `.ndjson`。
- `.sqlite` / `.sqlite3` / `.db`：以只读模式打开并设置 `PRAGMA query_only=ON`。数据库只有一个用户表时可省略 `--table`；多表必须 `--table`，未知表会报错并列出可用表。`--sql` 仅接受 `SELECT` / `WITH` 只读查询（与 `--table` 二选一）。
- `.xlsx` / `.xls`：需安装对应 pandas 引擎（未列入当前核心验收）。

`--out` / `--run-dir` 保存全部产物。**新输入用新 run 目录**，避免上一次的 stats/report 残留造成证据不一致。

## 2. profile.json

```json
{
  "schema_version": "1.0",
  "generated_at": "ISO-8601 with offset",
  "dataset": {"id": "...", "path": "...", "format": "csv", "sha256": "...", "size_bytes": 0, "table": null, "sql": null, "tables": null, "table_row_counts": null, "n_rows": 0, "n_columns": 0,
              "snapshot": {"path": "source_snapshot.csv", "sha256": "...", "rows": 0, "columns": 0, "row_column": "_source_row", "note": "..."}},
  "shape": {"n_rows": 0, "n_columns": 0},
  "column_kind_counts": {"numeric": 0, "categorical": 0},
  "columns": [{"name": "...", "dtype": "...", "kind": "numeric|categorical|text|identifier|datetime", "non_null": 0, "missing": 0, "missing_rate": 0.0, "unique": 0, "flags": [], "mean": 0.0, "std": 0.0, "outlier_count_iqr": 0}],
  "duplicates": {"duplicate_rows": 0, "duplicate_row_rate": 0.0, "duplicate_columns": []},
  "missing": {"cells": 0, "rate": 0.0},
  "candidate_targets": ["..."],
  "candidate_groups": ["..."],
  "warnings": ["..."],
  "suggestions": ["..."],
  "experience_hints": [{"record_id": "...", "tier": "long", "text": "...", "disclaimer": "..."}]
}
```

- `kind` 为启发式：数值 dtype → numeric；datetime → datetime；唯一值低 → categorical；唯一值高且平均长度 ≤32 → identifier，>32 → text，长文本 → text。最终类型需结合数据字典确认。
- `flags` 可能值：`has_missing`, `high_missing`（≥30%）, `constant`, `unique_per_row`, `id_like`, `possible_id_numeric`, `looks_numeric_as_text`, `has_surrounding_whitespace`。
- `outlier_*` 为 1.5×IQR 规则的描述统计，不是错误判定；只计非空数值。
- `experience_hints` 来自本地 seed 经验库，仅提示，不是数据证据。
- `dataset.sql` 记录 SQLite `--sql` 的实际查询；`dataset.snapshot` 指向 `source_snapshot.csv`（解析后的原始行 + 1 起 `_source_row`）。快照是便于复核的值快照，原文件字节与哈希仍以 `dataset.sha256` 为准。

## 3. cleaning_log.json

```json
{
  "schema_version": "1.0",
  "generated_at": "...",
  "dataset_id": "...",
  "input_path": "...",
  "input_sha256": "...",
  "output_path": "...",
  "output_sha256": "...",
  "table": null,
  "config": {"steps": []},
  "steps": [
    {"step": 1, "op": "drop_duplicates", "params": {"subset": ["sample_id"], "keep": "first"},
     "rows_before": 26, "rows_after": 24, "rows_changed": -2,
     "missing_before": 2, "missing_after": 2,
     "cells_changed": 0, "columns_affected": [], "detail": {"subset": ["sample_id"], "keep": "first", "removed": 2}}
  ],
  "summary": {
    "original_rows": 26, "final_rows": 24, "rows_removed": 2,
    "original_columns": [], "final_columns": [], "added_columns": [], "removed_columns": [],
    "original_missing_cells": 2, "final_missing_cells": 0, "missing_delta": -2,
    "original_duplicate_rows": 2, "final_duplicate_rows": 0, "steps_executed": 7
  },
  "warnings": [],
  "note": "No cleaning is performed unless listed in config.steps."
}
```

- `cells_changed` 表示该步直接改动的单元格数（去重/删行另由 `rows_changed`/`detail.removed` 描述；`coerce_numeric` 对非数值 dtype 统计所有被转换的非空单元格，包含无法解析而变缺失的个例）。
- `convert_units`：`{"op":"convert_units","column":"density","unit_col":"unit","to":"g/mL","factors":{"g/mL":1,"mg/mL":0.001}}` 按 `factors[源单位]/factors[目标单位]` 换算；`unit_col` 中非空测量缺单位或未知单位直接抛 `CleaningError`，成功后 `unit_col` 改为目标单位；无 `unit_col` 时用 `from`+`to` 固定换算。`detail` 记录 `rows_converted`、`factor` 或 `unit_counts_source`；不改变行数，verify 重放时一并执行。
- 默认零步骤也写 log，`cleaned.csv` 是输入副本（BOM 可能不同，内容等价；哈希以 `cleaning_log.output_sha256` 为准）。
- `row_audit.csv`：每个输入数据行一行，列为 `source_row`（原始读入表的数据行号，1 起，不等于物理文件行号）、`outcome`（kept/removed）、`analysis_row`（保留行在 cleaned.csv 的 1 起行号；移除为空）、`reason`（`kept after cleaning` 或 `step N: op`）。`cleaning_log.steps[].removed_source_rows` 给出每步移除的原始行号；各清洗 op 保留原始索引，不再 reset index。
- 使用 SQLite `--sql` 时，`cleaning_log.sql` 记录实际查询文本；`clean` 清洗查询结果而非原始表；`table` 为空。`verify` 会重放该 SQL 与清洗配置并比对 cleaned.csv。
- 失败步骤直接抛 `CleaningError`，不会写“成功”的日志。未知 op、缺列、无效参数必须修正后重跑。

## 4. stats.json

```json
{
  "schema_version": "1.0",
  "dataset": {"id": "...", "input_sha256": "...", "analysis_path": "...", "analysis_sha256": "..."},
  "parameters": {"target": "species", "group": "species", "alpha": 0.05},
  "shape": {"n_rows": 150, "n_columns": 5},
  "numeric_columns": ["..."], "categorical_columns": ["..."],
  "numeric_summary": [{"column": "...", "n": 150, "missing": 0, "mean": 0.0, "median": 0.0, "std": 0.0, "min": 0.0, "q1": 0.0, "q3": 0.0, "max": 0.0, "skew": 0.0}],
  "categorical_summary": [{"column": "...", "n": 150, "missing": 0, "unique": 3, "top_values": [{"value": "...", "count": 50}]}],
  "group_summary": [{"group": "...", "n": 50, "stats": {"col": {"n": 50, "mean": 0.0, "std": 0.0, "median": 0.0}}}],
  "group_tests": [
    {"column": "petal_length_cm", "group_column": "species", "test": "one_way_anova",
     "n_total": 150, "groups": [{"group": "...", "n": 50, "mean": 0.0, "std": 0.0}],
     "statistic": 1180.16, "p_value": 2.857e-91, "p_value_fdr": 1.143e-90,
     "effect_size_name": "eta_squared", "effect_size": 0.941,
     "levene_statistic": 0.0, "levene_p_value": 0.0, "kruskal_statistic": 0.0, "kruskal_p_value": 0.0,
     "normality_checks": [{"group": "setosa", "n": 50, "method": "shapiro_wilk", "statistic": 0.97, "p_value": 0.2}],
     "alpha": 0.05, "significant_after_fdr": true,
     "assumptions": ["exploratory; per-group Shapiro-Wilk checks are reported when 3<=n<=5000; tests assume approximate normality or adequate sample size"]}
  ],
  "contrasts": [
    {"column": "value", "group_column": "group", "left": "treatment", "right": "control", "direction": "left - right",
     "n_left": 24, "n_right": 24, "mean_left": 0.0, "mean_right": 0.0,
     "difference": 0.0, "ci95": [0.0, 0.0], "mean_difference_ci95": [0.0, 0.0],
     "test": "welch_t", "statistic": 0.0, "p_value": 0.0, "df": 0.0, "p_value_fdr": 0.0,
     "effect_size_name": "cohen_d", "effect_size": 0.0, "alpha": 0.05, "significant_after_fdr": true}
  ],
  "correlations": {"pearson_matrix": {}, "spearman_matrix": {}, "top_pairs": [{"a": "...", "b": "...", "pearson_r": 0.0, "spearman_r": 0.0, "n_pairwise": 150}], "target_correlations": [{"feature": "...", "n": 150, "pearson_r": 0.0, "pearson_r_ci95": [0.0, 0.0], "pearson_p": 0.0, "pearson_p_fdr": 0.0, "spearman_r": 0.0, "spearman_p": 0.0}]},
  "warnings": [], "assumptions": [], "notes": {}
}
```

- 两组：`test="welch_t"`，`effect_size_name="cohen_d"`（pooled SD，差值 = 第二组均值 − 第一组均值；组按字符串排序后确定第一/第二）；`df` 为 Welch 自由度；`mean_difference_ci95` 为近似 95% CI（Welch 自由度 + t 临界值，不做多重性校正）。
- 三组及以上：`test="one_way_anova"`，`effect_size_name="eta_squared"`（SS_between / SS_total）。
- 组内 n<2、组数<2、所有组零方差、组数>12 → `skipped=true` 并写 `reason`；不会伪报检验。
- 每组检验若有效，附 Levene（中位数中心）、Kruskal-Wallis 参考值与分组 Shapiro-Wilk（3≤n≤5000；n<3、n>5000 或常量组标为 `not_tested` 及原因；失败时写 `*_warning`/`reason`）。至少一组 p<alpha 时写 `normality_warning` 与外层 warning；不显著不等于证明正态。
- 所有主检验的 p 值经 BH-FDR；`significant_after_fdr = p_fdr < alpha`。小样本 n<30 给 warning；`alpha` 必须满足 0<alpha<1。
- `target_correlations[].pearson_r_ci95` 为 Fisher z 近似 95% CI（n>3 且 |r|<1），不做多重性校正。
- 以 `_outlier_iqr`/`_outlier_zscore` 结尾的列不参与数值摘要、检验与相关，避免衍生 flag 污染结果。
- `target` 仅当为数值时计算 `target_correlations`；分类目标通常设为 `group`。
- `contrasts` 仅由 `--contrast LEFT:RIGHT` 生成；`difference = mean(left) - mean(right)`，可重复；`--contrast` 要求已有 `--group` 与数值 `--target`。与主 `group_tests`（组名字母序）相互独立，专用于任务指定方向，避免手算翻符号；`verify` 会复算 contrast、CI、effect 与 BH-FDR。

## 5. figures.json

```json
{"schema_version": "1.0", "generated_at": "...", "dataset_id": "...",
 "figures": [{"id": "fig_distributions", "type": "histograms", "path": "figures/distributions.png", "title": "...", "numeric_columns": [], "source_sha256": "..."},
             {"id": "fig_target_scatter", "type": "scatter_target", "path": "figures/target_scatter.png", "target": "value", "group": "group", "features": ["score"], "source_sha256": "...", "point_data": "figures/target_scatter_points.csv", "point_count": 40}],
 "warnings": [], "note": "Figures are descriptive only; ..."}
```

- 标准 id：`fig_distributions`, `fig_boxplots_by_group`, `fig_correlation_heatmap`, `fig_target_scatter`。
- 若列>12，仅前 12 个绘图；>20 个相关列热图仅用前 20。报告参考文献有警告。
- 无 matplotlib 会报错并记录；若没有数值列则空图登记并写 warnings。
- 目标散点图的 `target_scatter_points.csv` 列为 `panel,feature,target,analysis_row,group,x,y`；`analysis_row` 与该散点在 cleaned.csv 的 1 起行号一致，可经 `row_audit.csv` 回查 `source_row`。`verify` 逐点核对该 CSV，并校验 registry 的 `point_count`、图文件存在与 `source_sha256`。

## 6. qa_report.json

```json
{"schema_version": "1.0", "generated_at": "...", "report": "...", "report_sha256": "...",
 "passed": true, "strict": false,
 "summary": {"pass": 9, "warn": 0, "fail": 0},
 "checks": [{"id": "required_sections", "status": "pass|warn|fail", "detail": "...", "evidence": {}}],
 "warnings": [], "failed": [],
 "note": "pass=no blocking structural issue found; this gate does not prove scientific correctness."}
```

检查项：`required_sections`, `placeholders`, `content_substance`, `task_completion`, `figure_references`, `evidence_files`, `hash_consistency`, `status_disclosure`, `numeric_traceability`, `stats_available`。缺失章节/占位符/摘要结果过短/缺失必需文件/缺失图片/证据哈希链不一致→fail；任务回答仍为草稿或未引用具体证据文件/图/表→warn；数字追溯/未登记图片→warn。`--strict` 会把 warn 直接改成 fail，并同步写入 `failed` 与计数。`hash_consistency` 核对 input → profile/cleaning → stats → 当前 cleaned.csv 的 SHA-256 与 stats shape；重新清洗后不重算 stats 会失败。`numeric_traceability` 将报告数字与 profile/stats/cleaning_log/figures/provenance、根目录自定义 JSON 证据（如 `supplementary_results.json`）以及 `task_brief.json` 摘录中的任务常数比较；`result.json`/`qa_report.json`/`verification_report.json`/`result_extra.json` 排除，防自证。不匹配可能来自派生数字、舍入或说明性阈值，需人工复核。

`output_contract` 可为字段名列表、`required_fields`、`fields`（字符串或对象）、`schema.properties`/`properties`、普通字段→说明对象；`discover` 归一化 `required_fields`，`assemble` 对顶层必填字段做门禁。额外字段可经 `assemble --extra-result fields.json` 深度合并；`$.stats...` 引用自动解析；数组可用 `{"$map":"$.stats.group_summary","columns":{"batch":"group","count":"n"}}` 改名投影。再次 `assemble` 会递归保留之前 `result.json` 中 Agent 添加的字段（内置计算键及 `status`/`qa`/`verification`/`evidence`/`trace_id` 不允许被覆盖）。

## 6.1 verification_report.json

```json
{"schema_version": "1.0", "generated_at": "...", "run_dir": "...", "passed": true,
 "summary": {"pass": 7, "fail": 0},
 "checks": [{"id": "stats_recompute", "status": "pass|fail", "detail": "...", "evidence": {}}],
 "failed": [], "note": "Consistency verification only; ..."}
```

7 项检查：`required_artifacts`, `input_integrity`, `hash_chain`, `clean_replay`, `row_audit`, `stats_recompute`, `figure_points`。`stats_recompute` 独立覆盖数值/分组摘要、Welch/ANOVA、效应量、均值差 CI、Pearson/Spearman、目标相关与 BH-FDR；`figure_points` 逐点回查目标散点。`verification_report.md` 是同一结果的可读版本。`assemble --status success` 自动重跑该核验，与严格 QA 同时通过才可 `success`。

## 6.2 证据包：source_snapshot、code/、reproduce.md、audit_trail.md

- `source_snapshot.csv`：原始读入行的值快照，第一列 `_source_row`（1 起；如原表已有同名列则用 `_qidi_source_row`，以 `profile.dataset.snapshot.row_column` 为准）。`input_integrity` 会把它与重新读取的原始数据逐值比较。
- `code/`：`assemble` 复制运行时 `.py`、`requirements.txt`、`SKILL.md`、清洗配置 `cleaning_config.json`，并写 `manifest.json`（文件哈希、版本、结果状态）；不包含构建脚本。
- `reproduce.md`：验证现有运行的命令、从原始输入重建的 pipeline 模板、记录参数与去重后的命令历史。
- `audit_trail.md`：输入、SQL、清洗步骤、QA、verify 7 项、代码快照、阶段与版本的可读索引；不替代结构化证据。
- 这些文件均登记到 `result.json.evidence.artifacts`；结果 evidence 还有 `source_snapshot`、`audit_trail`、`reproduce`、`code_manifest` 引用。

## 6.3 task_brief.json 与 results.task_answers

`task_brief.json`（profile 阶段生成）包含 `task_file`、`task_found`、`task_sha256`、`task_excerpt`（前 3000 字符）、`questions`（最多 8 条机械摘录）、`output_contract_required_fields` 与 `materials`（其他输入文件：数据字典/约束/附录，含 path、relative_path、format、bytes、sha256）。它是阅读清单，不含答案；`task_brief.md` 为可读版本；`discover` 的 `reference_materials` 使用同一材料清单。SKILL 要求分析前逐个读取材料原文，报告方法页也列出这些材料。

`result.json.results.task_answers`：

```json
{"status": "draft|final|missing", "source": "report.md", "text": "## 任务回答 ... 的正文"}
```

`final` 仅当 QA 的 `task_completion` 为 pass（无草稿标记、答案非占位、引用具体证据文件/图/表）；否则为 draft 或 missing。QA `task_completion` 仍不判断科学正确性。

## 7. result.json（本 Skill 信封）

```json
{
  "schema_version": "1.0", "case_id": "...", "generated_at": "...",
  "status": "success|partial|failed",
  "source": {"input": {"path": "...", "sha256": "...", "format": "...", "table": null, "n_rows": 0, "n_columns": 0}, "citation": "..."},
  "summary": {"n_rows": 0, "n_columns": 0, "raw_n_rows": 0, "raw_n_columns": 0, "language": "zh", "report": "report.md", "qa_passed": true, "verification_passed": true, "note": "..."},
  "results": {"analysis_type": "exploratory_data_analysis", "parameters": {"target": null, "group": null, "alpha": 0.05}, "headline": {...}, "statistics_ref": "stats.json", "report_ref": "report.md", "task_answers": {"status": "final", "source": "report.md", "text": "..."}},
  "evidence": {"artifacts": {"profile.json": {"path": "profile.json", "role": "...", "sha256": "...", "bytes": 0}, "verification_report.json": {"path": "verification_report.json", "role": "independent verification checks", "sha256": "...", "bytes": 0}}, "provenance": "provenance.json", "cleaning_log": "cleaning_log.json", "report": "report.md", "qa_report": "qa_report.json", "verification_report": "verification_report.json", "source_snapshot": "source_snapshot.csv", "audit_trail": "audit_trail.md", "reproduce": "reproduce.md", "code_manifest": "code/manifest.json"},
  "uncertainty": {"level": "exploratory", "assumptions": [], "warnings": [], "note": "..."},
  "exceptions": [], "change_records": [], "qa": {"passed": true, "summary": {}, "warnings": [], "failed": []},
  "verification": {"passed": true, "summary": {"pass": 7, "fail": 0}, "failed": [], "report": "verification_report.json"},
  "extensions": {"experience_hints": [], "hypothesis_evaluator": "not_run_by_pipeline", "trajectory_compressor": "not_run_by_pipeline"},
  "trace_id": "..."
}
```

- `headline` 从数据自动提取：缺失单元格、重复行、清洗步数/删除行数、检验数量、FDR 显著项、Top 相关、目标/分组。它是摘要索引，不代替 `stats.json` 的完整结果。
- `result.json` 不包含自己的哈希；`evidence.artifacts` 里不含 `result.json`。其他文件的哈希在 assemble 时计算。
- `summary.n_rows/n_columns` 为清洗后的分析样本形状；`raw_n_rows/raw_n_columns` 为原始输入形状。两者不可混用。
- `status` 与 `qa`：`assemble --status success` 会重跑严格 QA（`strict=true`）并重新运行独立核验；报告、统计、清洗、图点或行审计改动，缺失 QA/核验，任何 warning/fail、缺失任务回答、报告仍含草稿标记或 output_contract 必填顶层字段缺失，都会降级 `partial` 并使 `assemble` 退出 2。
- 与玻尔 `output_contract` 合并时保留上述键，同时补齐契约要求；已存在于旧 `result.json` 的契约必填顶层字段会在重新 assemble 时保留。最终写到 `/app/output/result.json` 或题面指定位置。

## 8. provenance.json

```json
{"schema_version": "1.0", "dataset_id": "...", "trace_id": "...",
 "started_at": "...", "updated_at": "...",
 "commands": [{"command": "...", "at": "...", "trace_id": "..."}],
 "stages": [{"stage": "profile", "at": "...", "trace_id": "..."}],
 "versions": {"python": "3.12", "platform": "...", "numpy": "...", "pandas": "...", "scipy": "...", "matplotlib": "..."},
 "input": {"path": "...", "sha256": "...", "format": "...", "table": null, "sql": null, "n_rows": 0, "n_columns": 0},
 "parameters": {"dataset_id": "...", "target": null, "group": null, "alpha": 0.05},
 "clean_config": {"path": null, "sha256": null, "steps_executed": 0},
  "discovery": {"input_root": "...", "task_file": "...", "case_file": "...", "case_id": "...", "selection": "case_reference", "materials": [{"relative_path": "data_dictionary.md", "format": "md", "bytes": 0, "sha256": "..."}], "output_contract": {...}},
 "citation": "..."}
```

- 每个阶段追加 `stages`、`commands`，不覆盖初始输入哈希；`do_profile` 新建 provenance。
- 命令字段使用进程 `sys.argv`；本地直接调用 Python API 时可能显示宿主进程参数，CLI 使用时记录实际命令。

## 9. 日志

`logs/app-YYYYMMDD.log`，行格式示例：

```text
2026-12-16T23:31:47+08:00 INFO qidi.analyze do_profile analyze.py:268 [a1b2c3d4e5f6] profile stage done dir=... elapsed_s=0.123 hints=4
```

- 参数：`--log-dir`（默认 `logs`，env `QIDI_LOG_DIR`）、`--log-level`（默认 `INFO`，env `QIDI_LOG_LEVEL`）、`--trace-id`（默认 env `QIDI_TRACE_ID` 或随机 12 位）。保留期 `QIDI_LOG_RETENTION_DAYS` 默认 14 天。
- 失败日志包含 `command failed command=... inputs=<截断 JSON> error_type=... error=...` 与完整堆栈；`trace_id` 贯穿同一进程的全部阶段。
