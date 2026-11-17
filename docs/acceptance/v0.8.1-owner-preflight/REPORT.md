# Medical Vision v0.8.1 P0 候选补验

2026-11-17，桌面 macOS。应用候选 `819cc87d8ce956632936525841728e2a32b375d2`。静态构建 JS 和 CSS 的 SHA-256 与 E 归档一致。在已有的独立环回站点、专用 PostgreSQL 和合成数据上执行。窄屏为 Ego Lite 的 390px 视口模拟，桌面为 1440px。

| 项目 | 本轮结果 | 证据 |
| --- | --- | --- |
| P01 独立登录 | 双视口通过。账号、密码、登录按钮与受邀首次设置入口可见。宽屏为左右布局，窄屏纵向排列。 | [1440px](screens/P01-login-1440.png) · [390px](screens/P01-login-390.png) |
| P02 登录进行中 | 双视口通过。注入 4 秒等待时显示「登录中」并禁用提交。等待中再触发表单提交，每个视口仅记录一次请求。 | [1440px](screens/P02-login-loading-1440.png) · [390px](screens/P02-login-loading-390.png) · [请求记录](login-requests.jsonl) |
| P03 登录错误和恢复 | 双视口通过。错误凭据与身份服务 503 各在表单内给出对应提示，UI 未显示内部响应细节。修正或恢复后实际登录到工作台。 | 错误凭据 [1440px](screens/P03-credentials-1440.png)／[390px](screens/P03-credentials-390.png) · 服务不可用 [1440px](screens/P03-unavailable-1440.png)／[390px](screens/P03-unavailable-390.png) · [动作结果](ui-result.json) |
| P05 账号菜单 | 双角色、双视口交互核对通过。下拉出现当前合成账号和「退出」，管理员可见用户管理，普通用户无该入口。菜单文本无切应用或联合退出。两角色各两个视口账号菜单及两个 390px 导航抽屉的稳定画面通过限定独立复核。 | [稳定截图](#p05p09-稳定补拍) · [四组动作结果](ui-result.json) |
| P09 样例只读放大 | 只读放大功能 10/10 通过。每个窗口都加载对应样例自己的图片，关闭后仍在工作台，焦点返回原卡按钮。操作前后影像输入、记录、Run 均为 3。五张样例双视口稳定画面通过限定独立复核。 | [稳定截图](#p05p09-稳定补拍) · [数据库行数](stable/sample-counts.json) |
| P58 原生另存 PDF | 通过。Ego Lite 在浏览器打印预览选择 `Save as PDF`，经 macOS 保存面板实际落盘。报告固定人工 v2、第 1 次 Check。六页均有正文，无额外空白页，长中文全文与同次下载 JSON 一致。 | [原生 PDF](exports/v081-native-long.pdf) · [同次 JSON](exports/v081-native-long.json) · [六页预览](exports/pdf-pages.png) · [字段核对](native-verification.json) |
| P60 原生取消 | 本轮取消路径通过。点击浏览器原生 `Cancel` 后回到预览，仍绑定人工 v2、第 1 次 Check，下拉仍为未应用的第 2 次，界面未报保存成功。随后从同一预览重新打开并另存。 | [原生操作记录](native-print-ui.md) · [E 已验证的缺图与重试](../v0.8.1-e/REPORT.md#e-独立复核后同包补证) |

## P09 过程截图

以下截帧保留操作过程。部分画面仍处于入场动画。最终视觉证据见[稳定补拍](#p05p09-稳定补拍)。

| 样例 | 桌面 1440px | 窄屏 390px |
| --- | --- | --- |
| 1 | [放大](screens/P09-sample-1-1440.png) | [放大](screens/P09-sample-1-390.png) |
| 2 | [放大](screens/P09-sample-2-1440.png) | [放大](screens/P09-sample-2-390.png) |
| 3 | [放大](screens/P09-sample-3-1440.png) | [放大](screens/P09-sample-3-390.png) |
| 4 | [放大](screens/P09-sample-4-1440.png) | [放大](screens/P09-sample-4-390.png) |
| 5 | [放大](screens/P09-sample-5-1440.png) | [放大](screens/P09-sample-5-390.png) |

PDF 逐页渲染核对排版，另逐字段比对记录、Run、版本与 Check ID、正文与来源摘要、影像来源及摘要、保存影像尺寸、五项标签／引用／原始分数（含缺失）、机器原文、完整人工解释、意见、备注、Check 信息和使用限制。Ego Lite 原生引擎标识为 Chromium 156，输出元数据为 `Skia/PDF m156`。采用浏览器默认页眉页脚，含合成站本机地址。

## 离线独立复核

独立复核核对归档的 27 份文件散列、查看 18 张截图，并重新渲染原生 PDF 的 6 页。PDF 与同次下载 JSON 的 51 项字段、五项正文和 160 句长中文内容相符。原验收的界面操作记录可核实浏览器原生 `Cancel`、`Save as PDF` 和 macOS 保存。独立复核仅使用已有证据，未操作浏览器或发起验收请求。P01–P03 双视口功能、P09 只读放大功能、P58 原生另存和 P60 原生取消在上述范围内通过。

P05 菜单截图早于入场动画结束，四组交互断言通过。P09 也存在未稳定截帧。390px 的样例 5 截帧中，背景样例 4 的文字和影像透过预览可见。首轮 P09 截图降为过程证据。 [样例 5 过程截图](screens/P09-sample-5-390.png)

## P05/P09 稳定补拍

收到用户授权后，通过 Ego Lite 支持的接管流程恢复原空间 93。复用同一 PostgreSQL 和合成数据，恢复其 API 和本地代理。实际响应的 JS 和 CSS 散列与冻结候选一致。账号及样例按钮由浏览器原生操作激活。初始鼠标操作未打开目标控件，改用浏览器按钮激活后可用。等待逻辑按实际渲染树定位弹窗容器。

每次截屏前确认菜单、弹窗或抽屉及其相关祖先已无运行中动画且不透明，边界在连续 6 个渲染帧中保持稳定。样例另确认图像已加载和解码，源路径与样例号相符。截图为浏览器原图，逐张检查了文字、图片和遮罩。原先 390px 样例 5 的背景残影在稳定帧中未出现。 [实际构建](stable/served-build.txt) · [操作与渲染记录](stable/operations.jsonl) · [前后行数](stable/sample-counts.json)

| P05 状态 | 1440px | 390px |
| --- | --- | --- |
| 普通用户账号菜单 | [截图](stable/screens/P05-account-viewer-1440.png) | [截图](stable/screens/P05-account-viewer-390.png) |
| 管理员账号菜单 | [截图](stable/screens/P05-account-admin-1440.png) | [截图](stable/screens/P05-account-admin-390.png) |
| 普通用户导航抽屉 | — | [截图](stable/screens/P05-navigation-viewer-390.png) |
| 管理员导航抽屉 | — | [截图](stable/screens/P05-navigation-admin-390.png) |

| P09 只读预览 | 1440px | 390px |
| --- | --- | --- |
| 样例 1 | [截图](stable/screens/P09-sample-1-1440.png) | [截图](stable/screens/P09-sample-1-390.png) |
| 样例 2 | [截图](stable/screens/P09-sample-2-1440.png) | [截图](stable/screens/P09-sample-2-390.png) |
| 样例 3 | [截图](stable/screens/P09-sample-3-1440.png) | [截图](stable/screens/P09-sample-3-390.png) |
| 样例 4 | [截图](stable/screens/P09-sample-4-1440.png) | [截图](stable/screens/P09-sample-4-390.png) |
| 样例 5 | [截图](stable/screens/P09-sample-5-1440.png) | [截图](stable/screens/P09-sample-5-390.png) |


### 稳定视觉独立复核结论

2026-11-17，P05 与 P09 在冻结候选 `819cc87` 的两个模拟视口内限定通过。独立复核逐张查看了 6 张账号菜单／导航截图和 10 张只读样例截图。身份、角色、使用指南及退出清晰可见，只有管理员导航出现用户管理入口。五张样例在两个视口的弹窗均清晰、无背景透出，390px 样例 5 的残影缺口关闭。首轮画面继续作为过程证据保留。

独立复核核实了送审时的 46 份文件散列、冻结构建 JS 和 CSS、应用差异为空、16 张截图的连续 6 帧稳定记录，以及 10 次样例路径和关闭回原卡记录。影像输入、记录与 Run 在放大前后均为 3。此次独立复核仅审阅已归档的文件和证据，未重新操作浏览器。

P34 仍待 Owner 决策，真机与 Owner 整版签收待验。B 中验站保留，验收未使用物理打印或外部模型，应用代码无改动。 [证据散列](evidence-sha256.txt)
