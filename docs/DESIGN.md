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
  ├─ 1. 输入快照与契约解析（原始哈希、字段、输出要求）
  ├─ 2. profile_data.py → profile.json / profile.md
  ├─ 3. 分析规划：读经验提示 + 假设评分（可选）→ 选定分析路径
  ├─ 4. clean_data.py → cleaned.csv + cleaning_log.json
  ├─ 5. eda_stats.py → stats.json + 相关矩阵 CSV
  ├─ 6. make_figures.py → figures/*.png + figures.json
  ├─ 7. 按 task.md 补任务特定分析与解释；生成 report.md
  ├─ 8. report_quality.py → qa_report.json
  └─ 9. build_result.py / assemble → result.json + provenance.json
```

支持两种运行模式：

- **分步模式**：Agent 按任务需要分别调用脚本、自己写额外分析脚本，最后统一 QA。适合未知固定案例。
- **pipeline 模式**：`python scripts/analyze.py pipeline --input ... --id ...` 一键生成通用 EDA 草稿；用于快速启动、演示与基线对照，不代替任务特定解释。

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
├── docs/                     # 需求、设计、变更、已知问题
├── scripts/
│   ├── qidi_logging.py       # 统一日志（控制台+按天文件，trace_id）
│   ├── qidi_io.py            # 输入读取、哈希、JSON 输出、版本收集
│   ├── profile_data.py       # 数据剖析
│   ├── clean_data.py         # 规则驱动清洗与清洗日志
│   ├── eda_stats.py          # 描述/分组统计、检验、相关
│   ├── make_figures.py       # 图表
│   ├── report_builder.py     # 通用 EDA 报告草稿
│   ├── report_quality.py     # 报告质量 Rail
│   ├── analyze.py            # CLI 入口（分步与 pipeline）
│   ├── experience_bank.py    # 分层经验银行（修正版）
│   ├── hypothesis_evaluator.py # 多维假设评估（修正版）
│   ├── trajectory_compressor.py # 轨迹压缩（修正版）
│   ├── seed_experience.json  # 经验银行初始条目
│   └── build_skill_package.py # 仅文本的提交包构建与资源限制校验
├── references/               # 给 Agent 的方法参考
├── templates/                # 清洗配置示例等
├── examples/                 # 演示数据、运行结果（不进入提交 Skill 包）
├── tests/                    # 单测与端到端测试（不进入提交 Skill 包）
├── dist/                     # build_skill_package.py 产物（不提交到 Skill 文本包）
└── logs/                     # 默认运行日志（本地）
```

## 4. 证据链与数据结构

### 4.1 provenance 与 trace

- 每次 CLI 启动生成/接收 `trace_id`（环境变量 `QIDI_TRACE_ID`，否则随机 12 位十六进制）；所有日志行携带。
- 命令行参数、cwd、Python/依赖版本、输入文件路径与 SHA-256 写入 `provenance.json` 与日志。
- 日志行格式：`YYYY-MM-DDTHH:MM:SS+08:00 LEVEL logger function file.py:line [trace] message`。
- 日志文件：`<log_dir>/app-YYYYMMDD.log`，按天滚动，保留 14 天（`QIDI_LOG_RETENTION_DAYS` 可改）。默认 `log_dir = ./logs`。

### 4.2 profile.json

字段：`dataset`（id、路径、格式、表名、sha256、行列数）、`columns[]`（类型、非空、缺失率、唯一值、数值描述/IQR 异常、类别 Top 值、flags）、`duplicates`、`warnings`、`suggestions`（候选目标/分组、来自经验银行的提示）。

类型猜测：pandas 读入的数值列为 numeric；布尔/低基数 object 为 categorical；唯一值接近行数的文本列为 identifier 候选；极端长文本列为 text。仅用于提示，最终由 Agent 看 `task.md` 决定。

### 4.3 cleaning_log.json

`config` 保存原始清洗配置；`steps[]` 每步包含 `step`、`op`、`params`、`rows_before/after`、`cells_changed`、`columns`、`detail`、`warnings`；`summary` 汇总行数/缺失/重复/列变化；`input_sha256`、`output_sha256`。支持 op：`rename`、`drop_columns`、`strip_whitespace`、`missing_tokens`、`coerce_numeric`、`drop_duplicates`、`impute`、`flag_outliers`、`cap_outliers`、`drop_outliers`、`drop_missing`。未知 op 或缺失列直接报错，不跳过。

### 4.4 stats.json

- `numeric_summary`, `categorical_summary`, `group_summary`
- `group_tests`：两组用 Welch t 检验 + Cohen's d；≥3 组用单因素 ANOVA + eta²；附带 Levene 方差齐性检验；p 值附 BH-FDR 修正；说明正态性未验证、探索性。
- `correlations`：Pearson/Spearman 矩阵与与目标变量的相关排序（仅数值目标）；大矩阵写 CSV。
- `warnings` / `assumptions`：样本量过小、组数不足、常量列、缺失后样本不足等。

### 4.5 图

`matplotlib` Agg 后端；文件名由列名 slug 化，避免中文缺字体时乱码；图题/轴标签使用英文/原始列名。每个图登记 `id,type,path,title,x,y,group,n,created_at,source_sha256,note`。图片仅用于报告展示，不参与数值计算。

### 4.6 report_quality.py

检查项：

- `required_sections`：摘要、数据与方法、数据质量、结果、图表、复现证据、异常与限制、不确定性（英文同义标题也可）。
- `placeholders`：TODO/TBD/待补/待确认/占位等。
- `figure_refs`：Markdown 引用图片存在且在 figures.json 登记。
- `evidence_files`：profile/stats/provenance/figures 等存在。
- `numeric_traceability`：抽取报告中的数字，与统计/剖析/清洗日志中的数值比较（按小数位容差），列出无法对应的数字（warning，可人工复核）。
- `status`：若报告或 result 为 partial/failed，必须显式说明异常/不确定性。
- 总体 `passed` 仅在无 fail 时为 true；warning 不阻断但记录。

### 4.7 result.json

最小信封：`schema_version`, `case_id`, `generated_at`, `status`, `source`, `summary`, `results`（执行的分析结果文件索引）, `evidence`, `uncertainty`, `exceptions`, `change_records`, `qa`, `extensions`。与题目 output_contract 合并时保留所有要求字段；无法满足的要求进入 `exceptions` 并在 `status` 标部分完成。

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
| 质量检查以 warning 为主 | 直接 fail | 数字追溯有格式/舍入噪声，硬失败会阻断有效报告；真正缺失章节/文件才 fail |
| 不把假设评分器作为自动决策器 | 完全自动选择分析 | 关键词启发式不可靠；仅提供候选评估与排序记录，最终由 Agent/人判断 |
| 不将原始数据强行归一化/清洗 | 全自动清洗 | 数据语义需看任务与数据字典；默认无清洗，所有 op 写入配置和日志 |
| 报告中文默认 | 纯英文 | 面向中文科研用户；字段名保留原样；`--language en` 可生成英文模板 |
| 经验银行不自动写入长期层 | 自动沉淀 | 防止一次运行的经验错误固化；后续可显式 `--save-experience`，当前仅 seed 提示 |

## 7. 依赖与运行环境

- Python 3.12（声明 >=3.10）
- 依赖：numpy、pandas、scipy、matplotlib；可选：pytest（测试）
- 输入格式：CSV/TSV/JSON/SQLite（Excel 可选，需要 openpyxl，未列入 v0.1 验收）
- 分析运行不访问网络。演示数据下载只在 `examples/build_demo_data.py` 显式执行。

## 8. 错误处理与日志

- 所有 CLI 子命令：解析参数 → 读输入 → 记 INFO 起止与文件字节数 → 异常捕获后 `logger.exception` 记录操作/输入/堆栈，退出码非 0，并尽可能写 `exceptions` 到 `result.json`。
- 不吞异常：`clean_data.py` 遇未知 op/缺列抛 `ValueError` 并在日志中记录 step/column/input。
- 失败路径：顶层 `main()` 捕获异常后写入 `logger.exception`（含 command/inputs/error/堆栈）并退出 1；不会伪造成功或静默继续。`result.json` 只在 `assemble`（或 pipeline 的最后一步）写；若失败发生在 assemble 前，则不会产生 result。assemble 后的 partial/failed 状态通过 `exceptions` 与 `status` 表达。
- 日志默认在 `logs/`；CLI `--log-dir` 可改；测试也会写入临时目录，避免污染。

## 9. 测试策略

- 单测：类型检测、profile 字段、清洗各 op 与日志计数、t/ANOVA 结果与边界、图文件生成、QA 各检查项、经验银行 TTL/升级、假设评分边界、轨迹压缩排序。
- 端到端：三个 UCI 数据集 CSV 与 SQLite 路径；一次完整 pipeline；断言产物存在且字段齐全。
- 无网络：测试数据先由 `examples/build_demo_data.py` 构建并提交到 examples/data（CSV/SQLite 文件由仓库保存，不随 Skill 包提交）。
- 基线：先手动设计三组对照，未实测前不得在 SUBMISSION 填写具体提升数字。

## 10. 当前实现状态（2026-12-16）

- 已实现：`scripts/analyze.py` 的 `profile/clean/stats/figures/report/qa/assemble/pipeline/hypotheses/compress-trace`；`qidi_logging.py`、`qidi_io.py`、`profile_data.py`、`clean_data.py`、`eda_stats.py`、`make_figures.py`、`report_builder.py`、`report_quality.py`；经验银行/假设评估/轨迹压缩修正版；`build_skill_package.py`；示例数据构造脚本与 38 个测试。
- 已在本机验证：38 passed；5 个 demo（Iris CSV、Concrete CSV、Wine CSV、messy_demo CSV+config、Iris SQLite）由 `examples/run_demos.py` 复现，退出码 0，QA 7/7 pass，result 默认 partial；合成 messy 清洗 7 步，26→24 行、缺失 2→0。
- 目前不包含：真实官方案例的 `case.json` 适配、三组基线实验、公开仓库发布、任务特定的回归/分类/时间序列模板。这些在 `docs/KNOWN-ISSUES.md` 中列为 P0/P1。
- `result.json` 的 `status` 默认策略：pipeline 明确传 `partial`；`assemble --status success` 仅在 QA passed 时生效，否则降级 partial。`report.md` 里标注“自动 EDA 草稿”，不冒充任务特定答案。
- `qa_report.json` 的 `numeric_traceability` 是 warning 级；如果补充了自定义分析，需把相应脚本/结果登记进证据或在报告中引用，以便追溯。
- 提交包：`dist/qidiwork-research-analysis-skill/` 由 `build_skill_package.py` 生成，当前 30 个文本文件、约 31 万 bytes（精确值见 `dist/skill_manifest.json`；限制 50 文件 / 单文件 500KB / 总 2MB）；`GITHUB_URL.txt` 已填 `<https://github.com/qidiai/qidiwork-research-skill>`。
