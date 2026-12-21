# KNOWN ISSUES / 已知问题与待办

> 按优先级排列。这里只记录真实存在的限制，不把未验证的东西写成能力。最近更新：2026-12-18（v0.2.0）。

## P0 — 影响正式提交/结论

- **尚未在玻尔官方 DeepSeek Harness / 官方固定案例上实测**：当前全部验证都在本地 Python 3.12 + UCI 本地副本上完成。官方 `case.json` 的真实 schema、`output_contract` 的嵌套结构、`/input` 真实布局和 `/app/output` 约定尚未拿到；`discover` 只解析常见字段/路径，`assemble` 只对解析出的**顶层必填字段**做门禁检查，不能替代真实契约验证。拿到真实 `case.json` 后需先跑一遍 `discover` + 下载/安装包测试。
- **三组对照尚未跑**：白板 Agent、简单 Prompt、GitHub 同领域 Top SKILL 都未实测；SUBMISSION 不填任何相对增益数字。Token Plan 已于 2026-12-17 收到；仍需在官方环境做公平对照。
- **任务特定答案仍未自动完成**：`pipeline` 只产出通用 EDA 草稿（`partial`），`report.md` 自带「任务回答草稿」。必须由 Agent 按 `task.md` 补任务特定分析/结论、删草稿标记并通过严格 QA，才可能成为 `success`；这不是一键自动科研分析器。若真实题需要回归、分类、时间序列、因果识别或专业领域校验，必须另写补充脚本并登记证据。

## P1 — 科学/工程限制

- **统计前提只做描述性检查**：分组 Shapiro-Wilk（3≤n≤5000）与 Levene 只是提示；小样本检验功效低，p≥0.05 不能证明正态/方差齐。ANOVA 未做正式残差诊断；不自动做事后两两比较，不校正 95% CI 的多重性；回归/混合模型/时间序列不自动完成。`stats.json` 的检验是探索性的。
- **数值追溯是出现检查，不是语义核对**：`numeric_traceability` 只检查报告数字是否出现在任意证据数值中（含容差/百分数换算），不绑定变量和指标；同一数值出现在别的变量上仍可能通过；且 ≤12 的小整数被视作结构性数字豁免，错误的小样本量可能漏检。严格 QA 会阻断未匹配项，但关键结论仍需逐项复算和领域复核。
- **输入发现是启发式**：常见扩展名（CSV/TSV/JSON/JSONL/SQLite/Excel）；`.json` 仅当顶层是记录数组/列字典才当数据；`case.json` 只从输入类键名和常见路径引用提取。非示例 schema、压缩包、PDF、数据库多表 JOIN、超大数据仍可能无法自动处理；多候选无引用会明确报错（此时才需要 Agent 选文件）。
- **`--alpha` 越界会报错，不自动修正**；显式传入的 target/group 不做语义校验，错误列名由 `stats` 报错。未传 target/group 时会用 profile 候选提示（含 `candidate_groups`），必须对照 `task.md` 核实。
- **复用旧 `--out` 不自动清理历史残留**：重跑不同 target/group 时旧图片/旧报告可能留在目录；当前要求每次用新 run 目录（或 clean output dir），最终 `/app/output` 提交前人工清理。未实现原子事务回滚。
- **Token 仍是大头**：`stats.json` 保存 Pearson/Spearman 矩阵（Wine 约 49 KB），一次运行含图约 0.8 MB；SKILL.md 已压缩并明确“只读 report.md/profile.md、按需查 JSON、不要整份 dump”，但模型若不遵守仍会耗 Token。无强制上下文截断。
- **SQLite 只读边界**：连接 `mode=ro` + `PRAGMA query_only=ON`，`--sql` 只允许 `SELECT`/`WITH` 开头；没有完整 SQL AST/authorizer 级审计，仍不应接受不可信 SQL 输入。Excel 的 `.xlsx/.xls` 需要 openpyxl/xlrd；演示数据重建需 `xlrd`（在 `requirements-dev.txt`）。
- **环境依赖较重**：运行依赖 numpy/pandas/scipy/matplotlib；干净环境首次安装可能耗时。缺少依赖会报错并写日志，不静默降级。没有离线 wheel 包。
- **报告文件自定义名**：`report`/`qa`/`assemble` 按 provenance 的 `report_name` 工作；若手动移动/改名报告而不更新 provenance，`qa`/`assemble` 会找不到或仍按旧名检查。
- **QA 不能证明科学正确**：结构、章节、引用、数字出现与输出契约字段是形式门禁；`content_substance` 只检查最少有效字符数。空话、错误统计选择、因果误写和领域错误仍需人工复核。

## 已规避（2026-12-18 审计后修复）

- 首轮无自动输入发现、`--input/--id/--out` 都必填 → 新增 `discover` 与自动默认；`case.json` 引用优先、单候选自动、多候选明确报错。
- 通用草稿可被 `assemble` 自动/带 `--status success` 升为 `success`；缺失/过期 QA 可绕过 → `assemble` 每次按当前报告重跑严格 QA；草稿、warning/fail、契约缺字段 → `partial` + 退出 2。
- `coerce_numeric` 对已全是数字文本的 object 列不写回 dtype → 始终转为数值 dtype 并正确计数。
- 报告 alpha 写死 0.05、命令显示 None、raw/analyzed n 混淆 → 全部修正；`summary` 增加 raw_*；报告使用最新命令。
- README 本机绝对路径/Windows 命令进包；SKILL 与 builder 打包口径矛盾；manifest note 过期 → 统一为便携命令、实际文件清单、动态 URL 说明；builder 新增必需文件/盘符路径/Windows 启动器/URL 校验。
- `numeric_traceability` 永远非阻断；`--strict` 计数不一致；任务回答/内容实质没有门禁 → 已加 `task_answers` / `task_completion` / `content_substance`，严格 QA 与最终 success 强制 0 warning。
- SQLite `--sql` 可 `ATTACH` 写文件 → `PRAGMA query_only=ON` + SELECT/WITH 前置校验。
- 重新 `clean` 后不重算 `stats` 仍可 success；图引用可逃出 run 目录 → `hash_consistency` 改为 fail 并核对 stats→cleaned 哈希/形状；图引用与 artifact 登记限制在 run 目录内。

## 许可/来源

- 四个扩展移植自 `openJiuwen/jiuwenswarm` PR !7492（Apache-2.0，原文件版权华为 2026）；来源注释/版权保留在文件头与 `THIRD_PARTY_NOTICES.md`。根目录 `LICENSE` 为 Apache-2.0。
- 演示数据为 UCI 公开数据本地副本；**不是官方比赛固定案例**，不得把示例结果当官方成绩。
- 仓库与运行产物不写入 API key、token、个人邮箱或作者学术码；提交到平台的用户材料须自行避免隐私/未公开成果。

## 待办（优先级）

1. **P0**：拿到真实 `case.json` 与官方固定案例后，验证 `discover` 解析、`output_contract` 顶层与嵌套必填字段、`/app/output` 路径，并在官方 Harness 跑通。
2. **P0**：设计并跑三组基线（白板/简单 Prompt/Top SKILL）；把真实数字填入 SUBMISSION 与 README，未测不得写增益。
3. **P0**：在干净环境按 `README.md` 安装 `requirements-dev.txt`，用未登录浏览器复验 GitHub；修完文档后重新 `build_skill_package.py` 并核对 manifest。
4. **P1**：补任务特定分析模板（回归/分类/时间序列）、更语义化的数字/样本量核对、输出目录新鲜度/清理、可选依赖降级。
5. **P1**：针对真实评测题做首轮自然提问 dry run（不给显式 --input/--id/--out），检查是否停步追问、Token 与耗时。
