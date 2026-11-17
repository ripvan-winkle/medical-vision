# v0.11 Dev 阶段记录

候选 `/private/tmp/medical-vision-v11-candidate`，基线 `84bd1e5`，分支 `codex/v0.11-evidence-followups`。保留 Lead 原有未提交文档；未提交、未推送，未调用真实 CV 或外部模型。`apps/web/node_modules` 是指向主工作区依赖的本地符号链接，不应提交。

已实现独立的本地规则、持久化表、账号/Run/机器原稿或正式版本正文身份、显式发送、失败保留/重试/删除和操作标识。诊断/治疗问题明确答复证据边界，问题不进入外部服务。Dev 隔离 PostgreSQL 测试 6 项通过。早期前端全量为 219 项，后续新增了版本恢复和回执丢失两项，Lead 最终全量复跑 221 项通过。

Ego 使用 15582 专用测试库、15254/18254 本地站，桌面三轮、v1 失败后显式重试和刷新恢复通过。390px 页面无横向溢出。等待专项先出现 Ego 沙箱启动失败，经单次提权启动后看到了等待提示及禁用发送。等待 E3 结果超时后，数据库显示该轮次为 `failed:identity_changed`，该所有者仍有有效会话。原 session token 是否撤销或正文身份是否变化尚未判明。Dev 暂停本次试验并交给 Lead。交接时故障模式为 delay，最终复验后已恢复正常。

Lead 随后完成前后端复跑、实际服务进程中断恢复和跨 Run 迟到响应专项，12 格结论见 [最终验收报告](../../acceptance/v0.11/LEAD-REPORT.md)。

## Lead 复核与静态检查补充

Lead 反馈，已用独立 HTTP 客户端观察到等待转成功，并在同一站点用 Ego 完成三轮等待及恢复、版本切换与刷新、切图和跨账号 404。此前 `identity_changed` 的原因仍未唯一确定；同源窗口共享 Cookie 可能导致旧 token 被撤销，上述历史记录保留，不以推测替代定位。

根据 Lead 的本轮指令，仅移除 `Followups.test.tsx` 未使用的 `waitFor` 导入；`apps/web` 下 `npm run lint` 和 `npm run build` 均通过。构建保留 Vite 大于 500 kB 的 chunk 提示。本轮未操作站点账号、未重复等待场景，也未自行判定整包验收通过。
