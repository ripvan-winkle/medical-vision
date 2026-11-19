# v0.24 行为追溯矩阵

基线 `db520acc7730683a083793b4a455ef6d0a2cd99d`。本表逐项映射 [PRD](../../PRD.md)、[81 张原型](../../versions/full-feature-screen-matrix-2026-11-17.md) 和当前使用入口。原型编号与设计评估保持原记录。列中的「既有」引用原版证据，「本轮」指 v0.24 汇总中注明的真实站或隔离验证。未重做的图面、设备和人工观察不据此签收。 [本轮 Dev 报告](DEV-REPORT.md) · [后续视觉修复](VISUAL-FOLLOWUP.md)

## R01–R19

| 需求 | 入口与应见结果 | 证据与缺口 |
| --- | --- | --- |
| R01 身份 | 登录、受邀开通、账号设置、管理员停用。用户可核对本人角色，管理员可撤销目标的既有会话，异号不能取本人对象 | 既有真实数据库双会话及原哈希保留。本轮累计隔离账号回归。SSO、跨应用跳转、联合退出无本期承诺。 [v0.22](../v0.22/LEAD-REPORT.md) |
| R02 输入 | 工作台的五个批准样例、来源和放大预览，或上传单张 PNG/JPEG。选图只暂存，来源可读 | 五样例准入见来源登记。上传错态既有，确认与启动的回归见本轮。 [样例来源](../v0.18/SAMPLE-SOURCES.md) · [DEV](DEV-REPORT.md) |
| R03 确认 | 确认研究影像页核对图、视位及计划模型和数据去向。确认正位后显式开始 | 本轮修正文案。前端验证启动响应丢失可重试，工作台样例与上传分流。 [DEV](DEV-REPORT.md) |
| R04 运行 | 按准备、CV、Evidence、解释、检查显示状态。重新分析产生独立 Run，重试续同 Run 且保留已完成阶段 | 本轮隔离注入 CV、解释超时及重复重试。旧 Run、原报告保持对应。 [v0.16](../v0.16/DEV-REPORT.md) · [DEV](DEV-REPORT.md) |
| R05 五项 | 固定 E1–E5，结果默认四位显示，Evidence 保留原值，缺项明确 | 本轮 Lead 实际本机运行核对 25/25，匹配四位及导出。本轮离线回归保持 E3 缺项。 [25 项数据](SAMPLE-SCORES.csv) · [DEV](DEV-REPORT.md) |
| R06 查看 | 原图全屏、拖动、缩放、适应、复位。当前项和全部区域仅在已核原图和来源绑定时可用 | 已有批准样例和合成几何、390px。五例真实区域和侧别待经审阅资料。 [v0.23](../v0.23/LEAD-REPORT.md) |
| R07 Evidence | 从发现、解释或引用进详情，核对 Run、模型、输入/保存哈希、来源、原值 | 本轮隔离重试保持原 Evidence，禁止异号读取。真实区域与原图证据独立确认。 [v0.23](../v0.23/DEV-REPORT.md) · [DEV](DEV-REPORT.md) |
| R08 核对 | 工程 Check 列引用、标签、数值或文字冲突。可定位同一发现，正式版与草稿结论分别处理 | 既有草稿及句级回归。工程核对、冻结的问答语义评测及医学/定位评价分别记录。 [v0.19](../v0.19/LEAD-INTEGRATION.md) · [v0.20](../v0.20/DEV-REPORT.md) |
| R09 编辑 | 人工复核按发现编辑，上游机器稿和旧版只读。句级对照，变更后重新核对 | v0.20 句级原文及差异，v0.21 草稿身份隔离。本轮累计前端和保存行为回归。 [v0.20](../v0.20/LEAD-REPORT.md) · [v0.21](../v0.21/DEV-REPORT.md) |
| R10 追问 | 常驻本地问答。机器稿、正式版、草稿与历史上下文绑定，Evidence / K 引用可回查 | 本轮离线问答缺失分数。v0.19 历史实时缺口仍存，旧台账和回放单记。 [v0.19](../v0.19/LEAD-INTEGRATION.md) · [v0.21](../v0.21/DEV-REPORT.md) |
| R11 知识 | 知识抽屉与独立知识库可检索、查来源/历史。新版本可使用，历史仍保留旧原文 | 本轮数据库回归注册同一合成条目两版、无匹配、阅读、摘要和旧/新报告。 [DEV](DEV-REPORT.md) |
| R12 复核 | 四态意见、必填理由、总体备注、草稿同步和冲突处理。保留本地输入，按新版本才可同步 | 本轮两独立会话证明旧修订拒绝覆盖，重新读取后可提交。人类使用观察另计。 [DEV](DEV-REPORT.md) |
| R13 保存 | 原子保存该 Run 的正文、意见、备注、摘要来源及身份。无改不增版，随后有独立 Check | v0.17 续编和检查、v0.21 摘要绑定，本轮跑旧/新报告累计用例。 [v0.17](../v0.17/DEV-REPORT.md) · [DEV](DEV-REPORT.md) |
| R14 历史 | 从影像记录选 Run 和只读正式版，看差异与原 Check。可从当前 Run 的旧正式版显式创建续编，原版保留 | 本轮累计同 Run 旧版本、跨 Run 读回及打印返回。历史模型输出与会话不会重跑。 [v0.17](../v0.17/DEV-REPORT.md) · [DEV](DEV-REPORT.md) |
| R15 记录 | 本人记录页状态/来源/版本、筛选排序和分页。重命名、归档和恢复仅改变整理信息 | 本轮累计 60 条活动/60 条归档记录及分页、归档和组织读回。无团队视图或永久删除。 [v0.15](../v0.15/DEV-REPORT.md) · [DEV](DEV-REPORT.md) |
| R16 导出 | 固定报告明确选 Check。裁剪预览与 PDF，JSON 保留整份固定快照和展示选择 | 本轮 5 对真实本机 PDF/JSON 已核对。隔离打印返回/历史读回和原生系统面板按 Dev 报告分别记录。 [Lead 报告](LEAD-REPORT.md) · [DEV](DEV-REPORT.md) |
| R17 指南 | 菜单和工作台进指南，定位批准样例，从本人记录进入运行、失败恢复、历史与报告。分数与限制可读 | 上版浏览器既有证据。三位首次使用者的任务完成率不得由 Dev 代填。 [v0.22](../v0.22/DEV-REPORT.md) |
| R18 异常 | 正常文案必须可定位问题和恢复动作，保持原记录、证据、草稿和固定结果 | 本轮离线 CV/解释、知识空态、草稿冲突及导出返回，累计账号权限、原图与旧记录。未知/超时/未执行区分。 [DEV](DEV-REPORT.md) |
| R19 UI | 沿用现有 UI 合同，支持桌面及 390px，真实路由覆盖必要状态与反馈 | 行为对应见下表。统一对图、物理设备和独立首次使用者观察继续保留各自验收。 [视觉清单](VISUAL-FOLLOWUP.md) |

## 原型 P01–P81

「既有」指在所链接版本中具备对应状态或可核路径。每行映射行为，原型样式、示例字句、时间和图面与运行态允许不同。未有真实信息的状态必须留空或说明原因。

| 原型 | R | 当前行为与入口 | 证据或适用条件 |
| --- | --- | --- | --- |
| [P01](../../product/screens/01-login.png) | R01、R18 | 独立登录页显示用户名、密码和受邀开通入口 | 既有登录组件。旧 SSO 入口当前范围外 |
| [P02](../../product/screens/01b-login-loading.png) | R01、R18 | 提交登录时防重复。会话校验显示等待状态 | 既有登录测试。等待状态本轮全量回归 |
| [P03](../../product/screens/01c-login-error.png) | R01、R18 | 凭据或服务错误反馈，允许重试 | 既有登录负例。本轮累计鉴权 |
| [P04](../../product/screens/01d-login-expired.png) | R01、R18 | 会话到期隐藏私有内容并要求重登 | 既有 SessionGate。本轮累计撤销与异号 |
| [P05](../../product/screens/01e-account-menu.png) | R01、R17 | 账号菜单进入账号设置、指南或退出 | 既有 v0.22。旧跨应用选项范围外 |
| [P06](../../product/screens/01f-account-settings.png) | R01、R19 | 本人设置显示账号角色状态，管理员另有用户管理 | 既有 v0.22。真实双会话权限 |
| [P07](../../product/screens/02-workspace.png) | R02、R15 | 工作台可选五批准样例、上传、回到最近研究 | 既有 v0.18 和实际普通站任务。完整五例由 Lead 核对 |
| [P08](../../product/screens/02b-sample-source.png) | R02、R07 | 样例卡来源含原图/本机处理、原标签材料 | 既有 v0.18。批准样例来源登记 |
| [P09](../../product/screens/02c-sample-zoom.png) | R02、R06 | 样例预览放大、关闭回原卡片 | 既有样例预览。新 Run 全屏另见 P19 |
| [P10](../../product/screens/03-confirm.png) | R02、R03 | 确认研究影像，显示来源、尺寸、视位与配置 | 本轮改正文案及确认页组件回归 |
| [P11](../../product/screens/03b-confirm-checked.png) | R03、R04 | 勾选研究正位后才允许开始。已暂存图可重用 | 本轮确认启动和丢失响应回归 |
| [P12](../../product/screens/03c-confirm-payload.png) | R03、R17 | 展开数据去向，能读图像及后续解释发送边界 | 既有确认页。外发门禁不随图中说明放开 |
| [P13](../../product/screens/04-analyzing.png) | R04、R18 | 运行按五阶段等待、读回、失败恢复 | 本轮隔离 CV 失败和同 Run 重试 |
| [P14](../../product/screens/04b-partial-vision-ready.png) | R04、R07 | 下游解释失败而 Evidence 到达，显示部分结果 | 本轮模拟解释超时，原证据仍可读 |
| [P15](../../product/screens/05-result.png) | R05、R08 | 结果页五项、默认四位、机器解释与待核对 | 五例分数由 Lead 核对。本轮隔离校验缺项 |
| [P16](../../product/screens/05b-overlay-all.png) | R06、R07 | 全屏显示已核全部区域和图例 | 既有 v0.23 合成三框。真实坐标待依赖 |
| [P17](../../product/screens/05c-overlay-selected.png) | R06、R07 | 从当前发现进入全屏，对应区域随图移动 | 既有 v0.23。真样例走无区域提示 |
| [P18](../../product/screens/05d-evaluation.png) | R08、R17 | 工程 Check、分数限制和医学评价分别表达 | 既有 v0.20。完整医学评价待依赖 |
| [P19](../../product/screens/05e-tooltip.png) | R06、R19 | 画布按钮可放大、缩小、适应、复位、退出 | 既有 v0.23 主站桌面和 390px。物理设备未测 |
| [P20](../../product/screens/06-evidence.png) | R05、R07 | 按发现读取 Evidence 原值，缺项有说明 | 既有 v0.18。本轮隔离 E3 缺项回答 |
| [P21](../../product/screens/06b-knowledge-drawer.png) | R10、R11 | 打开关联知识抽屉，查看原文并返回研究 | 既有 v0.19/v0.21。本轮累计知识来源 |
| [P22](../../product/screens/06c-evidence-source.png) | R07、R11 | 展开原图、模型、哈希和证据身份 | 既有 v0.18/v0.23。无侧别时说明 |
| [P23](../../product/screens/06d-knowledge-empty.png) | R11、R18 | 知识库检索未匹配，留在检索入口 | 本轮合成无匹配。不推断结果或诊断 |
| [P24](../../product/screens/06e-knowledge-failed.png) | R11、R18 | 资料失败区分空态，局部重试仍可用 | 既有 v0.21 组件失败回归。真服务故障未测 |
| [P25](../../product/screens/07-checks.png) | R08、R19 | 核对问题列表及已定义规则范围 | 既有 v0.20。超出规则由人工判断 |
| [P26](../../product/screens/07b-checks-located.png) | R08、R09 | 由结果或检查定位同一发现及句子差异 | 既有 v0.20。真实区域定位待依赖 |
| [P27](../../product/screens/08-review.png) | R09、R12 | 人工复核编辑，四态意见和总体备注 | 既有正式复核。本轮隔离保存及草稿冲突 |
| [P28](../../product/screens/08b-review-doubt.png) | R12、R18 | 存疑/不同意必须说明原因，保留已填项 | 既有复核组件。本轮累计前端 |
| [P29](../../product/screens/08c-compare.png) | R09、R19 | 机器与人工对照，窄屏上下，句级变化可读 | 既有 v0.20。本轮没有逐图对样式 |
| [P30](../../product/screens/08d-interp-editing.png) | R09、R12 | 逐发现编辑，当前输入与机器稿隔离 | 既有 v0.20。本轮累计复核 |
| [P31](../../product/screens/08e-interp-edited.png) | R09、R13 | 编辑后核对来源，显式同步草稿或保存正式版 | 既有 v0.20。当前草稿不构成正式版 |
| [P32](../../product/screens/08f-checks-stale.png) | R08、R09 | 修改后旧 Check 仍绑定旧正文，不套用到当前稿 | 既有 v0.20 的检查和版本绑定 |
| [P33](../../product/screens/08g-review-reason-error.png) | R12、R18 | 缺理由阻止保存并定位出错发现 | 既有复核回归。本轮累计前端 |
| [P34](../../product/screens/08h-leave-unsaved.png) | R12、R18 | 离开、重跑或续编先处置草稿，取消可停留 | 既有 v0.16/v0.17。本轮累计冲突 |
| [P35](../../product/screens/09-chat-empty.png) | R10、R19 | 追问空态和当前正文选择，输入可见 | 既有 v0.11/v0.21。单独检查会话边界 |
| [P36](../../product/screens/09b-chat-round1.png) | R07、R10 | 本地问题回传答案及同 Run Evidence 引用 | 本轮隔离 E3 缺项问答。五例普通本地问答由 Lead 核对 |
| [P37](../../product/screens/09c-chat-knowledge.png) | R10、R11 | 知识或混合回答可展开 K 引用，区分模型结果 | 既有 v0.12/v0.21。真实在线问答缺口另计 |
| [P38](../../product/screens/09d-chat-summary.png) | R10、R13 | 从问答明确选择加入摘要，版本保存后可回读 | 既有 v0.13/v0.21。本轮累计资料注册报告 |
| [P39](../../product/screens/09e-persistent-ask.png) | R10、R19 | 常驻追问可从发现发起并定位输入 | 既有 v0.12。本轮前端累计 |
| [P40](../../product/screens/09f-persistent-answer.png) | R10、R19 | 本地回答归入当前正文会话，保留引用与返回 | 既有 v0.12/v0.21。普通实时两轮待验 |
| [P41](../../product/screens/09g-chat-others.png) | R10、R14 | 切换机器、草稿、正式版和历史上下文 | 既有 v0.21。历史正文只读 |
| [P42](../../product/screens/09h-summary-list.png) | R11、R13 | 摘要去重、删除和查看原文，随保存版固定 | 既有 v0.13/v0.21。本轮两版教学原文保持隔离 |
| [P43](../../product/screens/09i-chat-others-expanded.png) | R10、R14 | 已保存旧正文和旧回答可展开、回查来源 | 既有 v0.21。不能追加到历史正文 |
| [P44](../../product/screens/09j-chat-pending.png) | R10、R18 | 消息发送等待，有稳定操作标识，不重复排队 | 既有 v0.11 组件。本轮累计前端 |
| [P45](../../product/screens/09k-chat-send-failed.png) | R10、R18 | 失败保留问题，显示重试，失败内容不进上下文 | 既有本地问答故障回归。真实在线故障未新增 |
| [P46](../../product/screens/09l-chat-retry-ok.png) | R10、R18 | 重试后显示可访问回答，旧失败记录保留 | 既有本地重试隔离回归。实时质量另计 |
| [P47](../../product/screens/10-save-checking.png) | R08、R13 | 保存产生正式版本并显示独立 Check 进度 | 既有 v0.17/v0.20。本轮累计旧报告读回 |
| [P48](../../product/screens/10b-save-saved.png) | R13、R14 | 保存成功可找到该版本，原稿和上个版本可读 | 既有 v0.17。本轮隔离旧/新教学报告 |
| [P49](../../product/screens/11-export.png) | R14、R16 | 从正式版本明确选 Check 并预览，展示可调整 | 既有 v0.22。本轮打印返回与历史回归 |
| [P50](../../product/screens/11b-history-menu.png) | R14、R15 | 由运行足迹或主操作进入历史，按 Run 分组 | 既有 v0.16/v0.17。本轮累计 |
| [P51](../../product/screens/11c-history-banner.png) | R13、R14 | 旧版只读、显示身份和保存时间，显式续编 | 既有 v0.17。保存后父版与来源可核 |
| [P52](../../product/screens/11d-export-scrolled.png) | R16、R19 | 固定报告长文可滚动，行动区可到达 | 既有 v0.22 长内容及 390px。本轮只复核行为 |
| [P53](../../product/screens/11e-export-draft.png) | R13、R16 | 未保存草稿与报告分开，未保存内容不出现在固定报告 | 既有 v0.22。本轮旧快照不变 |
| [P54](../../product/screens/11f-rerun-modal.png) | R04、R12 | 重新分析时确认当前 Run 和草稿处置 | 既有 v0.16。本轮累计重跑 |
| [P55](../../product/screens/11g-run-b-analyzing.png) | R04、R18 | 新 Run 进度独立，旧 Run 不会被覆盖 | 本轮新 Run 失败及上游保留。既有 v0.16 |
| [P56](../../product/screens/11h-run-b-result.png) | R04、R14 | 重新分析后的结果有运行编号，可返回旧结果 | 本轮累计 v0.16 和同 Run 重试 |
| [P57](../../product/screens/11i-history-two-runs.png) | R14、R15 | 同记录多个 Run 下各自列正式版本 | 既有 v0.16/v0.17。本轮旧报告固定 |
| [P58](../../product/screens/11j-export-print.png) | R16、R18 | 打印路径核对当前版本和 Check，取消后仍可预览 | 本轮浏览器回调及返回历史，原生取消按 Dev 报告范围 |
| [P59](../../product/screens/11k-export-json.png) | R13、R16 | 下载 JSON 保留固定快照及展示选择 | 既有 v0.22 实际双下载。五例由 Lead 实际下载 |
| [P60](../../product/screens/11l-export-failed.png) | R16、R18 | 导出失败/权限变化显示恢复动作，不能输出越权数据 | 既有 v0.22 权限与打印失败组件回归，本轮累计 |
| [P61](../../product/screens/12-records.png) | R14、R15 | 影像记录页包含来源、状态、最新正式版和分页 | 本轮累计 v0.15/v0.17 隔离数据 |
| [P62](../../product/screens/12a-records-after-archive.png) | R15、R18 | 归档后从活动列表离开，状态可回查 | 既有 v0.14 组织回归 |
| [P63](../../product/screens/12b-records-archived.png) | R15、R18 | 已归档集合按本人范围读取，支持恢复 | 本轮累计活动和归档组合 |
| [P64](../../product/screens/12c-records-filter.png) | R15、R19 | 分析/复核/来源/日期筛选、排序、分页 | 本轮累计 v0.15，旧界面细节留对图 |
| [P65](../../product/screens/12d-records-empty.png) | R15、R18 | 区分无记录和筛选无匹配，可清空条件 | 既有 v0.15。本轮累计隔离 |
| [P66](../../product/screens/12e-rename.png) | R15、R19 | 从记录行明确打开重命名，保存后保留身份 | 既有 v0.14。本轮前端累计 |
| [P67](../../product/screens/12f-rename-error.png) | R15、R18 | 重命名错误保留输入并允许修正或重试 | 既有 v0.14。并发以服务端元数据版本为准 |
| [P68](../../product/screens/12g-records-restored.png) | R15、R18 | 恢复归档时回到活动集合，版本与原图不改 | 既有 v0.14/v0.15。本轮累计 |
| [P69](../../product/screens/12h-records-unarchived.png) | R15、R19 | 支持从已归档切回活动，位置及过滤行为可核 | 既有 v0.14/v0.15。本轮累计 |
| [P70](../../product/screens/12i-records-load-failed.png) | R15、R18 | 读取失败与空态分开，可带原条件重试 | 既有 v0.15。本轮前端累计 |
| [P71](../../product/screens/13-knowledge.png) | R11、R19 | 独立知识库检索、来源及详情入口 | 本轮两版合成条目的检索、读取和摘要 |
| [P72](../../product/screens/13b-knowledge-history.png) | R11、R14 | 个人阅读历史可读取原来打开的版本 | 本轮累计 v0.21 的双账号与两版存档 |
| [P73](../../product/screens/14-guide.png) | R02、R17 | 工作台和账号菜单进入使用指南，可定位样例 | 既有 v0.22 主站路径。首次使用者观察未替代 |
| [P74](../../product/screens/14b-guide-lower.png) | R17、R19 | 指南能解释分数、数据去向、限制和恢复 | 既有 v0.22。完整 FAQ 另议 |
| [P75](../../product/screens/15-upload-error.png) | R02、R18 | 无效格式/解码失败给明确反馈，可重选 | 既有输入校验和上传组件。本轮累计前端 |
| [P76](../../product/screens/15b-upload-confirm.png) | R02、R03 | 上传的有效单图进入同一确认页 | 本轮确认页正名。既有 PNG/JPEG 测试 |
| [P77](../../product/screens/16-missing.png) | R05、R08 | 分数缺失保持 null，四位与原值显示明确区分 | 本轮隔离 E3 与本地回答。五例实际另行汇总 |
| [P78](../../product/screens/17-interp-failed.png) | R04、R18 | 解释超时保留原 Evidence，本地知识仍可读 | 本轮 MockTransport 超时以及外部关闭后同 Run 本地恢复 |
| [P79](../../product/screens/18-check-failed.png) | R08、R18 | 检查失败仍区分工程状态和医学评价，可恢复 | 既有正式版 Check 状态回归。本轮累计 |
| [P80](../../product/screens/19-vision-failed.png) | R04、R18 | CV 失败显示阶段与可执行恢复动作 | 本轮隔离 CV 失败重试，既有正式结果无改 |
| [P81](../../product/screens/19b-vision-failed-detail.png) | R04、R18 | 失败详情使用安全原因文案，重试就绪后回结果 | 本轮隔离。故障注入与真实模型分开登记 |
