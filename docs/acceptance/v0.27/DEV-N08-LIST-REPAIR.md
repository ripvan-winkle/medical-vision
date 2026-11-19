# v0.27 N08 列表编号回修

基线 `535161a`。最近获授权的 N06、N08 各真实发送一次。N06 已审核通过，N08 仍为 `failed`，累计真实验收为 **9/10**。本次回修真实外发 **0 次**，在线复验仍需 Owner 另行授权。

仅在 v0.27 N08 的数字检查中识别顺序成对的 `1.`、`2.`。编号须位于正文开头、换行后或中文句号后，点号后有空白，两项都有正文。只在数字检查时忽略编号，原答保留完整。单个、颠倒、空项、无空白、第三项、额外数字、错分、长原值、百分比、缺失已有读数和未经支持的临床结论仍会拒绝。请求内容、系统指导和出站 SHA 保持原样。

实际 N08 的留存三字段用离线传输外层逐字回放，验证其进入待独立审核。独立 PostgreSQL 中，旧批次的同摘要失败记录和新批次的模拟待审分别可读，新答经过显式模拟审核后仍带原编号，旧行逐字段未变。普通库四张相关台账表的只读摘要一致，原线上失败保持 `failed`。

## 复验命令

```bash
VISION_V27_LIVE_REPLAY_DIR="$PWD/storage/v27-acceptance/lead/live" \
VISION_V27_RETEST_REPLAY_DIR="$PWD/storage/v27-acceptance/lead/retest" \
VISION_V27_FINAL_RETEST_REPLAY_DIR="$PWD/storage/v27-acceptance/lead/final-retest" \
PYTHONPATH=apps/api/src storage/envs/api/bin/python -m pytest apps/api/tests/test_v27_answer_guidance.py -q
bash scripts/acceptance/v17/run_offline.sh v27
```

后端 610 项测试和 3 项隔离回归通过。普通站保持关闭，未更改运行配置。
