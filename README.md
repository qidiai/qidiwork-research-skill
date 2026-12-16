# QidiWork Research Analysis Skill

面向科研数据工作的 Agent Skill：把 CSV/TSV/JSON/SQLite 表格，按 **输入快照 → 数据剖析 → 规则清洗 → 统计检验 → 图表 → 证据化报告 → 质量 Rail** 做成可复核、可重跑的分析。

**当前状态：v0.1 本地验证版，公开 GitHub：<https://github.com/qidiai/qidiwork-research-skill>。** 未在玻尔官方 DeepSeek Harness 上实测；三组基线数字尚未产生（待实测后补）。详见 [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md)。

## 已验证的事实（2026-12-16，本地 Python 3.12）

- **38 项测试全部通过**：`python -m pytest tests -q`。
- 公开 UCI 数据 + SQLite 端到端运行通过：
  - **Concrete**（1030×9，0 缺失，25 完全重复行）：目标 `compressive_strength` 的 Pearson 相关：`cement` r=0.498、`superplasticizer` r=0.366、`age_days` r=0.329（BH-FDR 后 p<1e-25）。
  - **Iris（UCI bezdekIris 修正版）**（150×5，1 重复行）：4 个形态特征在 3 个 species 间经 BH-FDR 后均显著；`petal_length_cm` eta²=0.941，`petal_width_cm` eta²=0.929。
  - **Wine**（178×14，0 重复）：13 个数值特征在 3 个 class 间均显著（BH-FDR）；`flavanoids` eta²=0.728，`proline` eta²=0.704。
  - **Iris SQLite**：与 CSV 输入得到相同的 4 个显著检验结果，验证 `.sqlite` 只读读取路径。
  - 5 次 demo `qa_report.json` 均 `passed=true`（7/7 pass，0 fail，0 warn）。
- 合成 `messy_demo` 清洗演示：7 个显式步骤，26→24 行，缺失单元格 2→0，删除 2 个重复 sample_id，标记并缩尾 1 个 IQR 异常值；每步写入 `cleaning_log.json`。
- 四个 PR !7492 扩展的审计修正（假设分数 1–10 钳制、TTL 查询自动老化、OTLP 按时间排序、空轨迹不生成幽灵段、4 点轨迹可压缩）均有测试。

> 以上是**工程验证与公开数据示例**，不是平台自动评分，也不是相对白板 Agent / 简单 Prompt / Top SKILL 的增益。三组对照尚未实测。

## 它解决什么

- 字段、缺失、重复和异常逐项核对，留下记录；
- 清洗规则显式写在 JSON 配置里，每步记录行数和受影响列，不静默丢数据；
- 统计数字与 `stats.json`、图、报告同源，可回溯到原始输入 SHA-256；
- 报告质量 Rail 检查章节、占位符、图引用、证据文件和数字追溯；
- 四项科研扩展（经验银行、假设评估、轨迹压缩、报告质量）只作辅助，失败不破坏主流程；修复了原 PR 的审计问题。

## 快速开始

```powershell
cd G:\qidiwork_research_skill
python -m pip install -r requirements.txt
```

### 1. 构建公开演示数据（需要网络与 xlrd）

```powershell
python examples\build_demo_data.py
```

生成 `examples/data/`：Concrete / Iris（bezdekIris 修正版）/ Wine 的 CSV + SQLite，以及**合成** `messy_demo`。原始 URL、原始与构建后 SHA-256 记在 `examples/data/sources.json`；这些是本地验证副本，**不是官方固定案例**。说明见 [examples/data/README.md](examples/data/README.md)。

### 2. 跑一个完整 EDA 草稿

```powershell
python scripts\analyze.py pipeline `
  --id iris_demo `
  --input examples\data\iris.csv `
  --out examples\runs\iris_demo `
  --target species
```

产物在 `examples/runs/iris_demo/`：`profile.json`/`profile.md`、`cleaned.csv`、`cleaning_log.json`、`stats.json`、`correlation_pearson.csv`、`correlation_spearman.csv`、`figures/*.png`、`figures.json`、`report.md`、`qa_report.json`、`provenance.json`、`result.json`。

SQLite 输入：加 `--table iris`，例如 `--input examples\data\iris.sqlite`。

一次性复现 5 个本地 demo（Iris/Concrete/Wine/messy/Iris SQLite）并打印 QA 状态：

```powershell
python examples\run_demos.py
```

### 3. 清洗演示（合成数据，非科研真实数据）

```powershell
python scripts\analyze.py pipeline `
  --id messy_demo `
  --input examples\data\messy_demo.csv `
  --out examples\runs\messy_demo `
  --target value --group group `
  --clean-config examples\configs\messy_clean.json
```

`examples/configs/concrete_dedup_sensitivity.json` 展示了 Concrete 的“去重敏感性"变体，属于研究选择而非常规必需步骤，不要把它当作官方案例清洗要求。

### 4. 分步调用

```powershell
python scripts\analyze.py profile --id concrete_demo --input examples\data\concrete.csv --out examples\runs\concrete_demo
python scripts\analyze.py stats --run-dir examples\runs\concrete_demo --target compressive_strength
python scripts\analyze.py figures --run-dir examples\runs\concrete_demo
python scripts\analyze.py report --run-dir examples\runs\concrete_demo --language zh
python scripts\analyze.py qa --run-dir examples\runs\concrete_demo
python scripts\analyze.py assemble --run-dir examples\runs\concrete_demo --status success
```

> `pipeline` 默认 `status=partial`（仅是通用 EDA 草稿）；完成 task.md 的任务特定分析、改好报告且 QA 通过后，再显式 `assemble --status success`。QA 失败时成功会被自动降级为 `partial`。

### 5. 可选：假设评估与轨迹压缩

```powershell
python scripts\analyze.py hypotheses --input templates\hypotheses.example.json --out examples\runs\iris_demo\hypotheses_scored.json
python scripts\analyze.py compress-trace --input <trace.json> --out examples\runs\trace_compressed.json
```

### 6. 测试与构建提交包

```powershell
python -m pytest tests -q
python scripts\build_skill_package.py
```

`build_skill_package.py` 只打包 `SKILL.md`、`scripts/`、`references/`、`templates/`、`docs/` 以及说明/许可证等文本文件到 `dist/qidiwork-research-analysis-skill/`；**不包含** examples/tests/运行输出/图片。它会校验 ≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB、无符号链接，并把清单写到 `dist/skill_manifest.json`。`GITHUB_URL.txt` 已填公开仓库 URL。

## 输出与证据摘要

| 文件 | 内容 |
|---|---|
| `profile.json/md` | 来源/SHA-256、字段类型、缺失、重复、常量/ID 候选、IQR 异常、经验提示 |
| `cleaned.csv` + `cleaning_log.json` | 清洗结果与每步 rows before/after、cells_changed、columns_affected、detail；零步也记录 |
| `stats.json` + `correlation_*.csv` | 描述统计、分组汇总、Welch t / ANOVA（效应量、Levene、Kruskal-Wallis 参考、BH-FDR）、Pearson/Spearman、假设与警告 |
| `figures/*.png` + `figures.json` | 直方图、分组箱线图、相关热图、目标散点图（若有数值目标）与登记 |
| `report.md` | 中文/英文 EDA 报告草稿（含摘要、方法、质量、结果、图表、异常与限制、不确定性、复现证据） |
| `qa_report.json` | 7 项质量检查及证据（stats 缺失时追加 1 项）；缺失必需章节/占位符/缺文件/缺图表为 fail，其余通常 warn |
| `result.json` | 机读结果信封：`case_id`、`status`、`source`、`summary`、`results`、`evidence`、`uncertainty`、`exceptions`、`change_records`、`qa`、`extensions`、`trace_id` |
| `provenance.json` | 命令、trace_id、软件版本、参数、输入/输出、阶段记录 |

详细字段契约见 [references/contracts.md](references/contracts.md)，报告要求/自检清单见 [references/report-checklist.md](references/report-checklist.md)。

最小调用示例（合成 12 行数据 + 调用命令 + 示意输出）见 [references/minimal-example.md](references/minimal-example.md)；输入文件为 `templates/minimal_example.csv`，**不是正式案例结果**。

**与玻尔平台契约合并：** 运行时先读 `/input/task.md`、`/input/case.json` 的 `output_contract`；将本 Skill 的 result 键与契约要求合并，保留全部必填字段，最终写入任务要求的 `/app/output/result.json`（或题面指定路径）。具体步骤见 [SKILL.md](SKILL.md) 第 3 节；在未读到真实 case.json 前不假设字段名。

## 日志

- 默认 `logs/app-YYYYMMDD.log`（同时输出到 stderr）；`--log-dir` 或 `QIDI_LOG_DIR` 可改。
- 级别 `QIDI_LOG_LEVEL` 默认 INFO；保留期 `QIDI_LOG_RETENTION_DAYS` 默认 14 天。
- 每行带时区 ISO 时间戳、级别、模块/函数、`文件:行号`、trace_id。失败时顶层异常带 command/inputs/error 与完整堆栈；用 trace_id 可还原全过程。
- 例如：`2026-12-16T23:31:47+08:00 INFO qidi.analyze do_profile analyze.py:268 [a1b2c3d4e5f6] ...`。

## 目录结构

```text
qidiwork_research_skill/
├── SKILL.md                  # Agent 入口（frontmatter：name/description/allowed-tools）
├── README.md
├── SUBMISSION.md             # 好任务/好作品/好效果/引用与反馈（效果实测前留空）
├── GITHUB_URL.txt            # 公开 GitHub 仓库：https://github.com/qidiai/qidiwork-research-skill
├── LICENSE                   # Apache-2.0
├── THIRD_PARTY_NOTICES.md
├── requirements.txt
├── docs/                     # 需求、设计、变更、已知问题
├── scripts/
│   ├── analyze.py            # CLI：profile/clean/stats/figures/report/qa/assemble/pipeline/hypotheses/compress-trace
│   ├── qidi_logging.py       # 统一日志与 trace_id
│   ├── qidi_io.py            # 读表、哈希、JSON、版本
│   ├── profile_data.py       # 数据剖析
│   ├── clean_data.py         # 规则清洗与日志
│   ├── eda_stats.py          # 描述统计、检验、相关
│   ├── make_figures.py       # 图表
│   ├── report_builder.py     # 报告草稿
│   ├── report_quality.py     # 报告质量 Rail（QA）
│   ├── experience_bank.py    # 分层经验银行（审计修正版）
│   ├── hypothesis_evaluator.py
│   ├── trajectory_compressor.py
│   ├── seed_experience.json
│   └── build_skill_package.py
├── references/               # contracts.md / report-checklist.md
├── templates/                # 清洗配置、假设候选项示例
├── examples/                 # 公开数据、清洗示例、运行产物（不进 Skill 包）
├── tests/                    # 单测与端到端（不进 Skill 包）
├── logs/
└── dist/                     # build_skill_package.py 产物
```

## 引用与致敬

- **四个科研扩展**来自 `openJiuwen/jiuwenswarm` PR !7492（作者 `fengzii`，分支 `feature/sci-paper-agent`，commit `47c74a8`；GitHub #7376），Apache-2.0；原始版权声明保留在文件头与本项目 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 中。本项目做了逐项修正并新增测试。
- **演示数据**：UCI Concrete Compressive Strength（Yeh 1998）、Iris（Fisher 1936，`bezdekIris.data` 修正版）、Wine（Aeberhard et al. 1994）；见 [examples/data/README.md](examples/data/README.md) 与 `examples/data/sources.json`。
- 本项目的 Skill 封装、CLI、报告质量检查、证据链与测试为新增实现；不声称 100% 原创。

## 限制与下一步

见 [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md)。重点：
1. 官方固定案例未接触；需拿到真实 `/input/case.json` 后适配 `output_contract`。
2. 三组对照（白板/简单 Prompt/Top SKILL）与官方 Harness 运行尚未进行，SUBMISSION 中的“好效果”待实测。
3. GitHub 公开仓库已建立，需以未登录浏览器复验可访问；发布链接见 `GITHUB_URL.txt`。
4. 建模/回归/分类/时间序列等任务特定分析需 Agent 额外写脚本；本工具负责通用 EDA、清洗、统计、图、报告与质量门禁。
