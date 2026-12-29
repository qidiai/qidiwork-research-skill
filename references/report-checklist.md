# 报告检查清单（Report Checklist）

本文件对应 `report_quality.py` 的自动检查与人工自检。自动检查只保证结构和可追溯性，不证明科学结论正确。

## 1. QA 识别的必需章节

| 检查 ID | 可接受的标题关键词（中/英） |
|---|---|
| `summary` | 摘要、结论摘要、执行摘要、Abstract、Executive Summary、Summary |
| `task_answers` | 任务回答、任务问题回答、问题回答、Task answers、Task-specific answers |
| `methods` | 数据与方法、数据和方法、方法、Data and Methods、Methods、Methodology |
| `data_quality` | 数据质量、质量、Data Quality |
| `results` | 结果、分析结果、Results、Findings |
| `figures` | 图表、图与表、Figures |
| `evidence` | 复现证据、可复现证据、复现、Reproducibility |
| `limitations` | 异常与限制、异常说明、限制、局限、Limitations、Anomalies |
| `uncertainty` | 不确定性、Uncertainty |

建议直接沿用 `report` 子命令的中文/英文模板标题；若改标题，确保仍包含上表关键词之一。

## 2. 内容要求（人工检查，自动检查只能部分覆盖）

### 摘要（结论优先）

- 第一段先给结论：数据规模/质量、是否发现主要模式、哪些不能下结论。
- 不用“本报告将分析…”这类空话开头。
- 每条结论有对应数值（样本量、效应量、p 值/区间、比例）；不要只写“显著提高”。

### 任务回答

- 逐项回答 `task.md` 的具体问题：问题 → 结论 → 对应数值/证据位置 → 限制。
- 不能保留「任务回答草稿」模板段落，也不能只写“见结果”；必须引用具体证据文件（如 `stats.json`）、图号或表号，否则严格 QA 会阻断。
- 完成时同步删掉状态行「自动 EDA 草稿」与不确定性章节的「通用 EDA 草稿」等草稿标记；否则 `assemble --status success` 的严格 QA 不会放行。

### 数据与方法

- 数据来源、文件/表、SHA-256、行×列、字段单位。
- 任务目标与主/次分析；target、group 如何确定；α 水平。
- 清洗步骤与顺序；缺失/异常处理；样本量变化。
- 统计方法名称与假设；多重比较校正方式（本 Skill 默认 BH-FDR）；Shapiro-Wilk、Levene、95% CI 等实际计算结果。任务指定方向时使用 `--contrast LEFT:RIGHT` 并引用 `stats.json.contrasts`，不要在正文或脚本里自行翻符号。
- `reference_materials` 中的数据字典、单位、字段语义和纳排规则必须逐个读原文并在报告方法/限制中说明；不要只看 `task.md` 或凭列名猜测。
- 软件/版本、脚本路径、trace_id、命令（provenance）。

### 数据质量

- 缺失列及数量/比例；重复行及定义；常量/零方差列；IQR 异常值数量与规则。
- 每一步清洗前后行数、影响的单元格/列；不得只写“清洗完成”。
- 若未清洗，明确写“未执行额外清洗步骤；cleaned.csv 为输入副本”，不要暗示已做预处理。

### 结果

- 逐项回答 `task.md` 的问题；表格保留样本量、效应量与 p 值（或置信区间）。
- 区分描述性结果、探索性检验与确证性结论。
- 不把不显著写成“无差异/无效”；不把 p<0.05 写成“重要”。
- 相关分析给 Pearson 与 Spearman（至少给一个 + 散点图），并说明异常值影响。
- 若做了额外分析/自定义脚本：写脚本名、输入、参数、输出文件与关键数字。

### 图表

- 每个图有标题、轴标签、单位（若原始单位已知）、样本量或分组说明；报告中用相对路径引用图片。
- 引用存在的 `figures/*.png`，最好在 `figures.json` 登记；若图来自自定义脚本，在 `figures.json` 补登记或在“复现证据”里列文件名/生成脚本。
- 不使用与数据不一致的示意图替代结果图；如使用示意图，明确标“示意”。

### 异常与限制

- 缺失机制假设、异常值处理的影响、组不平衡/小样本、非正态/异方差、多重测试、数据版本。
- 模型/检验假设不满足时的退化方案；没有做的检查要写“未检验”。
- 任何失败、跳过、未回答的任务问题要列出来。

### 不确定性

- 置信区间或效应量的不确定性；探索性 vs 确证性；相关非因果；外推范围。
- 自动 pipeline 草稿只能保留 `partial`；最终成功报告由 Agent 完成任务回答并删除草稿标记后再 `assemble --status success`。

### 复现证据

- 证据文件：`profile.json`、`source_snapshot.csv`、`cleaning_log.json`、`row_audit.csv`、`cleaned.csv`、`stats.json`、`figures.json`、`figures/target_scatter_points.csv`、`verification_report.json/md`、`audit_trail.md`、`reproduce.md`、`code/manifest.json`、`provenance.json`、报告；自定义脚本与结果文件也列入。
- SHA-256、命令、版本、trace_id、日志位置。
- 报告数字全部可回溯；不允许手动改数字不更新证据。

## 3. 自动检查项

`report_quality.py` 会输出 `qa_report.json`：

- `required_sections`：缺章节 → **fail**。
- `placeholders`：`TODO`/`TBD`/`待补`/`待填`/`待确认`/占位/lorem ipsum → **fail**。
- `content_substance`：摘要 / 任务回答 / 结果章节为空或不足 20 个有效字符 → **fail**。
- `task_completion`：报告仍含草稿标记、任务回答仍是模板、内容过短或没有引用具体证据文件/图/表 → **warn**；填好任务回答并清理草稿后 pass。
- `figure_references`：引用的本地图片不存在 → **fail**；未登记/未被引用 → warn。
- `evidence_files`：缺 `profile.json`/`stats.json`/`provenance.json` → **fail**；缺 `cleaning_log.json`/`figures.json` → warn。
- `hash_consistency`：provenance/profile/cleaning/stats 的输入哈希不一致、cleaned.csv 哈希不一致、`stats.dataset.analysis_sha256` 与当前 cleaned.csv 不一致、或 stats.shape 与 cleaned.csv 行列数不一致 → **fail**。重新执行 `clean` 后若未重跑 `stats`（以及后续 report/qa），旧统计会被阻断而不是继续放行。
- `status_disclosure`：`result.json` 状态为 partial/failed 但报告未披露不确定性/限制 → **fail**（首次运行尚无 result 时 status=unknown，不触发）。
- `numeric_traceability`：报告中数字与证据数值（`profile/stats/cleaning_log/figures/provenance`、根目录自定义 JSON 证据、`task_brief` 任务常数；按小数位容差、百分数可换算）匹配；不能匹配的记 warn，列出上下文。**自定义 JSON 中的派生量会被识别；`result/qa/verification/result_extra` 不被当作证据；说明性阈值若不在任务或证据中仍可能被列为未匹配，需要人工复核而非忽略**。

`--strict` 把 warning 直接转成 fail（check 状态、failed 列表与计数同步）；`assemble --status success` 会自动执行同样的严格检查。任何 warning 或 fail 都会让结果降级为 `partial` 并返回退出码 2。如果数字是合理的派生值，请把它写入补充 JSON（如 `supplementary_results.json`）或改写成可回溯表达（如引用 `profile.missing.rate`）；不要为了重复核对均值/检验再写完整复算脚本，`verify` 已经独立重算。

## 4. 报告数字的常见坑

| 坑 | 正确做法 |
|---|---|
| 均值 5.843 写成 5.84 但不说明四舍五入 | 可保留 3 位；全文统一；数字来自 `stats.json` 可直接复现 |
| 缺失率 0.0192 写成 1.9% 但证据只有逐列 rate | 用 `profile.missing.rate`（空值率）或从 profile 派生并写在方法 |
| 声称“A 组显著高于 B 组”但只给 ANOVA p | 给各组均值、n、效应量、事后比较（若未做明确写“未做事后两两比较”） |
| 用整个数据集相关性解释亚组 | 说明分析单位与分母；亚组需另做分析/记录 |
| 用清洗后数据算相关但报告原 n | 报告清洗前后 n；确保 `analysis_sha256` 对应 cleaned.csv |
| 用“证明无差异” | 写“在当前样本量/方法下未观察到统计学显著差异；不能证明无差异” |
| 引用“经验银行”条目当证据 | 只能作为方法建议；结论引用当前数据结果或文献 |

## 5. 自检命令

```bash
python scripts/analyze.py verify --run-dir <run_dir>
python scripts/analyze.py qa --run-dir <run_dir> --strict
python scripts/analyze.py assemble --run-dir <run_dir> --status success
python -c "import json; q=json.load(open('<run_dir>/qa_report.json', encoding='utf-8')); print(q['passed'], q['summary']); print(q['failed']); print(q['warnings'][:5])"
```

如果 `verify`、`qa --strict` 或 `assemble --status success` 返回退出码 2：看 `verification_report.json` 的 `failed` 与 `qa_report.json` 的 `failed` 并修报告/证据；不要通过改 QA/verification 报告强行通过。`assemble` 每次都会按当前产物重新跑严格 QA 与独立核验，旧报告或手动改 `result.json.status` 不会绕过。**`assemble --status success` 成功后不要再改报告/结果/证据或手改哈希；若必须改，改完重新运行 assemble。**
