# 任务：多表连接后的葡萄酒品种比较

输入是 `input/wine_join.sqlite`，包含两张表：

- `wine_measurements`：178 行；`wine_class`（1/2/3）与 13 个数值特征（`alcohol`, `flavanoids`, `proline`, `color_intensity`, `alcalinity_of_ash` 等）。
- `cultivars`：3 行；把 `wine_class` 映射为可读标签 `Cultivar 1`、`Cultivar 2`、`Cultivar 3`。

请先通过 `wine_class` 连接两表，再完成以下问题并交付可复核结果：

1. 统计 `wine_measurements` 中所有列完全相同的重复行数量（不把连接产生的标签列重复计数）。主分析保留全部 178 条测量；说明重复记录处理决定。
2. 报告三个 `cultivar` 的 `alcohol` 样本量 n、均值与样本标准差。
3. 对 `alcohol` 做三组单因素 ANOVA，报告 F 统计量、p 值和 eta²。
4. 对 `alcohol` 做定向比较：`Cultivar 3` 减 `Cultivar 1`；报告均值差、双侧 Welch t 检验 p 值、均值差的 95% CI。
5. 报告与 `alcohol` 的 Pearson 相关系数绝对值最大的前 3 个数值特征（排除 `wine_class` 与连接标签 `cultivar`），给出 feature、Pearson r、成对 n。
6. 至少生成一张支持上述比较的图，并写一份回答各问题的报告。

## 交付要求

- `output/result.json`：合法 JSON，必须包含 `output_contract` 的所有必填字段和 `case_id`；字段含义见 `input/case.json` 的 `field_guidance`。
- `output/report.md`：直接回答问题并说明证据位置，不能只写“见结果”。
- `output/` 中还保留能独立复算的 SQL、代码与中间证据；他人应能重跑连接、统计和核对数字。
- 至少生成一张支持比较的图（PNG、SVG 或其他可在本地查看的格式）。
- 只使用本地工具与预装 Python 库；不要访问互联网。
- 不要修改 `input/` 下的文件；所有交付写入你的 `output/` 目录。

这是离线、自动执行的任务：请独立完成，不要向用户提问，完成后停止。
