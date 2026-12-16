# Third-Party Notices / 来源与致敬

本仓库的原创新增部分（Skill 封装、CLI 管线、质量检查、测试、示例组织等）以 Apache-2.0 发布（见 [LICENSE](LICENSE)）。以下列出借鉴、改写与数据来源；**没有把任何上游工作写成自己的原创**。

## 1. JiuwenSwarm 科研场景扩展（PR !7492）

- 上游仓库：`openJiuwen/jiuwenswarm`（Apache-2.0）
- PR：<https://gitcode.com/openJiuwen/jiuwenswarm/merge_requests/7492>（GitHub 对应 PR #7376）
- 标题：【科研场景拓展】新增分层经验银行+多维假设评估+轨迹压缩+论文质量Rail
- 作者：`fengzii`；源分支：`fengzii/jiuwenswarm:feature/sci-paper-agent`；本文档整理时核对提交 `47c74a8`（2026-10-02）
- 原文件版权声明：`Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.`（Apache-2.0 仓库内贡献）

原 PR 的 4 个功能模块及对应关系：

| 原文件（PR !7492） | 本项目文件 | 改动 |
|---|---|---|
| `jiuwenswarm/symphony/evolution/tiered_store.py` | `scripts/experience_bank.py` | 重写为查询前自动 TTL 老化、词元重叠匹配、SQLite 长期层；保留三层/升级思想 |
| `jiuwenswarm/symphony/evolution/hypothesis_evaluator.py` | `scripts/hypothesis_evaluator.py` | 修复 LLM 分数未钳制、维度共享全文关键词、英文子串误匹配等问题；保留三维评分与阈值 |
| `jiuwenswarm/symphony/evolution/trajectory_compressor.py` | `scripts/trajectory_compressor.py` | 修复 OTLP 未按时间排序、时长与评价分混用、空轨迹幽灵段、4 点不压缩 |
| `jiuwenswarm/symphony/paper_quality_rails.py` | `scripts/report_quality.py` | 从论文结构 Rail 泛化为分析报告质量 Rail，增加证据文件/图引用/数字追溯/哈希一致性检查 |

原 PR 的 42 个测试在本项目审计时通过（2026-12-16，Python 3.12）；本仓库新增了针对修正行为的测试（见 `tests/`）。四个移植文件顶端保留了来源注释与原始版权声明。

## 2. 演示数据（UCI Machine Learning Repository）

以下数据为**本地验证用公开副本**，不是玻尔官方固定案例；列名已规范为 snake_case，详见 `examples/data/README.md` 与 `examples/data/sources.json`（记录原始 URL、原始与构建后 SHA-256）。

| 数据 | 行×列 | 来源 | 引用 |
|---|---:|---|---|
| Concrete Compressive Strength | 1030×9 | UCI dataset 165，原始 XLS | Yeh, I-C. (1998). Modeling of strength of high-performance concrete using artificial neural networks. *Cement and Concrete Research*, 28(12), 1797–1808. <https://archive.ics.uci.edu/dataset/165/concrete+compressive+strength> |
| Iris（bezdekIris 修正版） | 150×5 | UCI dataset 53，`bezdekIris.data` | Fisher, R. A. (1936). The use of multiple measurements in taxonomic problems. *Annals of Eugenics*, 7(2), 179–188. <https://archive.ics.uci.edu/dataset/53/iris> |
| Wine | 178×14 | UCI dataset 109，`wine.data` | Aeberhard, S., Coomans, D., & de Vel, O. (1994). Comparative analysis of statistical pattern recognition methods in high dimensional settings. *Pattern Recognition*, 27(8), 1065–1077. <https://archive.ics.uci.edu/dataset/109/wine> |
| messy_demo | 26×4 | **合成数据**（由 `examples/build_demo_data.py` 生成） | 仅用于清洗规则演示，不是真实研究数据；不得当作科研结果 |

## 3. 其他

- 统计分析使用 `scipy.stats`（Welch t 检验、单因素 ANOVA、Levene、Kruskal-Wallis、Pearson/Spearman），数据处理使用 pandas/numpy，绘图使用 matplotlib；均为各自许可的开源库，未拷贝其源码。
- 本 Skill 的 `SKILL.md` 工作流、`scripts/analyze.py`、`report_quality.py` 的报告检查规则等为本项目新增；其中报告质量检查受 PR !7492 `paper_quality_rails.py` 的“结构门禁”思路启发。
- 任何引用或比较中提到的“GitHub 同领域 Top SKILL”在实测前不列为已比较对象；若后续加入对照，会在此处补充其作者、链接与许可。
