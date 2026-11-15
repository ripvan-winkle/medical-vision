# v0.6 候选与精确待提交范围

2026-11-16。v0.6 技术候选归档范围共 **52 条路径**，包括产品/迁移 18、测试 12、v0.6 文档/证据 22。实际浏览器、桌面和窄屏、基础键盘发布复验及 Owner 最终视觉仍待完成。整版放行另行记录。

## 锁定依据

- 归档前基线为 Git 提交 `5239a487759f8b99dd398c028a3f014dfb3f08d1`。以下产品、迁移和测试共 30 个文件逐一匹配 [最终技术验收清单](lead-candidate-sha256.txt)。该清单 SHA-256 为 `399f4b169b43da92d0141bc62387c061a3cdad13b546d04aebf72b4484d8b041`。
- 最终技术构建为 `assets/index-DZn5KaEE.js`，SHA-256 `22c047e20826603dde03d5e27c7f07f73834c70b361ba32ec0204fa101de3ef7`。取自 D 复核的存档散列，当前未重新构建或运行浏览器。B/C 的散列、执行结果按原取证时点保留。 [构建散列](lead-build-sha256.txt) · [D 复核](REPORT.md)

## 产品与迁移

```text
apps/api/migrations/005_review_revisions.sql
apps/api/migrations/006_revision_check_execution.sql
apps/api/src/medical_vision_api/cursors.py
apps/api/src/medical_vision_api/image_routes.py
apps/api/src/medical_vision_api/main.py
apps/api/src/medical_vision_api/manage.py
apps/api/src/medical_vision_api/review_drafts.py
apps/api/src/medical_vision_api/revision_checks.py
apps/api/src/medical_vision_api/revision_history.py
apps/api/src/medical_vision_api/revision_schema.py
apps/api/src/medical_vision_api/revisions.py
apps/web/src/ConnectedReview.tsx
apps/web/src/DraftMemory.tsx
apps/web/src/FormalSave.tsx
apps/web/src/Images.tsx
apps/web/src/RevisionCheck.tsx
apps/web/src/RevisionHistory.tsx
apps/web/src/pages.tsx
```

## 自动化测试

```text
apps/api/tests/test_revision_check_shutdown.py
apps/api/tests/test_revision_checks_integration.py
apps/api/tests/test_revision_draft_bridge_integration.py
apps/api/tests/test_revision_history_integration.py
apps/api/tests/test_revision_migration_integration.py
apps/api/tests/test_revision_save_integration.py
apps/api/tests/test_v04_recovery_integration.py
apps/web/src/ConnectedReview.test.tsx
apps/web/src/FormalSave.test.tsx
apps/web/src/Images.test.tsx
apps/web/src/RevisionCheck.test.tsx
apps/web/src/RevisionHistory.test.tsx
```

## v0.6 文档与证据

```text
docs/acceptance/v0.6-b/REPORT.md
docs/acceptance/v0.6-b/backend-candidate-sha256.txt
docs/acceptance/v0.6-b/ui-candidate-sha256.txt
docs/acceptance/v0.6-c/DEV-REPORT.md
docs/acceptance/v0.6-c/DEV-REVIEW-FIX.md
docs/acceptance/v0.6-c/REPORT.md
docs/acceptance/v0.6-c/dev-candidate-sha256.txt
docs/acceptance/v0.6-c/dev-review-fix-sha256.txt
docs/acceptance/v0.6-c/lead-build-sha256.txt
docs/acceptance/v0.6-c/lead-candidate-sha256.txt
docs/acceptance/v0.6-c/lead-live-api.json
docs/acceptance/v0.6-d/BROWSER-PLAN.md
docs/acceptance/v0.6-d/DEV-REPORT.md
docs/acceptance/v0.6-d/REPORT.md
docs/acceptance/v0.6-d/REVIEW-SCOPE.md
docs/acceptance/v0.6-d/candidate-sha256.txt
docs/acceptance/v0.6-d/lead-build-sha256.txt
docs/acceptance/v0.6-d/lead-candidate-sha256.txt
docs/acceptance/v0.6-d/lead-live-api.json
docs/versions/v0.6-a-contract.md
docs/versions/v0.6-plan.md
docs/versions/v0.6-retrospective.md
```

## 独立保留的未提交分组

**v0.5 证据**按工作区原 43 路径清单 `docs/acceptance/v0.5-c/REVIEW-SCOPE.md` 保存，其中 `docs/TASKS.md` 是下述共享文件，其余 42 条独立于本范围。以下 6 条纯对照后续记录也是独立范围。

```text
docs/acceptance/v0.5-c/isolated-world-control/REPORT.md
docs/acceptance/v0.5-c/isolated-world-control/coverage.md
docs/acceptance/v0.5-c/isolated-world-control/index.html
docs/acceptance/v0.5-c/isolated-world-control/isolated.js
docs/acceptance/v0.5-c/isolated-world-control/main.js
docs/acceptance/v0.5-c/isolated-world-control/result.json
```

**共享任务账** `docs/TASKS.md` 同时含 v0.5 历史诊断及 v0.6 当前状态。本轮拟提交范围排除整文件。若放行时选择同步状态，先在评审中确认 v0.6 段落的精确改动，并单独暂存对应片段。保留其余原工作区内容。

**其它并行文件**分组如下。

```text
AGENTS.md
docs/README.md
docs/architecture/current-preparation.md
docs/project-experience.md
docs/versions/mvp-delivery-plan.md
```

**v0.7 需求草稿** `docs/versions/v0.7-plan.md` 另行评审。

## 脱敏和校验

- 核查本组文档、相关诊断和纯对照共 69 个文件。结构及文本检查未发现凭据实值、会话令牌、证据正文或可还原业务 UUID。实际 HTTP 回执只保存合成请求的状态和布尔结果。候选测试中的账号与正文均用于合成夹具。30 个产品、迁移和测试文件的散列逐项匹配。
- 归档前核查涉及 107 条工作区路径。52 条为 v0.6 候选，55 条归入独立证据、共享任务账、其它并行文件及 v0.7 草稿。v0.6 链接目标都可由基线加本清单取得。
- 归档以此清单逐路径核对工作区和暂存差异。后续若修改候选代码，重新锁散列并复验受影响范围。
