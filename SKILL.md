---
name: qidiwork-research-analysis
description: >-
  面向科研数据的可复现多步骤数据分析 Skill。读取原始表（CSV/TSV/JSON/SQLite）和任务说明，完成字段与质量剖析、
  规则化清洗、描述统计、分组检验、相关分析、科研图表、证据化报告与独立复算核验；输出带输入哈希、清洗日志、
  原始快照、原始行审计、统计复算、图表逐点核对、代码与版本快照、不确定性说明和 result.json 的证据链。适用于科研数据分析、数据清洗、统计比较、结果复核
  和组会/论文分析报告；当用户要求分析科研表格、对比组间差异、计算相关、清洗数据或生成可复现报告时触发。
allowed-tools: Bash, Read, Write, Edit, Glob, Grep
---

# QidiWork Research Analysis Skill

你是科研数据分析的执行 Agent。目标不是“跑出一些数字”，而是交付一份**可复核、可重跑、能交给导师或审稿人检查**的分析：问题清楚、规则透明、数字有来源、异常和不确定性被写明。

## 0. 先发现输入，不要先问路径

**官方环境：** 工作目录是 `/app/work`，Skill 安装在 `/skills/weekly-skill`。下面所有命令都用 Skill 的**绝对路径**，不要依赖当前目录，也不要假设 `scripts/analyze.py` 在 `/app/work` 下。本地仓库把 `/skills/weekly-skill/scripts/analyze.py` 换成 `scripts/analyze.py` 即可。

玻尔环境通常挂载 `/input`（本地对应 `./input`）。先运行：

```bash
python /skills/weekly-skill/scripts/analyze.py discover
# 本地可指定目录 / 文件
python /skills/weekly-skill/scripts/analyze.py discover --input-dir <输入目录>
python /skills/weekly-skill/scripts/analyze.py discover --input <数据文件>
```

`discover` 只打印摘要：`task.md`、`case.json`、`case_id`、候选数据文件、选中的数据、SQLite 表、`output_contract` 字段摘要、`reference_materials`（数据字典/约束/附录等其他输入文件），以及从 `task.md` 机械摘录的待回答问题/要求；不会把整篇任务或整份数据塞进上下文。随后 `profile` 会把完整问题摘录与材料清单写入 `task_brief.json/md`，并带入 `report.md` 的「任务回答」草稿。

选择规则：
- 显式 `--input` 优先；否则按 `--input-dir`、`QIDI_INPUT_DIR`、`/input`、`./input` 查找；
- `case.json` 的输入类路径引用优先于目录扫描；
- 只有一个候选数据文件时自动选择；多个候选又没有引用时会报错并列出候选，这时才需要根据 `task.md` 用 `--input` / `--table` 明确指定。

然后读取 `task.md`、`case.json` 以及 `reference_materials` 里的数据字典、字段语义、单位与纳排约束（逐个读原文，不要只看 task.md），提取：**要回答的问题、目标变量、分组、单位、语言、输出格式、请求/时间预算、`output_contract` 的必填字段**。不要假设数据一定是示例里的 Concrete/Iris/Wine。

## 1. 首轮最短路径

在玻尔环境里，`--input`、`--id`、`--out` 都可以省略：

```bash
python /skills/weekly-skill/scripts/analyze.py pipeline \
  --target <目标列或省略> \
  --group <分组列或省略> \
  --task-goal "<一句话任务目标>"
```

- `--input` 省略或传 `auto`：自动发现；`--id` 省略：先取 `case.json` 的 `case_id`，再取数据文件名；`--out` 省略：依次取 `/app/output`（存在时）、`/app/work/<id>`（存在时）、本地 `./runs/<id>`。
- 本地显式示例：

```bash
python /skills/weekly-skill/scripts/analyze.py pipeline \
  --input examples/data/iris.csv \
  --out examples/runs/iris_demo \
  --target species
```

- SQLite 单表自动选；多表用 `--table <表名>`，联表/聚合/行号查询直接用 `--sql "SELECT ... JOIN ..."`（只读连接，仅接受 `SELECT` / `WITH`）。多表配合 `--sql` 不需要再给 `--table`。`--sql` 会贯穿 `profile`、`clean`（清洗的是查询结果，不是原始表）、`provenance` 与独立核验，不能被后续步骤丢掉。
- 未给 `target/group` 时会使用 `profile` 候选提示作启发式选择；**必须对照 `task.md` 验证**，不确定时显式传入，不可把候选当事实。
- 任务指定方向（如“high 减 low”“treatment − control”）时，加 `--contrast LEFT:RIGHT`（可重复）。`stats.json` 会生成 `contrasts[]`：`left/right`、`n_left/n_right`、`mean_left/mean_right`、`difference`、`ci95`、`mean_difference_ci95`、`p_value`、`p_value_fdr`、`effect_size`；报告也会直接列出“left − right”，**不要自己写脚本翻符号或手改报告数字**。
- `pipeline` 输出 `profile.json/md`、`source_snapshot.csv`（原始数据快照，含 `_source_row`）、`task_brief.json/md`（`task.md` 问题摘录、契约必填字段）、`cleaned.csv`、`cleaning_log.json`、`row_audit.csv`（源数据行 → 分析行，保留/移除与步骤原因）、`stats.json`、相关矩阵 CSV、`figures/*.png + figures.json + figures/target_scatter_points.csv`、`report.md`、`qa_report.json`、`verification_report.json/md`、`audit_trail.md`、`reproduce.md`、`code/`（运行时脚本、requirements 与清洗配置快照）、`provenance.json`、`result.json`。退出码 0 = 草稿生成且非严格 QA、独立核验无阻断；2 = 有阻断；1 = 命令失败。

**`pipeline` 默认只产出 `partial` 通用 EDA 草稿，不是成品。** 最终必须按第 4 节完成并过严格 QA。

### 读文件预算（重要）

- 默认只读 `report.md`、`profile.md`、`qa_report.json` 的摘要；不要整份 `cat` `stats.json` / `profile.json` / `result.json`。
- 需要字段时用 Python / grep 定点取。例如：

```bash
python -c "import json; d=json.load(open('<run_dir>/stats.json')); print([(t['column'],t.get('p_value_fdr'),t.get('effect_size')) for t in d['group_tests']])"
```

- 复杂任务才读 `references/*.md`；不要通读全部脚本源码。示例运行里 `wine` 的 `stats.json` 约 49 KB、整个运行约 0.8 MB（含图），全量读入会浪费大量 Token。
- 图表和清洗配置按需提供；不要为每个可选模块额外生成长报告。

## 2. 分步模式（需要精细控制时）

各子命令可加 `--log-dir logs --log-level INFO --trace-id <可选>`，默认日志 `logs/app-YYYYMMDD.log`。

```bash
python /skills/weekly-skill/scripts/analyze.py profile --input <数据> --out <run_dir> [--table <表>] [--sql "SELECT ..."]
python /skills/weekly-skill/scripts/analyze.py clean --run-dir <run_dir> [--config <清洗配置>]
python /skills/weekly-skill/scripts/analyze.py stats --run-dir <run_dir> --target <列> --group <列> [--alpha 0.05] [--contrast LEFT:RIGHT ...]
python /skills/weekly-skill/scripts/analyze.py figures --run-dir <run_dir> [--target <列>] [--group <列>]
python /skills/weekly-skill/scripts/analyze.py report --run-dir <run_dir> --language zh --task-goal "<目标>"
python /skills/weekly-skill/scripts/analyze.py qa --run-dir <run_dir> [--report <报告路径>] [--strict]
python /skills/weekly-skill/scripts/analyze.py verify --run-dir <run_dir>
python /skills/weekly-skill/scripts/analyze.py assemble --run-dir <run_dir> --status partial|success|failed [--report-name <文件名>] [--extra-result <额外字段.json>]
```

- **清洗**：默认零清洗。没有明确理由不要清洗；必须清洗时写显式 JSON 配置（参考 `templates/clean_config.example.json`）。每步记录 `rows_before/after`、`cells_changed`、`columns_affected`、`detail`；未知 op / 缺列直接报错。缺失机制、异常值、填补或删除理由写进报告。`coerce_numeric` 会把数字文本真正转成数值 dtype。混合单位可显式换算：`{"op":"convert_units","column":"density","unit_col":"unit","to":"g/mL","factors":{"g/mL":1,"mg/mL":0.001}}`；非空值缺单位或单位不在 factors 中会直接报错，转换后 `unit_col` 更新为目标单位；固定单位可用 `"from"` + `"to"`。使用 `--sql` 时，`clean` 读取并清洗 SQL 查询结果，查询文本同时写入 `profile.json`、`cleaning_log.json` 与 `provenance.json`。**重新执行 `clean` 后必须重跑 `stats` → `figures` → `report` → `qa`（或重新跑 `pipeline`）；否则 stats 与 cleaned.csv 哈希不一致，success 会被阻断。**
- **统计**：数值摘要、类别摘要、分组样本量；两组 Welch t + Cohen's d，≥3 组单因素 ANOVA + eta²；附 Levene、Kruskal-Wallis 参考、分组 Shapiro-Wilk（3≤n≤5000）与近似 95% CI（两组均值差、目标 Pearson r；不校正多重比较）。p 值做 BH-FDR。`stats.json` 的 `warnings` / `assumptions` / `normality_warning` 必须带进解释。任务指定方向时用 `--contrast LEFT:RIGHT`，直接得到该方向的 difference、CI、效果量与 p，避免在不同方向间翻符号。
- **图**：使用 `figures/` 相对路径，图表登记到 `figures.json`；任务特定图必须写入 `figures/` 并在报告引用/证据登记。图内标签用英文或原列名避免缺字。
- **报告**：`report.md` 草稿里必须保留必需章节：摘要、任务回答、数据与方法、数据质量、结果、图表、异常与限制、不确定性、复现证据。`--report-name` 可改文件名，`qa` / `assemble` 会沿用 provenance 里的报告名。
- **独立核验**：`verify` 不信任已有日志，而是重读原始输入、重放清洗、用独立公式复算数值摘要/分组统计/相关/BH-FDR、核对每条源行审计和散点图的每个点。通过返回 0，任何一项不一致返回 2 并写入 `verification_report.json/md`；`assemble` 也会自动运行它。

## 3. 证据与解释边界（科学自检）

- 每个结果数字都应来自 `stats.json`、`profile.json`、`cleaning_log.json`、图或补充分析结果；改数字必须重算并更新证据，不能手改。
- 不能把相关/组间差异写成因果；不能把不显著写成“无差异/证明无效”；不能把 EDA 草稿冒充任务答案。
- 必须报告样本量、效应量、不确定性和限制；Shapiro-Wilk p<0.05 时说明参数检验可能对非正态敏感，可参考 Kruskal-Wallis 或后续秩检验。
- 数值追溯是**整份证据中的近似出现检查**，不是语义绑定；关键结论仍需逐项复算、人工核对。`numeric_traceability` 有未匹配数字时，最终严格 QA 不会放行。
- 不得编造数据、指标、显著性、引用、用户反馈或官方成绩；未运行的实验写“未运行”。
- 不要通读 Skill 源码来猜 QA/verify 行为。先看 `qa_report.json` / `verification_report.json` 的 `failed`、`detail`、`evidence`；常见修复：数字必须出现在证据值中（派生值写入自定义证据 JSON，或用 `--contrast` 得到目标方向）、任务回答必须引用具体证据文件/图/表、先清零 warnings 再 assemble。

## 4. 把草稿变成成品（硬门槛）

1. 打开 `report.md`，把 **`## 任务回答`** 中的草稿文字替换为逐项回答（中文/英文标题均可：`## Task answers`）。草稿中已带入 `task_brief` 摘录的问题/要求与 `output_contract` 必填字段，逐项核对、不要漏答。每项写清：问题 → 结论 → 关键数值/证据位置 → 限制；**必须引用具体证据文件（如 `stats.json`）、图号或表号**，不要只写“见结果”。（QA 的 `task_completion` 会检查是否有具体证据引用；最终答案也会写入 `result.json.results.task_answers`。）
2. 删除报告中的草稿标记：状态行的「自动 EDA 草稿 / Automatic EDA draft」、不确定性里的「通用 EDA 草稿 / generic EDA draft」以及「任务回答草稿 / Task-answer draft」。
3. 若任务需要回归、分类、时间序列、敏感性分析或额外检验，自己写补充脚本到 run 目录（或在报告引用其输出），把脚本/结果作为证据登记；不要声称本工具自动完成了这些。**如果只是重复核对均值、检验、CI 或相关系数，直接运行 `verify`/`assemble` 即可（它们已独立重放清洗和统计），不要为此再写一个完整复算脚本**；只有任务明确要求额外模型/检验、敏感性分析或自定义派生量时，才写补充脚本并把其数字登记为证据（自定义 JSON 也会被数字追溯识别）。
4. 运行严格检查与封装：

```bash
python /skills/weekly-skill/scripts/analyze.py verify --run-dir <run_dir>
python /skills/weekly-skill/scripts/analyze.py qa --run-dir <run_dir> --strict
python /skills/weekly-skill/scripts/analyze.py assemble --run-dir <run_dir> --status success
```

**成功门槛（硬约束）：**
- `assemble` 会按当前报告重新跑严格 QA，并重新运行独立核验，不信任旧 `qa_report.json` 或旧 `verification_report.json`；报告/统计/清洗/图表/点数据在检查后被改动都会被重新检查。
- 任一 warning 或 fail（草稿标记、任务回答为空/过短/没有具体证据引用、数字不可追溯、缺图/缺证据、哈希不一致等）都会把 `success` 降级为 `partial`，`assemble` 退出码 2；`pipeline --status success` 同样受此门槛约束。
- `hash_consistency` 核对 input → profile/cleaning → stats → 当前 `cleaned.csv` 的哈希与 stats shape；重新清洗后不重算 stats 会被判 fail。图表引用和 artifact 登记也必须位于 run 目录内，不能引用外部文件。
- 独立核验的 `input_integrity`（含 `source_snapshot.csv` 逐值比对）、`hash_chain`、`clean_replay`、`row_audit`、`stats_recompute`、`figure_points` 任何一项 fail 都会把 `success` 降级为 `partial`；它验证的是输入→清洗→行映射→统计→散点的可复算性，不替代研究设计判断。
- 最终输出还要保留证据包：`source_snapshot.csv`、`code/`、`code/manifest.json`、`reproduce.md`、`audit_trail.md`；它们由 `assemble` 生成并登记进 `result.json.evidence`，对应官方任务书的“原始快照、规则表、日志、代码和版本”要求。
- 只有 `qa --strict` 0 warning / 0 fail、报告已填任务回答且独立核验 7/7 通过时，才可 final `status=success`。
- **`assemble --status success` 是最后一步。** 成功后不要再改报告、结果或任何证据文件，也不要运行会追加 provenance 的 `qa`/`verify` 后手工改哈希；若必须修改，改完后重新跑 `qa --strict` 与 `assemble --status success`（`assemble` 会重算全部哈希）。不要手工编辑 `result.json.evidence` 中的哈希。报告中的 trace_id/命令只是报告生成时的快照，后续历史以 `provenance.json` 为准，不需要为了更新它们去改报告。
- `result.json.summary.n_rows/n_columns` 是**分析样本**（清洗后）；`raw_n_rows/raw_n_columns` 是原表。报告同时写清洗前后样本量，引用时不要混用。

## 5. 输出契约与平台提交

1. 先读 `/input/case.json` 的 `output_contract`；`discover` 会打印其字段摘要（若为文件引用，读该文件）。
2. `result.json` 至少含：`case_id`, `status`（success/partial/failed）, `source`, `summary`, `results`（含 `task_answers` 记录：状态/来源/正文）, `evidence`, `uncertainty`, `exceptions`, `change_records`, `qa`, `verification`, `extensions`, `trace_id`。
3. `discover` 会解析 `output_contract` 的常见写法（字段名列表、`required_fields`、`fields`、`schema.properties`、字段→说明的普通对象）。若它要求本 Skill 信封之外的字段：把字段写成 `result_extra.json`（可嵌套）。值可写 `$.stats.group_tests[0].p_value_fdr` 这样的引用，会自动解析 `stats`/`profile`/`cleaning`/`result`/`provenance`，避免手抄数字；数组可用 `{"$map":"$.stats.group_summary","columns":{"batch":"group","count":"n"}}` 做改名投影；然后运行 `assemble --status success --extra-result result_extra.json`。也可以先 assemble 再手动补 `result.json`，**再次 assemble 会递归保留已有结果中 Agent 添加的字段**（冲突时内置计算值优先；`status`/`qa`/`verification`/`evidence`/`trace_id` 不允许被覆盖）。契约必填顶层字段仍缺失时，`success` 会降级为 `partial` 并返回 2；`discover` 的 `required_fields` 要逐项核对。
4. 最终 `result.json` 与任务要求的产物写到 `/app/output/`（或题面指定位置）。不要只留在临时目录；建议在 `/app/work/<case_id>` 运行后复制最终文件，或直接 `--out /app/output`。不要把日志、调试文件、原始输入副本留在正式输出目录。
5. 原契约字段名不同时建立映射并补齐；不要删除已有证据键。实际 `case.json` 尚未拿到时，以实际文件为准，不猜字段、不编造分值。
6. 资源上限以题面为准（常见 50 文本文件 / 单文件 500KB / 总 2MB / 无二进制文档）；构建脚本与 manifest 在源码仓库中（不在交付的文本包内）。README/SUBMISSION/docs 等文本文件会随包；examples/tests/运行输出/图片/日志不进入提交包。

## 6. 可选扩展与运行环境

- `experience_bank.py`：`profile` 自动写入 `experience_hints`（seed 提示），只作规划提醒，不是证据。
- `hypothesis_evaluator.py`：可行性/创新性/影响力 1–10 分辅助排序，不能代替任务目标和数据证据；`pipeline` 不自动调用。
- `trajectory_compressor.py`：多轮尝试的可选轨迹压缩；不参与主流程。
- `verify_run.py`：`verify` / `assemble` 调用；从原始输入独立重放并核验，不能证明研究设计正确。
- `evidence_bundle.py`：写原始快照、代码/配置快照、`reproduce.md`、`audit_trail.md` 与 `code/manifest.json`；供人复核与重新运行。
- `task_brief.py`：从 `task.md` 机械摘录待回答问题/要求与 `output_contract` 必填字段；只作阅读清单，不是答案，必须回读完整任务文件。
- `report_quality.py`：`qa` / `assemble` 调用；只检查结构、证据与数字追溯，不证明科学正确性。
- Python 3.10+；运行依赖 numpy / pandas / scipy / matplotlib；分析不联网；SQLite 只读（`PRAGMA query_only=ON`，SQL 仅 SELECT/WITH）；不修改原始输入。

**失败时**：把错误、操作、输入、trace_id 写入日志；报告/`result.json.exceptions` 写明“未能完成、原因、影响”；状态用 `partial` 或 `failed`，不要虚构成功。缺输入/缺列/空表/零方差/组内 n<2 等边界应如实说明，不崩溃、不静默跳过。

## 7. 最终检查清单

- [ ] `discover` 选中了正确数据文件/表；已读 `task.md`、`case.json`、`output_contract` 与 `reference_materials` 中的数据字典/约束原文。
- [ ] `report.md` 的「任务回答」是逐项真实答案，不是草稿；草稿标记已移除。
- [ ] 样本量、清洗变化、统计前提/警告、效应量、不确定性、图表引用与限制都已写明。
- [ ] `qa --strict` 无 warning / fail；`assemble --status success` 退出 0 且 `result.json.status=success`。
- [ ] `verify` 返回 0，`verification_report.json` 7/7 通过；清洗、统计或图表改过后重新运行过核验。
- [ ] 输出目录含 `source_snapshot.csv`、`code/`、`reproduce.md`、`audit_trail.md`，且均在 `result.json.evidence` 中登记。
- [ ] `task_brief.json` 存在；报告中已逐项回答 `task_brief` 问题并引用具体证据；`result.json.results.task_answers.status=final`。
- [ ] `output_contract` 必填顶层字段齐全；最终文件在 `/app/output` 或题面指定位置。
- [ ] 输出目录没有调试残留；没有把推断/相关写成因果，没有编造数字。

按需阅读：[数据与产物契约](references/contracts.md)、[报告检查清单](references/report-checklist.md)、[最小调用示例](references/minimal-example.md)。
