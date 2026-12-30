# KNOWN ISSUES / 已知问题与待办

> 按优先级排列。这里只记录真实存在的限制，不把未验证的东西写成能力。最近更新：2026-12-30（v0.10.0）。

## P0 — 影响正式提交/结论

- **官方固定案例与逐项评分不可见**：12 月赛已出分五次：185858（v0.2.0）**73/100**；198029（v0.8.0）**64.3333/100**；198478（v0.10.0）**32.3333/100**；198501（重建 v0.2.0 + 188 条当前轨迹）**39/100**；198511（185858 的精确重放：32 文件、383,315 bytes 包 + 原 35 条轨迹，bundle 903,787 bytes）**53/100**（均 outcome=partial、final）。同一 v0.2.0 来源三次得分 73/39/53；198511 的 903,787-byte 包与 185858 当时记录一致（原始 bundle 不可下载，未逐字节比对）。官方 20:29 回复称 198029 属**正常评测波动**，其 GitHub 加分 `work_match_needs_review`、暂未计入；197856/197906 为评价异常终态、暂未入队重评；198478、198501、198511 的评分差异已登记内部复核（见下）。viewer_url 始终 `401 viewer_unauthorized`，无逐项扣分明细，因此**无法确定这些差异来自版本改动、正常评测波动、案例/判分器/模型条件变化还是其他原因**。本轮下载的官方挑战包仅含 `task.md`、`challenge.json`、`config.json`：确认固定案例为 Concrete(1030)、Iris(150, bezdek)、Wine(178) 快照及 SQLite，并列明评分维度（实际效果 40、使用增益 25、创新 15、可靠体验 10、生态贡献 10、GitHub 公开链接 +5）；但每个案例的 `task.md`、`case.json`、`output_contract` 真实内容与 Harbor 判分细节仍不可得，`discover`/`assemble` 不能替代真实契约验证。当前有效最高分仍为 73。
- **版本/评测结论需谨慎**：本地四任务两轮对照未能预测官方分数（本地 v0.8 全部 success 且 QA/verify 通过，官方 198029 为 64.3333；v0.10 进一步降到 32.3333）。官方仅将 198029 归为正常波动，未解释 198478；同一 v0.2.0 来源在 185858/198501/198511 得 73/39/53，说明不能用单次分数反推版本或因果。现策略是：额度 5/5 已用尽，无法继续提交；官方已将 185858/198501/198511 分差及 197804 异常登记内部复核，等待结论；若确认受平台异常影响，再申请重评/退额/补次。任何后续尝试仍需考虑评测波动、GitHub 加分待复核与额度。
- **额度与重评（2026-12-30 07:31 官方核查）**：官方确认本账号在 agent-6aefb2fd 12 月赛内共 5 次已出分记录（185858=73、198029=64.3333、198478=32.3333、198501=39、198511=53），5/5 额度由这 5 次占用；197804（evaluation_error）与 198524（quota_exceeded）均为 `quota_charged=0`。GitHub 加分：198029 当前 `github_points=0`（`work_match_needs_review`，`verification_pending=true`）；198501/198511 为 `github_unavailable`（`verification_pending=true`）；185858 库内 `github_bonus` 字段为空，需复核原始归档后确认是否已含在 73 分内。185858/198501/198511 分差原因及 197804 异常原因已登记内部复核，有结论后同步。197856/197906 仍为 evaluation_error 终态。
- **提交额度已用尽**：尝试提交 v0.3.0 精确复现包（32 文件、398,386 bytes；配 197804 原 54 条轨迹预检 bundle **1,064,975 bytes**，与原记录一致）时，平台返回 HTTP 429 `contest_quota_exceeded`：`used_submissions=5`、`max_submissions=5`。提交记录 198524 已创建，但包未上传、未进入评测（平台状态 `pending_review`、`execStatus=failed`），不产生分数。当前无法再提交任何版本，v0.3.0 真实分数仍未知；官方已确认这 5 次额度由五次已出分记录占用，197804/198524 未扣次数。
- **平台异常线索（其他参赛者反馈，未经官方确认）**：2026-12-30 09:58 群内用户106035 反馈，12-29 21:15–23:36 平台重跑历史 pending_review 队列后，全站出现“多用例残缺 0 分拉均但实扣 5/5 正式配额”的情况，列举 12 笔历史重跑均呈 /3 低分并扣额；该说法尚未见官方确认。我们的 198478（21:46，32.3333）、198501（22:50，39.0）、198511（23:47，53.0）出分时间接近，可作为要求将三单纳入复核的线索，不能作为已证实原因。
- **三组对照尚未跑**：白板 Agent、简单 Prompt、GitHub 同领域 Top SKILL 都未实测；SUBMISSION 不填任何相对增益数字。Token Plan 已于 2026-12-17 收到；仍需在官方环境做公平对照。
- **任务特定答案仍未自动完成**：`pipeline` 只产出通用 EDA 草稿（`partial`），`report.md` 自带「任务回答草稿」。必须由 Agent 按 `task.md` 补任务特定分析/结论、删草稿标记并通过严格 QA，才可能成为 `success`；这不是一键自动科研分析器。若真实题需要回归、分类、时间序列、因果识别或专业领域校验，必须另写补充脚本并登记证据。

## P1 — 科学/工程限制

- **统计前提只做描述性检查**：分组 Shapiro-Wilk（3≤n≤5000）与 Levene 只是提示；小样本检验功效低，p≥0.05 不能证明正态/方差齐。ANOVA 未做正式残差诊断；不自动做事后两两比较，不校正 95% CI 的多重性；回归/混合模型/时间序列不自动完成。`stats.json` 的检验是探索性的。
- **数值追溯是出现检查，不是语义核对**：`numeric_traceability` 只检查报告数字是否出现在任意证据数值中（含容差/百分数换算），不绑定变量和指标；同一数值出现在别的变量上仍可能通过；且 ≤12 的小整数被视作结构性数字豁免，错误的小样本量可能漏检。严格 QA 会阻断未匹配项，但关键结论仍需逐项复算和领域复核。
- **输入发现是启发式**：常见扩展名（CSV/TSV/JSON/JSONL/SQLite/Excel）；`.json` 仅当顶层是记录数组/列字典才当数据；`case.json` 只从输入类键名和常见路径引用提取。多表数据库需显式 `--sql`（或单表 `--table`）；压缩包、PDF、超大表或非标准 schema 仍可能无法自动处理；多候选无引用会明确报错（此时才需要 Agent 选文件）。
- **`--alpha` 越界会报错，不自动修正**；显式传入的 target/group 不做语义校验，错误列名由 `stats` 报错。未传 target/group 时会用 profile 候选提示（含 `candidate_groups`），必须对照 `task.md` 核实。
- **复用旧 `--out` 不自动清理历史残留**：重跑不同 target/group 时旧图片/旧报告可能留在目录；当前要求每次用新 run 目录（或 clean output dir），最终 `/app/output` 提交前人工清理。未实现原子事务回滚。
- **Token 仍是大头**：`stats.json` 保存 Pearson/Spearman 矩阵（Wine 约 49 KB），一次运行含图约 0.8 MB；SKILL.md 已压缩并明确“只读 report.md/profile.md、按需查 JSON、不要整份 dump”，但模型若不遵守仍会耗 Token。无强制上下文截断。
- **SQLite 只读边界**：连接 `mode=ro` + `PRAGMA query_only=ON`，`--sql` 只允许 `SELECT`/`WITH` 开头；没有完整 SQL AST/authorizer 级审计，仍不应接受不可信 SQL 输入。Excel 的 `.xlsx/.xls` 需要 openpyxl/xlrd；演示数据重建需 `xlrd`（在 `requirements-dev.txt`）。
- **环境依赖较重**：运行依赖 numpy/pandas/scipy/matplotlib；干净环境首次安装可能耗时。缺少依赖会报错并写日志，不静默降级。没有离线 wheel 包。
- **报告文件自定义名**：`report`/`qa`/`assemble` 按 provenance 的 `report_name` 工作；若手动移动/改名报告而不更新 provenance，`qa`/`assemble` 会找不到或仍按旧名检查。
- **QA 不能证明科学正确**：结构、章节、引用、数字出现与输出契约字段是形式门禁；`content_substance` 只检查最少有效字符数。空话、错误统计选择、因果误写和领域错误仍需人工复核。
- **verify 只做一致性核验**：`verify` 能发现清洗、统计、行映射、散点和哈希链不一致，但不能判断统计方法选择、研究设计、因果解释或业务口径是否正确；散点图有逐点数据审计，直方图/箱线图/热图目前只做文件与来源哈希检查。手写的补充图表或额外分析不在自动 verify 范围内。
- **原始快照是解析值快照，不是原文件字节副本**：`source_snapshot.csv` 保存 pandas 读入后的值（CSV 会按推断类型写回），因此行顺序/数值可核对，但原始文本格式、编码或前导零以原文件与 `profile.dataset.sha256` 为准；SQL 输入快照的是查询结果，原库表仍由原始文件哈希和 SQL 文本追溯。代码快照由 `assemble` 生成，`verify` 不强制比较它与当前安装脚本，仅纳入 evidence 哈希。
- **正式对照增益证据仍缺，本地试点有限**：三组正式对照（白板 / 简单 Prompt / Top SKILL）仍未运行。只完成了本地四任务（Concrete/Iris/Wine/两表 Wine JOIN）各两轮试点：baseline 两轮合计 189 请求/227 工具调用/62.00 分钟/124 文件，Skill v0.8 为 204/248/42.81 分钟/412 文件；所有条件数值正确，v0.8 每轮 QA 9/9、verify 7/7。单轮波动很大，墙钟受并发影响；两轮合计 v0.8 请求/工具更多但观测墙钟更少，**效率结论是混合的，不能宣称已稳定超过基线，更不能替代官方固定案例对照**。详见 [`BENCHMARK-2026-12-29.md`](BENCHMARK-2026-12-29.md)。
- **任务摘录是启发式**：`task_brief` 只机械提取问号/动作前缀/列表项与契约字段，可能漏掉隐含要求、表格内约束或图片/PDF 内容；Agent 必须回读完整 `task.md`。QA 只检查任务回答是否引用具体证据文件/图/表与基本长度，不能判断答案是否正确、完整或回答的是正确问题；`discover` 问题摘录与 `results.task_answers` 均不能替代人工核对。

## 已规避（2026-12-18 审计后修复）

- 首轮无自动输入发现、`--input/--id/--out` 都必填 → 新增 `discover` 与自动默认；`case.json` 引用优先、单候选自动、多候选明确报错。
- 通用草稿可被 `assemble` 自动/带 `--status success` 升为 `success`；缺失/过期 QA 可绕过 → `assemble` 每次按当前报告重跑严格 QA；草稿、warning/fail、契约缺字段 → `partial` + 退出 2。
- `coerce_numeric` 对已全是数字文本的 object 列不写回 dtype → 始终转为数值 dtype 并正确计数。
- 报告 alpha 写死 0.05、命令显示 None、raw/analyzed n 混淆 → 全部修正；`summary` 增加 raw_*；报告使用最新命令。
- README 本机绝对路径/Windows 命令进包；SKILL 与 builder 打包口径矛盾；manifest note 过期 → 统一为便携命令、实际文件清单、动态 URL 说明；builder 新增必需文件/盘符路径/Windows 启动器/URL 校验。
- `numeric_traceability` 永远非阻断；`--strict` 计数不一致；任务回答/内容实质没有门禁 → 已加 `task_answers` / `task_completion` / `content_substance`，严格 QA 与最终 success 强制 0 warning。
- SQLite `--sql` 可 `ATTACH` 写文件 → `PRAGMA query_only=ON` + SELECT/WITH 前置校验。
- 重新 `clean` 后不重算 `stats` 仍可 success；图引用可逃出 run 目录 → `hash_consistency` 改为 fail 并核对 stats→cleaned 哈希/形状；图引用与 artifact 登记限制在 run 目录内。

## 已规避（2026-12-29，v0.4.0）

- **`--sql` 血缘断链**：此前 `_input_from_meta` 不保存 SQL，`do_clean`/`clean_file` 又不接收 SQL；多表 JOIN 会失败或退化为清洗原始表。现已把 SQL 写入 profile/cleaning/provenance，`clean` 读取查询结果，`verify` 重放同一查询并逐列比较 cleaned.csv。测试覆盖多表 LEFT JOIN 与空匹配行。
- **只有哈希/结构，没有独立复算**：新增 `verify_run.py`（7 项检查），重算摘要/检验/相关/FDR 与行审计，逐点回查散点；`assemble --status success` 自动重跑，任一失败降级 partial。
- **契约数组与值引用能力不足**：`--extra-result` 新增 `$map` 投影；`verification` 加入受保护字段；`$ref` 支持嵌套路径；测试覆盖。
- **报告与成功门槛未披露核验**：报告复现证据增加核验说明与散点数据；result 增加 `verification` 和 `verification_report` evidence；严格成功要求严格 QA + verify 同时通过。

## 已规避（2026-12-29，v0.5.0）

- **输出缺少原始快照/代码/审计日志**：此前只在 provenance 记路径与版本，不符合任务书“原始快照、规则表、日志、代码和版本”的显式证据要求。现由 `evidence_bundle.py` 生成 `source_snapshot.csv`、`code/`、`reproduce.md`、`audit_trail.md`，并写入 `result.json.evidence`；verify 逐值核对原始快照。
- **核验阶段丢失 provenance 记录**：`do_verify` 写入磁盘后，`do_assemble` 使用旧内存对象会覆盖 verify stage；现在核验后重新加载 provenance，并保证 stages 顺序为 profile→clean→stats→figures→report→qa→verify→assemble。

## 已规避（2026-12-29，v0.6.0）

- **任务问题只存在于原始 task.md，报告草稿可能与任务脱节**：新增 `task_brief.py`，在 profile 阶段提取问题/要求与契约字段并写入 `task_brief.json/md`、`discover` 摘要和报告「任务回答」草稿；Agent 仍需逐项回答。
- **最终答案只散落在报告中**：`assemble` 现在把任务回答正文回填到 `result.json.results.task_answers`（status/source/text），机器读取与人工读报告一致。
- **任务回答只有 20 字符门槛、引用“见结果”也能过**：`task_completion` 增加具体证据文件/图/表引用检查；严格 QA 会阻断空泛回答。

## 已规避（2026-12-29，v0.7/v0.8）

- **方向性比较要手写翻符号**：任务只给了 `high >= 40` 时，通用分组检验按字母序输出 low-high，Agent 为得到 high-low 写了额外脚本并引发 QA。新增 `--contrast LEFT:RIGHT`，在 stats 与报告直接产出目标方向的 difference/CI/效果量，verify 同时复算。
- **合法派生值/任务阈值被 numeric_traceability 误判**：自定义 JSON（如 supplementary_results.json）中的派生量、task.md 中的阈值 40 原先不在证据值集合。现在纳入根目录自定义 JSON 与 task_brief 常数；`result/qa/verification/result_extra` 仍排除，防自证。
- **assemble 后为了 trace/命令手工改报告与哈希**：报告改为“报告生成时”快照，SKILL 明确 `assemble --status success` 是最后一步、不得手改证据哈希；若必须改，重跑 assemble。
- **Agent 通读源码、重复写完整复算脚本**：SKILL 明确先看 QA/verify 报告、不要通读源码、verify 已提供独立复算；除非任务额外模型/敏感性/自定义派生量，不再写重复交叉验证脚本。试点模型请求因此从 59 降到 37 再降到 23。

## 已规避（2026-12-29，v0.9.0）

- **数据字典/参考材料未被 discover 清点**：官方固定案例包含“科研材料、必要的输入约束”；此前 `discover` 只列 task/case/数据。新增 `reference_materials`（排除 task/case/数据候选，记录相对路径/格式/字节/SHA-256），写入 provenance，并在 `task_brief`、报告方法页与 SKILL 中要求逐个读取；防止只看 task.md 漏掉字段语义、单位或纳排约束。

## 已规避（2026-12-29，v0.10.0）

- **混合单位只能手写脚本**：新增 `convert_units` 配置算子，支持 `unit_col` 按行换算（`factors` 源单位→目标单位因子）或固定 `from`→`to`；非空测量缺/未知单位直接报错，目标单位列同步改写，`detail` 记录源单位计数、因子和行数；verify 重放该换算。单测覆盖混合单位、固定换算与未知单位报错（并入既有测试，保持 56 项）。

## 许可/来源

- 四个扩展移植自 `openJiuwen/jiuwenswarm` PR !7492（Apache-2.0，原文件版权华为 2026）；来源注释/版权保留在文件头与 `THIRD_PARTY_NOTICES.md`。根目录 `LICENSE` 为 Apache-2.0。
- 演示数据为 UCI 公开数据本地副本；**不是官方比赛固定案例**，不得把示例结果当官方成绩。
- 仓库与运行产物不写入 API key、token、个人邮箱或作者学术码；提交到平台的用户材料须自行避免隐私/未公开成果。

## 待办（优先级）

1. **P0**：等待官方处理评测异常，并在官方固定案例上跑通 v0.10.0，复核 `discover` 解析、`reference_materials`、`convert_units`、`output_contract` 顶层与嵌套必填字段、`/app/output` 路径与新分数。
2. **P0**：设计并跑三组基线（白板/简单 Prompt/Top SKILL）；把真实数字填入 SUBMISSION 与 README，未测不得写增益。
3. **P0**：在干净环境按 `README.md` 安装 `requirements-dev.txt`，用未登录浏览器复验 GitHub；修完文档后重新 `build_skill_package.py` 并核对 manifest。
4. **P1**：补任务特定分析模板（回归/分类/时间序列）、更语义化的数字/样本量核对、输出目录新鲜度/清理、可选依赖降级；后续可把直方图/箱线图也纳入逐点/分箱回查。
5. **P1**：针对真实评测题做首轮自然提问 dry run（不给显式 --input/--id/--out），检查是否停步追问、Token 与耗时。
