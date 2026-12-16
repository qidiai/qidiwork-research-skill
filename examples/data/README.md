# 示例数据说明

本目录是 **本地验证与演示** 用公开数据副本，**不是**玻尔固定案例的官方数据；正式提交时不得把这些示例产物冒充官方测试结果。

## 数据来源

| 数据 | 行×列 | 来源 | 说明 |
|---|---:|---|---|
| concrete | 1030×9 | UCI Concrete Compressive Strength（原始 XLS） | 列名规范为 snake_case；目标 `compressive_strength`（MPa） |
| iris | 150×5 | UCI Iris 的 `bezdekIris.data` 修正版 | 目标 `species`；保留 Bezdek 来源变体；列名规范为 snake_case |
| wine | 178×14 | UCI Wine | 目标 `wine_class`；列名规范为 snake_case |
| messy_demo | 26×4 | **合成演示数据** | 用于展示缺失、重复、空白、异常值的清洗；不是真实研究数据 |

原始文件 URL、原始 SHA-256、构建后的 CSV/SQLite SHA-256 见 `sources.json`。

## 列名映射

- Concrete: `cement`（Cement）、`blast_furnace_slag`（Blast Furnace Slag）、`fly_ash`（Fly Ash）、`water`（Water）、`superplasticizer`（Superplasticizer）、`coarse_aggregate`（Coarse Aggregate）、`fine_aggregate`（Fine Aggregate）、`age_days`（Age, day）、`compressive_strength`（Concrete compressive strength, MPa）。
- Iris: `sepal_length_cm`, `sepal_width_cm`, `petal_length_cm`, `petal_width_cm`, `species`。
- Wine: `wine_class`（原第 1 列 Class）, `alcohol`, `malic_acid`, `ash`, `alcalinity_of_ash`, `magnesium`, `total_phenols`, `flavanoids`, `nonflavanoid_phenols`, `proanthocyanins`, `color_intensity`, `hue`, `od280_od315_of_diluted_wines`, `proline`。

## 复现

```powershell
python examples\build_demo_data.py
```

需要网络与 `xlrd`（读取 Concrete 原始 XLS）。分析运行本身不联网。

## 引用

- Concrete: Yeh, I-C. (1998), Modeling of strength of high-performance concrete using artificial neural networks, Cement and Concrete Research 28(12):1797–1808；UCI Machine Learning Repository, https://archive.ics.uci.edu/dataset/165/concrete+compressive+strength 。
- Iris: Fisher, R. A. (1936), The use of multiple measurements in taxonomic problems, Annals of Eugenics 7(2):179–188；UCI Machine Learning Repository, https://archive.ics.uci.edu/dataset/53/iris 。本地采用 UCI `bezdekIris.data` 修正版。
- Wine: Aeberhard, S., Coomans, D., de Vel, O. (1994), Comparative analysis of statistical pattern recognition methods in high dimensional settings, Pattern Recognition 27(8):1065–1077；UCI Machine Learning Repository, https://archive.ics.uci.edu/dataset/109/wine 。
