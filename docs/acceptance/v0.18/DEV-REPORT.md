> 归档说明：以下为主工作区混合候选的原始 Dev 证据，不代表隔离发布候选散列或最终 Lead 验收。隔离归属见 RELEASE-EXTRACTION.md，隔离散列另见 release-candidate.sha256。

# v0.18 Dev 交付 · 读懂五张样例

2026-11-19。候选位于主目录 `/Users/winkle/project/medical_ai/medical-vision` 的本地 `dev`，基线为 `8977a8b`，保留原有 UI 和生产在途改动。v0.18 的文件快照见 [候选散列](candidate.sha256)。由 Lead 独立复验。[执行单](../../versions/v0.18/development-handoff.md)

| 任务 | 交付内容 |
| --- | --- |
| V18-01 | 样例资料按登记原图和副本散列绑定。从来源弹窗、确认页和本次 Run 读取同一份版本化资料。包含 NIH 条目、原始标签、中文释义、模型拆分关系、问题及对照操作。[来源审核](SAMPLE-SOURCES.md) |
| V18-02 | 五项各有模型读数、概念和本例原标注对照。通用读数方法说明同模型同标签的分数方向及使用边界。完整原值保留在依据抽屉。本版无经过核准的同标签参考分布。 |
| V18-03 | 五项本地原稿使用完全相同的固定文字时集中显示一次，每项保留四位分数与依据动作。可从读数聚焦到该证据编号的提问。现有知识读取失败支持重试，保留已取得的分数和原标注。 |

| 验收组 | Dev 自测证据 |
| --- | --- |
| A01 | 5/5 已核对官方 CSV、普通站登记副本实际散列及模型对应拆分。样例 1、5 的未匹配结论限已核拆分文件名。 |
| A02 | 5/5 普通态从选图确认到结束，五次均为实际本机 CV 且五阶段成功。[五例运行](REAL-SAMPLE-RESULTS.md)列出 Run。 |
| A03 | 25/25 同项比对实际接口分数、页面四位、标签、概念与原稿字段。最终候选逐项打开 25 个依据抽屉并读回完整原值。五例的五项原稿共同说明各显示一次。 |
| A04 | 实际点击样例 1 气胸的原标注对照、完整原值和追问入口。原条目为胸膜增厚，超出当前五项。页面显示 0.6576，原值为 0.6576030254364014。 |
| A05 | 隔离测试核对零分、缺项、原资料未标和知识读取失败。验证失败提示与重试仍可用，正常数值保持显示。与真实五例分开计数。 |
| A06 | 同一个旧 v0.17 Run 重新打开后仍正确读取五项 Evidence 和五份原稿。留存改动前后首屏、实际点击及 390px 截图。390px 下页面和各行均无水平溢出，原标注抽屉完整位于视口内。当前普通样例库无该测试账号的既有正式版本，正式历史与固定报告由现有前端夹具回归覆盖。 |

[逐项原值和页面证据](REAL-SAMPLE-RESULTS.md)。截图和完整采集 JSON 在本机 `storage/v17-samples/v18-evidence/`，包含 `before-result.png`、`after-existing-run.png`、`sample-1-click-path.json`、`sample-1-390-comparison.png`、`mobile-history.json` 、`final-result.png`、`final-originals.json` 与 `sample-1.json` 至 `sample-5.json`。

- 主目录普通站在 15173，API 在 18181。两者已按 [README](../../../README.md#integrated-acceptance) 从主目录启动。前端此前提供了缓存的旧模块，重启后核实服务的源码与候选一致。
- `npm run build`、`npm run lint`、`npm test` 均通过（244 项前端测试）。构建提示现有打包块大于 500 kB。
- `PYTHONPATH=apps/api/src storage/envs/api/bin/python -m pytest apps/api/tests -q` 为 150 项通过、178 项跳过。该命令未设集成库的专用测试变量，真实样例走普通站独立验证。触及的后端模块 Ruff 检查和 `git diff --check` 通过。
- 兼容与回退方面，新增的是可选的 API 展示资料。没有数据库迁移，也没有改写已保存的 Run、原稿或报告。回退该包源码并按 README 重启两项服务即可，保留已有研究记录。
