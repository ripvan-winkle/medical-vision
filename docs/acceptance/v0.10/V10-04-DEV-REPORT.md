# V10-04 阶段 A 累积回归：Dev 记录

2026-11-18，候选 `/private/tmp/medical-vision-v10-candidate`，基线 `710c67f`。未提交、未推送；V10-04 为本地合成回归，不代表生产或真实模型验收。Lead 的独立结果另见主工作区 `docs/acceptance/v0.10/V10-04-LEAD-REPORT.md`。

## 同候选回归

| 范围 | 实际结果及边界 |
| --- | --- |
| 普通入口 | 从同一候选使用 `medical_vision_api.ordinary:create_ordinary_app`，无验收故障工厂、无合成 CV 开关；API 18214，前端 15214，独立合成 PG 15556。四个验收相关环境开关逐项拒绝的新增测试通过。现有合成 Run 成功读回，原有合成机器原稿和新增本地替身均标明来源；没有运行真实 CV。 |
| 样例和上传 | 用明确标记的纯色合成样例清单，浏览器选择、预览、勾选确认；普通 API 生成记录，浏览器从记录列表读回图片及“待分析”，未运行。PNG/JPEG 也在浏览器选择、预览、勾选确认，再通过普通 API 确认建档，各为 200；坏文件提示“图片损坏或超过像素限制”。浏览器没有点击“开始分析”，故不能将 API 建档写成浏览器完整开始分析链。无真实图片和真实样例运行。 |
| 五项 E/K/原文与 30 格 | 普通站浏览器展示五项 E 与五个 K；逐个打开抽屉核对本次冻结 catalog 的概念、短片段和 URL，5/5 一致（未重新访问外站）。本次重跑 V10-01 与 V10-02 各 30 格机器断言、坏语料回归通过；人工语义结论沿用 Lead 的 V10-02 独立审阅，本次机器脚本仍将 `human_review` 标为 pending，不伪称本次重新人工签核。 |
| 草稿与正式版本 | 用隔离合成 Run 的真实浏览器填备注、显式同步、刷新后恢复；保存正式 v1，在历史页读回。开始误等自动同步超时，检查后按页面要求点击“同步草稿”成功；不是自动同步通过。 |
| 所选 Check / 固定报告 / JSON | 浏览器在 v1 报告选择已完成 Check 的尝试 1，显示固定报告并实际下载 JSON；UI JSON 与下载文件完全一致，五项齐全，绑定尝试 ID 与 Check ID 相同。下载文件 `storage/v10/v10-04-report.json`（仅合成），SHA-256 `1ccdc886458ea9c54b3fc6561548617bb1e4f2873c0d05cc98b52ea6d7f8ccbf`。之后通过普通 API 同步不同的新草稿，重读所选快照与修改前完全相等，报告仍为旧备注。没有进行实际打印或 PDF 输出。 |
| 旧快照 | 独立合成 PG 15557，使用 `c242355` 原始代码生成并保存合成报告，再由当前候选读回；完整快照相等，包括原稿、正式内容及排队 Check，证据 `storage/v10/evidence/legacy-replay-result.json`。这是升级前合成回放，不等于读取实际旧业务库。 |
| 权限与恢复 | 普通 API 对 Run、替身解释、草稿、历史及固定快照分别检查：匿名 401×5、本人 200×5、另一测试账号 404×5，见 [状态记录](v10-04-permissions.json)。另在既有验收专用工厂重跑无匹配、知识失败、解释失败及恢复；Evidence 保留且 Run/CV 尝试/正式版本计数不增。故障注入只在 18204 验收工厂，普通入口 18214 不接入。 |

## 自动检查

- 后端 `PYTHONPATH=apps/api/src …/python -m pytest apps/api/tests -q`：117 passed、89 skipped；跳过数据库集成项未计通过，1 条 Starlette/httpx 弃用警告。新增四项测试验证普通工厂拒绝验收开关。
- 前端 `npm test -- --run`：18 文件、210 项通过；`npm run lint`、`npm run build` 通过，构建有既有大包提示。受影响后端和验收脚本 ruff 通过。
- V10-03 最终候选的跨号/迟到响应和桌面、390px 浏览器独立验证以 主工作区 `docs/acceptance/v0.10/V10-03-LEAD-REPORT.md` 为准；本次没有把那部分重复声称为新的独立 Lead 测试。

## 留给 Lead 的站点

- 普通入口 `http://127.0.0.1:15214`，普通 API `127.0.0.1:18214`；原 V10-03 故障站 `http://127.0.0.1:15204` / API 18204 保留。两者均使用隔离合成 PG 15556。旧快照回放另用隔离 PG 15557。
- 私有账号及两个合成 Run ID：`/private/tmp/medical-vision-v10-candidate/storage/v10/accounts.json`（0600）；合成输入位于 `storage/v10/fixtures/`。账号 A 的 `runs[0]` 已有合成正式 v1、所选 Check、已下载报告，以及后续不同的新草稿。站内其他合成图片记录处于未运行状态。
- 普通站的测试样例 `storage/v10/fixtures/sample-manifest.json` 只有首张纯色合成文件可选，其余不可用。普通模式限制 CV 仅使用固定获准真实样例；此合成样例不符合该名单，不应启动推理。未把这些测试样例或账号当作真实生产数据。
- 恢复/无匹配测试使用原故障站，切换 `storage/v10/fault.json` 的 `normal`、`no_match`、`read_failed`、`explanation_failure` 或 `delay`；试毕恢复 `normal`。机器脚本 `scripts/acceptance/v10/verify_station.py` 与 `verify_faults.py` 仅对专用站/数据库执行。

## 尚未覆盖

未运行真实 CV、真实影像、真实提供方或外部模型；没有真实旧业务库迁移/回看、真实打印、真机和跨浏览器验证。普通 API 在本次回归复用的合成 PG 中，尚未完成真实获准样例的重新推理或生产部署。V10-04 独立结论由 Lead 作出；不进入 v0.11。
