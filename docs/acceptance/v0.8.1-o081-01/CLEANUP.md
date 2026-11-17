# P34 / O081-01 一次性环境清理记录

## Owner 最终收尾（2026-11-17）

**清理已完成。** 本 Owner 对话保留用户对仅本项目一次性测试卷、随机凭据及临时账号并验收后清理的直接答复：“允许，完成后清理”。Lead 因其审批上下文缺少直接授权被拒绝删除后停止重试，Owner 在此授权上下文核验精确归属后完成删除。

- 删除前再次确认容器已停止、该匿名卷只挂载给 `medicalvision-v081-p34-pg`。
- 已删除该容器及卷 `fec0bd61ccbc240d012de458e4d96d5bd077a7f8e66cdadba6665b546e7e8200`；随后精确查询均不存在。合成账号、会话、草稿及记录随一次性库清除。
- 已删除 `storage/local/v081-p34`、`/tmp/vision-p34-lead.i1LQEJ`、`/tmp/vision-o081-lead.OgN7Ah` 及两个指向它们的临时指针；临时凭据与合成输入清除。
- 15176、18276、15476 均无监听。B 中验站容器 `426d67eae6fc` 仍为 healthy，未操作其他库卷及浏览器。
- 归档报告、截图、PDF/JSON 和散列记录保留。无推送、上线或新功能。

## Lead 停站过程（以下为永久删除之前的历史记录）

2026-11-17。Owner 已对 `2ca420f` 限定签收。本轮停站完成，永久清除待用户直接授权。 [Owner 复验](OWNER-REPORT.md)

| 项目 | 已执行与验证 |
| --- | --- |
| 前端代理 | 核对 `15176` 对应 PID `19146` 和 `storage/local/v081-p34/proxy.mjs`，发送 SIGTERM。端口无监听。 |
| API | 核对 `18276` 对应 PID `4337` 和合成验收工厂 `fixture_app:create_fixture`，发送 SIGTERM。端口无监听。 |
| PostgreSQL | 停止 `medicalvision-v081-p34-pg`（`aabb150db22e`）。容器状态 `exited`，退出码 0，`15476` 无监听。 |
| 一次性卷 | 仅挂载到上述容器的 `/var/lib/postgresql/data`。卷 `fec0bd61ccbc240d012de458e4d96d5bd077a7f8e66cdadba6665b546e7e8200` 仍存在，合成记录、账号、会话与草稿仍保留在停用的库中。 |
| 本地临时文件 | `storage/local/v081-p34` 与本包的 `/tmp/vision-p34-lead.i1LQEJ`、`/tmp/vision-o081-lead.OgN7Ah` 及对应指针仍保留。一次性凭据及合成输入所在运行目录未删除。 |
| B 中验站 | PostgreSQL 容器 `426d67eae6fc` 继续运行，原卷 `medicalvision-v081-b-owner-review-data` 保留。 |

自动审批拒绝了永久删除，理由是现有可信消息未提供用户对这次不可逆删除的直接授权。隔离站已不可访问。待直接授权后，可删除上述已停止的容器、独占卷及本包临时文件。此时才完成库内会话与合成草稿的清除。

P34、O081-01 及 Owner 整版验收的原证据散列均校验通过。浏览器、其他站点及业务卷未操作。本记录留在本地，未提交或推送。
