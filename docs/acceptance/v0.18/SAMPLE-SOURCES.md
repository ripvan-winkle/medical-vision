# v0.18 五张样例的来源与训练关系

资料版本 `nih-cxr14-sample-learning-v1`。五张图来自普通站登记清单，均核对可用标志、实际副本 SHA-256、登记原始 SHA-256 和 NIH 条目。样例 1–4 的原始文件是已登记的本机 NIH 副本。样例 5 是获准的 NIH 官方归档替代图。[样例登记、处理与来源限制](../../versions/v0.2-samples.md)

读取本机留存的 [NIH 官方 Data_Entry_2017_v2020.csv](https://nihcc.app.box.com/v/ChestXray-NIHCC/file/219760887468)，SHA-256 为 `c69a6daca3549af707ca9cacbdf9f9a7b6a9188e8c61157df653520bb72d8eb1`。五个文件名均唯一匹配，只取原始标签和视位。

| 样例 | 原始条目与视位 | NIH 原始标签与释义 | 模型五项交集 | 当前模型训练关系 |
| --- | --- | --- | --- | --- |
| 1 | `00012188_000.png` · PA | `Pleural_Thickening`（胸膜增厚） | 无 | 按文件名未匹配 |
| 2 | `00000019_000.png` · PA | `Atelectasis`（肺不张）、`Effusion`（胸腔积液）、`Pleural_Thickening`（胸膜增厚） | E1、E3 | 留出清单 |
| 3 | `00000073_000.png` · PA | `No Finding`（数据集标记无发现） | 无逐项标注 | 训练清单 |
| 4 | `00000258_000.png` · PA | `Infiltration`（浸润影） | 无 | 训练清单 |
| 5 | `00001075_000.png` · PA | `Infiltration`（浸润影） | 无 | 按文件名未匹配 |

普通站 CV 使用 `v0.15-five-label-cnn-v2` 与 `grayscale-bilinear-224-div255-v1`。实际配置的模型 manifest SHA-256 为 `977fd45c190a68b62e5d8cdb3c8772096df2cca87910f8e83916327cba551ebd`，训练运行 ID 为 `v015-final-20261012-001`。模型 manifest 固定权重 SHA-256 为 `5784895c0c5f4bb15e73929e6b45d75ba0a48ceca5c106624c7babdcff1acfe4`。

模型 manifest 和 final.run 都绑定分组拆分 `nih-effusion-group-split-v0.15-20261011` 的 `split-summary.json`，SHA-256 为 `843c7f9a4e47be004ee5728a38b9d32bde9aba80b12d3cce5e76d0b889c5a431`。摘要绑定以下清单并引用同一 NIH CSV 散列。

| 清单 | SHA-256 | 唯一文件名匹配 |
| --- | --- | --- |
| `train-dev/train-dev-manifest.json` | `63e84fdd8e30b9526b47a0ddb7933e8c28770011c36fd0e19e0c1779533cbac8` | 训练 3、4，开发验证无 |
| `holdout-sealed/holdout-manifest.json` | `bb7fa91990b4749ee79e559cadd5e82fb95362a4b2bddaab52fc371a4afb8bc0` | 留出 2 |

样例 3、4 另核对实际训练视图文件与登记原图散列一致。“按文件名未匹配”限上述三组清单，本次未据此推断患者级独立性。更早的 v4 随机拆分摘要和当前 v0.15 分组拆分的散列不同。来源条目供学习对照，逐项未标可以包含漏标，模型分数是未经校准的模型输出。
