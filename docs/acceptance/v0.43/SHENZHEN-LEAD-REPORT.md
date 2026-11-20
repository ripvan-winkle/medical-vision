# v0.43 Shenzhen E3 探索验收

2026-11-20。Dev 使用公开 NLM 影像和冻结 Vision 模型完成本机推理。Lead 独立筛片、推理并对账，323 份临床读片文本散列和 44 张入组 PNG 的散列、原始 E3 数值全部一致。[运行脚本](shenzhen_e3_probe.py) · [原始队列与视位说明](https://qims.amegroups.org/article/view/5132/html) · [NLM 公开标注](https://data.lhncbc.nlm.nih.gov/public/Tuberculosis-Chest-X-ray-Datasets/Shenzhen-Hospital-CXR-Set/Annotations/index.html)

## 筛选结果

| 阶段 | 实际数量 |
| --- | ---: |
| 官方 TB 标注统计表中的影像 | 336 |
| 与原 35 人留出按文件名及来源分组同时匹配并排除 | 13 |
| 剩余候选影像，来源组号各异 | 323 |
| 取得官方逐片读片文本 | 323 |
| 逐片确证的成人 PA | 0 |
| 年龄确认的成人正位片，逐片 PA／AP 未证 | 317 |
| 未成年，逐片视位未证 | 6 |
| 年龄不明、文本不可用、逐片明确 AP | 各 0 |
| 剩余队列有积液区域标注的影像 | 44，含 55 处标注 |
| 以上 44 张成功打分 | 44 |
| 入组 PNG 获取失败或解码失败 | 各 0 |
| 无积液区域标注，E3 阴性参考未核实 | 279 |

以病例来源组排除历史留出后才读取该影像的积液标注。剩余来源组的独立性尚未跨机构核实。公开读片文本可用于判断年龄，原论文只将 Shenzhen 全队列描述为正位且含儿童 AP。实际 44 张为成人正位片，逐片 PA／AP 未证。区域标注来自初判及资深医师复核，适用于本次标阳影像探索。[标注流程](https://www.mdpi.com/2306-5729/7/7/95)

## 冻结模型 E3 原始分数

| 原分区间 | 片数 | 占 44 张标阳且成功推理的影像 |
| --- | ---: | ---: |
| 低 `[0,0.2)` | 17 | 38.6% |
| 中 `[0.2,0.5)` | 12 | 27.3% |
| 高 `[0.5,1]` | 15 | 34.1% |

最低 0.0250，中位 0.3093，最高 0.8173。17 张低分里有 7 张不高于 0.1，其中 2 张不高于 0.05。分段使用全精度。44 张 PNG 均为 8-bit，40 张为索引色、4 张为 RGB，沿用现有灰阶转换和缩放。

**Lead 判断。** E3 值得继续取得独立数据并验证区分能力，当前暂停拟合。这批数据覆盖 TB 队列中有积液区域标注的病例。缺少明确阴性和目标人群抽样分母，17／44 只能描述该批标阳影像的低分覆盖，无法得出目标人群的区分度或校准结论。单调校准保留原排序，待独立成人 PA 阳性／阴性参考覆盖后按预登记协议检查区分能力及分段精度。正式开发与封存终测各计 0 人，页面和报告继续显示原始研究分数。[预登记协议](../v0.37/PROTOCOL.md) · [Chang 英文申请备稿](E3-CHANG-REQUEST-DRAFT.md)

## 本机复算

从项目根目录执行。使用已保留的 NLM 输入缓存。脚本默认离线，并更新本机逐片结果，运行前可先复制需要留存的现有回执。

```sh
PYTHONDONTWRITEBYTECODE=1 storage/probes/v00/baseline/env/bin/python \
  docs/acceptance/v0.43/shenzhen_e3_probe.py \
  > storage/v43-shenzhen/recheck-aggregate.json
cmp storage/v43-shenzhen/recheck-aggregate.json \
  docs/acceptance/v0.43/shenzhen-e3-aggregate.json
```

Dev 输入缓存为 `storage/v43-shenzhen/clinical/` 和 `storage/v43-shenzhen/images/`，逐片数值及散列见该目录 `private-results.json`。Lead 独立结果见 `storage/v43-shenzhen/review-a/cases.json`。两套逐片文件和影像仅留本机忽略目录。聚合回执保留来源统计、旧留出清单、模型权重、模型清单、推理脚本及输入清单的 SHA-256。[聚合回执](shenzhen-e3-aggregate.json)
