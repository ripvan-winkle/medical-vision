# v0.8.1 E 逐项证据审计

A–E 基线 `819cc87`。P34 另在 `de1031c` 复核。逐行对照[批准清单](../../versions/v0.8.1/prototype-checklist.md)。历史 A–D 证据保留原候选和边界。E 的实际回归及仍未测项见[汇总报告](REPORT.md)。E 补证已通过限定技术独立复核，Owner 判定待完成。候选补验结论和 P05/P09 补拍证据已更新到对应行，真机和 Owner 整版签收仍待验。

## 50 项适用 P0 图

| ID | 原图 | 需求 | 已有证据 | 仍需确认或证据边界 |
| --- | --- | --- | --- | --- |
| P01 | 01-login.png | R01，L01/A01 | 同候选双视口独立登录功能通过，账号、密码、登录和受邀设置入口已补拍 | [1440px／390px](../v0.8.1-owner-preflight/REPORT.md) |
| P02 | 01b-login-loading.png | R01，L01/A01 | 同候选双视口登录进行中和防重复通过，每个视口仅一次延迟提交 | [截图与请求记录](../v0.8.1-owner-preflight/REPORT.md) |
| P03 | 01c-login-error.png | R01，L01/A01 | 同候选双视口错误凭据、身份服务 503 和恢复登录通过 | [两种错误的双视口截图](../v0.8.1-owner-preflight/REPORT.md) |
| P04 | 01d-login-expired.png | R01，L01/A01 | C 最终候选实际到期读写拒绝、同号恢复、异号清除；E 关联 N02/N07 [包证据](../v0.8.1-c/REPORT.md) | E 同候选验证到期及重验，见 N02/N07 |
| P05 | 01e-account-menu.png | R01，L01/A01 | 同候选两角色双视口交互通过，四张账号菜单及两张窄屏导航稳定截图已补齐，管理入口符合角色 | [六张稳定截图](../v0.8.1-owner-preflight/REPORT.md#p05p09-稳定补拍) · 限定独立复核通过 |
| P07 | 02-workspace.png | R02/R03/R06，U01/U02 | C 工作台双视口，三种样例操作及上传区 [包证据](../v0.8.1-c/REPORT.md) | 合成样例，不涵盖真实素材外发 |
| P08 | 02b-sample-source.png | R02/R03/R06，U01/U02 | C 最终候选五张合成样例双视口来源；实装默认清单元数据 [包证据](../v0.8.1-c/REPORT.md) | 真实图像未在 E 重新加载 |
| P09 | 02c-sample-zoom.png | R02/R03/R06，U01/U02 | 同候选五张合成样例双视口只读放大 10/10 通过，稳定弹窗均已截取，关闭回原卡且数据无新增 | [十张稳定截图](../v0.8.1-owner-preflight/REPORT.md#p05p09-稳定补拍) · 限定独立复核通过 |
| P10 | 03-confirm.png | R02/R03/R06，U01/U02 | C 勾选和数据去向双视口；服务配置信息测试 [包证据](../v0.8.1-c/REPORT.md) | 实际配置以本地无外部服务为准 |
| P11 | 03b-confirm-checked.png | R02/R03/R06，U01/U02 | C 最终候选未勾选／缺图禁用、重试及幂等 [包证据](../v0.8.1-c/REPORT.md) | 同候选 E 未重拍 |
| P12 | 03c-confirm-payload.png | R02/R03/R06，U01/U02 | C 勾选和数据去向双视口；服务配置信息测试 [包证据](../v0.8.1-c/REPORT.md) | 实际配置以本地无外部服务为准 |
| P13 | 04-analyzing.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 双视口等待／部分就绪 [包证据](../v0.8.1-b/REPORT.md) | 合成代理响应，执行器实际状态未复跑 |
| P14 | 04b-partial-vision-ready.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 双视口等待／部分就绪 [包证据](../v0.8.1-b/REPORT.md) | 合成代理响应，执行器实际状态未复跑 |
| P15 | 05-result.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 结果两视口；D 最新工作区历史与报告入口 [包证据](../v0.8.1-b/REPORT.md) | B 个人视觉中验待签 |
| P18 | 05d-evaluation.png | R04–R08/R14/R15/R18，U03/U04/U06 | 同候选双宽展开来源、工程忠实性与未验证的医学评价 | [1440](supplement/P18-evaluation-1440.png) · [390](supplement/P18-evaluation-390.png) · Owner 视觉待签 |
| P19 | 05e-tooltip.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 独立三比例适配／缩放／拖移／复位 [包证据](../v0.8.1-b/REPORT.md) | 真机未测，E 见 N08 |
| P20 | 06-evidence.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 抽屉双视口，原值及来源和数据库快照时间 [包证据](../v0.8.1-b/REPORT.md) | B 个人视觉中验待签 |
| P22 | 06c-evidence-source.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 抽屉双视口，原值及来源和数据库快照时间 [包证据](../v0.8.1-b/REPORT.md) | B 个人视觉中验待签 |
| P25 | 07-checks.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 受控核对结果，实际事项定位双视口 [包证据](../v0.8.1-b/REPORT.md) | 合成事项，真实模型未调用 |
| P26 | 07b-checks-located.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 受控核对结果，实际事项定位双视口 [包证据](../v0.8.1-b/REPORT.md) | 合成事项，真实模型未调用 |
| P27 | 08-review.png | R09/R12/R13/R18，U05/S01 | 同候选五行四态、影像→工作区顺序及备注/同步/保存入口 | [1440 复核](supplement/P27-review-1440.png) · [390 复核](supplement/P27-review-390.png) · [1440 备注](supplement/P27-note-1440.png) · [390 备注](supplement/P27-note-390.png) |
| P28 | 08b-review-doubt.png | R09/R12/R13/R18，U05/S01 | 双宽实际选择存疑，原值与必填理由可见，输入保留 | [1440](supplement/P28-reason-1440.png) · [390](supplement/P28-reason-390.png) |
| P29 | 08c-compare.png | R09/R12，U05 | 同候选机器稿只读与人工稿对照，桌面并排、窄屏堆叠 | [1440](supplement/P29-compare-1440.png) · [390](supplement/P29-compare-390.png) |
| P30 | 08d-interp-editing.png | R09/R12，U05 | 实际编辑人工稿后页头标未同步，标签往返保留输入 | [1440 正文](supplement/P30-edit-1440.png) · [390 正文](supplement/P30-edit-390.png) · [1440 状态](supplement/P30-unsynced-1440.png) · [390 状态](supplement/P30-unsynced-390.png) |
| P31 | 08e-interp-edited.png | R09/R12，U05 | 双宽实际同步，页头明确已同步但尚无正式版本 | [1440](supplement/P31-synced-1440.png) · [390](supplement/P31-synced-390.png) |
| P32 | 08f-checks-stale.png | R09/R12/R13/R18，U05/S01 | 实际未同步草稿存在时，运行级核对明示只适用机器稿 | [1440](supplement/P32-stale-check-1440.png) · [390](supplement/P32-stale-check-390.png) · 数据库预置合成事项 |
| P33 | 08g-review-reason-error.png | R09/R12/R13/R18，U05/S01 | B 缺理由保存禁用并保留输入，双视口 [包证据](../v0.8.1-b/REPORT.md) | 真机未测 |
| P34 | 08h-leave-unsaved.png | R09/R12/R13/R18，U05/S01 | B/D 应用内守卫已验证。Owner 退回后，`de1031c` 的真实桌面浏览器前后退三选一、原目标、回执恢复和身份隔离通过限定复核 | [P34 独立证据](../v0.8.1-p34/LEAD-REPORT.md) · 真机及整版签收待验 |
| P47 | 10-save-checking.png | R09/R12/R13/R18，U05/S01 | B 双视口排队、完成、注入失败、版本重试 [包证据](../v0.8.1-b/REPORT.md) | 受控调度，E 复跑本地 Check 集成 |
| P48 | 10b-save-saved.png | R09/R12/R13/R18，U05/S01 | B 双视口排队、完成、注入失败、版本重试 [包证据](../v0.8.1-b/REPORT.md) | 受控调度，E 复跑本地 Check 集成 |
| P49 | 11-export.png | R14/R16，U07/U08 | D 两视口报告弹窗和直达，P2 关闭返回复验 [包证据](../v0.8.1-d/REPORT.md) | P2 回修截图沿用初版，独立复验为自动化 |
| P50 | 11b-history-menu.png | R14/R16，U07/U08 | D 桌面历史菜单和时间；E 实测窄屏两版及保存时间 | [390](supplement/P50-history-menu-390.png) |
| P51 | 11c-history-banner.png | R14/R16，U07/U08 | D 桌面旧版只读；E 实测窄屏 v1 标明只读、显示影像和五项 | [390 只读与返回](supplement/P51-history-readonly-390.png) · [390 五项](supplement/P51-history-five-390.png) |
| P52 | 11d-export-scrolled.png | R14/R16，U07/U08 | D 窄屏；E 实测桌面长报告内部滚动、末端限制可见，影像就绪后两项导出可用 | [1440](supplement/P52-long-report-bottom-1440.png) |
| P53 | 11e-export-draft.png | R14/R16，U07/U08 | E 双宽实测无版提示、有版且未同步时三选一，取消保留输入；绑定沿用 D | [1440 空](supplement/P53-empty-1440.png) · [390 空](supplement/P53-empty-390.png) · [1440 草稿](supplement/P53-draft-guard-1440.png) · [390 草稿](supplement/P53-draft-guard-390.png) |
| P58 | 11j-export-print.png | R14/R16，U07/U08 | 同候选原生另存人工 v2、第 1 次 Check 的长中文报告，6 页无空白，PDF/JSON 一致 | [原生实物与复核](../v0.8.1-owner-preflight/REPORT.md) · 限定为冻结候选合成数据 |
| P59 | 11k-export-json.png | R14/R16，U07/U08 | D 两版本只读 JSON 与实际下载逐字节相同 [包证据](../v0.8.1-d/REPORT.md) | 回修未重导出，独立复核确认散列相同 |
| P60 | 11l-export-failed.png | R14/R16，U07/U08 | E 复原缺图后仍为同一快照；同候选原生取消后保留固定人工 v2、第 1 次 Check 及未应用的第 2 次，下拉和预览均保留 | [390 缺图](supplement/P60-missing-image-390.png) · [390 恢复](supplement/P60-image-recovered-390.png) · [原生操作记录](../v0.8.1-owner-preflight/native-print-ui.md) |
| P61 | 12-records.png | R04–R08/R14/R15/R18，U03/U04/U06 | C 列表缩略图与分页双视口；本人权限接口复核 [包证据](../v0.8.1-c/REPORT.md) | 同候选 E 未重拍 |
| P65 | 12d-records-empty.png | R04–R08/R14/R15/R18，U03/U04/U06 | C 空态／503 错态及重试双视口 [包证据](../v0.8.1-c/REPORT.md) | 503 为隔离代理注入，断网专项暂缓 |
| P70 | 12i-records-load-failed.png | R04–R08/R14/R15/R18，U03/U04/U06 | C 空态／503 错态及重试双视口 [包证据](../v0.8.1-c/REPORT.md) | 503 为隔离代理注入，断网专项暂缓 |
| P73 | 14-guide.png | R17，MVP短指南 | C 指南流程与数据去向双视口 [包证据](../v0.8.1-c/REPORT.md) | E 未逐图重拍 |
| P74 | 14b-guide-lower.png | R17，MVP短指南 | C 指南流程与数据去向双视口 [包证据](../v0.8.1-c/REPORT.md) | E 未逐图重拍 |
| P75 | 15-upload-error.png | R02/R03/R06，U01/U02 | C 最终候选格式/超大/损坏双视口及有效上传恢复 [包证据](../v0.8.1-c/REPORT.md) | 真机未测 |
| P76 | 15b-upload-confirm.png | R02/R03/R06，U01/U02 | C JPEG 上传沿同一确认页，双视口 [包证据](../v0.8.1-c/REPORT.md) | 合成输入 |
| P77 | 16-missing.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 正常及缺项双视口，缺项未改写零 [包证据](../v0.8.1-b/REPORT.md) | 真实模型沿用历史证据 |
| P78 | 17-interp-failed.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 合成解释/CV 错误、脱敏详情与重试双视口 [包证据](../v0.8.1-b/REPORT.md) | 故障注入；真实外部服务未调用 |
| P79 | 18-check-failed.png | R04–R08/R14/R15/R18，U03/U04/U06 | A/B 隔离 Run 级 Check 失败仍可复核及保存；版本 Check 另测 [包证据](../v0.8-owner-fix/REPORT.md) | 故障注入，依赖完整合法原稿 |
| P80 | 19-vision-failed.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 合成解释/CV 错误、脱敏详情与重试双视口 [包证据](../v0.8.1-b/REPORT.md) | 故障注入；真实外部服务未调用 |
| P81 | 19b-vision-failed-detail.png | R04–R08/R14/R15/R18，U03/U04/U06 | B 合成解释/CV 错误、脱敏详情与重试双视口 [包证据](../v0.8.1-b/REPORT.md) | 故障注入；真实外部服务未调用 |

## N01–N10

| ID | 核对目标 | 已有证据 | 仍需确认或证据边界 |
| --- | --- | --- | --- |
| N01 | 受邀单次设置、admin/user用户列表权限；原01f被排除不影响当前管理能力 | E 同候选 API 覆盖一次性设置与角色；C 有实际页面证据 | E 未重拍受邀及管理页 |
| N02 | 刷新恢复已同步草稿；同号重验保留、异号清除；未同步与已同步准确区分 | E 实际刷新已同步草稿、到期后同号保留未同步、异号拒绝 | 详见同候选证据；浏览器完全关闭后不承诺恢复未同步输入 |
| N03 | 两标签编辑冲突保留输入，迟到旧响应不能覆盖当前Run/身份/版本 | E 实际双标签冲突、旧快照迟到切版本／身份；PG 与组件覆盖切 Run | 切 Run 的迟到响应采用组件受控测试 |
| N04 | 同步/保存失败及未知回执按原操作键查询；重复点击/无改不增版本 | E 实际提交后代理回执 503，草稿与正式保存按原键恢复；PG 竞争、原子回滚和无改 | 注入是局部响应故障，断网专项暂缓；[重验原始追踪](supplement/operations.jsonl) |
| N05 | 明确选择版本Check；下拉选择未应用不改变当前报告；历史Check迟到不污染新版本 | D 实测双版本多 Check。E 实测迟到旧版本。同候选补验原生取消、另存均维持固定绑定，未应用选项仍保留 | [固定报告原生验证](../v0.8.1-owner-preflight/native-print-ui.md) |
| N06 | 报告图像按固定版本关联/鉴权/完整适应；加载失败、摘要不符、撤权、打印前未就绪分别处理 | E 隔离 PG 验固定绑定、损坏、越权。D 验缺图恢复和等待解码。同候选原生 PDF 保留保存影像 | [原生影像字段核对](../v0.8.1-owner-preflight/native-verification.json) |
| N07 | 退出/到期及A/B/无归属admin对记录、图像、Run、草稿、历史、报告、下载拒绝；旧弹窗/缓存内容清空 | E 10 入口本人／异号／无归属 admin／匿名；浏览器到期、退出、切号清理 | 账号和会话均为隔离合成数据 |
| N08 | 桌面/窄屏横方纵图首次与缩放拖移复位全帧；标签/抽屉切换不重置有效草稿或错配证据 | E 三种影像比例双视口适配、缩放拖移复位，标签和抽屉保留草稿 | 真机未测 |
| N09 | 刷新及应用/PG重启后Run、来源、版本、Check绑定读回；不因换页面触发真实模型调用 | E 实际重启 API 和独立 PG 后，Run、历史、两版快照及图像散列一致 | 未启动真实模型；[重启前](supplement/before-restart.json) · [重启后](supplement/after-restart.json) |
| N10 | 五张准入样例、PNG/JPEG共用输入链；素材/模型/提示词未变时引用已核实历史真实证据，不伪称新外发 | C 默认清单元数据映射、合成 PNG/JPEG 共用链；历史真实七格 | E 未新增真实模型、重新外发或医疗评价 |
