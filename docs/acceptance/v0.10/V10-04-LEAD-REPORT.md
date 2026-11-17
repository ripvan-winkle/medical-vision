# Medical Vision v0.10 · V10-04 阶段 A 本地累积回归

2026-11-18（Asia/Seoul）。**V10-04 本地累积回归通过。** 隔离候选 `/private/tmp/medical-vision-v10-candidate`，基线 `710c67f`。本报告覆盖阶段 A 的本地功能。 [执行单](../../versions/v0.10/development-handoff.md) · [V10-03 最终版浏览器复核](V10-03-LEAD-REPORT.md) · [V10-04 Dev 报告](V10-04-DEV-REPORT.md)

| 回归路径 | 实际证据 |
| --- | --- |
| 普通入口与已存结果 | Dev 在关闭故障工厂的普通入口启动并读回隔离合成 Run。五项 Evidence、E/K 和 K 原文均可打开。 |
| PNG/JPEG 输入与恢复 | Lead 在 Ego Lite 用合成 PNG 和 JPEG 进入真实预览和确认页，查看来源和本机处理说明。勾选前开始按钮禁用，勾选后启用且无 Run 请求。坏文件报错后两种文件均可重新选择。Dev 另外通过普通 API 验证建档。 Lead 输入记录（本地证据 `storage/v10/lead-v1004-inputs.json`） |
| E/K、失败与权限 | 独立重跑冻结 30 格，实际输出与已归档结果一致。最终候选的合成 PG、浏览器状态、无匹配及失败恢复、迟到响应、账号与语料版本校验见 V10-03 复核。 |
| 草稿、正式版本与回看 | Dev 在普通入口用隔离合成 Run 同步草稿、刷新恢复、显式保存正式版本并在历史中回看。修改后续草稿后，已选报告快照保持不变。 |
| 选定 Check、固定报告与下载 | Lead 在两个本机入口均用 Ego Lite 选择已存版本的 Check，打开预览并下载实际 JSON。版本/Check 标识、保存备注和五项原始分数与快照 API 一致，合成来源标记保留，原稿未被 v0.10 补充说明覆盖。 普通入口下载核对（本地证据 `storage/v10/lead-v1004-ordinary-report.json`） |
| 升级历史兼容 | Dev 在独立 PostgreSQL 15557 用 `c242355` 生成合成旧报告，再用当前候选读回并比对报告来源、保存内容和指定 Check。完整快照相等。Lead 核对了旧基线归档源码及结果。 兼容记录（本地证据 `storage/v10/evidence/legacy-replay-result.json`） |

Lead 同一候选独立复跑前端 210 项及 typecheck，后端最终回归 117 项通过、89 项按环境跳过，新增 4 项验证普通工厂拒绝验收开关。两种视口采用 Ego Lite 与设备尺寸模拟。正常运行和历史回归使用合成 Run，知识解释使用确定性本地替身。真机、跨浏览器、实际旧业务库、实际打印、真实 CV 与外部模型均未执行。

保留 [普通入口](http://127.0.0.1:15214/) 和 [故障验收入口](http://127.0.0.1:15204/)，两者使用隔离合成 PG 15556。测试账号及 Run 列表见 本机私有文件（本地证据 `storage/v10/accounts.json`）。真实服务与新知识片段外发按 [授权边界](../../versions/v0.10/development-handoff.md#本地准备与真实联调) 另行处理。
