# 需求文档 — QidiWork Research Analysis Skill

## 1. 背景与目标

科研数据从原始表到可引用结论之间，通常要经过读题、数据结构核对、清洗、统计、出图、报告和复核。重复劳动多，且常见失败包括：列名或单位误读、缺失值和异常值被静默处理、统计前提未检查、报告数字与计算结果不一致、异常和不确定性没有说明。

本项目交付一个 Agent 可调用的 Skill（`SKILL.md` + `scripts/` + `references/`），让 DeepSeek Harness 或其他支持 Agent Skills 的 harness 能够按固定证据流程完成多步骤数据分析，产出可复现、可核查的报告。

## 2. 目标用户

- 需要完成组会报告、课程论文、科研论文数据分析的研究生与科研人员。
- 要在多个相似数据集上复用分析流程的数据分析人员。
- 需要把分析口径、清洗规则和异常记录交给他人复核的科研团队。

## 3. 范围

### 3.1 必做（v0.2）

- 接收 CSV/TSV/JSON/SQLite（后续扩展 Excel）表格输入，记录来源与 SHA-256。
- 自动剖析：行列数、字段类型、缺失、重复、常量列、唯一值、IQR 异常、数值描述统计、潜在分组/目标列。
- 配置驱动清洗：重命名、缺失标记、类型转换、单位换算、去重、缺失值处理、异常值标记/缩尾/删除；每一步写入 `cleaning_log.json`。
- 统计：描述统计、分组汇总、均值比较（Welch t 检验 / 单因素 ANOVA，含效应量与 FDR 修正）、Pearson/Spearman 相关、任务指定方向的 contrast（`--contrast LEFT:RIGHT`，含差异/CI/效果量）。
- 出图：直方图、分组箱线图、相关热图、目标变量散点图；图与数据同源并登记。
- 报告草稿：输出带证据定位的 Markdown 报告草稿；任务特定解释由 Agent 按 `task.md` 补全。
- 质量 Rail：检查报告必要章节、占位符、图表引用存在性、证据文件完整性，并对报告数字做来源核对（以警告为主，不静默通过）。
- 经验银行提示：根据数据特征检索内置分析经验条目（只作提示，不作为事实证据）。
- 原始数据与输出证据链：原始文件哈希、清洗日志、统计结果、图、运行清单、环境版本。
- 全流程结构化日志：带时区 ISO 时间戳、级别、模块/函数、文件:行号、trace_id；控制台与按天文件双写。

### 3.2 可选/后续

- 模型选择、回归/分类建模、假设检验的正式前提诊断与功效分析。
- 经验银行的跨会话 SQLite 持久化与命中升级。
- 轨迹压缩（用于多轮调参/多版本分析的审计摘要）。
- 多语言报告模板（当前中文为主，字段名保留原文）。
- Excel/Parquet/多表关联。

### 3.3 明确不做

- 不编造不存在的数据、指标或显著性。
- 不把 EDA 相关或 p 值直接解释为因果关系。
- 不在未检查任务要求的情况下硬编码输出答案。
- 不以本 Skill 自动草稿代替研究者对研究设计、统计假设与领域含义的判断。
- 不提交或输出任何 API Key、token、个人邮箱等敏感信息。
- 当前版本不承诺跨模型一致的最优分析选择；假设评分器只做决策辅助。

## 4. 输入约定

运行时（玻尔官方 Skill 环境）先由 `discover` 发现以下文件（存在则用）：

| 路径 | 用途 |
|---|---|
| `/input/task.md` | 任务说明、要回答的问题、语言与交付要求 |
| `/input/case.json` | 案例元数据、输出契约 `output_contract`、数据文件与资源索引 |
| `/input/dataset.*` 或资源中提供的数据文件/SQLite | 原始数据；以 case.json 与实际文件为准 |
| `/app/work` | 工作目录 |
| `/app/output` | 最终产出；按原输出契约写入 `result.json` |

自动发现顺序：显式 `--input` → `--input-dir` / `QIDI_INPUT_DIR` → `/input` → `./input`。`case.json` 的输入类路径引用优先；唯一候选自动选中；多候选且无引用时列出候选并报错，不静默猜测。`--id` 默认取 `case_id` 或数据文件名；`--out` 默认依次取 `/app/output`、`/app/work/<id>`、`./runs/<id>`。

本地演示使用 `examples/data/` 中的公开 UCI 数据（Concrete、Iris、Wine），由 `examples/build_demo_data.py` 生成 CSV 与 SQLite 副本；数据来源见 `THIRD_PARTY_NOTICES.md`。

## 5. 输出契约（本项目最小契约）

每次运行输出目录包含：

- `profile.json` / `profile.md`：数据结构与质量剖析。
- `source_snapshot.csv`：原始数据快照（解析值，含 1 起 `_source_row`）；原始文件字节与哈希仍以输入文件为准。
- `task_brief.json` / `.md`：从 `task.md` 机械摘录的问题/要求、`output_contract` 必填字段与 `reference_materials`（数据字典/约束/附录等输入文件）；不包含答案，Agent 必须回读完整任务与材料原文。
- `cleaned.csv`、`cleaning_log.json`（执行清洗时）：清洗后的数据与每步规则、行数/单元格变化。
- `stats.json`、`correlation_pearson.csv`、`correlation_spearman.csv`（执行统计时）。
- `figures/*.png`、`figures.json`、`figures/target_scatter_points.csv`：图、登记信息与散点逐点数据。
- `report.md`（或调用方指定的报告文件名）：报告草稿或最终报告。
- `qa_report.json`：质量检查结论与证据。
- `verification_report.json` / `.md`、`row_audit.csv`：独立清洗重放、统计复算、行审计与散点回查结果。
- `code/`、`code/manifest.json`、`reproduce.md`、`audit_trail.md`：运行时脚本/清洗配置快照、校验清单、复现说明与审计摘要。
- `provenance.json`：命令、输入哈希、软件版本、参数、输出清单。
- `result.json`：机器可读结果信封，包含至少
  - `case_id`, `status`（`success` / `partial` / `failed`）、`source`（数据来源与哈希）、`results`（含 `task_answers` 状态/来源/正文）、`evidence`、`uncertainty`、`exceptions`、`change_records`、`qa`、`verification`。

`report.md` 必须有「任务回答」章节，最终回答需引用具体证据文件/图/表；pipeline 默认 `partial`，只有填入真实任务回答并清除草稿标记、通过严格 QA（0 warning / 0 fail）且独立核验 7/7 通过后才允许 `success`。`assemble --status success` 会重新跑 QA 与独立核验；旧 QA/核验、缺失 QA、修改后的报告或数据都不会绕过。任何 warning/fail、核验失败、证据包写入失败、报告仍处草稿或契约必填顶层字段缺失都会降级 `partial` 并返回退出码 2。

提交到玻尔题目时，须把 `output_contract` 的全部必需字段合并进 `result.json`；本 Skill 的附加字段只做补充，不覆盖原契约字段。已有 `result.json` 中的契约必填顶层字段在重新 assemble 时保留。

## 6. 非功能要求

- Python 3.10+；运行依赖见 `requirements.txt`（numpy / pandas / scipy / matplotlib）；测试与演示构建依赖见 `requirements-dev.txt`（pytest / xlrd）。
- 所有资源为 UTF-8 文本；供平台提交的 Skill 包不超过 50 个文本文件、单文件 ≤500 KB、总计 ≤2 MB。
- 确定性：固定数据与配置时，统计数值与图由同版本库重复生成；随机操作不使用或固定种子。
- 不联网（分析运行期间不下载数据）；数据下载只在 `examples/build_demo_data.py` 中显式执行。SQLite 连接只读并设置 `PRAGMA query_only=ON`，`--sql` 仅接受 `SELECT` / `WITH`。
- 失败不得静默：缺文件、缺列、空表、类型转换失败等必须进入 `status` / `exceptions` / 日志。
- 日志遵循 `docs/DESIGN.md` 的格式与保留期；默认日志写入运行目录旁的 `logs/`（或 `--log-dir`）。

## 7. 验收标准

1. `python -m pytest tests -q` 全部通过。
2. 在 Concrete、Iris、Wine（CSV 与 SQLite 各至少一种）上运行端到端 demo，得到剖析、清洗、统计、图、报告草稿与质量报告。
3. 清洗日志能说明每一步改变了多少行/单元格；错误配置（缺列、非法 op）产生可定位错误而不是静默跳过。
4. 统计结果给出样本量、检验名、统计量、p 值、效应量、探索性说明；分组 Shapiro-Wilk、Levene、Kruskal-Wallis 参考与适用时的两项 95% CI；分组少于 2、方差为 0、`alpha` 越界等边界情况不崩溃且如实说明。
5. 报告质量检查能发现缺失章节（含任务回答）、占位符、过短章节、缺失图表、草稿标记、明显未被证据支撑的数字、input→cleaned→stats 哈希链不一致与越出 run 目录的图路径；独立核验能发现原始快照、清洗重放、行审计、统计复算、BH-FDR、散点逐点或哈希链不一致；严格 QA 或最终 `success` 不放行任何 warning/fail/核验失败；打包构建拒绝本机绝对路径/缺失文件。
6. 输入自动发现、`case.json` 引用优先、单候选自动选中、多候选报错、SQLite 单表自动选表、多表 SQL 查询与 `--table` 校验都有测试；SQL 查询文本贯穿 profile/cleaning/provenance；`assemble --status success` 不能绕过严格 QA 或独立核验。
7. 日志文件包含 trace_id、时间、级别、模块、函数、文件:行号；出错时可按 trace_id 还原过程。
8. Skill 包大小与文件数满足上限；`SKILL.md` 有合法 frontmatter 且能指导 Agent 读取任务和输出契约。

## 8. 约束与已知限制

详见 `docs/KNOWN-ISSUES.md`。官方已出分五次：v0.2.0 attempt 185858 **73/100**（当前最高），v0.8.0 attempt 198029 **64.3333/100**，v0.10.0 attempt 198478 **32.3333/100**，v0.2.0 重建包 attempt 198501 **39/100**，185858 的 903,787-byte 原包重放 attempt 198511 **53/100**；v0.3.0 的 197804/197856/197906 仍为 evaluation_error 终态。官方 20:29 回复确认 197804/197856/197906/198029 的 `quota_charged=0`；198478、198501、198511 的说明与额度待官方确认。同一 v0.2.0 来源得分 73/39/53；提交 v0.3.0 原包（1,064,975 bytes，与 197804 记录一致）时平台返回 HTTP 429 `contest_quota_exceeded`（`used_submissions=5` / `max_submissions=5`），198524 未进入评测，额度已用尽，v0.3.0 真实分数仍未知。三组正式对照（白板 Agent、简单 Prompt、同领域 Top SKILL）尚无实测数据，本地四任务两轮试点见 `docs/BENCHMARK-2026-12-29.md`，任何增益只能实测后填写。
