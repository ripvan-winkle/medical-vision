# Medical Vision 项目约定

- 本机的开发、启动和 Owner 验收入口统一为 `/Users/winkle/project/medical_ai/medical-vision` 的 `dev` 分支。开发、联调、演示和业务验收统一用 `bash scripts/local.sh up` 与 `status`；前端 15173、API 18181、现有业务库 15643 与影像目录配套，知识服务 56503。按版本复用，带写入破坏的自动化夹具临时启动、用毕停止。[本机启动](README.md#integrated-acceptance)
- `dev` 跟踪 `origin/dev`，用于开发、验收与归档。`main` 跟踪 `origin/main`，用于经 Owner 授权的生产发布。开发交付提交到 `dev`，快进推送到 `origin/dev`，并核对两端提交和主工作区状态。面向 Owner 的手册一律使用主目录和统一端口，临时地址只保留在隔离验证证据中。

- 项目通用交互约定见 [交互样式记录](docs/product/interaction-style-notes.md)。“返回 icon-btn”复用 `BackIconButton`，由使用处传入要返回的站内页面。

- 唯一需求标准是 [PRD](docs/PRD.md)，四页认可的视觉方向见 [原型](docs/prototype/key-pages.html)；其他图板仅供参考。
- `apps/web/` 为前端，`apps/api/` 为后端，`deployment/` 为隔离基础设施，`scripts/` 为探针和验证工具，`docs/` 保存计划、证据和 [任务状态](docs/TASKS.md)。
- Lead/Product 维护范围及验收，Dev/QA 执行获批包、记录验证与风险，交付后等待独立验收；不自动进入下一包。验收证据见 [任务记录](docs/TASKS.md)。
- 不复用旧项目身份、数据库和业务状态；旧项目经验与限制见 [准备说明](docs/architecture/current-preparation.md#imaging-经验转化为-vision-准入清单2026-11-13)。
- v0.51 起由管理员直接建号。admin 和 user 在本人研究记录上的业务权限相同，账号管理仅限 admin。每个环境独立用私有配置初始化两个部署账号。凭据、真实数据、发布和额外权限须依授权处理。
- 前端外壳、视觉变量、基础组件和页型以 `/Users/winkle/project/medical_ai/medical-llm/ui-contract/UI-SPEC.md` 及同目录 tokens、组件和基准图为准。锁定 `medical-ui-contract@0.1.0`（2026-11-14 草案，源提交 `ff958bfe44f717dfdd39699363118f9f5a45cb85`），[来源散列](docs/acceptance/ui-contract-0.1.0/source-sha256.txt) 随接入记录保存。新增页面从 `apps/web/src/ui-contract/` 复用外壳和基础组件，使用其设计变量。升级时同步记录规范差异、更新实现和截图。原型继续用于理解 Vision 业务内容与流程。

## 功能交付与完成标准

Owner 要求「开发一个功能」时，默认按以下流程推进同一个功能，包含本次功能的 Git 合并、生产部署和生产验收。Owner 明确要求仅开发、暂缓发布或暂停时，以该次指令为准。发布中需要新增生产权限、扩大变更范围或执行未获授权的破坏性操作时，单独处理该项授权。

1. **Dev 实现并自测。** 在 `dev` 的统一开发环境内，与 Dev 完成实现、联调和必要测试，提交验收候选及验证结果给 Lead。
2. **Lead 独立验收。** 在 `dev` 环境按功能验收条件复验，将结论、证据与未通过项同步给 Owner 和 Dev，并更新任务记录。验收失败回到 Dev 修复，再由 Lead 复验。
3. **归档并合并。** Lead 验收通过后，将验收过的变更提交到 Git 并推送 `origin/dev`，核对提交、范围和工作区，再将本次验收通过的范围合并到 `main` 并推送 `origin/main`。核对待部署构件与 `main` 上的目标提交一致。
4. **部署并在生产验收。** 按项目发布流程部署目标构件。Lead 在生产环境确认实际运行版本，并通过真实用户入口验证本功能的验收条件，记录结果和证据。失败或回退后回到相应阶段处理并复验。

**只有生产验收通过，才标记「开发完成」。** 中间节点分别使用「Dev 自测通过」「Lead 验收通过」「已合并 main」「已部署，待生产验收」。因访问权限、依赖或验收失败阻塞时，记录已完成阶段、卡点和恢复条件。Dev 自测、合并和服务就绪检查各有独立作用，生产验收仍需验证实际功能。生产发布遵守 Owner 的授权范围，同一发布已获授权时无需重复确认。
