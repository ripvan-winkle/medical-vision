# v0.33 开发自验

dev 与 origin/dev 的候选基线为 `4752e111d0cc567449d6ec1eaf80207a25543606`。[候选摘要](candidate.sha256) · [81 图与 19 条 PRD](DEV-COVERAGE.md) · [Lead 普通入口复验](LEAD-REPORT.md)

Dev 使用独立 PostgreSQL、普通应用工厂和 Ego Lite。测试沿用应用的真实会话、对象权限和正式检查 worker。外部生成调用 0 次。Lead 负责统一入口的普通数据库复验。

## P33-01

在本人 Run 同步一份总体备注，再输入未同步稿。独立数据库将该真实会话的有效期缩短到 16 秒。浏览器到期前读到 200 及对应期限，到期后持原会话请求身份接口得到 401。原账号重新登录后保留 Run、筛选查询及锚点，同标签内恢复未同步稿。完整刷新后读回服务器同步稿。证据为 `auth-expiry.json` 和 `auth-expired.png`。

另向隔离身份接口注入 503。复核内容退出画面，点击重试恢复原 URL 和未同步稿。证据为 `auth-native-and-503.json` 和 `auth-unavailable.png`。

样例 1 正式保存提交成功后，测试网关将回执替换为 503。页面进入保存结果未知并暂停新保存。查询原操作返回 200；再次保存相同正文返回 200，正式清单始终只有 v1。证据为 `save-receipt.log` 和样例 1 绑定文件。

## P33-02

切出再切回原生标签后录得 trusted 的 hidden、visible、focus 事件和身份接口 200。随后从第三标签退出 A 并真实登录 B，两个原标签均回到 B 的工作台。释放此前实际返回 200 的旧报告、草稿和正文应答，三条信号都已中止，旧内容无回显。B 请求 A 的 Run、原图、草稿、正文和报告，各返回 404。证据为 `auth-native-and-503.json` 和 `auth-two-accounts.json`。

## P33-03

从普通工作台逐张选图、确认正位、开始分析。五例均为本轮新跑的真实本地 CV，每个 Run 有五项 Evidence。模型为 `v0.15-five-label-cnn-v2`，预处理为 `grayscale-bilinear-224-div255-v1`，解释为 `local_rules`。每例进入复核并保存人工 v1，等待正式 Check 1 完成，明确选择同一 Check 后预览。浏览器定位中断时从原 Run 或已保存版本接续。

| 样例 | Run | 正式版本 v1 | 完成的 Check 1 | 实际导出 |
| --- | --- | --- | --- | --- |
| 1 · 00012188_000.png | `44e3d874-fafa-4623-a28e-b9cd4035bbd5` | `84573a5b-a94d-4bc3-9235-c10fe8074dca` | `9fbb080f-d9cd-40d9-9ffb-2edab61b367a` | `sample-1.pdf` 3 页、`sample-1.json` |
| 2 · 00000019_000.png | `f5f74aaa-8a76-452e-8b14-096596aefd44` | `666e10b1-67cc-4aec-a49e-71b07748e970` | `67ca4833-dae3-465b-b244-8e5d4397ea5b` | `sample-2.pdf` 3 页、`sample-2.json` |
| 3 · 00000073_000.png | `d377d33b-0121-4b04-9ec9-1369174b8c3b` | `e81f6f4c-e38c-4217-8249-cafbb041b762` | `a3f2d045-1c3d-4888-9d52-cec3d7a7a891` | `sample-3.pdf` 3 页、`sample-3.json` |
| 4 · 00000258_000.png | `370e8b3d-015f-48f3-8983-f9bcd95895b0` | `15dd360b-b155-436e-847a-546187ddf708` | `1ab75fe5-8a8b-401b-a15a-801ac8f637ad` | `sample-4.pdf` 3 页、`sample-4.json` |
| 5 · 00001075_000.png | `a1902c1b-94ec-4084-b64c-9e63b6911c4f` | `54be9ea5-f83f-4ad3-9e58-753ca39fca37` | `b4009327-1106-4122-9a1d-733926eab726` | `sample-5.pdf` 4 页、`sample-5.json` |

五份 JSON 由浏览器实际下载，五份 PDF 由 Chromium 打印渲染。逐例回到历史再打开同一 Check，核对 Run、正式版、Check、正文和来源摘要。16 页均为 A4 且有文字，样例 5 的第 36 段可定位。原生打印面板取消沿专项验收。

在打印媒体隐藏独立的 Ant Check portal。选择 Check、打开或切换报告及进入纸张预览都显式关闭下拉。390px 实点样例 1 和 5，并等动画结束后核对编号。样例 1 保持下拉展开时再打印，首页无浮层，仍为同一 v1、Check 1 和 3 页。样例 5 同版纸张仍为 4 页。证据为 `report-390.png`、`check-popup-final.json`、`sample-1-popup-open.pdf`、`sample-1-popup-regression-1.png` 和 `sample-5-paper-final.pdf`。

桌面身份实测截图为 1437×827，窄屏登录及报告截图为 390×844。390px 搜索样例 5 命中一条，回访时保留查询。报告正文宽和滚动宽均 318px，纸张内容均 316px。证据为 `login-390.png`、`layout-390.json` 和 `report-390.png`。

## P33-04

首次使用者实际场次为 0/3。Owner 可安排 1 位，另 2 位待安排。[主持步骤](USER-REVIEW.md#给首次使用者的一次任务)

## P33-05

[覆盖台账](DEV-COVERAGE.md) 按 81 图登记本轮实点 14、历史证据 56、既定取舍 6、后置 2、未测 3。19 条 PRD 登记本轮相关实点 14、历史证据 4、后置 1。实点按对应子动作计。胸片坐标、叠加、图例和侧别按 Owner 决定后置。新手表现、余图像素和移动真机仍待验。

执行 `npm run typecheck`、`npm run lint`、`npm test` 和 `npm run build`，290 项前端测试通过。构建仍有主 bundle 体积提示。本机证据及 `artifacts.sha256` 在 `storage/v33-acceptance/dev/`。回退使用基线前端构建，数据和 API 沿用原有契约。
