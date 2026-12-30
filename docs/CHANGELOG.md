# CHANGELOG — QidiWork Research Analysis Skill

按时间倒序记录。格式：日期 / 变更 / 原因 / 验证。

## 2026-12-30 — 官方 07:31 核查回复；平台异常线索（待确认）

- **官方核查**：官方确认本账号在 agent-6aefb2fd 12 月赛内共 5 次已出分记录（185858=73、198029=64.3333、198478=32.3333、198501=39、198511=53），5/5 额度由这 5 次占用；197804（evaluation_error）与 198524（quota_exceeded）均为 `quota_charged=0`。GitHub 加分：198029 当前 `github_points=0`（`work_match_needs_review`，`verification_pending=true`）；198501/198511 为 `github_unavailable`（`verification_pending=true`）；185858 库内 `github_bonus` 字段为空，需复核原始归档后确认是否已含在 73 分内。185858/198501/198511 分差原因及 197804 异常原因已登记内部复核，有结论后同步。
- **平台异常线索（未经官方确认）**：2026-12-30 09:58 群内用户106035 反馈，12-29 21:15–23:36 平台重跑历史 pending_review 队列后，全站出现“多用例残缺 0 分拉均但实扣 5/5 正式配额”的情况，列举 12 笔历史重跑均呈 /3 低分并扣额；该说法尚未见官方确认。我们的 198478（21:46，32.3333）、198501（22:50，39.0）、198511（23:47，53.0）出分时间接近，可作为要求将三单纳入复核的线索，不能作为已证实原因。
- **状态**：额度 5/5 用尽，无法继续提交；官方已登记 185858/198501/198511 分差及 197804 异常的内部复核，等待结论。README、SUBMISSION、KNOWN-ISSUES、REQUIREMENTS、CHANGELOG 同步。

## 2026-12-29 — 官方 198478 得 32.3333；回滚 v0.2.0 的 attempt 198501 得 39.0

- **官方结果**：attempt 198478（v0.10.0）于 21:46（北京时间）出分 **32.3333/100**，`outcome=partial`、`scoringState=final`、`execStatus=completed`、`harbor_errors=0`；summary 为 “Partial credit — push your agent for a more complete, genuinely-derived solution.”。这比 185858（v0.2.0，73）低 40.67 分，比 198029（v0.8.0，64.3333）低 32 分；无逐项明细，官方尚未回复 198478；平台记录 `countsTowardQuota=false`，是否扣额度未获官方确认。
- **判断**：三次出分呈 v0.2.0 73 → v0.8.0 64.3333 → v0.10.0 32.3333 的下降；同时 SKILL 从 7.5k chars 增至 12k chars，`pipeline` 产物和硬门槛显著增加。官方仅将 198029 归为正常波动，不能把下降完全归因于复杂度；但继续给重版本加功能的风险已经很高，最高分仍为 73。
- **行动**：从 GitHub commit `dcf5b6cb4fefe4ddeab88dea3c7e5cd3f56b2549` 重建未改动的 v0.2.0 包（32 文件、383,315 bytes，manifest 全过，54 tests），生成 188 条脱敏轨迹并通过 dry-run；21:53（北京时间）提交为 attempt **198501**。
- **198501 结果（22:50）**：`scored`、39.0/100、partial、final；耗时约 57 分钟。185858 的提交记录写明 v0.2.0、32 文件、383,315 bytes；本次重建包同源、同文件数、同字节数（原始 bundle 不可下载，未能逐文件比对），却从 73 降到 39，差 34 分。198029/198478/198501 的分数与版本复杂度并非单调关系。因无法判断是正常评测波动还是 12-28 至 12-29 间案例、判分器或模型条件变化，且官方尚未回复 198478/198501，已停止继续提交并请官方核查；当前有效最高分仍为 73。
- **198511 精确重放（23:47）**：把 185858 的原始 35 条轨迹与 v0.2.0 重建包重新打包，预检 bundle 为 **903,787 bytes**，与 185858 记录一致；提交为 attempt **198511**，耗时约 51 分钟，得 **53.0/100**（partial，final）。同一 v0.2.0 来源三次得分 73 / 39 / 53，说明 39 分不能简单归因于版本或轨迹长度，跨日/多次评测的条件或波动是重要不确定项；当前有效最高分仍为 73。证据与提交记录已写入 README、SUBMISSION、KNOWN-ISSUES，并已停止继续提交等待官方核查。
- **额度耗尽（23:52）**：为测试 v0.3.0 真实分数，从 commit 2767cb94 重建包（32 文件、398,386 bytes）并与 197804 的 54 条原始轨迹组合；预检 bundle **1,064,975 bytes**，与 197804 原记录一致。提交时服务端返回 HTTP 429 `contest_quota_exceeded`（`used_submissions=5`、`max_submissions=5`）；提交记录 198524 已创建但包未上传、未进入评测（平台状态 `pending_review`、`execStatus=failed`），不产生分数。v0.3.0 真实分数仍未知，额度已用尽，当前最高仍为 73。
- **官方任务包**：`playground task download --challenge-id agent-6aefb2fd` 成功；`task.md` 确认固定案例使用 Concrete(1030)、Iris(150, bezdek)、Wine(178) 快照及 SQLite，并给出评分维度（实际效果 40、使用增益 25、创新 15、可靠体验 10、生态贡献 10、GitHub 公开链接 +5）；每案例具体问题/契约与 Harbor 判分细节仍不可得。本地试点使用同名 UCI 数据，但仍不能代替官方成绩。
- **版本/状态**：代码库仍为 v0.10.0；官方最佳仍为 v0.2.0 的 73（同一来源的 198501/198511 为 39/53）。README、SUBMISSION、KNOWN-ISSUES、REQUIREMENTS、BENCHMARK、CHANGELOG 同步；额度已用尽（198524 被 429 contest_quota_exceeded 拒绝、未进入评测），待官方核查 198478/198501/198511 的评分与计次。

## 2026-12-29 — v0.10.0：可审计的 convert_units 单位换算算子

- **原因**：官方题面把“单位与量纲差异”列为五种突破方向之一；此前遇到混合单位只能写补充脚本，且容易漏记换算因子/源单位。
- **实现**：`clean_data.py` 新增 `convert_units`：`column`、`to`、`factors`（源单位→目标单位因子）必填；`unit_col` 模式按行换算并校验非空测量的单位（缺失/未知单位直接抛 `CleaningError`），转换后把 `unit_col` 更新为目标单位；无 `unit_col` 时用 `from`+`to` 固定换算。`detail` 记录 `rows_converted`、`factor` 或 `unit_counts_source`、`unit_column_updated`。`_step_effect` 在报告中显示换算影响；`verify` 在 clean_replay 中重放同一配置。
- **验证**：`tests/test_profile_and_cleaning.py` 扩展既有测试（不改测试数）：`[1000,2.5,500]`（mg/mL,g/mL,mg/mL）→ `[1.0,2.5,0.5]` g/mL 且单位列更新；固定 from→to 换算；未知单位抛错。`python -m pytest tests -q` → **56 passed**。
- **文档/状态**：SKILL、README、SUBMISSION、DESIGN、REQUIREMENTS、references/contracts、KNOWN-ISSUES 与 CHANGELOG 同步；`VERSION = 0.10.0`。attempt 198029（v0.8.0）仍 evaluation_error，v0.10.0 尚未提交；当前有效最高分仍为 73。
- **晚间复查（20:05 北京时间）**：attempt 198029（v0.8.0）已由平台重评并 `scored`：`outcome=partial`、`score=64.3333`、`scoringState=final`、`execStatus=completed`、`harbor_errors=0`，`scoringDetails.summary="Received and graded in full. Solid — refine for a more complete and rigorous solution."`，比 185858 的 73 低 8.67 分。`viewer_url` 仍 401，官方未回复 198029，也无逐项扣分。**不能确定下降来自 v0.8 复杂度、评测波动还是重评条件变化**；当前有效最高分仍为 73，197856/197906/197804 仍 failed。策略改为：不继续堆功能，先确认 197856/197906 是否重评与额度，再考虑用轻量候选版争取超过 73。
- **20:29 官方回复**：① 198029 的 64.3333 属于**正常评测波动**；其 GitHub 链接加分目前 `work_match_needs_review`、暂未计入。② 197856/197906 目前为评测异常终态（pending_review / evaluation_error），**暂未入队重评**。③ 197804/197856/197906/198029 的 `quota_charged` 实查**均为 0**。因此 64.3333 不是格式/额度问题；197856/197906 不会自动重评。当前有效最高分仍为 73，v0.10.0 尚未提交。

## 2026-12-29 — v0.9.0：reference_materials 清点，避免漏读数据字典与约束

- **原因**：官方题面与运行契约要求先读数据字典、字段语义和约束，固定案例包含科研材料；v0.8.0 的 `discover` 只列 task/case/数据候选，可能漏掉输入目录中的数据字典/附录。
- **实现**：`discover_inputs` 新增 `materials`（排除 task/case 与数据候选，记录相对路径、格式、字节数、SHA-256）；`format_discovery` 输出 `reference_materials (...; read before analysis)`；`provenance.discovery`、`task_brief.json/md` 与报告「数据与方法」页同步列出；SKILL 明确开始分析前必须逐个读材料原文，最终清单加入该项。
- **验证**：`tests/test_discovery.py` 的输入目录加入 `data_dictionary.md`，断言 discover 文本/JSON、provenance、task_brief 与 report 均包含该材料；`python -m pytest tests -q` → **56 passed**。
- **版本/状态**：`VERSION = 0.9.0`；已提交的 attempt 198029 使用 v0.8.0，当前有效最高分仍为 73；v0.9.0 待平台恢复后提交。

## 2026-12-29 — v0.8.0：定向对比与本地对照试点驱动的效率修复

- **本地公平对照试点（Concrete/Iris/Wine/两表 Wine JOIN，各两轮，非官方）**：第一轮 baseline 99 请求/114 工具调用/24.14 分钟/57 文件，v0.8 95/114/19.06/208；第二轮 baseline 90/113/37.86/67，v0.8 109/134/23.75/204。两轮合计 baseline 189/227/62.00/124，v0.8 204/248/42.81/412；所有条件数值正确，v0.8 每轮 QA 9/9、verify 7/7。Concrete 单任务第一轮 v0.6→v0.7→v0.8 的请求为 59→37→23。单轮波动很大（Concrete baseline 2.95→7.91 分钟等），四组并发会噪声化墙钟；两轮合计 v0.8 请求/工具更多但观测墙钟更少，效率结论是混合的，不能替代官方固定案例/多轮对照。完整方法、数值与限制见 [`docs/BENCHMARK-2026-12-29.md`](BENCHMARK-2026-12-29.md)；四任务输入与真值在 `benchmarks/pilot-20261229/`。**不是官方分数。**
- **`--contrast LEFT:RIGHT`**：`stats`/`pipeline` 新增可重复定向对比，要求数值 target 与 group；输出 `contrasts[]`（left/right、n、means、difference、Welch t/p、BH-FDR、Cohen's d、95% CI）。报告直接列出 left − right；verify 复算 contrast；解决 v0.6 试点里 Agent 手写 supplementary 脚本翻 high-low 符号、进而触发 numeric_traceability 的问题。验证：56 tests；`high:low` 得到 +27.892、CI [26.598, 29.185]、d=2.816；stats_recompute 覆盖 contrast/CI/FDR。
- **numeric_traceability 兼容合法证据**：纳入根目录自定义 JSON（如 `supplementary_results.json`）与 `task_brief` 中的任务常数（如 40 MPa 阈值）；仍排除 `result/qa_report/verification_report/result_extra`，避免结果封装自身数字自证。QA 失败提示补充 `--contrast` 与自定义证据指引。验证：56 tests。
- **效率与收尾规则**：报告中的 trace/命令注明是“报告生成时”快照，后续以 provenance 为准；SKILL 明确不要通读源码、不要为了重复核对再写完整复算脚本（verify 已独立重算）、`assemble --status success` 是最后一步、不得手工刷新哈希；如果必须改，重跑 assemble。试点中 Agent 因 trace/哈希不同步而手工补 hash 的路径因此被提示消除。
- **版本与验证**：`VERSION = 0.8.0`；`python -m pytest tests -q` → **56 passed**；5 个 demo 全部 `ALL_OK`；本地 benchmark 使用同一模型/任务/工具，原始输出保留在仓库外。
- **v0.8.0 正式提交**：attempt **198029**（36 个技能文件，1,567,179-byte bundle，sha256 `67d4c5bd…`）于 12-29 13:38 提交；13:45 仍 `pending_review / evaluation_failed`，验证日志 `STANDALONE_INGRESS ... files=35`、`submission_sha256=bb52aae2…`、`Standalone evaluation failed: RuntimeError`；平台字段 countsTowardQuota=false。模型网关故障未恢复，当前有效最高分仍为 73。

## 2026-12-29 — v0.6.0：task.md 问题摘录、证据引用门禁与结果回填任务回答

- **任务答案闭环**：此前 `report.md` 只放通用占位文字，`task.md` 的具体问题与 `output_contract` 字段需要 Agent 自己重新翻找；最终答案只留在 Markdown，`result.json` 不含正文。v0.6.0 新增 `scripts/task_brief.py`，在 profile 阶段机械摘录任务问题/要求（最多 8 条）与契约必填字段，写 `task_brief.json/md`，`discover` 文本显示 4 条摘录与字段，`--json` 增加摘要；报告草稿的「任务回答」启动即列出问题与必填字段。
- **QA 任务引用检查**：`task_completion` 在最终状态下额外要求答案正文引用具体证据文件（如 `stats.json`）、图号或表号，否则记 warn；严格检查与 `assemble --status success` 阻断空泛回答。仍不判断答案科学正确性。
- **结果回填**：`assemble` 从最终报告抽取「任务回答」正文写入 `result.json.results.task_answers`（`status=draft|final|missing`、`source`、`text`，最长 12000 字符）；status 仅在 QA `task_completion` pass 时为 final。
- **验证**：`python -m pytest tests -q` → **56 passed**；契约测试新增断言：`task_brief` 提取到 “Compare value between groups.”，报告草稿包含该问题，pipeline 结果 `task_answers.status=draft`；`_complete_report` 后 success 结果 `status=final` 且正文包含 `stats.json`；5 个 demo 仍 `ALL_OK`、verify 7/7。
- **文档**：README、SKILL、SUBMISSION、docs/DESIGN、docs/KNOWN-ISSUES、docs/REQUIREMENTS、references/contracts、references/minimal-example、references/report-checklist 同步到 v0.6.0。

## 2026-12-29 — v0.5.0：按任务书补齐原始快照、代码快照、复现说明与审计轨迹

- **任务书硬要求**：官方 `task.md` 的 Skill 运行输出要求明确列出“原始快照、规则表、日志、代码和版本”。v0.4.0 虽已把输入哈希、命令、版本写入 provenance 并在 Skill 目录保留代码，但输出目录本身缺少原始快照与代码副本，可能在“结果完整性 / 结果可核验性”失分。
- **原始快照**：`do_profile` 读取原始数据后写出 `source_snapshot.csv`，前置 `_source_row` 列，并在 `profile.dataset.snapshot` 记录路径、SHA-256、行数、行号列与实际 SQL。`verify` 的 `input_integrity` 现在逐值比较快照与重读的原始数据；快照或 metadata 被改动会 fail。SQLite `--sql` 时快照为查询结果，SQL 文本另记。
- **代码与配置快照**：新增 `scripts/evidence_bundle.py`。`assemble` 把运行时脚本、`requirements.txt`、`SKILL.md`、`cleaning_config.json` 复制到 `code/` 并写 `code/manifest.json`；`build_skill_package.py` 不复制。`reproduce.md` 给出 verify 命令、从原始输入重建 pipeline 的命令模板与去重后的命令历史；`audit_trail.md` 汇总输入、SQL、清洗、QA、verify 7 项、阶段与版本。
- **结果登记与门槛**：`source_snapshot.csv`、`audit_trail.md`、`reproduce.md`、`code/manifest.json` 纳入 `_artifact_evidence`、`result.json.evidence` 索引与报告复现证据；证据包写入失败会把 `success` 降级为 `partial`。修复了 `do_verify` 写盘后 `do_assemble` 用旧内存 provenance 覆盖 verify stage 的问题；当前阶段顺序为 profile→clean→stats→figures→report→qa→verify→assemble。
- **版本与验证**：`VERSION = 0.5.0`；`python -m pytest tests -q` → **56 passed**；`python examples/run_demos.py` → 5 个 demo `ALL_OK`，QA 8 pass/1 warn/0 fail，verify 7/7，且每个输出包含 source_snapshot.csv、code/、reproduce.md、audit_trail.md。新增断言覆盖原始快照被篡改时 `input_integrity` fail，以及输出证据在 result 中登记。
- **文档**：README、SKILL、SUBMISSION、docs/DESIGN、docs/KNOWN-ISSUES、docs/REQUIREMENTS、references/contracts、references/minimal-example、references/report-checklist 同步到 v0.5.0。

## 2026-12-29 — v0.4.0：独立复算核验、SQL 血缘修复与散点逐点回查

- **现实反馈**：官方 12 月赛 attempt 185858（v0.2.0）总得分 **73/100**；逐项明细未公开。后续 v0.3.0 的 197804/197856/197906 均因评测时模型网关 HTTP 400（evaluation_error）未出分；官方 10:05 明确“非提交格式问题”，转内部保障群处理。改造依据：官方 rubric（实际效果 40 / 使用增益 25 / 创新增益 15 / 可靠体验 10 / 生态贡献 10 + GitHub 5）与公开高分作品对比。
- **关键 bug：`--sql` 血缘断链**。v0.3.0 允许 `pipeline --sql` 由多表 JOIN 查询启动，但 `_input_from_meta` 不保存 SQL、`do_clean`/`clean_file` 不接收 SQL：clean 会退回原始表或直接因多表失败，profile/清洗/统计口径不一致。修复：SQL 贯穿 `profile.dataset`、`cleaning_log`、`provenance.input`；`clean_file` 把 SQL 传给 `read_table`；`_analysis_frame` 兜底也用 SQL；`profile.md` 展示实际查询。验证：`tests/test_verify.py::test_sql_pipeline_keeps_query_lineage_and_verifies`（多表 LEFT JOIN、未匹配行、verify 重放）。
- **独立核验 `verify_run.py`**：新增 `scripts/verify_run.py`（7 项检查）：required_artifacts、input_integrity、hash_chain、clean_replay、row_audit、stats_recompute、figure_points。它重读原始输入、重放清洗、独立复算摘要/Welch/ANOVA/效应量/CI/相关/BH-FDR、核对源行映射，并逐点核对散点数据；写 `verification_report.json/.md`。`verify` CLI 退出 0/2。
- **散点逐点数据**：目标散点图同时写 `figures/target_scatter_points.csv`，记录 panel/feature/target/analysis_row/group/x/y 与 point_count；verify 按 analysis_row 回查 cleaned.csv 的数量、x/y 与分组一致，registry/报告/result evidence 登记。
- **成功门槛升级**：`assemble` 在严格 QA 后自动重跑独立核验；`success` 需 QA 与 verify 同时通过，否则降级 `partial` 并返回 2。result 新增 `verification` 与 `verification_report` evidence；`verification` 纳入 extra-result 受保护字段。报告复现证据新增核验说明与散点数据哈希。
- **契约绑定 `$map`**：`--extra-result` 支持 `{"$map":"$.stats.group_summary","columns":{"batch":"group","count":"n"}}` 数组改名投影；仍支持 `$.` 引用、嵌套对象深度合并与 Agent 字段递归保留。验证：契约测试加入 group_rows 投影。
- **测试与演示**：`python -m pytest tests -q` → **56 passed**；新增 `test_verify_passes_and_detects_stats_point_and_cleaned_tampering`（分别篡改 stats/散点/cleaned/row_audit 均 fail）与 SQL 血缘测试；`python examples/run_demos.py` → 5 个 demo `ALL_OK`，QA 8 pass/1 warn/0 fail，verify 7/7 通过。
- **文档**：README、SKILL、SUBMISSION、docs/DESIGN、docs/KNOWN-ISSUES、references/contracts、docs/CHANGELOG 同步到 v0.4.0；测试数更新为 56。

## 2026-12-28 — v0.3.0：首轮 attempt 185858（73 分）后的改进

- **现实反馈**：首次提交尝试 185858 已完整评分，得分 **73/100（outcome=partial）**；使用 1/5 次机会。评分侧只提供总分与 summary，没有逐维扣分明细；改进依据来自官方 rubric、已提交包和高分公开样板。
- **官方调用路径**：此前 SKILL 重写后命令使用相对 `scripts/analyze.py`，而评测工作目录为 `/app/work`、Skill 位于 `/skills/weekly-skill`。已将官方环境全部命令改为绝对路径 `python /skills/weekly-skill/scripts/analyze.py`，并说明本地仓库替换方式。验证：从非仓库临时 cwd 用绝对脚本路径运行 `discover`，退出码 0。
- **输出契约增强**：`_output_contract_summary` 现支持字段名列表、`required_fields`、`fields`（字符串或 `{name/key}` 对象）、`schema.properties`/`properties`、普通字段→说明对象；用于 `discover` 摘要与 `assemble` 必填顶层字段门禁。
- **结果扩展与保留**：`assemble --extra-result <json>` 可深度合并任务/契约字段；再次 assemble 会递归保留已有 `result.json` 中 Agent 添加的字段（内置计算值优先；`status`/`qa`/`evidence`/`trace_id` 不可覆盖）。验证：`tests/test_cli_and_qa.py` 的契约测试改为经 `--extra-result` 填充，并断言二次 assemble 保留嵌套任务字段；`tests/test_discovery.py` 覆盖四种 contract 包装形态。
- **值引用绑定**：`result_extra.json` 中 `$.stats...` / `$.profile...` / `$.cleaning...` / `$.result...` / `$.provenance...` 自动解析为真实计算值，减少手抄数字；测试覆盖 `$.stats.group_tests[0].p_value_fdr`。
- **逐行来源审计**：新增 `row_audit.csv`（`source_row/outcome/analysis_row/reason`），记录每条输入数据行的保留/移除、最终分析行号及移除步骤；`cleaning_log.json.steps[].removed_source_rows` 记录对应原始行号；report 与 evidence 自动登记。清理 op 不再 reset index，保留可追溯性。验证：messy demo 26 行 → 24 kept / 2 removed，原因 `step 4: drop_duplicates`。
- **SQLite 多表 SQL 修复**：`--sql` 提供只读 SELECT/WITH（含 JOIN）时不再因多表要求 `--table`；`discover` 的 `table_selection=sql_query`，显式表名校验仍保留。验证：`tests/test_discovery.py`。
- 验证：`python -m pytest tests -q` → **54 passed**；`python examples/run_demos.py` → 5 个 demo `ALL_OK`；`dist` 32 files，约 0.4 MB（精确值以 `dist/skill_manifest.json` 为准）。

## 2026-12-18 — v0.2.0：按群反馈做自我审计并补齐首轮/收尾门槛

**审计依据**：重读群里 44 项作品反馈与近两日公告后，先做只读自我审计（独立子 agent + 本机代码/文档/封装核对，基线 38 passed），再按 P0→P1 修复。完整审计记录见 `docs/AUDIT-2026-12-18.md`。

### 修复（P0）

- **首轮找不到输入 / 必填参数过多** → 新增 `scripts/input_discovery.py` 与 `discover` 子命令；`profile`/`pipeline` 的 `--input`、`--id`、`--out` 改为可选。自动查 `--input-dir`/`QIDI_INPUT_DIR`/`/input`/`./input`；`case.json` 输入类引用优先；唯一候选自动选，多候选无引用明确列候选报错；SQLite 单表自动选、多表报错。验证：`tests/test_discovery.py` 5 项 + 全量 54 passed。
- **通用 EDA 草稿可被当成 success / QA 可绕过** → 新增 `task_answers` 必需章节、`task_completion` 与 `content_substance` 检查；`assemble` 每次按当前报告重新跑 QA，`--status success` 自动严格 QA，任何 warning/fail、任务回答草稿/过短、报告在 QA 后被改、缺失 QA 或契约必填顶层字段缺失都会降级 `partial` 并返回 2。`pipeline --status success` 同样受门槛约束。验证：`test_cli_and_qa.py` 新增草稿阻断、删除 QA、追加伪造数字、骨架报告、契约字段保留等测试。
- **`coerce_numeric` 静默不写回** → 对数字文本 object 列始终赋值为 numeric dtype；`cells_changed` 记录所有被转换的非空单元格。验证：`test_coerce_numeric_always_assigns_numeric_dtype`。
- **报告/结果数值不一致** → 报告不显著摘要使用实际 `alpha`；结果 `summary.n_rows/n_columns` 改为分析样本（清洗后），新增 `raw_n_rows/raw_n_columns`；报告“最近命令”读取 provenance 最新一条命令，不再显示 None。验证：`test_report_uses_actual_alpha_and_latest_command`、messy demo 断言 26×4→24×5。
- **打包/README 不可移植且口径冲突** → README 重写为 POSIX/通用命令与相对 clone 指令；SKILL 明确实际提交包包含哪些文件；builder 对必需文件、GitHub URL、本机盘符路径、Windows 专用启动器做硬校验；manifest note 动态说明真实仓库 URL。验证：`tests/test_build_package.py` + 重新构建 `dist/skill_manifest.json`。

### 修复（P1）

- **统计自检**：分组检验新增 Shapiro-Wilk（3≤n≤5000，附 `normality_checks`/`normality_warning`，不显著不证明正态）、两组均值差近似 95% CI、目标 Pearson r 的 Fisher z 95% CI；校验 `0<alpha<1`。报告方法/限制/不确定性同步更新。
- **自动 group 提示兑现**：未传 group 时使用 profile 的 `candidate_groups` 首个候选（仍需对照 task.md 核实）；未传 target 仍用候选提示。
- **严格 QA 计数**：`--strict` 将 warn 就地转为 fail，`failed`/计数一致；缺失报告也返回 `failed` 列表；`numeric_traceability` 未匹配数字在严格模式阻断。
- **自定义报告名保持**：`report --report-name` 的命名由 provenance 记录；`qa`/`assemble` 沿用实际报告名，evidence/summary 正确引用。
- **SQLite 只读 SQL**：连接 `mode=ro` + `PRAGMA query_only=ON`，`--sql` 仅接受 SELECT/WITH；回归测试覆盖 ATTACH/DELETE 拒绝。
- **Token/依赖**：SKILL.md 重写压缩（不再整篇读 JSON/源码，改为 report.md + 定点查询 + 按需 references）；`pytest`/`xlrd` 移至 `requirements-dev.txt`；提示 `stats.json` 含矩阵、勿全量读取。
- **示例可移植**：`examples/run_demos.py` 用相对输入/输出/日志，重跑后不再把本机盘符写进 report/summary 路径（`provenance.cwd` 为环境事实保留）。
- **测试质量**：替换 `p_value_fdr` 恒真断言；新增严格 QA/契约/输入发现/SQLite 只读/打包卫生回归。

### 复审追加修复（修改后独立复审）

- **阻塞：重新 clean 后不重算 stats 仍可 success** → `hash_consistency` 由 warn 升级为 fail；`_check_hashes` 现在核对 input → profile/cleaning → stats → 当前 cleaned.csv 的哈希（含 `stats.dataset.analysis_sha256`）以及 stats.shape 与 cleaned.csv 行列数。`test_success_gate_rechecks_report_and_missing_qa_cannot_bypass` 追加端到端复现：成功后 drop_columns 清洗、不重跑 stats → `assemble --status success` 返回 2，result=partial，hash_consistency=fail。
- **图引用/证据路径越出 run 目录** → `_check_figures`、`_check_evidence_files` 与 `_artifact_evidence` 强制路径位于 run_dir 内；对 `../outside.png` 回归断言 figure_references=fail。
- **SKILL 引用包内不存在的构建入口** → 改为说明构建脚本与 manifest 在源码仓库、不在交付文本包内。
- 仍保留并在 KNOWN-ISSUES 披露：numeric_traceability 为出现检查（≤12 小整数豁免）、旧 run 目录不自动清理、真实官方契约未测。

### 文档

- 更新：`README.md`、`SKILL.md`、`SUBMISSION.md`、`docs/DESIGN.md`、`docs/REQUIREMENTS.md`、`docs/KNOWN-ISSUES.md`、`references/contracts.md`、`references/report-checklist.md`、`references/minimal-example.md`；新增 `docs/AUDIT-2026-12-18.md`、`requirements-dev.txt`。

### 验证

- `python -m pytest tests -q` → **54 passed**（2026-12-18，本地 Python 3.12）。
- `python examples/run_demos.py` → 5 个 demo 全部 `ALL_OK`：退出码 0，QA `passed=true`（8 pass / 1 warn / 0 fail；warn 为 pipeline 草稿的 `task_completion`），`result.status=partial`。
- `python scripts/build_skill_package.py` → `dist/qidiwork-research-analysis-skill/` **32 files，约 0.37 MB**（精确值见 `dist/skill_manifest.json`）；manifest 的必需文件、UTF-8、无符号链接、无本机绝对路径、无 Windows 专用启动器检查全部通过；从干净临时副本以 dist 包 smoke 运行 `discover` + `pipeline` 成功。
- 仍需真实官方 `case.json`/Harness 实测、三组基线；详见 `docs/KNOWN-ISSUES.md`。

## 2026-12-17 — 公开 GitHub 发布

- **Token Plan 到账**：用户于 12-17 确认收到官方 999 元 Token Plan；SUBMISSION/KNOWN-ISSUES 同步“待配置网关与固定案例后跑三组对照”，仍未填写任何基线数字。
- **反馈激励措辞更正**：此前 `SUBMISSION.md` 与群提交草稿写了“按群规则有效反馈有光子奖励（10,000/30,000）”并附作者学术码。核对后：11-12 交流有此口径，但 12-17 群公告未确认，且明确本群不处理光子相关事项、14:12 管理员说光子当天暂不发放；不应写成现行群规则承诺。已从 `SUBMISSION.md` 删除奖励承诺与预填学术码，群消息草稿同步改为只邀请反馈（激励以官方最新口径为准）；消息未发出，无公开错误版本需要撤回。验证：`rg 光子` 仅保留口径说明与 KNOWN-ISSUES 风险条目。
- 创建公开仓库 `qidiai/qidiwork-research-skill`（<https://github.com/qidiai/qidiwork-research-skill>），`GITHUB_URL.txt` 已填该 URL；README/SUBMISSION/KNOWN-ISSUES/DESIGN 同步发布状态。
- 上传仓库文件（52 个源文件/文档/测试/示例数据；不含 dist、logs、examples/runs、缓存）；首个功能 commit `b2ef4bd...`；`private=false`，未登录 GitHub API 读取 `SKILL.md`/`GITHUB_URL.txt`/`SUBMISSION.md` 均 200。
- 说明：本机直连 github.com 网页/raw.githubusercontent.com 偶发连接重置/超时；建议用户在浏览器匿名打开仓库复验。待办：三组基线实测、官方固定案例适配、每次迭代后 `build_skill_package.py` 校验并更新。

## 2026-12-16 — v0.1.0 实现与本地验证

### 新增（实现）

- `scripts/analyze.py`：`profile` / `clean` / `stats` / `figures` / `report` / `qa` / `assemble` / `pipeline`，以及可选的 `hypotheses`、`compress-trace` 子命令。
- `scripts/qidi_logging.py`：带时区 ISO 时间戳、级别、模块/函数、文件:行号、trace_id 的日志；stderr + 每日文件 `logs/app-YYYYMMDD.log`；默认保留 14 天；启动环境摘要。
- `scripts/qidi_io.py`：CSV/TSV/JSON/JSONL/SQLite/Excel 读取、SHA-256、JSON 安全化、版本采集；SQLite 只读打开，多表必须显式 `--table`。
- `scripts/profile_data.py`：字段类型/缺失/重复/常量/ID/IQR 异常/文本型数字/空白检测；候选 target/group 提示；经验银行提示接入。
- `scripts/clean_data.py`：11 个显式清洗 op（strip_whitespace、missing_tokens、coerce_numeric、rename、drop_columns、drop_duplicates、impute、flag_outliers、cap_outliers、drop_outliers、drop_missing）；每步 rows/cells/columns/detail 记入 `cleaning_log.json`；未知 op/缺列报错。
- `scripts/eda_stats.py`：数值/类别摘要、分组统计、Welch t（Cohen's d）/单因素 ANOVA（eta²）、Levene、Kruskal-Wallis 参考、BH-FDR、Pearson/Spearman、目标相关；边界跳过并说明；`target` 作为分组时不报告 label-code 的 target 相关。
- `scripts/make_figures.py`：直方图网格、分组箱线图、Pearson 热图、目标散点图；`figures.json` 登记。
- `scripts/report_builder.py`：完整中/英 EDA 报告草稿（`--language zh|en`；8 个必需章节，保存证据与哈希；英文由 QA 验证 7 pass/0 warn/0 fail）。
- `scripts/report_quality.py`：QA Rail，7 项常规检查（缺 stats 时追加 1 项）：必需章节、占位符、图引用、证据文件、哈希一致性、状态/不确定性披露、数字可追溯性；`--strict` 将 warning 当 fail。
- `scripts/experience_bank.py`（PR 模块修正移植）：查询前自动老化、自动升级、可选 SQLite 长期层、词元匹配、seed 提示；资源失败不影响主流程。
- `scripts/hypothesis_evaluator.py`（PR 模块修正移植）：LLM 分数钳制 1–10、维度分字段计分、英文关键词词边界、异常/非 mapping 回调回退；历史有界。
- `scripts/trajectory_compressor.py`（PR 模块修正移植）：OTLP 按 `startTimeUnixNano` 排序、评价分与时长分离（缺失分→None）、空轨迹不生成 segment、4 点可压缩。
- `scripts/seed_experience.json`：19 条分析经验提示（缺失/异常/重复/分组/相关/多测试/泄漏等）。
- `examples/build_demo_data.py`：从 UCI 下载 Concrete（XLS→CSV）、Iris（`bezdekIris.data` 修正版）、Wine；写 CSV+SQLite 和 `sources.json`；另生成明确标注的合成 `messy_demo`。
- `examples/run_demos.py`：一键复现 5 个本地 demo 并汇总 QA/result 状态（全部 ALL_OK，7 pass/0 warn/0 fail，partial）。
- `templates/minimal_example.csv` + `references/minimal-example.md`：按题面“最小调用示例”要求提供合成输入、调用命令与示例输出（明确标注示例）；实际本地运行 QA 通过，结果为 partial 的通用 EDA。
- `examples/configs/messy_clean.json`、`concrete_dedup_sensitivity.json`；`templates/clean_config.example.json`、`templates/hypotheses.example.json`。
- `tests/`：38 个测试，覆盖日志、剖析、清洗、统计/图、QA、经验银行、假设评估、轨迹压缩、端到端 CLI/输出契约。
- `scripts/build_skill_package.py`：构建仅含 UTF-8 文本的 Skill 提交包并校验 ≤50 文件/≤500KB 单文件/≤2MB 总量/无符号链接。
- `SKILL.md`、`references/contracts.md`、`references/report-checklist.md`、`README.md`、`SUBMISSION.md`、`GITHUB_URL.txt`（公开仓库 `qidiai/qidiwork-research-skill`）、`THIRD_PARTY_NOTICES.md`、`LICENSE`（Apache-2.0）。

### 修复（来自 2026-12-16 审计）

- 现象：LLM 返回 999 时假设评分总分 1506 → 根因：未校验/未钳制 LLM 分数 → 修复为 1–10 钳制 + 类型校验；验证：test_hypothesis_llm_scores_are_clamped_and_cannot_explode_total。
- 现象：`new` 命中 `renew`，跨字段关键词抬高维度 → 修复：英文词边界 + 维度分字段计分；验证：两个 hypothesis 测试。
- 现象：TTL 过期 short/mid 在未手动 `decay()` 时仍被 `query` 返回 → 修复：查询前自动 `decay`；验证：test_experience_query_auto_ages_expired_short_records。
- 现象：OTLP 未按时间排序、时长毫秒与评分混用、空轨迹生成幽灵 segment、4 点不压缩 → 修复：排序、分离 None、空 segments=[]、保留率下限按 `ceil(n*max_ratio)` 与端点；验证：4 个 trajectory 测试。
- 现象：profile 把常量 categorical 列也加入 group 候选 → 修复：仅 2≤unique≤12 才进入 group；验证：test_profile_reports...。
- 现象：`target==group`（如 wine_class）仍计算与 label code 的 target 相关、warning 与行为不一致 → 修复：该场景 `target_correlations=None`，保留 warning；验证：demo 运行与测试。
- 现象：报告数字追溯把 `1,180.16` 错拆为 180.16、把时间/版本号/SHA-256 标签当结果、把阈值/整体缺失率误报 → 修复：去除时间/版本/SHA 标签、千分位归一化、profile 增加整体 missing.rate、方法学常数白名单；验证：iris/wine/messy QA 均 `passed=true`（0 warning）。

### 验证结果（本地）

- `python -m pytest tests -q` → 38 passed（约 8s）。
- 5 次 pipeline（iris CSV、concrete CSV、wine CSV、messy CSV + config、iris SQLite）→ 退出码 0，qa `passed=true`（7 pass / 0 warn / 0 fail）；result 默认 `partial`（通用 EDA 草稿）。
- Concrete: 1030×9，25 duplicate rows，0 missing；target correlations (cement r=0.498 等)。
- Iris: 150×5，1 duplicate row；4/4 ANOVA FDR significant（petal_length eta²=0.941）。
- Wine: 178×14，0 duplicate；13/13 numeric features FDR significant（flavanoids eta²=0.728）。
- messy_demo 清洗：26→24 行，missing 2→0，去重 2，IQR 标记/缩尾 1；7 步 log 完整。

### 尚未验证

- 官方 DeepSeek Harness / 官方固定案例未运行；`output_contract` 适配待真实 `case.json`。
- 三组对照（白板/简单 Prompt/Top SKILL）未测；SUBMISSION 未填具体增益。
- 公开 GitHub 仓库已建立为 `qidiai/qidiwork-research-skill`；发布后需匿名访问复验。三组对照未测。
- 依赖版本与资源上限校验在本地通过（见 `dist/skill_manifest.json` 构建后数字）。

## 2026-12-16 — v0.1.0 初始化

### 新增

- 建立项目文档骨架：`README.md`、`docs/REQUIREMENTS.md`、`docs/DESIGN.md`、`docs/CHANGELOG.md`、`docs/KNOWN-ISSUES.md`。
- 规划并开始实现科研多步骤数据分析 Skill：输入快照 → 剖析 → 清洗 → 统计 → 图 → 报告 → 质量检查。
- 计划移植 PR !7492 的四项科研扩展（分层经验银行、多维假设评估、轨迹压缩、报告质量 Rail），并修复审计发现的问题。

### 原因

- 用户批准开发 Skill，作为玻尔 AI 产品挑战赛 Skill 共创三群的参赛作品。
- 依据 2026-12-16 代码审计：原 PR 模块未接入运行时，且有分数未校验、TTL 不自动生效、OTLP 排序/量纲问题。

### 验证

- 当前仅文档与 `scripts/qidi_logging.py`，功能和测试将在后续条目中补充。
