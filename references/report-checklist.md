# 报告检查清单（Report Checklist）

本文件对应 `report_quality.py` 的自动检查与人工自检。自动检查只保证结构和可追溯性，不证明科学结论正确。

## 1. QA 识别的必需章节

| 检查 ID | 可接受的标题关键词（中/英） |
|---|---|
| `summary` | 摘要、结论摘要、执行摘要、Abstract、Executive Summary、Summary |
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

### 数据与方法

- 数据来源、文件/表、SHA-256、行×列、字段单位。
- 任务目标与主/次分析；target、group 如何确定；α 水平。
- 清洗步骤与顺序；缺失/异常处理；样本量变化。
- 统计方法名称与假设；多重比较校正方式（本 Skill 默认 BH-FDR）。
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
- 自动 pipeline 草稿必须说明“任务特定解释尚待补充”；最终成功报告由 Agent 改完后再改状态。

### 复现证据

- 证据文件：`profile.json`、`cleaning_log.json`、`stats.json`、`figures.json`、`provenance.json`、报告；自定义脚本与结果文件也列入。
- SHA-256、命令、版本、trace_id、日志位置。
- 报告数字全部可回溯；不允许手动改数字不更新证据。

## 3. 自动检查项

`report_quality.py` 会输出 `qa_report.json`：

- `required_sections`：缺章节 → **fail**。
- `placeholders`：`TODO`/`TBD`/`待补`/`待填`/`待确认`/占位/lorem ipsum → **fail**。
- `figure_references`：引用的本地图片不存在 → **fail**；未登记/未被引用 → warn。
- `evidence_files`：缺 `profile.json`/`stats.json`/`provenance.json` → **fail**；缺 `cleaning_log.json`/`figures.json` → warn。
- `hash_consistency`：provenance/profile 输入哈希不一致、cleaned.csv 哈希不一致 → warn。
- `status_disclosure`：`result.json` 状态为 partial/failed 但报告未披露不确定性/限制 → **fail**（首次运行尚无 result 时 status=unknown，不触发）。
- `numeric_traceability`：报告中数字与证据数值（按小数位容差、百分数可换算）匹配；不能匹配的记 warn，列出上下文。**派生数字、图表/模型外部数字或说明性阈值可能被列为未匹配，需要人工复核而非忽略**。

`--strict` 把 warning 当 fail。推荐流程：先让 `qa` 正常通过（无 fail），再逐条检查 warning；如果 warning 是合理的派生数字，可以在报告中把它对应的计算写入证据/补充分析，或改写成可回溯表达（如引用 `profile.missing.rate`）。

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
python scripts/analyze.py qa --run-dir <run_dir>
python -c "import json; q=json.load(open('<run_dir>/qa_report.json', encoding='utf-8')); print(q['passed'], q['summary']); print(q['failed']); print(q['warnings'][:5])"
```

如果 `qa` 返回退出码 2：看 `failed` 列表并修报告/证据；不要通过改 `qa_report.json` 强行通过。
