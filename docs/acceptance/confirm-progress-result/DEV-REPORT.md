# 确认、分析进度与结果阅读 · 开发自验

从 `db34b4d` 开工，冻结时主目录 dev 和 origin/dev 为 `25a67b17045cb5ebd6a0d56261954a3b07cfbdee`，已纳入并行交付的工作台及结果卡更新。验收方向见 [交互约定](../../product/interaction-style-notes.md#影像确认分析进度与结果说明)。Dev 在专用隔离站运行正常应用工厂，外部生成调用为 0 次。

| 交互 | 实测与证据 |
| --- | --- |
| 确认 | Ego Lite 实测 NIH 样例和本人上传入口。样例提供来源抽屉和清单视位，上传显示「待人工确认」。模型与数据去向抽屉展示拟用模型、本地规则及文件处理。模型抽屉关闭后焦点回入口。样例未勾选时按钮禁用，连续提交两次只出现一次确认和一次启动。模拟预览失败时勾选后仍禁用，解除故障并重试后可启动，换图返回工作台。证据为 `sample-flow.json`、`upload-build-flow.json`、`confirm-sample-*.png`、`confirm-data-390.png`。 |
| 分析 | 样例 1 在隔离站延迟解释，前置 CV 和 Evidence 为真实输出。进度显示影像、真实五阶段，隐藏概述、结果工具、复核状态及运行历史。早到五项默认收起，展开后可读原值和打开依据。生成中的直接入口和刷新继续停留在进度。构建版用未注入故障的样例 3 于约 1.13 秒显示完成，等待超过 3.5 秒仍须显式进入。构建版本人上传案例注入一次解释失败，显示原因、重试及只读 Evidence，重试保持同一 Run 和同一 Evidence。证据为 `sample-flow.json`、`fast-build-layout.json`、`upload-build-flow.json`、`early-evidence-820.png`、`failure-820.png` 及 `completed-progress-*.png`。 |
| 结果 | 三个宽度实测影像、固定五项、默认解释区顶部的紧凑说明。学习问题在结果中仅出现一次。来源与 Evidence 抽屉关闭返还原链接，从本句转入追问后可回原入口。样例 1 正式 v1 的实际 Check 完成，回看并下载原快照 JSON，Run、版本、Check、来源摘要和原来三句结果说明一致。缺分和既有正式报告另有自动化回归。证据为 `result-top-*.png`、`result-reading-*.png`、`sample-flow.json`、`report-flow.json` 和 `fixed-report.json`。 |

Ego Lite 对齐的视口为 1440×900、820×900、390×900。上述三页工作区与主体的滚动宽均等于可见宽。确认卡在 1440px 时与影像并列且首屏可达操作，在 820px、390px 时排在影像之后。实测确认字段使用 14px 正文。

运行 `npm run typecheck`、`npm run lint`、`npm test` 和 `npm run build`，27 个测试文件、290 项通过。构建仍有主 bundle 体积提示。浏览器的慢解释、失败解释及图片读取失败为隔离注入；模型运行、保存、Check 和 JSON 下载为真实应用流程。未发起外部解释授权、坐标和真实设备的验证。证据保存在本机 `storage/three-page-acceptance/dev/`。

## 确认卡末轮复验

固定五项改为正文。来源和尺寸放在同一字段，1440px 时样例和上传均实测为一行，390px 时长样例名在字段内自然换行。视位独立显示。「开始分析后会创建研究记录」位于勾选前，两个抽屉入口随主操作之后。模型配置缺失或无效时，确认卡直接提示状态，原因可在抽屉读取。

自动化覆盖 candidate、missing、invalid 和旧配置，核对状态出现位置、预览与勾选门禁、抽屉细节和进入前无运行请求。Ego Lite 在真实隔离站重拍样例和上传的 1440×900、390×900 画面。两种入口均在图片已就绪且已勾选后启用开始分析。桌面首屏可达主操作，窄屏滚动至确认卡可见全部操作，测试页无横向溢出。截图及实测数据见本机 `storage/three-page-acceptance/dev/confirm-final/`。
