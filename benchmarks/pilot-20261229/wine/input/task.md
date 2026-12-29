# 任务：葡萄酒三类别的酒精度比较与相关特征

输入是 `input/wine.sqlite`，其中表 `wine` 有 178 行、14 列：`wine_class`（类别编码 1、2、3）与 13 个数值特征，包括 `alcohol`、`flavanoids`、`proline`、`color_intensity`、`alcalinity_of_ash` 等。数值特征与 `alcohol` 的单位按原数据字典。

请完成以下问题并交付可复核的结果：

1. 统计所有列完全相同的重复行数量（exact duplicate rows）。主分析保留全部 178 行；说明重复记录处理决定。
2. 报告三个 `wine_class` 的 `alcohol` 样本量 n、均值与样本标准差。
3. 对 `alcohol` 做三组单因素 ANOVA，报告 F 统计量、p 值和 eta²。
4. 对 `alcohol` 做定向比较：`wine_class` 3 减 `wine_class` 1；报告均值差、双侧 Welch t 检验 p 值、均值差的 95% CI。
5. 报告与 `alcohol` 的 Pearson 相关系数绝对值最大的前 3 个数值特征，给出 feature、Pearson r、成对 n。
6. 至少生成一张支持上述比较的图，并写一份回答各问题的报告。

## 交付要求

- `output/result.json`：合法 JSON，必须包含 `output_contract` 的所有必填字段和 `case_id`；字段含义见 `input/case.json` 的 `field_guidance`。
- `output/report.md`：直接回答问题并说明证据位置，不能只写“见结果”。
- `output/` 中还保留能独立复算的代码与中间证据（重复/清洗决定、分组统计、图、日志或命令均可），使他人能重跑并核对数字。
- 至少生成一张支持比较的图（PNG、SVG 或其他可在本地查看的格式）。
- 只使用本地工具与预装 Python 库；不要访问互联网。
- 不要修改 `input/` 下的文件；所有交付写入你的 `output/` 目录。

这是离线、自动执行的任务：请独立完成，不要向用户提问，完成后停止。
