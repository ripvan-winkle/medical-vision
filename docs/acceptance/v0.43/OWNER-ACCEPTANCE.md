# v0.43 本机验收

本版验收 E3 数据准入、普通应用保持原分、已有报告回归，以及外部 16 位 PNG 的合成处理路径。正式拟合和封存终测待数据放行，两组各有 0 名已核合格患者。Chang 的回信并行跟踪。

## 用 `review_a` 验网页

从 `/Users/winkle/project/medical_ai/medical-vision` 的 `dev` 启动。前端使用 `15173`，后端使用 `18181`。两个地址的 `/api/ready` 均应返回 `{"status":"ready"}`。[首次与日常启动](../../../README.md#integrated-acceptance)

| 步骤 | 在哪点 | 应看到什么 | 对应需求 |
| --- | --- | --- | --- |
| 1 | 打开 [影像工作台](http://127.0.0.1:15173/)，用 `review_a` 登录。在左侧点「影像记录」，打开已有的样例 2 完成记录。 | 进入该次研究结果。若账号还没有完成记录，从工作台选择样例 2，勾选正位胸片确认后点「开始分析」。分析完成后点「查看分析结果」。 | V43-04 普通样例链回归 |
| 2 | 在右侧「固定五项结果」找「积液 E3」，悬停标题旁的问号，再点 E3 的「查看依据」。 | E3 显示四位小数的原始模型分数，问号说明分数未经校准，依据对应本次结果的 E3。页面没有附加研究参考频率。 | V43-04 原分回退 |
| 3 | 若这次研究已有正式版本，点右上「查看报告」，再点已有的「人工 vN」。进入后核对所选版本和核对记录。 | 报告仍显示所选快照的原始分数。点返回可以回到该次研究。若账号没有已保存版本，可查看下方归档的固定版本回归结果。 | V43-04 旧报告回归 |

## 复算两项工程证据

```sh
cd /Users/winkle/project/medical_ai/medical-vision
set -o pipefail
PYTHONDONTWRITEBYTECODE=1 storage/envs/api/bin/python \
  docs/acceptance/v0.43/recount_admission.py ../medical-imaging-data storage \
  | diff - docs/acceptance/v0.43/admission-evidence.json
PYTHONDONTWRITEBYTECODE=1 storage/probes/v00/baseline/env/bin/python \
  docs/acceptance/v0.43/e3_png_bit_depth_probe.py
```

- 准入命令无差异输出，表明 3,437 名候选的历史排除与正式两组各 0 人的归档结果一致。[V43-01 验收证据](LEAD-REPORT.md)
- 合成探针中，16 位转 8 位后保留 192 个灰阶，预处理像素散列与对照一致，`matches_all_five_scores` 为 `true`。真实外部影像的转换规则待来源核实。[外部输入验证](E3-EXTERNAL-PRESCREEN.md#并行资料路径与高位深输入)
- 固定版本／Check 的只读快照回归已与归档逐字节比对。样例 2 的 Vision 与 Medical LLM 双轮回点已用本机回环替身验过，可直接查看证据。[固定快照复验](LOCAL-REVIEW.md#普通入口与同一报告只读对照) · [样例 2 联合冒烟](LEAD-REPORT.md#最终候选联合冒烟)
