# v0.10 合成联调接入：Dev 离线交接

候选目录 `/private/tmp/medical-vision-v10-candidate`，基线 `710c67f`。本次未请求真实百炼或真实 CV，未更改主工作区生产包、首笔真实响应或其 Lead 报告，未提交或推送。首笔原响应 SHA-256 为 `460a04e4fff006433fd29253149d4cb61847c663f46f8ac46007792327b3a3cd`，受控导入先校验文件散列、原响应散列、权限、返回结构、引用和目标合成 Evidence。新库中该记录标为 `real_first_import`，不是新请求。

- 普通应用只挂载拥有者限定的 GET，未装配发送路由。显式联调独立工厂仅接受回环 15568 数据库及明确启用标志，真实发送前以固定白名单检查实际序列化的请求。A01 无论新库记录状态如何均禁止重发；A04/A07/A10/A13 在发送前按数据库唯一 case 持久化领取，超时、失败、重复操作不自动再发。
- 五个用例分别有独立合成账号与 Run；当前 15568 库有五个绑定，仅 A01 已只读导入，其他四项尚无尝试。页面展示来自本地 Evidence 的分数、未校准和非诊断提示，已保存解释单独标注来源；语料快照包含实际片段、出处、定位、版次和许可链接，不覆盖原有 30 格语料。
- `scripts/acceptance/v10/run_bailian_offline.sh`：隔离 15566、随机标记、MockTransport；27 项通过（仅有 Starlette/httpx 弃用提示）。覆盖四个待测焦点各自完整编码内容、拥有者、并发领取、超时及 429 后不重发和原文快照；另有 A01 禁发及范围/引用测试。默认台账写入 `/private/tmp`，不再覆盖先前报告。
- `npm run typecheck`、全量前端 19 个测试文件 / 216 项、构建、定向 ESLint、Ruff、`git diff --check` 通过（构建提示现有 JS chunk 大于 500 kB）。新增测试涵盖 Run 和会话切换、旧响应迟到、显式发送、只读恢复、普通无绑定卡片隐藏及读取失败不重复展示 Evidence。
- 15569 隔离浏览器站：E2 正常替身发送、刷新保留及 K2 较长原文/来源/许可展示；E3 故障站返回 429，显示明确失败且无重复发送按钮。API 检查匿名、跨账号拒绝、自定义载荷拒绝、只读 GET、A01 禁发。390px 视口在侧栏动画稳定后内容宽 390、无页面横向溢出；检查了故障面板截图 `/private/tmp/vision-v10-narrow-panel.png`。桌面普通站与故障站均使用本地 `MockTransport`。
- `verify_first_import.py` 在禁止外部 HTTP 的 TestClient 中确认五个合成绑定、A01 只读展示、普通应用 POST 不可用、调用前后台账一致。

## 当前可复验配置

现存 15568 容器 `medicalvision-v10-synthetic-five-pg` 与 15569 容器 `medicalvision-v10-synthetic-browser-pg` 分开；私有凭据分别保存在各自 `storage/v10-synthetic-*/accounts.json`（0600），请勿贴入报告。容器、目录已存在时准备脚本拒绝覆盖。浏览器站目前本地监听：普通 15234/18234，故障 15235/18235。15569 才可运行 `start_synthetic_browser.sh mock|fault`；工厂拒绝其他库，替身服务禁用外部同步 HTTP 和 CV。两个 Vite 配置分别为 `vite.v10-browser-mock.config.ts`、`vite.v10-browser-fault.config.ts`。

仅 Lead 审核后可设置自己的 `VISION_V10_BAILIAN_BASE_URL` 与 `VISION_V10_BAILIAN_KEY_FILE`，运行 `scripts/acceptance/v10/start_synthetic_operator.sh`；它只启动 18236，不会自行发送。另在 `apps/web` 运行 `npx vite --config vite.v10-synthetic-operator.config.ts`（15236）。实际请求须由 Lead 用对应合成账号显式操作。服务端不接受浏览器自定义正文。启动脚本不会提供或改写真实 endpoint/key。

## 限制

真实 A04/A07/A10/A13 尚未执行；JSON 与编号合格不能代替 Lead 的逐句材料支持审阅。未知结果、等待和失败有不同显示，但本次浏览器只触发了提供方失败，未知和等待尚未独立浏览器复验；排版仅抽查桌面及 390px，并非全尺寸或辅助技术验收。新试验路由的并发、超时与 429 已通过替身回归，进程中断后的独立进程恢复尚未单独实测，仍需 Lead 独立复核。旧脚本曾意外重写一次脱敏离线台账，已及时报告 Lead；当时该文件与隔离补丁副本字节一致，不能据此证明更早状态。原真实首笔报告与响应未被覆盖。
