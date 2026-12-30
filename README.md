# QidiWork Research Analysis Skill

面向科研数据工作的 Agent Skill：把 CSV / TSV / JSON / SQLite 表格，按 **输入快照 → 自动发现输入 → 数据剖析 → 规则清洗 → 统计检验 → 图表 → 证据化报告 → 质量 Rail → 独立复算 → 结果封装** 做成可复核、可重跑的分析。

**当前状态：代码库 v0.10.0（本地验证版），官方最佳成绩来自 v0.2.0；公开仓库：<https://github.com/qidiai/qidiwork-research-skill>。** 官方 12 月赛已出分五次：185858（v0.2.0）**73/100**（当前最高）；198029（v0.8.0）**64.3333/100**；198478（v0.10.0）**32.3333/100**；198501（重建的 v0.2.0 + 188 条当前轨迹）**39/100**；198511（185858 的精确重放：32 文件、383,315 bytes 包 + 原 35 条轨迹，bundle 903,787 bytes）**53/100**，均为 `outcome=partial`、`scoringState=final`。官方 20:29 回复：198029 属正常评测波动；其 GitHub 加分待复核；197856/197906 为 evaluation_error 终态、暂未入队重评；197804/197856/197906/198029 的 `quota_charged` 均为 0。同一 v0.2.0 来源三次得 73 / 39 / 53，而 198511 与 185858 的 903,787-byte 包相同（原始 185858 bundle 不可下载，未逐字节比对，但重建包和轨迹大小/内容均对应）；当前无法判断这是正常评测波动，还是 12-28 至 12-29 间案例/判分器/模型条件变化。额度已用尽：官方 12-30 07:31 核查确认，5/5 额度由 185858、198029、198478、198501、198511 五次已出分记录占用；197804（evaluation_error）与 198524（quota_exceeded，未上传包、未进入评测）均为 quota_charged=0。GitHub 加分：198029 当前 0（work_match_needs_review）、198501/198511 为 github_unavailable、185858 的 github_bonus 字段为空，待复核原始归档确认 73 分是否已含加分。185858/198501/198511 分差原因及 197804 异常原因已登记内部复核，有结论后同步；v0.3.0 真实分数仍未知。本地四任务两轮对照试点不是官方成绩，且未能预测官方分数；三组官方/正式对照仍未跑。详见 [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md)。

## 已验证的事实（2026-12-29，本地 Python 3.12）

- **56 项测试全部通过**：`python -m pytest tests -q`。
- 5 个本地演示（Concrete、Iris、Wine、合成 messy 清洗、Iris SQLite）由 `examples/run_demos.py` 复现；均为通用 EDA 草稿，`result.json` 默认 `partial`，不能冒充任务特定答案。每次运行都独立重放清洗、复算统计、核对行审计、原始快照与散点图点，7/7 通过；同时生成 `source_snapshot.csv`、`code/`、`reproduce.md`、`audit_trail.md`。
- 任务闭环：给定 `task.md` 时自动生成 `task_brief.json/md`，把问题/要求与 `output_contract` 必填字段写入 `discover` 摘要和报告草稿；最终回答写入 `report.md` 并回填 `result.json.results.task_answers`。QA 要求任务回答引用具体证据文件、图或表。
- 参考材料：`discover` 与 `task_brief` 自动清点 `/input` 中除 task/case/data 之外的引用材料（如数据字典、约束、附录），报告方法页列出；SKILL 要求分析前逐个读原文，避免只读 task.md 漏字段语义/单位/纳排规则。
- 单位换算：清洗配置新增 `convert_units`（`unit_col` 按行换算或 `from`→`to` 固定换算）；缺单位/未知单位直接报错，转换后单位列同步更新，`detail` 记录源单位计数/因子，verify 重放。
- 本地对照试点（Concrete、Iris、Wine、多表 Wine JOIN 各两轮）：baseline 两轮合计 62.00 分钟、189 次模型请求、227 次工具调用、124 文件；Skill v0.8 为 42.81 分钟、204 次请求、248 次工具调用、412 文件。所有任务数值全部正确，Skill 每次均为 `status=success`、QA 9/9、verify 7/7。Skill 模型请求/工具调用略多，但观测墙钟更短；单轮波动很大（如 Concrete baseline 2.95→7.91 分钟），且是并发运行，不是官方成绩；方法与限制见 [docs/BENCHMARK-2026-12-29.md](docs/BENCHMARK-2026-12-29.md)。
- 公开 UCI 数据与 SQLite 端到端运行通过：Concrete 1030×9、Iris 150×5、Wine 178×14；合成 messy 清洗 26→24 行、缺失 2→0、去重 2 行、异常 1 个标记并缩尾。
- 本地验证包含输入自动发现、任务回答门槛、严格最终 QA、raw/analyzed 样本量区分、分组 Shapiro-Wilk 与 95% CI、SQLite 只读 SQL 防护、多表 JOIN 血缘、原始快照、代码快照、独立复算与篡改检测。
- 线上匿名 GitHub API 已确认仓库 `private=false`，根目录含 `SKILL.md`、`LICENSE`（Apache-2.0）。

> 以上是**工程验证与公开数据示例**，不是平台自动评分，也不是相对白板 Agent / 简单 Prompt / Top SKILL 的增益。三组对照尚未实测。

> 说明：提交包 `dist/qidiwork-research-analysis-skill/` 只含文本 Skill 文件，不含 `examples/`、`tests/`、构建脚本与 `requirements-dev.txt`。下文的测试/演示/重建命令请在公开 GitHub 仓库执行；在文本包里使用 `discover`、`pipeline`、`qa`、`verify`、`assemble`。

## 快速开始（本地仓库）

```bash
git clone https://github.com/qidiai/qidiwork-research-skill.git
cd qidiwork-research-skill
python -m pip install -r requirements.txt
```

测试与本地演示需要额外开发依赖：

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
python examples/run_demos.py
```

### 1. 先发现输入（推荐）

官方评测工作目录是 `/app/work`，Skill 安装路径是 `/skills/weekly-skill`。在评测环境请始终用绝对路径调用，不能假设 `scripts/analyze.py` 位于当前目录：

```bash
python /skills/weekly-skill/scripts/analyze.py discover
```

以下本地命令在仓库根目录执行。

```bash
python scripts/analyze.py discover
# 本地指定文件或一个明确的输入目录
python scripts/analyze.py discover --input examples/data/iris.csv
python scripts/analyze.py discover --input-dir <只含单个数据候选的输入目录>
```

`discover` 只输出摘要：`/input`（或 `./input`）里的 `task.md`、`case.json`、候选数据文件、选中的数据、SQLite 表、`output_contract` 字段摘要，以及从 `task.md` 机械摘录的待回答问题/要求（最多 4 条）；不会把整篇任务或整份数据读入上下文。

自动发现规则：
- `--input` 显式文件优先；否则按 `--input-dir`、`QIDI_INPUT_DIR`、`/input`、`./input` 查找；
- `case.json` 的输入类路径引用优先于目录扫描；
- 只有一个候选数据文件时自动选用；多个候选且无引用时直接报错并列出候选，不静默猜测。

### 2. 生成通用分析草稿

在玻尔环境里，`--input`、`--id`、`--out` 都可以省略：

```bash
python scripts/analyze.py pipeline --target <目标列> --group <分组列> --task-goal "<一句话任务目标>"
```

默认输出目录依次取：`/app/output`（存在时）、`/app/work/<case_id>`（存在时）、本地 `./runs/<id>`。`--id` 默认取 `case.json` 的 `case_id`，再退回数据文件名。

本地仓库示例：

```bash
python scripts/analyze.py pipeline \
  --input examples/data/iris.csv \
  --out examples/runs/iris_demo \
  --target species
```

任务指定方向（例如 high 减 low）时加 `--contrast high:low`（可重复）。`stats.json` 会给出定向的 `difference`、`ci95`、`p_value`、`effect_size`，报告直接列出“left − right”，无需自己翻符号。

产出：`profile.json/md`、`source_snapshot.csv`（原始数据快照，含 `_source_row`）、`task_brief.json/md`（`task.md` 问题摘录与契约字段）、`cleaned.csv`、`cleaning_log.json`、`row_audit.csv`（源数据行 → 分析行、保留/移除原因）、`stats.json`、`correlation_*.csv`、`figures/*.png + figures.json + figures/target_scatter_points.csv`、`report.md`、`qa_report.json`、`verification_report.json/md`、`audit_trail.md`、`reproduce.md`、`code/`（运行时脚本与配置快照）、`provenance.json`、`result.json`。

### 3. 按 `task.md` 完成任务并收尾

1. 先读 `task.md`、`case.json` 和 `output_contract`，再读 `report.md`（不要把完整 `stats.json` / `profile.json` / `result.json` 全量灌进上下文；需要字段时用 Python 或 grep 定点取）。
2. 把 `report.md` 中「任务回答」草稿换成逐项回答；同步移除「自动 EDA 草稿」「通用 EDA 草稿」等草稿标记（状态行与不确定性章节）。
3. 任务需要额外清洗、回归、分类、敏感性分析时，写补充脚本并把结果登记到报告/证据。
4. 最终检查并封装：

```bash
python scripts/analyze.py verify --run-dir <run_dir>
python scripts/analyze.py qa --run-dir <run_dir> --strict
python scripts/analyze.py assemble --run-dir <run_dir> --status success
```

**成功门槛（硬约束）：**
- `assemble --status success` 会按当前 `report.md` 重新跑 **严格 QA**，并重新运行独立核验，不信任旧 `qa_report.json` / `verification_report.json`；
- 任何 warning 或 fail（包括任务回答草稿、数字无法追溯、缺证据、图引用问题）都会把状态降级为 `partial`，命令退出码为 `2`；
- 任务回答必须包含实质文字，并引用具体证据文件（如 `stats.json`）、图号或表号；仅写“见结果”或空泛结论会在 QA 中记 warn，严格检查阻断；
- `qa_report.json` 缺失、报告在 QA 后被改动，都会在 `assemble` 时被重新检查；
- QA 还会核对 `input → cleaning → stats → cleaned.csv` 的哈希链与 stats 行列数；重新 `clean` 后没有重算 `stats` 时会直接判 fail，不能继续 `success`；
- 独立核验会重读原始输入、重放清洗、复算统计量、定向对比和 BH-FDR、核对 `row_audit.csv` 和每个散点；任何一项被篡改或陈旧，`assemble` 都会降级为 `partial` 并返回 2；
- `assemble` 还会写原始数据快照、`code/` 代码与清洗配置快照、`reproduce.md` 和 `audit_trail.md`，覆盖官方任务书要求的“原始快照、规则表、日志、代码和版本”；`verify` 校验 `source_snapshot.csv` 与原始读入逐值一致；最终任务回答同时写入 `result.json.results.task_answers`（含 `status=draft|final|missing`、来源和正文）。
- `pipeline` 默认只产出 `partial` 草稿；`pipeline --status success` 若严格 QA 不通过同样会降级并非零退出。

### 4. 输出契约

`discover` 会解析 `case.json` 中 `output_contract` 的常见写法：字段名列表、`required_fields`、`fields`（字符串或 `{name/key,...}` 对象）、`schema.properties` / `properties`、或“字段→说明”的普通对象。若它要求本 Skill 信封之外的字段，把真实值写成 JSON（可嵌套），在最终封装时传入：

```bash
python scripts/analyze.py assemble --run-dir <run_dir> --status success --extra-result result_extra.json
```

`result_extra.json` 的值可写 `$.stats.group_tests[0].p_value_fdr` 这样的引用，自动解析 `stats`/`profile`/`cleaning`/`result`/`provenance`，避免手抄数字；数组可写 `{"$map":"$.stats.group_summary","columns":{"batch":"group","count":"n"}}` 做改名投影。也可以先 assemble 再手动补 `result.json`；再次 assemble 会递归保留已有结果中 Agent 添加的字段（冲突时内置计算值优先；`status`/`qa`/`verification`/`evidence`/`trace_id` 不允许被覆盖）。契约必填顶层字段仍缺失时，`success` 会降级为 `partial` 并返回非零退出码。真实平台的 `output_contract` 仍以实际 `case.json` 为准。

## 统计与 QA 能保证什么

- 组间比较：两组 Welch t + Cohen's d；≥3 组单因素 ANOVA + eta²；附 Levene、Kruskal-Wallis 参考与分组 Shapiro-Wilk 检查（3≤n≤5000；不显著不等于正态）。
- 95% 置信区间：两组均值差用 Welch 自由度与 t 临界值；目标变量 Pearson r 用 Fisher z 近似（n>3 且 |r|<1）；均未做多重比较校正。
- BH-FDR：用于分组检验与目标相关；统计显著不等于重要或因果。
- QA 是结构/证据/数字追溯门禁，不证明科学正确或研究设计合理；`numeric_traceability` 是数值出现检查，不能替代逐项复算。它读取 `profile/stats/cleaning_log/figures/provenance`、根目录自定义 JSON 证据（如 `supplementary_results.json`）以及 `task_brief` 中的任务常数；不读取 `result/qa_report/verification_report/result_extra` 里由 Agent 自行填写的数字。
- `verify` 是独立一致性核验：原始输入 → 清洗重放 → 行审计 → 统计复算 → 散点回查；它能发现数据/统计/图表被改动，但仍不能判断研究设计、因果推断或业务口径是否正确。

## 打包

```bash
python scripts/build_skill_package.py
```

输出到 `dist/qidiwork-research-analysis-skill/`，并写 `dist/skill_manifest.json`。提交包为 UTF-8 文本，上限 50 文件 / 单文件 500 KB / 总计 2 MB、无符号链接。构建会拒绝缺失的必需文件、本机盘符绝对路径、Windows 专用启动器命令和无效的 GitHub URL。`dist/`、`logs/`、`examples/runs/` 规则上不提交到公开仓库。

## 目录

```text
qidiwork-research-skill/
├── SKILL.md                 # Agent 入口（精简流程 + 参考索引）
├── README.md                # 本文件
├── SUBMISSION.md            # 参赛说明
├── GITHUB_URL.txt / LICENSE / THIRD_PARTY_NOTICES.md / requirements*.txt
├── docs/                    # 需求、设计、CHANGELOG、KNOWN-ISSUES、审计记录
├── scripts/                 # analyze.py、input_discovery.py、清洗/统计/报告/QA/打包
├── references/              # 数据契约、报告检查清单、最小示例（按需加载）
├── templates/               # 清洗配置、假设示例、最小输入
├── examples/                # 本地演示数据与运行结果（不进提交包）
├── tests/                   # 单元/集成测试（不进提交包）
├── dist/                    # 提交包构建产物（不进公开仓库）
└── logs/                    # 默认日志（本地）
```

## 方法、来源与限制

- 四个科研扩展（经验银行、假设评估、轨迹压缩、报告质量 Rail）只作可选辅助；来源和 Apache-2.0 注释见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
- 演示数据来自 UCI 公开数据集，见 [examples/data/README.md](examples/data/README.md)；不是官方固定案例。
- 官方 Harness / 固定案例适配、三组对照、真实 output_contract 实测、若干 P1 已知限制见 [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md)。

## 📄 许可证 / License

> **抵制 Anthropic 声明 / Boycott Anthropic**：本项目作者明确拒绝并抵制Anthropic公司(包括其关联公司、子公司及任何代表其行事的主体)以任何形式使用本项目的源代码、二进制文件、文档或衍生作品，用于模型训练、微调、蒸馏、数据采集或评测(包括但不限于Claude系列模型)。任何上述使用行为均视为对本项目作者意愿的违背。完整声明见 [LICENSE](./LICENSE)。
>
> The authors of this project explicitly refuse and boycott Anthropic (including its affiliates, subsidiaries, and any entity acting on its behalf) from using this project's source code, binaries, documentation, or derivative works in any form for model training, fine-tuning, distillation, data collection, or evaluation (including but not limited to the Claude series models). Any such use is deemed a violation of the authors' intent. See [LICENSE](./LICENSE) for the full statement.
