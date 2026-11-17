# V10-03 Dev 自测与独立验收站

2026-11-18。候选 `/private/tmp/medical-vision-v10-candidate`，基线 `710c67f`；本报告是 Dev 自测，等待 Lead 独立验收。改动未提交、未推送；V10-04 尚未开始。

## 变更范围

- 研究结果的解释页新增只读“本地替身解释”，明确声明用于本地流程验证，不改写保存的机器原稿或报告。每项分开显示当前 Run 的 E 证据与通用 K；原始值仍可由现有证据抽屉查看。
- 新增所有者范围 GET `/api/research-runs/{run_id}/v10-local-explanation`，只读取当前 Run 的已存 Evidence 和本地检索，使用 V10-02 确定性替身与校验，不创建 Run、不运行 CV、不写草稿或版本。等待、无匹配、知识读取失败和解释读取失败分别可见；失败时原 Evidence 保留，显式重试有同步防重。
- K 原文走新增的所有者范围 `v10-local-knowledge`，要求与当前读取的 catalog 摘要一致，版本不符返回 409；既有 v0.9 E 原文入口仍保留。抽屉继续使用 v0.9 的无面板位移动画，保留 mask、焦点和关闭行为。Run、账号或请求代次变化时旧响应被中止且不显示。
- 验收专用工厂 `scripts/acceptance/v10/serve_app.py` 仅接受本机独立 PG 15556，并从隔离文件控制合成故障；普通入口不接入该故障控制。不得用此验收工厂当生产服务。

## 已测与边界

- **Ego Lite + 合成 Run**：1440×900、390×844 下可看到替身和 E/K，页面无横向溢出；肺不张 K1 和心影增大 K2 原文打开后，可信鼠标在内容出现即点击关闭，4/4 实际命中关闭并隐藏，能打开下一项。最终版本证据 [布局记录](v10-03-browser-layout.json)。
- 浏览器故障演示：E2 无匹配时保留 Evidence 且不显示 K2；读取失败时有重试；解释失败时 Evidence 仍可读。延迟期间快速双击重试仅发出一次请求，恢复后 K2 重现。上述异常与切号浏览器检查发生在添加 K 原文摘要绑定前；最终版本的异常状态另由组件测试及隔离 API 测试覆盖，未重新逐项在浏览器复测。
- 浏览器切号：A 的本地解释等待时另一标签退出并登录 B；等待超过旧响应延迟后，A 的解释和 Evidence 均未显示。切图：等待时转到另一合成 Run，显示目标 Run 的替身。组件测试另模拟忽略中止信号的迟到成功响应，分别覆盖 Run 和账号切换；浏览器切图使用页面导航，不等同 SPA 迟到成功模拟。
- 合成 PostgreSQL 实测：所有者 200、另一用户 404；5 项原文版本匹配 200、错误摘要 409；重复读取前后 Run 4、CV 阶段尝试 4、正式版本 0 均不变，见 [API 记录](station-api-check.json)。合成故障下无匹配、读取失败、解释 503、恢复命中及计数不变见 [故障记录](station-fault-check.json)。计数反映隔离数据库，不是网络抓包。
- 前端 18 文件 / 210 测试通过，lint 与 build 通过（Vite 大包提示）；后端 113 通过 / 89 跳过，ruff 与针对路由 mypy 通过，1 条 Starlette/httpx 弃用警告。未验证真实影像、真实 CV、外部模型、跨浏览器或 v0.10 正式保存/历史/报告完整链；上述应留给后续授权和 V10-04。

## 留给 Lead 的本机站点

- 前端：`http://127.0.0.1:15204`；API `127.0.0.1:18204`；专用合成 PG `127.0.0.1:15556`。容器 `medicalvision-v10-localtest-pg`。这些服务保持运行，未占用 v0.9 的 15194/18194/15494。
- 私有测试账号及两个合成 Run ID 保存在 `/private/tmp/medical-vision-v10-candidate/storage/v10/accounts.json`（权限 0600），数据库 secret 在同目录 `db.env`；不复制凭据到报告、聊天或 Git。使用账号 A 查看自己两个 Run；账号 B 用于跨号拒绝。
- 登录后访问 `/runs/<accounts.json 的 runs[0]>`。查看“本地替身解释”、E 原值和 K 原文；刷新应保留当前 Run。切换 `runs[1]` 可验切图。该站只含合成输入；不要从本入口启动真实模型。
- 故障控制文件 `/private/tmp/medical-vision-v10-candidate/storage/v10/fault.json`：`{"mode":"no_match"}`、`{"mode":"read_failed"}`、`{"mode":"explanation_failure"}`、`{"mode":"delay"}`；改后刷新页面，检查对应状态与证据。恢复写 `{"mode":"normal"}` 后点击“重试本地解释”。`delay` 每项最多等待约 1 秒，用于观察等待和防重；仅此验收工厂读取该文件。
- 可执行 `PYTHONPATH=apps/api/src …/python scripts/acceptance/v10/verify_station.py` 与 `verify_faults.py`（候选根目录、专用站运行时），后者结束会恢复 normal。重启站点需沿用本候选及同一私有环境，切勿把故障工厂接到其他数据库。

现存替身为本地确定性模板，不是外部模型答复；V10-02 的 30 格人工语义结论依独立复核结果，不由本报告代签。
