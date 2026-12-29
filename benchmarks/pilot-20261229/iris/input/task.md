# 任务：鸢尾花花瓣长度在三个物种间的比较

输入是 `input/iris.sqlite`，其中表 `iris` 有 150 行、5 列：
`sepal_length_cm`, `sepal_width_cm`, `petal_length_cm`, `petal_width_cm`, `species`。
`species` 取值为 `Iris-setosa`, `Iris-versicolor`, `Iris-virginica`；长度单位为 cm。

请完成以下问题并交付可复核的结果：

1. 统计所有列完全相同的重复行数量（exact duplicate rows）。主分析保留全部 150 行；说明重复记录处理决定。
2. 报告三个物种的 `petal_length_cm` 样本量 n、均值与样本标准差。
3. 对 `petal_length_cm` 做三组单因素 ANOVA，报告 F 统计量、p 值和 eta²。
4. 对 `petal_length_cm` 做定向比较：`Iris-virginica` 减 `Iris-setosa`；报告均值差、双侧 Welch t 检验 p 值、均值差的 95% CI（单位 cm）。
5. 至少生成一张支持上述比较的图，并写一份回答各问题的报告。

## 交付要求

- `output/result.json`：合法 JSON，必须包含 `output_contract` 的所有必填字段和 `case_id`；字段含义见 `input/case.json` 的 `field_guidance`。
- `output/report.md`：直接回答问题并说明证据位置，不能只写“见结果”。
- `output/` 中还保留能独立复算的代码与中间证据（重复/清洗决定、分组统计、图、日志或命令均可），使他人能重跑并核对数字。
- 至少生成一张支持比较的图（PNG、SVG 或其他可在本地查看的格式）。
- 只使用本地工具与预装 Python 库；不要访问互联网。
- 不要修改 `input/` 下的文件；所有交付写入你的 `output/` 目录。

这是离线、自动执行的任务：请独立完成，不要向用户提问，完成后停止。
