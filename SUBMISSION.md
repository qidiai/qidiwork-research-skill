# SUBMISSION — QidiWork Research Analysis Skill

> 玻尔 AI 产品挑战赛 Skill 共创（共创三群）/ 科研多步骤数据分析方向。
> **当前状态：代码库 v0.10.0（本地验证版）；公开 GitHub：<https://github.com/qidiai/qidiwork-research-skill>；三组正式对照尚未实测。** 官方 12 月赛已出分五次：185858（v0.2.0）**73/100**（当前最高）；198029（v0.8.0）**64.3333/100**；198478（v0.10.0）**32.3333/100**；198501（重建的 v0.2.0）**39/100**；198511（185858 的 903,787-byte 原包精确重放）**53/100**（均 partial，final）。官方 20:29 回复：198029 属正常评测波动，GitHub 加分待复核；197856/197906 为 evaluation_error 终态、暂未入队重评；197804/197856/197906/198029 的 quota_charged 均为 0。同一 v0.2.0 来源三次得分 73/39/53，差异 34 分；官方 12-30 07:31 核查：5/5 额度由 185858/198029/198478/198501/198511 五次已出分记录占用；197804 与 198524 均为 quota_charged=0。GitHub 加分：198029=0（work_match_needs_review）、198501/198511=github_unavailable、185858 待复核原始归档；185858/198501/198511 分差及 197804 异常已登记内部复核，待结论。本地四任务两轮试点不是官方分数（见第三节）。

## 一、好任务：真实问题是什么

科研数据分析的痛点不只是“不会写 Python”，而是**一条分析链上反复做、又最容易出错的事**：

1. 拿到原始表（CSV / SQLite）后，要逐列核对字段、缺失、重复、异常、类型和单位；
2. 每次都要重新决定怎么清洗、怎么处理缺失/异常，处理了又说不清改了哪几行；
3. 描述统计、分组比较、相关分析的口径与假设容易被忽略（小样本、零方差、多变量、多组比较）；
4. 报告里的数字和图表、统计表经常对不上，最后的“质量检查”只能靠人工；
5. 换一个数据集，前一次的经验与失败记录很难复用。

**适合谁：** 做组会报告、课程论文、科研论文数据分析的研究生/科研人员，以及需要复核别人分析口径的团队。

**为什么值得做：** 让分析结果不仅能“出图”，还能回答：从哪个原始文件来、做了哪些规则性改动、用了什么统计假设、哪些结果不确定、哪些任务没有回答。这直接对应科研可信度与审稿复核。

## 二、好作品：我们做了什么

**QidiWork Research Analysis Skill** 是一个 Agent 可调用的 Skill 包（`SKILL.md` + 可运行脚本 + 参考文档），把分析流程固定为：

**输入快照 → 数据结构剖析 → 分析规划（可选假设排序）→ 规则化清洗 → 统计 → 图表 → 证据化报告 → 质量 Rail → 独立复算核验 → 证据包（快照/代码/日志/复现说明）→ result.json**

关键设计：

| 设计 | 说明 |
|---|---|
| 先找输入，后读题 | `discover` 解析 `/input`、`task.md`、`case.json`、数据候选、`output_contract` 与 `reference_materials`（数据字典/约束/附录）；不硬编码固定数据集答案 |
| 证据链 | 输入 SHA-256、清洗日志（每步行数/单元格变化）、统计 JSON、图登记、命令/版本/trace_id 全部落盘 |
| 独立复算 | `verify` 重读原始输入、重放清洗、复算统计量与 BH-FDR、核对每一条源行审计和每个散点；`assemble --status success` 必须同时通过严格 QA 与独立核验 |
| 原始快照与代码证据 | 输出保留 `source_snapshot.csv`、`code/`（脚本+配置+manifest）、`reproduce.md`、`audit_trail.md`；对应官方任务书的“原始快照、规则表、日志、代码和版本”要求 |
| 任务答案闭环 | `task_brief.json/md` 自动摘录 `task.md` 问题与 `output_contract` 字段并带入报告草稿；QA 要求答案引用具体证据文件/图/表；最终答案回填 `result.json.results.task_answers` |
| 定向对比与效率 | `--contrast LEFT:RIGHT` 直接产出任务方向的 difference/CI/效果量，避免 Agent 手写翻符号；本地 Concrete 试点把 Skill 模型请求从 59 降到 23（与基线持平），同时保留 QA 与 verify |
| 单位换算 | 清洗配置 `convert_units` 支持按单位列或固定 `from`→`to` 换算，缺/未知单位直接报错；单位列同步改写，源单位计数/因子/行数写入清洗日志，verify 重放 |
| 不静默处理 | 默认不清洗；每步清洗显式配置；缺失/异常/零方差/小样本都进入 warnings/exceptions/uncertainty |
| 报告质量 Rail | 检查必需章节、占位符、图引用存在性、证据文件、数字可追溯性；fail 会阻断 `success` |
| 复用四项科研扩展 | 分层经验银行（提示）、多维假设评估（辅助排序）、轨迹压缩（多轮分析轨迹）、报告质量检查（已泛化）；修复了审计发现的范围/排序/TTL 问题 |
| 可复核的通用 EDA | 在公开 UCI Concrete / Iris (Bezdek variant) / Wine 和 SQLite 输入上端到端通过；不把这些示例冒充官方结果 |
| 任务特定分析由 Agent 完成 | 脚本只做确定性计算/检查；问题理解、额外建模、解释与取舍由 Agent 按 task.md 完成 |

### 当前已验证的事实（本地）

- **自动化测试：56 项全部通过**（`python -m pytest tests -q`，2026-12-29，Python 3.12）。
- **四个公开数据端到端运行 + SQLite 运行完成**：
  - Concrete：1030×9；25 个完全重复行；0 缺失；目标 `compressive_strength`；Pearson 与 `cement` r=0.498、`superplasticizer` r=0.366、`age_days` r=0.329（p_fdr 均 <1e-25）。
  - Iris（UCI bezdekIris 修正版）：150×5；1 个重复行；四个形态学变量在 3 个 species 间经 BH-FDR 后均显著；`petal_length_cm` eta²=0.941、`petal_width_cm` eta²=0.929。
  - Wine：178×14；0 重复；13 个数值特征在 3 个 class 间经 BH-FDR 后均显著；`flavanoids` eta²=0.728、`proline` eta²=0.704。
  - Iris SQLite：与 CSV 输入得到相同的 4 个显著检验结果（同样的数据，不同输入格式）。
- **清洗演示（合成 messy_demo，不是科研真实数据）**：7 步显式规则把 26 行→24 行、缺失单元格 2→0、删除 2 个重复 sample_id、标记并缩尾 1 个 IQR 异常值；每一步写入 cleaning_log。
- **QA**：5 次 demo 运行 `qa_report.json` 均 `passed=true`（8 pass / 1 warn / 0 fail；唯一 warn 为 `task_completion`，提示 pipeline 仍是通用 EDA 草稿）；`result.status` 均为 `partial`。
- **独立核验**：5 次 demo `verification_report.json` 均 7/7 通过（原始输入完整性、哈希链、清洗重放、行审计、统计复算、散点回查）；测试还验证了篡改统计、散点、清洗表或行审计会被 `verify` 判 fail。
- **收尾门槛（2026-12-18 新增）**：`assemble --status success` 会重跑严格 QA；草稿标记、任务回答为空、数字不可追溯、缺证据或契约必填字段缺失都会降级 `partial` 并返回 2。输入支持 `discover` 自动发现；统计附分组 Shapiro-Wilk 与两组/相关近似 95% CI。
- **证据链硬校验**：`hash_consistency` 核对 input → cleaning → stats → 当前 `cleaned.csv` 的 SHA-256 与 stats 行列数；重新清洗未重算 stats 会判 fail，不能继续 success；图引用/证据登记限制在 run 目录内。
- **2026-12-28 可用性补强**：SKILL 的官方环境命令改为 `/skills/weekly-skill/scripts/analyze.py` 绝对路径（工作目录 `/app/work` 可直接执行）；`output_contract` 支持字段列表、`required_fields`、`fields`、`schema.properties` 与普通字段映射；新增 `assemble --extra-result <json>`，并递归保留 Agent 已添加到 `result.json` 的字段。
- **2026-12-29 v0.4.0 深度补强**：修复 `--sql` 未贯穿 `clean`/`provenance`/`profile` 的血缘断链，SQLite 多表 JOIN 现在从查询结果开始清洗并写入全链路；新增独立 `verify`（7 项检查）与散点图逐点数据回查；`assemble --status success` 自动要求核验通过；`--extra-result` 支持 `$map` 数组改名投影。`python -m pytest tests -q` 为 56 passed，5 个 demo 全部 QA 与核验通过。
- **2026-12-29 v0.5.0 证据完整化**：按官方任务书补齐输出证据包：`source_snapshot.csv`（全部原始读入行 + `_source_row`）、`code/`（运行时脚本、requirements、清洗配置与 manifest）、`reproduce.md`、`audit_trail.md`。`verify` 的 `input_integrity` 现在还会逐值核对快照与原始数据；`result.json.evidence` 与 `provenance` 阶段记录同步登记。56 tests passed，5 个 demo 7/7 核验通过。
- **2026-12-29 v0.6.0 任务答案闭环**：`task_brief` 自动提取 `task.md` 中可能的问题/要求与契约必填字段，`discover` 输出与报告草稿均可见；QA 的 `task_completion` 新增“必须引用具体证据文件/图/表”的提示；最终回答以 `results.task_answers`（status/source/text）写入 `result.json`。56 tests passed。
- **2026-12-29 v0.7/v0.8 试点驱动优化**：新增 `--contrast LEFT:RIGHT`（定向差异/CI/效果量进入 stats 与报告）；QA 数字追溯纳入根目录自定义 JSON 证据与 `task_brief` 任务常数；报告 trace/命令改为“生成时快照”，SKILL 明确 assemble 后不再改证据、不重复写二次复算脚本。本地试点 baseline 23 请求/2.95 分钟，Skill v0.6 59/11.65 分钟 → v0.7 37/6.33 → v0.8 23/4.57；详见 [`docs/BENCHMARK-2026-12-29.md`](docs/BENCHMARK-2026-12-29.md)。
- **审计修正**：原 PR !7492 的假设评分越界（LLM 返回 999 时总分 1506）已修复为 1–10 钳制与维度独立计分；TTL 查询不老化、OTLP 未按时间排序、空轨迹幽灵段、4 点不压缩等已有回归测试。

### 与已有方案的关系（诚实边界）

- **原创/新增：** Skill 入口与工作流、CLI 管线、报告质量检查、输入哈希/证据/QA、示例数据构建、全部测试，以及上述四项扩展的修正版。
- **借鉴与来源：**
  - 四个科研扩展来自作者在 `openJiuwen/jiuwenswarm` 的 PR !7492（`feature/sci-paper-agent`，2026-10-02，Apache-2.0）；原模块的版权声明保留在来源与文件头中。
  - 分层经验银行是在 JiuwenSwarm 上游 `ExperienceBank` 的三层思路上重做；不是完全原创。
  - 演示数据来自 UCI：Concrete（Yeh 1998）、Iris（Fisher 1936，UCI bezdekIris 变体）、Wine（Aeberhard et al. 1994）；仅用于本地验证，不是官方固定案例。
  - 统计计算使用 SciPy/pandas/numpy，绘图使用 matplotlib；未拷贝其源码。
- **没有声称：** 未声称 100% 原创；未声称已有自动评分、用户反馈或三组对照结果；未使用任何未公开数据/预制答案。

## 三、好效果：官方首轮、本地试点与待实测对照

> 按题面说明，平台会为固定的 3 个案例生成/提供基础 Agent 与加载 Skill Agent 的对照，参赛者不提交白板、隐藏测试或预生成正式答案，也不得编造平台分数。下面三组对照是面向共创交流的补充实验设计，**尚未运行**。官方 12 月赛首轮 attempt 185858 已产生总分 **73/100**；平台不提供逐项明细或官方固定案例下载，且 v0.3.0 后续提交因模型网关 HTTP 400 未生成评分，因此本文件不填任何未实测数字。

必须在同一模型、同一任务/数据、同一工具权限与预算下，至少 3 次重复，才能填这一节。Token Plan 已于 2026-12-17 收到；官方固定案例与官方 Harness 运行尚未进行，**以下实验尚未执行**：

| 对照 | 设置 | 指标 |
|---|---|---|
| ① 白板 Agent | 官方 DeepSeek Harness，不加载任何 SKILL | 任务完成率、答案数值正确率、证据可追溯性、报告 QA 通过率、耗时/工具调用 |
| ② 简单 Prompt | 3–5 行提示词（同模型、同工具、同预算） | 同上 |
| ③ 同领域 Top SKILL | 选公开的科研数据分析 Skill（发布前确定并注明作者/链接/许可） | 同上 |
| Ours | 加载本 SKILL.md + scripts | 同上 |

### 本地四任务两轮试点（非官方，已运行）

在官方模型网关故障期间，做了同模型、同任务、同工具权限的本地四任务试点（Concrete/Iris/Wine/多表 Wine JOIN，各两轮，不是官方成绩）。所有任务、所有条件的核心数值均正确；基线在若干轮次也自行写了独立核对（例如 Iris 22/22、Wine 93/93/33/33、Concrete 66/66），但并非每轮都有统一的形式门禁。以下为两轮合计，墙钟受并发影响应谨慎解读：

| 案例 | 基线（请求/工具/分钟） | Skill v0.8（请求/工具/分钟） | 结果 |
|---|---|---:|---|
| Concrete | 38 / 45 / 10.86 | 39 / 49 / 7.93 | 双方数值全对；Skill 两轮 success、QA 9/9、verify 7/7 |
| Iris | 48 / 60 / 14.89 | 63 / 74 / 12.57 | 同上 |
| Wine | 46 / 52 / 11.57 | 39 / 49 / 6.64 | 同上 |
| Wine JOIN（两表） | 57 / 70 / 24.68 | 63 / 76 / 15.67 | 同上 |
| **合计** | **189 / 227 / 62.00 分钟** | **204 / 248 / 42.81 分钟** | 文件：124 vs 412；字节：3.67 MB vs 11.42 MB |

结论：两轮合计 v0.8 模型请求多 8%、工具调用多 9%，但观测会话耗时少约 31%；单轮波动很大（Concrete 基线 2.95→7.91 分钟、Wine Skill 2.34→4.30 分钟），且四组并发会噪声化墙钟。双方核心数值均正确；v0.8 的价值是每个任务都强制通过同一套 QA/独立复算并留下完整证据链，而不是宣称核心正确率或速度全面胜出。Concrete 单任务上 v0.6→v0.8 的模型请求为 59→37→23，说明修正有效，但不应外推为对基线的稳定优势。该试点非官方固定任务，不能替代官方三案例/多轮对照；方法与限制见 [`docs/BENCHMARK-2026-12-29.md`](docs/BENCHMARK-2026-12-29.md)。

**目前可说的“效果”只限官方总分与工程验证，不是官方相对增益：** 官方首轮 73/100；56 个测试通过、5 个端到端样例 QA 通过、独立核验 7/7、清洗日志与散点可逐步核对；本地单任务试点如上。三组正式增益在实测前将为空白，不用推测/模拟数字代替。

### 对应题面评分维度（自评映射，不是官方得分）

| 维度 | 本作品对应内容 |
|---|---|
| 实际效果（40） | `SKILL.md` 固定链路；`profile → clean → stats → figures → report → qa → verify → assemble`；原始快照、代码快照、输入哈希、清洗日志、行审计、统计 JSON、散点数据、报告与 result 可独立复算；SQLite JOIN 血缘已修复；5 个本地公开数据 demo 全通过（非官方分数） |
| 使用增益（25） | 用 1 条 `pipeline` 命令减少手工编排；报告草稿由证据生成；`assemble` 自动复算和逐点核验，减少人工复核；本地四任务两轮试点 v0.8 请求 204 vs 基线 189、工具 248 vs 227，但观测墙钟 42.81 vs 62.00 分钟（并发下墙钟有噪声）；**效率结果混合，不宣称全面胜出**；正式三组对照待实测 |
| 创新增益（15） | 独立清洗重放/统计复算/散点回查；`$map` 契约数组投影；分层经验提示、假设评估辅助排序、轨迹压缩、报告质量 Rail；修复审计缺陷并保留测试 |
| 可靠体验（10） | 输入自动发现、空表/缺列/类型错误/未知清洗 op/零方差组/少于 2 组等有明确错误或跳过说明；`partial`/`failed` 状态诚实；严格 QA 与独立核验 fresh check；测试 56 项 |
| 生态贡献（10） | 使用说明、字段契约、最小示例、数据来源与许可、模板、56 个测试、端到端 demo 复现脚本、`build_skill_package.py` 资源/路径校验、公开 GitHub 仓库 |
| GitHub 公开链接（+5） | <https://github.com/qidiai/qidiwork-research-skill>（需评审无需登录可打开；以 GitHub 公开访问为准） |

## 四、引用与致敬

详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。如果本作品对你有帮助，请使用/引用时注明：
- `openJiuwen/jiuwenswarm` PR !7492（作者 fengzii），以及原始 `paper_quality_rails.py`、`tiered_store.py` 等上游；
- UCI 数据集原作者与 UCI 仓库；
- 本 Skill 仓库：<https://github.com/qidiai/qidiwork-research-skill>。

## 五、邀请试用与反馈

欢迎在 GitHub Issues / 评论区留下**真实使用反馈**，特别希望你写清：

1. 用了哪个数据/任务（可匿名化）；
2. 哪些步骤省了时间，哪些步骤不好用/报错；
3. 结果有没有数字对不上、图表读不懂、报告需补充什么；
4. 你的使用建议。

**反馈激励口径：** 此前 11-12 的交流提到过“有效反馈 10,000 光子、高质量反馈 30,000 光子”；但截至 2026-12-17，群公告没有确认该激励，且明确“本群不处理账号封禁、光子扣除及相关申诉”，14:12 管理员也说光子当天暂不发放。因此本提交**不把光子奖励写成承诺**，也不在公开文档中预填作者学术码；如后续群主/官方确认激励口径，再按官方说明补充。反馈仅用于改进产品与公开致谢，不对外披露原始科研数据。

> 发布状态：公开仓库已建立（`qidiai/qidiwork-research-skill`）；发布前须以未登录浏览器复验可访问，并确认 GitHub Issues/评论区入口可写。三组对照实验尚未进行，SUBMISSION 的“好效果”部分保持待实测状态。
