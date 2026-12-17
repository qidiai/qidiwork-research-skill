# CHANGELOG — QidiWork Research Analysis Skill

按时间倒序记录。格式：日期 / 变更 / 原因 / 验证。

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
