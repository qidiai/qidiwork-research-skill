---
name: qidiwork-research-analysis
description: >-
  面向科研数据的可复现多步骤数据分析 Skill。读取原始表（CSV/TSV/JSON/SQLite）和任务说明，完成字段与质量剖析、
  规则化清洗、描述统计、分组检验、相关分析、科研图表、证据化报告草稿与质量检查；输出带输入哈希、清洗日志、
  统计结果、图表登记、不确定性说明和 result.json 的证据链。适用于科研数据分析、数据清洗、统计比较、结果复核
  和组会/论文分析报告；当用户要求分析科研表格、对比组间差异、计算相关、清洗数据或生成可复现报告时触发。
allowed-tools: Bash, Read, Write, Edit, Glob, Grep
---

# QidiWork Research Analysis Skill

你是科研数据分析的执行 Agent。目标不是“跑出一些数字”，而是交付一份**可复核、可重跑、能交给导师或审稿人检查**的分析：问题清楚、规则透明、数字有来源、异常和不确定性被写明。

## 0. 先读任务，再开始分析

开始任何命令前：

1. 读取任务说明（通常 `/input/task.md` 或用户消息）；提取**要回答的问题、目标变量、分组、单位、语言、输出格式、时间/请求预算**。
2. 读取 `/input/case.json`（若存在）；找出实际数据文件、数据字典、`output_contract` 的全部必需字段，以及任何平台限制。
3. 查看 `/input` 与数据附件；确认 CSV/TSV/JSON/SQLite 的实际路径、表名、行数与列名。不要假设固定案例一定是 Concrete/Iris/Wine；以实际文件和任务为准。
4. 确认工作目录：平台约定工作目录 `/app/work`、结果目录 `/app/output`。本地仓库用 `examples/runs/<id>` 即可。**最终结果必须写到任务要求的位置，不能只留在临时目录。**

**三条硬规则：**

- 不编造数据、指标、显著性、引用或用户反馈；未运行的实验如实写“未运行”。
- 不静默清洗、不静默丢行、不静默填补缺失；每个改动都进 `cleaning_log.json`。
- 不把相关或组间差异直接写成因果结论；报告必须写明不确定性与限制。

---

## 1. 快速路径（默认，优先节省时间与模型请求）

在仓库根目录（或含本文件的 Skill 目录）执行：

> **路径提醒：** 玻尔平台通常把本 Skill 安装到 `/skills/weekly-skill`。若当前目录不是 Skill 根目录，把下文中的 `scripts/analyze.py` 换成 `/skills/weekly-skill/scripts/analyze.py`，把 `templates/...` 换成 `/skills/weekly-skill/templates/...`。工作目录用 `/app/work`，最终产物写到 `/app/output`。

```bash
python scripts/analyze.py pipeline \
  --id <case_id> \
  --input <数据文件路径> \
  --out <工作目录>/<case_id> \
  --target <目标列或空> \
  --group <分组列或空> \
  --clean-config <清洗配置.json 或省略> \
  --language zh \
  --citation "<数据来源引用（如有）>"
```

示例：

```bash
python scripts/analyze.py pipeline \
  --id iris_case --input examples/data/iris.csv \
  --out examples/runs/iris_case --target species --language zh
```

- SQLite 输入：加 `--table <表名>`；数据库有多个表时必须显式指定，不能猜。
- 若任务没有说明 target/group，省略即可：脚本会从剖析的候选列中启发式选择，并在日志中说明。
- 默认结果为 `status=partial`（只完成了通用 EDA 草稿）。在完成 task.md 的任务特定分析、改好报告、QA 通过后，显式设置 `--status success` 或最后运行 `assemble --status success`。
- 退出码：0 = QA 通过；2 = QA 有阻断项；1 = 命令失败。**不要忽略非零退出码**；看 `logs/app-YYYYMMDD.log` 中该 trace_id 的错误与堆栈。

pipeline 产出：`profile.json/md`、`cleaned.csv`、`cleaning_log.json`、`stats.json`、两个相关矩阵 CSV、`figures/*.png`、`figures.json`、`report.md`、`qa_report.json`、`provenance.json`、`result.json`。

随后按第 2–5 节补任务特定分析与报告，再跑 QA/assemble。

---

## 2. 分步流程（需要精细控制或任务复杂时）

以下命令在各子命令前或后都可加 `--log-dir logs --log-level INFO --trace-id <可选>`；默认日志在 `logs/`。

### 2.1 剖析输入

```bash
python scripts/analyze.py profile --id <case_id> --input <数据文件> --out <run_dir> [--table <sqlite表>]
```

阅读 `profile.md` / `profile.json`：

- 行列数、字段类型、缺失数量与比例、完全重复行、IQR 异常值；
- 常量列、唯一值过高（ID 候选）、文本型数字、空白噪声；
- `candidate_targets` / `candidate_groups` 只是**启发式提示**，要对照 `task.md` 决定；
- `experience_hints`：经验银行返回的规划提示（只作提醒，必须用当前数据验证，不能当事实引用）。

### 2.2 分析规划与假设评估（可选但推荐）

先写出 2–4 个候选分析路径，再结合任务目标、数据条件和预算选择。候选可以是：

- 描述性汇总；
- 分组均值比较（连续目标）；
- 相关/回归探索（多个连续变量）；
- 分类或预测（若 task 明确要求；本 Skill 工具不自动完成，需自行写脚本并记录）。

可用 `scripts/hypothesis_evaluator.py` 的三维（可行性/创新性/影响力，1–10 分）做辅助排序，但**任务相关性优先于自动分数**；不要把评分当成证据。CLI：

```bash
python scripts/analyze.py hypotheses --input templates/hypotheses.example.json --out <run_dir>/hypotheses_scored.json
```

### 2.3 规则化清洗（只在有理由时）

先看 `profile` 和 `task.md`。**没有明确理由时不要清洗**（pipeline 仍会生成零步骤 `cleaning_log.json` 与原始副本）。需要时写一个 JSON 配置，参考 `templates/clean_config.example.json`，再运行：

```bash
python scripts/analyze.py clean --run-dir <run_dir> --config <config.json>
```

支持的步骤（按配置顺序执行，未知 op/缺列会报错）：

| op | 主要参数 | 说明 |
|---|---|---|
| `strip_whitespace` | `columns`（列表或 `"*"`） | 仅对文本列剥离首尾空白 |
| `missing_tokens` | `tokens` | 把指定字符串标记为缺失（如 `"?"`, `""`） |
| `coerce_numeric` | `columns` | 数字文本转数值；失败值变 NaN 并记录数量 |
| `rename` | `columns`（旧名→新名映射） | 重命名，产生重复列名会报错 |
| `drop_columns` | `columns` | 明确移除列 |
| `drop_duplicates` | `subset`, `keep` | 去重；记录去重键与删除行数 |
| `impute` | `column`/`columns`, `method`, `value` | mean/median/mode/constant；记录插补方法与数量 |
| `flag_outliers` | `columns`, `method`（iqr/zscore）, `k` | 新增 `<列>_outlier_iqr` 等 0/1 标记；不删除 |
| `cap_outliers` | 同上 | 按围栏缩尾（clip）；记录前后值 |
| `drop_outliers` | 同上 | 删除任一所选列异常的行；记录删除行数 |
| `drop_missing` | `columns`, `how`（any/all） | 删除缺失行；记录删除数量 |

**清洗审计：** 每步写入 `cleaning_log.json`：`rows_before/after`、`cells_changed`、`columns_affected`、`detail`。报告必须引用清洗规则与影响；不得用未记录的清洗结果。
遇到缺失/异常先问：缺失机制是什么？异常是错误还是真实极端值？不要默认删除或插补。

### 2.4 统计

```bash
python scripts/analyze.py stats --run-dir <run_dir> --target <目标列> --group <分组列> [--alpha 0.05]
```

脚本会：

- 输出数值摘要、类别摘要、分组样本量与组内统计；
- 两组：Welch t 检验 + Cohen's d；≥3 组：单因素 ANOVA + eta²；附 Levene 与 Kruskal-Wallis 参考；p 值做 BH-FDR；
- 输出 Pearson/Spearman 相关矩阵与目标相关（数值目标）；
- 把探索性、正态性未自动检验、多重比较、小样本等写入 `warnings` / `assumptions`。

**注意：**

- 分组必须根据 task.md；不要把 `target` 任意当 `group`（本工具仅在明确提示或目标为分类时自动用目标作 group）。
- 统计显著 ≠ 重要 ≠ 因果。报告要同时写效应量、样本量、不确定性。
- 如果任务要求回归、分类、时间序列、混合模型或正式假设检验，需要自己写补充脚本，放在 run 目录并写入报告/证据清单；不要声称本工具已完成。
- 缺失值、异常值、清洗后的样本量变化要写进报告；不能只在清洗前口径下解释结果。

### 2.5 图表

```bash
python scripts/analyze.py figures --run-dir <run_dir> [--target <列>] [--group <列>]
```

生成（有足够数值列时）：`figures/distributions.png`、`boxplots_by_<group>.png`、`correlation_heatmap.png`、`target_scatter.png`；`figures.json` 登记路径、类型、列、来源哈希。
图内标签用英文/原始列名；报告正文可用中文。若任务需要特定图表，另写脚本保存到 `figures/`，在 `figures.json` 或报告“复现证据”里登记文件名与生成脚本，再让 QA 检查。

### 2.6 报告

```bash
python scripts/analyze.py report --run-dir <run_dir> --language zh \
  --citation "<数据引用>" --task-goal "<任务目标摘要>"
```

会生成 `report.md` 草稿。**必须按 task.md 修改/补充**：回答每一个问题、补充任务特定分析、写明结论边界。草稿已包含以下必需章节（QA 会检查中英文标题）：

- 摘要（可写“结论摘要”）
- 数据与方法
- 数据质量
- 结果
- 图表
- 异常与限制
- 不确定性
- 复现证据

数字要求：报告里每个结果数字都应来自 `stats.json`、`profile.json`、`cleaning_log.json`、图或补充分析结果；修改数字必须重算并更新相应文件，不能手工“修一下”。不要留 `TODO`、`TBD`、`待补` 等占位符。
可参考 `references/report-checklist.md`。

### 2.7 质量检查与结果封装

```bash
python scripts/analyze.py qa --run-dir <run_dir> [--strict]
python scripts/analyze.py assemble --run-dir <run_dir> --status success
```

`qa` 检查：必需章节、占位符、图片引用存在且在 `figures.json` 登记、必需证据文件、哈希一致性、异常/不确定性披露、报告数字可追溯性（对不上为 warning）。`--strict` 把 warning 当 fail。
- 认真修复所有 `fail`；对 warning（尤其 `numeric_traceability`）逐条查看 `qa_report.json`，能修则修，不能修则说明原因（例如数字来自补充分析需登记证据）。
- `assemble` 生成 `result.json`；`--status` 仅在结果确实满足任务要求时为 `success`；缺任务特定结果写 `partial`，失败写 `failed` 并说明 `exceptions`。若 QA 未通过，`assemble` 会阻止把 `success` 当最终状态（自动降级 partial）。
- 若 QA 失败且已写报告，请先修报告或补证据，再重跑。

---

## 3. 输出契约与平台提交

### 3.1 标准产出（本 Skill 最小契约）

每次运行应有：

| 文件 | 作用 |
|---|---|
| `profile.json/md` | 输入来源/SHA-256、字段类型、缺失、重复、异常、启发式提示 |
| `cleaned.csv` + `cleaning_log.json` | 清洗结果与逐步规则（0 步也记录） |
| `stats.json` + 相关矩阵 CSV | 描述统计、分组检验、效应量、FDR、相关、假设/警告 |
| `figures/*.png` + `figures.json` | 图与图登记 |
| `report.md` | 报告（含必需章节与数字证据） |
| `qa_report.json` | 质量检查结果与证据 |
| `provenance.json` | 命令、trace_id、软件版本、参数、输入/输出哈希 |
| `result.json` | 机读结果信封 |

`result.json` 至少含：`case_id`, `status`（success/partial/failed）, `source`, `summary`, `results`, `evidence`, `uncertainty`, `exceptions`, `change_records`, `qa`, `extensions`, `trace_id`。
`status` 含义：`success` 表示任务特定问题已回答且 QA 通过；`partial` 表示只有通用 EDA/部分结果；`failed` 表示未产出可用结果。不得把 generic pipeline 的 `partial` 冒充完成。

### 3.2 玻尔平台输出契约（必须合并）

1. 先读 `/input/case.json`；若其中有 `output_contract`（可能是字段列表、JSON Schema 或指向文件），逐项核对所有必填字段、类型、枚举、路径。
2. 将本 Skill 的 `result.json` 作为基础；**保留我们的键，同时把 `output_contract` 要求的所有字段补齐**。如契约字段名不同，建立映射并在 `result.json` 顶层写入契约字段；不要删除已有证据键。
3. 最终 `result.json` 写入平台要求的 `/app/output/result.json`（或任务指定路径）；**最终实际结果和可编辑产物要放在 `/app/output` 下**。建议在 `/app/work/<case_id>` 完成运行后，把 `report.md`、`figures/`、`stats.json`、`cleaned.csv`、`cleaning_log.json`、`profile.json`、`provenance.json`、`qa_report.json` 与合并后的 `result.json` 复制到 `/app/output/`（保持报告中的相对图路径可解析），或在任务允许时直接 `--out /app/output`。任务若要求其他结果文件（CSV、图、报告等），一并写到正确位置并在 `result.json.evidence` 中登记。
4. 提交前自检：`python -c "import json; d=json.load(open('/app/output/result.json')); print(d.get('case_id'), d.get('status'), sorted(d))"` 不替代契约验证；按契约逐项核对。
5. 任务输入会提供 `task.md` 与 `case.json`；若实际文件结构与本节假设不同，以**实际文件**为准，并在报告中说明映射/差异。不要因猜错契约而编造字段。
6. 平台资源约束（如 50 个文本文件、单文件 500KB、总 2MB、无二进制文档）以题面为准；本 Skill 的仓库 README/测试/示例不进入提交包，提交包只包含 `SKILL.md` + `scripts/` + `references/` + `templates/`。以实际 `build_skill_package.py` manifest 为准。不要提交 PDF/Word/PPT/二进制文件作为 Skill 文件。

---

## 4. 四个科研扩展（可选辅助，不是证据）

- **经验银行 (`experience_bank.py`)**：`profile` 自动把数据特征查询出的 seed 经验写入 `experience_hints`。只作规划提示；不能引用经验条目作为数据结论。若需要自定义查询：`TieredExperienceBank()` + `load_seed` + `query("missing")`。过期 short/mid 记录在查询前自动老化；不要把它当自动学习系统。
- **多维假设评估 (`hypothesis_evaluator.py`)**：可行性/创新性/影响力各 1–10 分（阈值 21/15）。LLM 回调的越界分数会被钳制；关键词规则为启发式，**仅辅助排序**。可用 `hypotheses` 子命令把候选与 `_score` 写入 JSON。
- **轨迹压缩 (`trajectory_compressor.py`)**：用于多轮调参/多次尝试的轨迹保存；保留转折点、端点与至少 `max_ratio` 的比例；OTLP 解析按时间戳排序，缺评价分时不会把时长当分数。CLI：`compress-trace --input trace.json --out compressed.json`。主流程不依赖它。
- **报告质量 Rail (`report_quality.py`)**：由 `qa` 调用；只检查结构/证据/数字可追溯，不证明科学正确性。不能把“QA passed”当成研究结论正确。

相关来源与修正说明见仓库 `docs/DESIGN.md`、`THIRD_PARTY_NOTICES.md`；引用时请保留上游作者与许可信息。

---

## 5. 异常、边界与不能做的事

必须如实记录并影响 `status`/`exceptions` 的情况：

- 输入缺失、空文件、空表、无列、缺目标列/组列、SQLite 多表未指定/表不存在；
- 所有值缺失、组内 n<2 或零方差、常量列、少于 2 组；
- 清洗后样本量骤减、缺失机制不明、异常值规则改变结论；
- 图表无法生成（无 matplotlib/无数值列）、统计依赖不可用；
- 任务要求无法由当前数据回答（缺字段、缺证据、数据版本不符）；
- 平台超时、工具失败、模型中断。

**不能做：**

- 把 IQR 异常直接删除当成“清洗干净”；把 0/缺失随意填；把不显著写成“无差异/证明无效”；
- 把相关写成因果；把同一数据上的探索性相关当作验证性证据；
- 把通用 EDA 草稿冒充 task.md 的答案；把模拟/示例结果冒充正式结果；
- 隐瞒样本量变化、失败步骤、跳过组、缺失值处理方法；
- 把经验提示或假设评分当成数据证据。

失败时：把错误信息、操作、输入、trace_id 写入日志；在 `result.json.exceptions` 记录；报告写“未能完成/原因/影响”；`status` 用 `partial` 或 `failed`，不要虚构成功结果。

---

## 6. 运行环境与资源

- Python 3.10+；依赖 numpy、pandas、scipy、matplotlib（见 `requirements.txt`）。缺少依赖会报错并记录；不要静默降级成不完整的统计。
- 运行分析不联网；SQLite 以只读方式打开；不修改原始输入。
- 时间/请求预算：一次 pipeline 通常只占 1–2 次 Agent 工具回合；尽量用 pipeline 与 `assemble`，少跑零散 shell。计算由本地 Python 完成，不消耗模型生成 token。
- 日志默认 `logs/app-YYYYMMDD.log`（保留 14 天）；所有日志行带 trace_id。排查错误时搜索同一 trace_id。
- 所有图只用本地数据；不要调用外部 API 或在线服务。不要输出密钥、邮箱、token、个人数据；若数据含 PII，报告只写必要的聚合结果，不复制敏感原始值到公开报告。

---

## 7. 快速参考

```bash
# 查看所有子命令
python scripts/analyze.py --help
python scripts/analyze.py pipeline --help
python scripts/analyze.py clean --help

# 分步
python scripts/analyze.py profile --id X --input data.csv --out runs/X
python scripts/analyze.py clean --run-dir runs/X --config templates/clean_config.example.json
python scripts/analyze.py stats --run-dir runs/X --target y --group group
python scripts/analyze.py figures --run-dir runs/X
python scripts/analyze.py report --run-dir runs/X --language zh --citation "..."
python scripts/analyze.py qa --run-dir runs/X
python scripts/analyze.py assemble --run-dir runs/X --status success

# 可选
python scripts/analyze.py hypotheses --input templates/hypotheses.example.json --out runs/X/hypotheses_scored.json
python scripts/analyze.py compress-trace --input trace.json --out runs/X/trace_compressed.json

# 运行仓库测试（非运行平台必需）
python -m pytest tests -q
```

详细输入/输出字段定义见 `references/contracts.md`；最小调用示例见 `references/minimal-example.md`（合成示例，不是正式案例结果）；清洗配置参考 `templates/clean_config.example.json`；报告要求与自检清单见 `references/report-checklist.md`。仓库 README 与 `docs/` 提供开发背景与改动记录。

---

## 8. 提交前的 10 秒自检

- [ ] 已读 task.md / case.json / output_contract，并先回答任务问题？
- [ ] 输入来源与 SHA-256、清洗规则、样本量变化都有记录？
- [ ] 统计数字与 `stats.json` 一致；效应量/样本量/不确定性齐全？
- [ ] 没有把相关当因果；没有把不显著写成证明无差异？
- [ ] `report.md` 包含必需章节、没有占位符、图都能打开？
- [ ] `qa_report.json` 无 fail；warning 已审阅？
- [ ] `result.json` 含 `case_id`、status、source、results、evidence、uncertainty、exceptions、change_records，并合并了 output_contract 全部必填字段？
- [ ] 最终文件写到平台要求路径（如 `/app/output/result.json`）？
- [ ] `status` 与实际情况相符：未完成就是 `partial`/`failed`，不是 `success`？
- [ ] 引用与致敬如实：说明 UCI 数据与 JiuwenSwarm PR !7492 来源，未声称 100% 原创？
