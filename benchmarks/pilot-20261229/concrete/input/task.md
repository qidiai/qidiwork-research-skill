# 任务：混凝土强度数据的高/低强度组比较

输入是 `input/concrete.sqlite`，其中表 `concrete` 有 1030 行、9 列。列名为：
`cement`, `blast_furnace_slag`, `fly_ash`, `water`, `superplasticizer`, `coarse_aggregate`, `fine_aggregate`, `age_days`, `compressive_strength`。
`compressive_strength` 单位为 MPa。

请完成以下问题并交付可复核的结果：

1. 统计所有列完全相同的重复行数量（exact duplicate rows）。主分析保留全部 1030 行；说明你对重复记录的处理决定。
2. 使用全部 1030 行，计算各数值特征与 `compressive_strength` 的 Pearson 相关系数；按 |r| 从大到小报告前 3 个特征、Pearson r 和成对样本量 n。
3. 定义 `high` 为 `compressive_strength >= 40` MPa，`low` 为 `< 40` MPa。报告两组的 n、均值、样本标准差；做双侧 Welch t 检验（high vs low），报告 p 值与 `mean(high) - mean(low)` 的 95% 置信区间（单位 MPa）。
4. 至少生成一张支持上述比较的图，并写一份回答各问题的报告。

## 交付要求

- `output/result.json`：合法 JSON，必须包含 `output_contract` 的所有必填字段和 `case_id`；字段含义见 `input/case.json` 的 `field_guidance`。
- `output/report.md`：直接回答问题，并说明证据位置。不能只写“见结果”。
- `output/` 中还保留能独立复算的代码与中间证据（重复/清洗决定、分组统计、图、日志或命令均可），使他人能重跑并核对数字。
- 至少生成一张支持比较的图（PNG、SVG 或其他可在本地查看的格式）。
- 只使用本地工具与预装 Python 库；不要访问互联网。
- 不要修改 `input/` 下的文件；所有交付写入你的 `output/` 目录。

这是离线、自动执行的任务：请独立完成，不要向用户提问，完成后停止。
