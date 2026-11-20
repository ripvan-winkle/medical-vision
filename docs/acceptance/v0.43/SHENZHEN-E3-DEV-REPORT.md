# v0.43 Shenzhen E3 阳性标注探索

从主目录 `dev` 基线 `1a8d631` 执行。数据来源为 NLM 的公开统计 CSV、同名逐片临床记录和原始 PNG。逐片数据及模型结果存于本机忽略目录 `storage/v43-shenzhen/`。仓库只记录可复算代码和聚合结果。

## 纳入与分数

| 流向 | 影像数 |
| --- | ---: |
| 原官方统计表 | 336 |
| 与本机原 35 张留出按原始文件名及来源组映射重叠 | 13 |
| 排除后，取得同名官方逐片记录 | 323／323 |
| 年龄核实 | 成人 317，未成年 6，年龄未知 0 |
| 成人 PA 逐片确证／成人正位但 PA 未证 | 0／317 |
| 排除留出后有积液区域标注 | 44 张、55 处，全部为成人正位、PA 未证 |
| 无积液区域标注，参考状态未核实 | 279 |
| 描述性分支实际下载或复用官方 PNG，并解码、打分 | 44／44 |
| 无法获取／无法解码 | 0／0 |

原留出组号是本机不透明键。用清单同一行的官方文件名前缀核对其来源组，再比较与统计表的重叠。文件名与来源组各排除同一 13 张。排除后才读取 E3 区域字段。没有打开留出组的原图、临床读片或 E3 值。

逐片读片给出年龄，但没有提供可证的 PA 或 AP 方向。原始发布论文的深圳专节只保证总体为正位，且含儿童 AP。因而所有成人片均保留 PA 未证状态。该批的区域标注覆盖和模型响应按影像观察，正式独立开发和终测仍各为 0。无区域的影像没有计为阴性。[官方统计及读片资料](https://data.lhncbc.nlm.nih.gov/public/Tuberculosis-Chest-X-ray-Datasets/Shenzhen-Hospital-CXR-Set/index.html) · [队列论文深圳专节](https://qims.amegroups.org/article/view/5132/html#Shenzhen-chest-X-ray-set)

| E3 全精度原分段 | 成人正位、PA 未证、已标阳性 |
| --- | ---: |
| `[0, 0.2)` | **17／44（38.6%）** |
| `[0.2, 0.5)` | 12／44 |
| `[0.5, 1]` | 15／44 |

使用本机 CPU 的冻结 `v0.15-five-label-cnn-v2` 和 `grayscale-bilinear-224-div255-v1`。复用仓库 CV worker，按原精度分段。上轮未另行下载全部图库。复验时复用了同一任务团队已缓存的 19 份官方 PNG，另 25 份已缓存 PNG 与团队缓存逐份散列一致。脚本也与独立复验的三段计数一致。未做拟合、校准、频率展示或临床推断。

## 复算

从主目录运行以下命令。默认离线，仅需已核本机缓存。若缺公开输入，`--download` 只从 NLM 官方路径获取剩余候选临床记录及筛选所需的 PNG。结果写入本机忽略目录，标准输出只含聚合。

```sh
set -o pipefail
PYTHONDONTWRITEBYTECODE=1 storage/probes/v00/baseline/env/bin/python \
  docs/acceptance/v0.43/shenzhen_e3_probe.py \
  | diff - docs/acceptance/v0.43/shenzhen-e3-aggregate.json
```

[聚合结果和输入、模型、权重及 CV worker 指纹](shenzhen-e3-aggregate.json)。本机私有目录包括 `statistics.csv`、`clinical/`、`images/` 和 `private-results.json`。首次排除检查发现本机组号不能直接作为 NLM 文件名前缀，改按清单行映射后通过。Python 环境未安装 NumPy，Torch 输出了提示，本轮实际使用的 Tensor 路径成功运行。
