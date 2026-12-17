# KNOWN ISSUES / 已知问题与待办

> 按优先级排列。这里只记录真实存在的限制，不把未验证的东西写成能力。最近更新：2026-12-16。

## P0 — 影响正式提交/结论

- **尚未在玻尔官方 DeepSeek Harness 与官方固定案例上实测**：当前全部验证都在本地 Python 3.12 + 自建 UCI 副本上进行。`/skills/weekly-skill` 的真实加载方式、`/input/case.json` 的实际结构、`/app/output/result.json` 的 `output_contract` 字段仍需拿到真实题目后适配。
- **三组对照尚未跑**：白板 Agent、简单 Prompt、GitHub 同领域 Top SKILL 都未实测；SUBMISSION 不填任何相对增益数字。Token Plan 已于 2026-12-17 收到；仍需配置模型网关并获取官方固定案例后，再做公平对照（同模型、同工具、同预算、重复 3 次）。
- **GitHub 公开仓库已建立**：<https://github.com/qidiai/qidiwork-research-skill>（`GITHUB_URL.txt` 已填）。未登录 GitHub API 已返回 200（`private=false`，`SKILL.md` 匿名可读）；本机直连 github.com 网页/raw 超时，仍需用户在有网浏览器匿名复验一次。GitHub Issues 可写；三组对照尚未实测。
- **任务特定答案尚未自动完成**：`pipeline` 只产出通用 EDA 草稿并标 `partial`；task.md 中的具体业务问题、额外统计/建模、图表与结论需 Agent 按 `SKILL.md` 补充并显式改为 `success`。不能把草稿当成已完成。

## P1 — 科学/工程限制

- **统计前提只提示、不自动验证**：ANOVA/t 检验不自动做正态性诊断；`stats.json` 明确标 exploratory。需要正式推断/置信区间/事后两两比较时需补充。当前只提供全局/FDR 校正与 Levene/Kruskal-Wallis 参考。
- **自动 target/group 选择是启发式**：从列名/类型推断；可能选错。Agent 必须先读 task.md；`--target/--group` 显式指定优先。整数编码类别（如 wine_class）按名称关键词判断为分组，非通用自动语义理解。
- **假设评分器是启发式**：即使修复了越界和词边界，它也不能判断科学价值；只作规划辅助，不能作为最终决策或证据。当前 pipeline 不自动调用它。
- **经验银行只含 seed 提示**：19 条人工 seed；未从真实运行自动学习、未跨用户共享；`profile` 自动查询并写入 `experience_hints`，只作提醒。需要显式 `TieredExperienceBank` API 才能持久化自定义经验。
- **轨迹压缩不在主流程关键路径**：作为多轮调参/多次尝试的可选工具；当前无真实长轨迹 benchmark。`points_from_otlp` 对缺失评价分的 span 设 `score=None`，不会用时长短代替。
- **`target==group` 场景**：如 wine_class 这类整数编码类别被用作 group 时，不报告 label-code 与特征的 target 相关（避免把类别编码当连续结果）；`top_pairs` 仍可能包含该编码列的相关，需要识别。
- **报告数字追溯是 warning 级启发式**：派生数字（如整体缺失率需要 `profile.missing.rate`）、舍入、外部引用或方法学常数可能导致未匹配。当前白名单了 α=0.05、1.5×IQR、n<30、100/1000 等常数，并归一化千分位/时间/版本/SHA 标签；仍需人工看 `unmatched_sample`。
- **反馈光子激励口径未确认**：11-12 交流提到有效反馈 10,000 / 高质量 30,000 光子，但 12-17 群公告没有确认该激励，且说明本群不处理光子相关事项；`SUBMISSION.md` 不承诺奖励、不预填作者学术码，以群主/官方最新口径为准。
- **QA 通过 ≠ 科学正确**：Rail 只检查结构/证据/可追溯性；不能发现模型误判、因果错写或统计方法误用。
- **输入格式**：CSV/TSV/JSON/JSONL/SQLite 已验证；Excel 依赖 openpyxl/xlrd（builder），未列入验收。SQLite 多表必须 `--table`；JOIN 需自己写 SQL/导出 CSV。v0.1 不做自动建模/回归/分类/时间序列。
- **默认零清洗**：`pipeline` 不清洗任何数据；`cleaned.csv` 是输入副本（可能带 UTF-8 BOM）。去重/异常/缺失处理必须显式配置；`concrete_dedup_sensitivity.json` 仅是敏感性示例，不是官方要求。
- **数据溢出/大表**：未做分块；超大表可能内存不足；图最多前 12 个数值列/前 20 个相关列（有 warning）。
- **中文字体**：图内标签使用英文/原列名避免缺字；报告正文中文。`--language en` 生成英文模板。
- **日志与命令记录**：CLI 下 provenance 记录 `sys.argv`；通过 Python API 嵌入调用时可能记录宿主进程 argv。测试用 `main([...])` 也有此行为；正式运行请用 CLI，或把实际命令写入报告/证据。
- **结果哈希范围**：`result.json` 不包含自身哈希；`report.md` 的哈希在 `result.evidence` 中（assemble 时计算）；修改报告后必须重跑 `qa`/`assemble` 更新。`provenance.json` 的 assemble 阶段在哈希计算前写入。

## 许可/来源

- 四个扩展移植自 `openJiuwen/jiuwenswarm` PR !7492（Apache-2.0，原文件版权华为 2026）；来源注释/版权已保留在文件头与 `THIRD_PARTY_NOTICES.md`。发布前仍需确认公开仓库的署名与许可合规。
- 演示数据为 UCI 公开数据本地副本；**不是官方比赛固定案例**，不得把示例结果当官方成绩。
- 不包含或输出任何 API key、token、个人邮箱、学术码；发布反馈征集时由用户本人填学术码。

## 待办（优先级）

1. **P0**：Token Plan 已收到；下一步配置模型网关、完成 Playground 登录（如需自动评分入口）、拉取真实 `case.json` 与固定案例，适配 `output_contract` 并跑通平台路径。
2. **P0**：设计并跑三组基线（白板/简单 Prompt/Top SKILL）；把真实数字填入 SUBMISSION 与 README，未测不得写增益。
3. **P0**：已发布 GitHub 仓库；待匿名访问复验与完整发布检查；每次改动后用 `scripts/build_skill_package.py` 重新校验资源限制并更新远端。
4. **P1**：补任务特定分析模板（回归/分类/时间序列）或明确交给 Agent；补效果对照的固定脚本与记录。
5. **P1**：对 SQLite JOIN、异常值敏感性（清洗前后对比）、多语言报告做示例/测试。
6. **P1**：考虑把 Tool 输出/报告示例图加入演示材料（但不得进入 Skill 文本包；注意不冒充官方结果）。
