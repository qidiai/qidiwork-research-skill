# 设计文档 — QidiWork Research Analysis Skill

## 1. 设计原则

1. **先读题，后分析**：任何统计/建模前先读 `task.md`、`case.json` 的字段与 `output_contract`，明确要回答的问题和不能触碰的约束；不假设数据集固定为某三个案例。
2. **证据先行**：每个结论都要能回溯到原始输入哈希、规则、脚本、输出表/图；报告里的数字来自机读结果，不是手写复述。
3. **不静默修复**：清洗、缺失、异常、失败、跳过都留下记录；不能把未知当正常值。
4. **确定性工具 + Agent 推理**：数值计算、画图、校验交给脚本；问题理解、分析设计、解释和取舍由 Agent 完成。
5. **轻量且可摘除**：四个科研扩展只作辅助，任一失败不能破坏基本分析流程；关键路径必须可独立工作。

## 2. 架构

```
用户/任务
  │  /input/task.md + case.json + 数据
  ▼
Agent（SKILL.md 工作流）
  ├─ 0. input_discovery.py：发现 task/case/数据/表/契约摘要（不读全文）
  ├─ 1. 输入快照与契约解析（原始哈希、字段、输出要求）
  ├─ 2. profile_data.py → profile.json / profile.md
  ├─ 3. 分析规划：读经验提示 + 假设评分（可选）→ 选定分析路径
  ├─ 4. clean_data.py → cleaned.csv + cleaning_log.json
  ├─ 5. eda_stats.py → stats.json + 相关矩阵 CSV
  ├─ 6. make_figures.py → figures/*.png + figures.json
  ├─ 7. 按 task.md 补任务特定分析与解释；生成 report.md
  ├─ 8. report_quality.py → qa_report.json（含 task_completion / content_substance）
  └─ 9. assemble → 严格 QA 复核 → result.json + provenance.json
```

支持两种运行模式：

- **分步模式**：Agent 按任务需要分别调用脚本、自己写额外分析脚本，最后统一 QA。适合未知固定案例。
- **pipeline 模式**：`python scripts/analyze.py pipeline [--input auto]` 一键生成通用 EDA 草稿；输入/id/out 会自动解析，用于快速启动、演示与基线对照，不代替任务特定解释。

## 3. 目录结构

```
qidiwork_research_skill/
├── SKILL.md                  # 给 Agent 的执行说明（Skill 入口）
├── README.md                 # 项目说明/快速开始/测试
├── SUBMISSION.md             # 参赛说明（好任务/好作品/好效果、引用）
├── GITHUB_URL.txt            # 公开仓库链接（已填）
├── LICENSE                   # Apache-2.0
├── THIRD_PARTY_NOTICES.md    # UCI 数据与上游代码来源
├── requirements.txt
├── requirements-dev.txt      # pytest / xlrd（仅开发/演示）
├── docs/                     # 需求、设计、变更、已知问题
├── scripts/
│   ├── qidi_logging.py       # 统一日志（控制台+按天文件，trace_id）
│   ├── qidi_io.py            # 输入读取、哈希、JSON 输出、版本收集
│   ├── input_discovery.py     # /input 自动发现、case/任务定位、契约摘要
│   ├── task_brief.py         # task.md 问题摘录、契约字段与材料清单
│   ├── profile_data.py       # 数据剖析
│   ├── clean_data.py         # 规则驱动清洗与清洗日志
│   ├── eda_stats.py          # 描述/分组统计、检验、相关
│   ├── make_figures.py       # 图表
│   ├── report_builder.py     # 通用 EDA 报告草稿
│   ├── report_quality.py     # 报告质量 Rail
│   ├── verify_run.py         # 原始输入重放、统计复算、行审计、散点回查
│   ├── evidence_bundle.py    # 原始快照、代码/配置快照、复现说明、审计轨迹
│   ├── analyze.py            # CLI 入口（分步与 pipeline）
│   ├── experience_bank.py    # 分层经验银行（修正版）
│   ├── hypothesis_evaluator.py # 多维假设评估（修正版）
│   ├── trajectory_compressor.py # 轨迹压缩（修正版）
│   ├── seed_experience.json  # 经验银行初始条目
│   └── build_skill_package.py # 仅文本的提交包构建与资源限制校验
├── references/               # 给 Agent 的方法参考
├── templates/                # 清洗配置示例等
├── benchmarks/               # 本地对照试点任务输入与真值（不进入提交 Skill 包）
├── examples/                 # 演示数据、运行结果（不进入提交 Skill 包）
├── tests/                    # 单测与端到端测试（不进入提交 Skill 包）
├── dist/                     # build_skill_package.py 产物（不提交到 Skill 文本包）
└── logs/                     # 默认运行日志（本地）
```

## 4. 证据链与数据结构

### 4.1 provenance 与 trace

- 每次 CLI 启动生成/接收 `trace_id`（环境变量 `QIDI_TRACE_ID`，否则随机 12 位十六进制）；所有日志行携带。
- 命令行参数、cwd、Python/依赖版本、输入文件路径与 SHA-256 写入 `provenance.json` 与日志。
- `discover` 把 `/input` 中除 task/case/数据候选以外的文件列入 `reference_materials`（相对路径、格式、字节数、SHA-256），并写入 provenance；`task_brief` 与报告方法页列出这些材料，SKILL 要求逐个读数据字典/约束原文。候选数据文件（如测试用 noise.csv 或 SQLite）不混入材料清单。
- 日志行格式：`YYYY-MM-DDTHH:MM:SS+08:00 LEVEL logger function file.py:line [trace] message`。
- 日志文件：`<log_dir>/app-YYYYMMDD.log`，按天滚动，保留 14 天（`QIDI_LOG_RETENTION_DAYS` 可改）。默认 `log_dir = ./logs`。

### 4.2 profile.json

字段：`dataset`（id、路径、格式、表名、sha256、行列数）、`columns[]`（类型、非空、缺失率、唯一值、数值描述/IQR 异常、类别 Top 值、flags）、`duplicates`、`warnings`、`suggestions`（候选目标/分组、来自经验银行的提示）。

类型猜测：pandas 读入的数值列为 numeric；布尔/低基数 object 为 categorical；唯一值接近行数的文本列为 identifier 候选；极端长文本列为 text。仅用于提示，最终由 Agent 看 `task.md` 决定。

### 4.3 cleaning_log.json

`config` 保存原始清洗配置；`steps[]` 每步包含 `step`、`op`、`params`、`rows_before/after`、`cells_changed`、`columns`、`detail`、`warnings`；`summary` 汇总行数/缺失/重复/列变化；`input_sha256`、`output_sha256`。支持 op：`rename`、`drop_columns`、`strip_whitespace`、`missing_tokens`、`coerce_numeric`、`convert_units`、`drop_duplicates`、`impute`、`flag_outliers`、`cap_outliers`、`drop_outliers`、`drop_missing`。未知 op 或缺失列直接报错，不跳过。

`convert_units` 要求 `column`、`to` 与 `factors`（源单位→目标单位的正比例因子，目标单位也须在 factors 中）；可用 `unit_col` 按行换算（非空测量缺单位/未知单位直接报错，转换后 `unit_col` 改写为目标单位），或 `from`+`to` 对整列固定换算。`detail` 记录 factor/rows_converted/源单位计数；verify 会在 clean_replay 中重放该换算。

### 4.4 stats.json

- `numeric_summary`, `categorical_summary`, `group_summary`
- `group_tests`：两组用 Welch t + Cohen's d；≥3 组用单因素 ANOVA + eta²；附 Levene、Kruskal-Wallis 参考、分组 Shapiro-Wilk（3≤n≤5000；标注原因）与两组均值差近似 95% CI；p 值附 BH-FDR 修正；说明探索性，非显著正态检验不证明正态。
- `contrasts`：`--contrast LEFT:RIGHT`（可重复）对数值 target 计算指定方向的 `mean(left)-mean(right)`、Welch t、p、BH-FDR、Cohen's d、近似 95% CI、组样本量和均值；`parameters.contrasts` 记录顺序。这样 `high - low` 等任务方向不需要 Agent 事后翻符号。
- `correlations`：Pearson/Spearman 矩阵与目标变量相关排序（仅数值目标）；`pearson_r_ci95` 为 Fisher z 近似；大矩阵另写 CSV。
- `warnings` / `assumptions`：样本量过小、组数不足、常量列、缺失后样本不足等。

### 4.5 图

`matplotlib` Agg 后端；文件名由列名 slug 化，避免中文缺字体时乱码；图题/轴标签使用英文/原始列名。每个图登记 `id,type,path,title,x,y,group,n,created_at,source_sha256,note`。目标散点图额外把每个画出的点写入 `figures/target_scatter_points.csv`（`panel,feature,target,analysis_row,group,x,y`），使每个点能回查到 cleaned.csv 的具体行；图片本身不参与数值计算。

### 4.6 report_quality.py

检查项：

- `required_sections`：摘要、数据与方法、数据质量、结果、图表、复现证据、异常与限制、不确定性（英文同义标题也可）。
- `task_answers`：任务回答（`## 任务回答` / `## Task answers`）为必需章节；草稿态由 `task_completion` 记 warn。
- `placeholders`：TODO/TBD/待补/待确认/占位等。
- `content_substance`：摘要 / 任务回答 / 结果章节不足 20 个有效字符 → fail。
- `task_completion`：报告仍含草稿标记、任务回答仍是模板或过短、最终回答没有引用具体证据文件/图/表 → warn；填好任务回答并清理草稿后 pass。
- `figure_references`：Markdown 引用图片存在且在 figures.json 登记。
- `evidence_files`：profile/stats/provenance/figures 等存在。
- `hash_consistency`：核对 input → profile/cleaning → stats → 当前 `cleaned.csv` 的 SHA-256 与 stats shape；重新清洗后未重算 stats 判 fail；图引用与 artifact 登记路径必须留在 run 目录内。
- `numeric_traceability`：抽取报告中的数字，与统计/剖析/清洗日志、根目录自定义 JSON 证据（如 `supplementary_results.json`）以及 `task_brief` 中任务常数的数值比较（按小数位容差），列出无法对应的数字（warning，可人工复核）；`result/qa_report/verification_report/result_extra` 被排除，避免用结果封装自身的派生计数自证。
- `status`：若报告或 result 为 partial/failed，必须显式说明异常/不确定性。
- 总体 `passed` 仅在无 fail 时为 true；`--strict` 会把 warning 就地改为 fail，并同步写入 `failed` 列表与计数。`assemble --status success` 自动以严格模式复核。

### 4.7 verify_run.py（独立复算）

`verify_run.py` 只读核验，写 `verification_report.json` 与 `verification_report.md`，共 7 项：

- `required_artifacts` / `input_integrity`：核心产物存在；重读原始文件（含 `table`/`sql`），核对文件哈希、行列数、列名与 SQL 记录。
- `hash_chain`：input → cleaning → stats → 当前 cleaned.csv 的 SHA-256 一致性。
- `clean_replay`：从原始数据与 `cleaning_log.config` 重放 `clean_dataframe`，与 cleaned.csv 逐列比较；SQLite 的 `--sql` 在这里也重新执行。
- `row_audit`：源行 1..N 全覆盖、保留/移除互斥、analysis_row 连续且与重放后的索引映射一致、移除原因对应具体 step/op。
- `stats_recompute`：独立重算数值摘要、分组摘要、Welch/ANOVA 统计量与效应量、均值差 95% CI、Pearson/Spearman、目标相关和 BH-FDR；容差 `rtol=1e-7, atol=1e-9`。
- `figure_points`：每个图文件存在、source_sha256 匹配 cleaned.csv；散点图的每个点从 analysis_row 回查 cleaned.csv 的 feature/group 值，数量、源行、x/y、group 全部一致。

该模块不信任已有 QA/结果缓存，也不判断研究设计；`assemble --status success` 必须在严格 QA 之后重新运行它且全部通过。任一检查失败，`assemble` 降级 `partial` 并返回 2。

### 4.8 result.json

最小信封：`schema_version`, `case_id`, `generated_at`, `status`, `source`, `summary`, `results`, `evidence`, `uncertainty`, `exceptions`, `change_records`, `qa`, `verification`, `extensions`。`summary.n_rows/n_columns` 是分析样本，`raw_n_rows/raw_n_columns` 是原始表；`report` 使用实际报告文件名。`results.task_answers` 记录任务回答的状态（draft/final/missing）、来源与正文。`assemble --status success` 重新严格 QA 并运行独立核验；草稿、warning/fail、核验失败或 output_contract 必填顶层字段缺失会把状态降级 `partial` 并返回 2。`result.json` 中已有的契约必填顶层字段在重新 assemble 时保留；最终写到 `/app/output/result.json`。

### 4.9 evidence_bundle.py（输出侧证据包）

官方任务书要求输出保留“原始快照、规则表、日志、代码和版本”。仅在 provenance 中记路径不够，v0.5.0 在输出目录显式落盘：

- `source_snapshot.csv`：`do_profile` 读取原始数据后立即写出全部原始行，前置 `_source_row`（局部清洗前索引）；`profile.dataset.snapshot` 记录路径、SHA-256、行数、行号列。SQLite `--sql` 时快照的是查询结果，SQL 文本另记。
- `code/`：`assemble` 时复制运行时 `.py`、`requirements.txt`、`SKILL.md`、清洗配置 `cleaning_config.json`，写 `manifest.json` 与说明；`build_skill_package.py` 不复制。
- `reproduce.md`：给出 `verify` 命令、从原始输入重建的 pipeline 命令模板、记录参数与去重后的命令历史。
- `audit_trail.md`：汇总输入哈希、SQL、清洗步骤/行数、QA、verify 7 项、代码快照、阶段与版本。

这些文件都登记进 `result.json.evidence.artifacts` 与结果 evidence 索引；`verify` 把快照与原始输入逐值比较，快照被改动则 `input_integrity` fail。证据包失败会把 `success` 降级为 `partial`。

### 4.10 task_brief.py（任务问题摘录与答案闭环）

- `write_task_brief` 在 `profile` 阶段读取已发现的 `task.md`，按问号/动作前缀/列表项机械摘录最多 8 条问题或要求，同时记录 `output_contract` 必填字段、任务文件 SHA-256、前 3000 字符摘录与 `task_found`；写 `task_brief.json/md`。它不含答案，`task.md` 中不可提取时明确标记并回退为空列表。
- `discover` 文本输出显示 4 条摘录与契约字段；`--json` 增加 `task_brief` 摘要。`report_builder` 在「任务回答」草稿中展示问题与必填字段，Agent 必须逐项替换为回答。
- QA 的 `task_completion` 在最终状态下额外要求答案正文引用具体证据文件（如 `stats.json`）、图号或表号；缺失时记 warn，严格检查阻断。
- `assemble` 从最终报告抽取「任务回答」正文到 `result.json.results.task_answers`（status=final 仅当 QA `task_completion` 为 pass；草稿为 draft；缺失为 missing）。这使评分器既可读报告，也可从结构化结果读取答案。

## 5. 四个科研扩展的移植与修正

来源：`openJiuwen/jiuwenswarm` PR !7492（分支 `feature/sci-paper-agent`，2026-10-02 提交 47c74a8）的作者实现。原模块未接入运行时；本项目将其作为可选辅助，并修复审计发现的问题。

| 原模块 | 本项目 | 修正 |
|---|---|---|
| `tiered_store.py` | `experience_bank.py` | 查询前自动清除过期 short/mid；保留原 upsert/query/promote/decay；文本匹配用词元重叠；仅作提示 |
| `hypothesis_evaluator.py` | `hypothesis_evaluator.py` | LLM 分数钳制 1–10 并校验类型；关键词按词边界/中文匹配；三维度从对应字段分别计分，避免交叉污染；历史有界 |
| `trajectory_compressor.py` | `trajectory_compressor.py` | OTLP 按 `startTimeUnixNano` 排序；对“无评价分时用时长”从阈值比较中分离或归一化；空轨迹不生成幽灵 segment；保留率下限 |
| `paper_quality_rails.py` | `report_quality.py` | 通用化到分析报告：章节、证据文件、图引用、数字可追溯、异常/不确定性强制字段；只做提示与门禁，不做内容正确性证明 |

经验银行只作为 planning aid：seed 条目放在 `seed_experience.json`，按数据特征触发命中提示，不写入数值结果。任何经验提示都必须在报告中按当前数据重新验证。

## 6. 设计取舍

| 决策 | 备选 | 选择理由 |
|---|---|---|
| 使用 pandas/scipy/matplotlib | 完全 stdlib | 科研数据分析的常见依赖齐备；自写统计/绘图易错。脚本启动时检查依赖并给出明确错误；目标环境 scientific-python 提供这些库 |
| 生成通用 EDA 报告草稿 | 让 Agent 从零写全部报告 | 降低重复劳动、保证数字与证据一致；仍要求 Agent 按 task.md 补任务特定解释 |
| 通用 QA 以 warning 记录线索，最终 success 强制 strict | 只做软告警 | 数字追溯有格式/舍入噪声，草稿阶段不能一刀切 fail；但最终交付必须把 warning 清零，避免草稿或错误数字被当成成功 |
| 清洗参数与 SQL 查询必须在每一步可重放 | 只在 profile 里展示 SQL | `--sql` 若不贯穿 clean/provenance，多表 JOIN 会退回原始表；v0.4.0 将 SQL 写入 profile/cleaning/provenance，并由 clean_replay 重新执行验证 |
| success 必须同时通过严格 QA 和独立复算 | 只靠 QA 的哈希与结构检查 | 哈希只能证明文件未变，不能证明 stats 数字算对或图点来自源行；verify 重新计算并逐点回查，不通过则降级 partial |
| 输入自动发现优先于追问路径 | 固定 --input/--id/--out | 评测反馈里多次出现首轮停步追问；显式参数仍优先，候选有歧义时明确报错而非猜测 |
| 不把假设评分器作为自动决策器 | 完全自动选择分析 | 关键词启发式不可靠；仅提供候选评估与排序记录，最终由 Agent/人判断 |
| 不将原始数据强行归一化/清洗 | 全自动清洗 | 数据语义需看任务与数据字典；默认无清洗，所有 op 写入配置和日志 |
| 报告中文默认 | 纯英文 | 面向中文科研用户；字段名保留原样；`--language en` 可生成英文模板 |
| 经验银行不自动写入长期层 | 自动沉淀 | 防止一次运行的经验错误固化；后续可显式 `--save-experience`，当前仅 seed 提示 |

## 7. 依赖与运行环境

- Python 3.12（声明 >=3.10）
- 运行依赖：numpy、pandas、scipy、matplotlib（`requirements.txt`）；开发/演示：pytest、xlrd（`requirements-dev.txt`）
- 输入格式：CSV/TSV/JSON/SQLite（Excel 可选，需要 openpyxl，未列入 v0.1 验收）
- 分析运行不访问网络。演示数据下载只在 `examples/build_demo_data.py` 显式执行。

## 8. 错误处理与日志

- 所有 CLI 子命令：解析参数 → 读输入 → 记 INFO 起止与文件字节数 → 异常捕获后 `logger.exception` 记录操作/输入/堆栈，退出码非 0，并尽可能写 `exceptions` 到 `result.json`。
- 不吞异常：`clean_data.py` 遇未知 op/缺列抛 `ValueError` 并在日志中记录 step/column/input。
- 失败路径：顶层 `main()` 捕获异常后写入 `logger.exception`（含 command/inputs/error/堆栈）并退出 1；不会伪造成功或静默继续。`result.json` 只在 `assemble`（或 pipeline 的最后一步）写；若失败发生在 assemble 前，则不会产生 result。assemble 后的 partial/failed 状态通过 `exceptions` 与 `status` 表达。
- 日志默认在 `logs/`；CLI `--log-dir` 可改；测试也会写入临时目录，避免污染。

## 9. 测试策略

- 单测：类型检测、profile 字段、清洗各 op/coerce_numeric 数值 dtype/日志计数、t/ANOVA、Shapiro-Wilk、CI、边界、图文件、QA 各检查项与严格计数、输出契约保留、输入发现、经验银行 TTL/升级、假设评分边界、轨迹压缩排序、打包路径卫生。
- 端到端：三个 UCI 数据集 CSV 与 SQLite 路径；自动发现 + 完整 pipeline；草稿→填任务回答→strict QA→独立核验→assemble success；旧 QA/修改后报告/重新 clean 未重算 stats/缺契约字段/越界图路径的阻断。
- 独立核验：7 项检查全部通过；篡改统计、散点 x 值、cleaned.csv、row_audit.csv 时 verify 返回 2 并定位对应检查；SQLite 多表 LEFT JOIN 查询贯穿 profile→clean→provenance→verify。
- 无网络：测试数据先由 `examples/build_demo_data.py` 构建并提交到 examples/data（CSV/SQLite 文件由仓库保存，不随 Skill 包提交）。
- 基线：先手动设计三组对照，未实测前不得在 SUBMISSION 填写具体提升数字。

## 10. 当前实现状态（2026-12-29，v0.10.0）

- 已实现：`discover/profile/clean/stats/figures/report/qa/verify/assemble/pipeline/hypotheses/compress-trace`；`input_discovery.py`、`task_brief.py`、`verify_run.py`、`evidence_bundle.py`；`qidi_logging.py`、`qidi_io.py`、`profile_data.py`、`clean_data.py`、`eda_stats.py`、`make_figures.py`、`report_builder.py`、`report_quality.py`；经验银行/假设评估/轨迹压缩修正版；`build_skill_package.py`；示例数据构造脚本与 56 个测试。
- 已在本机验证：56 passed；5 个 demo 由 `examples/run_demos.py` 复现，退出码 0，QA `passed=true`（8 pass / 1 warn / 0 fail；warn 为草稿 `task_completion`），独立核验 7/7，result 默认 partial；合成 messy 清洗 7 步，26→24 行、缺失 2→0，result 同时记录 raw 26×4 / analyzed 24×5。
- 输出证据包已验证：每个 demo 生成 `source_snapshot.csv`、`code/`（含 analyze.py / cleaning_config.json / manifest.json）、`reproduce.md`、`audit_trail.md`；`result.json.evidence` 可查其哈希，verify 逐值核对原始快照。
- 任务闭环已验证：带 `task.md` 的契约测试会生成 `task_brief.json`、问题进入 `discover` 与报告草稿；`_complete_report` 后 `results.task_answers.status=final` 且正文引用 `stats.json`；草稿阶段为 draft。
- 参考材料清点已验证：`discover` 列出 `reference_materials`，`task_brief.json`、provenance 与报告方法页包含材料清单；SKILL 要求分析前读原文；测试用 `data_dictionary.md` 覆盖。
- 单位换算已验证：`convert_units` 的 `unit_col` 混合单位换算、固定 from→to 换算与未知单位报错均有断言；`cleaning_log.detail` 记录源单位计数/因子/行数，verify 重放覆盖（56 tests）。
- 定向对比已验证：`--contrast treatment:control` 的 `difference` 为正且 CI 包含差值；`stats_recompute` 同时复算 contrast 与 BH-FDR；报告自动列出 left − right。
- 本地对照试点（Concrete/Iris/Wine/两表 Wine JOIN 各两轮）：两轮合计 baseline 189 请求/227 工具调用/62.00 分钟/124 文件，Skill v0.8 204/248/42.81/412；所有条件数值正确，v0.8 每轮 QA 9/9、verify 7/7，JOIN 案例验证了多表 SQL 血缘。Concrete 第一轮 v0.6→v0.7→v0.8 的请求为 59→37→23。单轮波动大、墙钟受并发影响；两轮合计请求/工具 Skill 更多但墙钟更少，效率结论混合，不是官方分数；完整测量与限制见 [`BENCHMARK-2026-12-29.md`](BENCHMARK-2026-12-29.md)。
- 目前不包含：真实官方案例的 `case.json` / `output_contract` 实测、三组基线实验、任务特定的回归/分类/时间序列模板；旧输出目录复用仍不自动清理（请每次用新 run 目录）。这些在 `docs/KNOWN-ISSUES.md` 中列为 P0/P1。
- `result.json` 的 `status` 策略：pipeline 默认 `partial`；`assemble --status success` 会重跑严格 QA 与独立核验，任何 warning/fail、核验失败、草稿标记或契约必填字段缺失都会降级 `partial` 并返回 2。`report.md` 初始标注“自动 EDA 草稿”，不冒充任务特定答案。
- `numeric_traceability` 在普通 QA 中是 warning，在最终严格 QA 中阻断；补充分析的脚本/结果需登记进证据或在报告中引用。
- 提交包：`dist/qidiwork-research-analysis-skill/` 由 `build_skill_package.py` 生成（精确文件数/字节见 `dist/skill_manifest.json`）；构建校验必需文件、UTF-8、本机盘符路径、Windows 专用启动器、GitHub URL 与 50 文件/500KB/2MB 上限。
