# Medical Vision 项目约定

- 唯一需求标准是 [PRD](docs/PRD.md)，四页认可的视觉方向见 [原型](docs/prototype/key-pages.html)；其他图板仅供参考。
- `apps/web/` 为前端，`apps/serve/` 为后端，`infra/` 为隔离基础设施，`scripts/` 和 `tests/` 为验证工具，`docs/` 保存计划、证据和 [任务状态](docs/TASKS.md)。
- Lead/Product 维护范围及验收，Dev/QA 执行获批包、记录验证与风险，交付后等待独立验收；不自动进入下一包。验收证据见 [任务记录](docs/TASKS.md)。
- 不复用旧项目身份、数据库和业务状态；旧项目经验与限制见 [准备说明](docs/current-preparation.md#imaging-经验转化为-vision-准入清单2026-11-13)。
- 独立登录/会话属于 v0.1-B；受邀开通、admin/user 与用户列表属于 v0.1-C，均为 MVP。凭据、真实数据、发布和额外权限须依授权处理。
