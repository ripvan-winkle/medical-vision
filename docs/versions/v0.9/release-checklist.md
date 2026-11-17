# Medical Vision v0.9 收口检查

状态：v0.9 助手代验完成。知识抽屉修复已复验，发布候选基于 `c242355`，在独立工作区归档。已有证据入口见 [Lead 复核](../../acceptance/v0.9/LEAD-REPORT.md) 及 [本机验收](../../acceptance/v0.9/LOCAL-ACCEPTANCE.md)。

## 追加关闭复核

- Ego 原生元素点击四轮均关闭，事件实际命中关闭按钮。使用 Chrome 可信鼠标事件从按钮当时的几何中心点击，1440px 的一次进场中失败。点击时按钮已移动，事件到达抽屉容器。两种视口的稳定关闭共四次均成功。证据留在候选私有目录的 `lead-close-native.json` 和 `lead-close-cdp.json`。
- Dev 在 `KnowledgeDrawer.tsx` 只关闭知识抽屉的面板位移动画，保留按钮、焦点、遮罩和读取契约。隔离 Vite 已重启并核对实际送达模块包含新配置。Dev 用可信鼠标在 1440px 和 390px 对心影增大及积液完成快速和稳定关闭 8/8 次，关闭后可打开下一项。Lead 在 1437px 实际窗口核对五项关闭，在 390px 核对心影增大及积液的快速关闭，全部命中关闭按钮并生效。
- 追加独立 Ego 复验在 1440px 与 390px 各覆盖全部五项，原文出现后立即单击关闭，10/10 次在 2 秒内关闭且下一项可打开。
- 本次前端全量回归 205 项通过，Dev 定向知识测试和构建通过。复用既存 Run，资料、后端和其它抽屉沿用候选现有实现。

## 拟纳入的代码

| 范围 | 从隔离候选取用的精确路径 |
| --- | --- |
| API | `apps/api/src/medical_vision_api/main.py`、`research.py`、`ordinary.py`、`knowledge.py`、`knowledge_catalog.json`（同目录） |
| API 测试 | `apps/api/tests/test_v09_knowledge.py` |
| Web | `apps/web/src/Research.tsx`、`KnowledgeDrawer.tsx`、`KnowledgeDrawer.test.tsx`（同目录） |
| 本机隔离验收配置 | `apps/web/vite.v09-isolated.config.ts` |

单独以基线和隔离候选的实际文件做差异核对。主工作区的 `research.py` 含生产容量控制，候选的同名文件含本地确定性说明，两份都应保留原路径和对应修改，提交 v0.9 时取隔离候选版本。主工作区的 `cv_adapter.py`、`007_external_permits.sql`、`production*.py`、生产测试、`deployment/production/`、`docs/deployment/` 及根目录 `.dockerignore` 属并行生产部署范围。准备提交采用隔离候选并按表列明文件，分别核对工作树与提交文件列表。

验收工具 `scripts/acceptance/v09/check-knowledge-faults.py`、候选 README 附录和候选中的早期本机指引含当前机器路径及试配状态，仅作为本机证明材料。发布文档若引用这些材料，应说明它们的本机范围。已存 Run、样例图、权重、口令、会话、数据库卷及原始运行证据留在本机私有目录。

## 拟纳入的文档

- v0.9 的 [开发任务](development-handoff.md)、[复盘](../v0.9-retrospective.md)、[Lead 复核](../../acceptance/v0.9/LEAD-REPORT.md) 和 [本机验收](../../acceptance/v0.9/LOCAL-ACCEPTANCE.md)。Dev 阶段证据应归档到对应目录，保留历史标记。对远端读者使用相对链接或明确的本机证据说明。
- [v0.10 规划](../v0.10-plan.md)、PRD、任务状态与文档索引。若随本次推送这些入口，则连同它们引用的交付总计划、完整路线、81 图矩阵和九份短计划一起归档，避免悬空链接。后续版本仍标为规划。

## 提交前核对

1. 冻结追加 Ego 复核的实际结果、候选文件范围与源记录，逐项同步到 Lead 报告。状态写为助手代验，用户免于再次操作。未测项逐条列明。
2. 核对代码只包含表列路径，文档的来源、状态和链接能独立读懂。现有测试基线为前端 205 项、后端 106 通过／89 跳过。修订文案验证沿用已存 Evidence 回放，历史报告使用合成快照比对。
3. 仅在隔离候选封包。提交前核对暂存文件及差异，检查文件、凭据和真实数据范围。追加复核通过后再核对远端分支当前指向、快进关系及实际推送结果，并复核主工作区原有在途改动。
