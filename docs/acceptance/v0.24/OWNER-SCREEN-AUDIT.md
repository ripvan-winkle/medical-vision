# v0.24 · 81 张原型逐图功能与界面差异

与 [Owner 总体验收](OWNER-GLOBAL-REVIEW.md) 配套。按原 PNG 的页面状态逐张核读，核对当前主目录 dev 的正常页面、组件实现和对应版本验证。原图可点开。单图以该状态特有的操作判定；结果页共有的总述缺口统一见 P15，记录页共有的关键词检索缺口见 P61。每行的「可用」只计主要行为，不能当作像素复现或该图所有子项均签收。

| 主行为结论 | 图数 | 含义 |
| --- | ---: | --- |
| 可用 | 42 | 有对应行为，仍记录入口、编排或操作差别 |
| 部分 | 30 | 原图至少一个子动作、内容或同屏联动欠缺，或需补核 |
| 依赖 | 2 | 真实资料不足，已有合成路径与缺口分别记录 |
| 待验 | 1 | 相近能力有证据，原图所要求的整条操作仍需复现 |
| 取舍 | 6 | 身份、素材、演示或外发与现行 PRD 的明确选择不同 |

实站核对了工作台、样例 1 确认、结果四个标签、气胸知识抽屉、记录、知识库、指南及同版固定报告。其余状态按实现和已有验收证据对照，尤其等待、失败、并发和切号，本轮未在普通站逐态注入。每组提供实现与验证入口，[Lead 行为矩阵](BEHAVIOR-MATRIX.md)保留历史证据来源。全体沿用 Vision 顶栏、左栏、字体和组件合同；表内另记业务布局差异。

## 登录与账户

[当前实现](../../../apps/web/src/pages.tsx) · [对应验证](../v0.22/LEAD-REPORT.md)

| 图号 / 原图 | PRD | 原图可做什么 | 结论 | v0.24 的实际行为、差异或复测点 |
| --- | --- | --- | --- | --- |
| [P01 · 01-login](../../product/screens/01-login.png) | R01、R18 | 共用账号，登录后返回工作台 | 取舍 | 双栏独立受邀登录，带用户名、密码和首次设置入口。认可版已改登录方案。 |
| [P02 · 01b-login-loading](../../product/screens/01b-login-loading.png) | R01、R18 | 居中登录卡显示正在校验跨应用会话 | 取舍 | 本地提交有忙碌与防重；等待文字和对应服务随独立身份变化。 |
| [P03 · 01c-login-error](../../product/screens/01c-login-error.png) | R01、R18 | 认证不可用，重试并保留原研究位置 | 部分 | 有服务不可用与凭据错误提示。保留原研究地址并在重试成功后回到该位置，尚缺本候选的整条复现。 |
| [P04 · 01d-login-expired](../../product/screens/01d-login-expired.png) | R01、R18 | 到期后同号重登，回原位置处理原草稿 | 待验 | 会话失效保护私有内容；已同步稿可恢复，未同步稿依赖标签内存。需实测到期、同号与异号三种返回路径。 |
| [P05 · 01e-account-menu](../../product/screens/01e-account-menu.png) | R01、R17 | 账户菜单有用户设置、切应用、退出 | 取舍 | 本地菜单有账户、指南、退出；跨应用入口依 PRD 排除。 |
| [P06 · 01f-account-settings](../../product/screens/01f-account-settings.png) | R01、R19 | 统一设置说明弹窗，介绍切换、返回和联合退出 | 取舍 | Vision 有自己的账号设置页、角色和状态。原图标注的统一设置占位和联合退出属明确差异。 |

## 工作台与确认

[当前实现](../../../apps/web/src/Images.tsx) · [对应验证](../v0.18/LEAD-REPORT.md)

| 图号 / 原图 | PRD | 原图可做什么 | 结论 | v0.24 的实际行为、差异或复测点 |
| --- | --- | --- | --- | --- |
| [P07 · 02-workspace](../../product/screens/02-workspace.png) | R02、R15 | 上传、五例、最近研究表在一个工作台 | 可用 | 三者都在。实站样例卡有选择、来源、放大三个动作，最近研究在资料说明及提示下方；对齐时看首屏到最近记录的距离。 |
| [P08 · 02b-sample-source](../../product/screens/02b-sample-source.png) | R02、R07 | 从示例卡查看来源及散列 | 可用 | 实站用来源对话框取代小浮层，内容换为 NIH 登记与真实处理来源。 |
| [P09 · 02c-sample-zoom](../../product/screens/02c-sample-zoom.png) | R02、R06 | 放大示例，关闭回卡片，预览不分析 | 可用 | 独立只读预览已有。比对弹窗的图片占比、关闭按钮和返回原卡位置。 |
| [P10 · 03-confirm](../../product/screens/03-confirm.png) | R02、R03 | 确认图像、范围、拟用模型、演示场景 | 取舍 | 有影像、视位、模型、样例问题、数据去向及勾选。故障演示开关留在隔离验证；普通站用真实配置。 |
| [P11 · 03b-confirm-checked](../../product/screens/03b-confirm-checked.png) | R03、R04 | 确认正位后启用开始 | 可用 | 勾选与开始在资料卡之后，启动才建 Run。操作具备；对图调整按钮与勾选的阅读距离。 |
| [P12 · 03c-confirm-payload](../../product/screens/03c-confirm-payload.png) | R03、R17 | 展开外发内容，列出区域、影像身份等字段 | 取舍 | 有「查看数据去向」。显示获准的结构化字段；当前许可决定实际外发集合。旧图的载荷不能直接搬入。 |

## 进度、结果与影像

[当前实现](../../../apps/web/src/Research.tsx) · [对应验证](../v0.23/LEAD-REPORT.md)

| 图号 / 原图 | PRD | 原图可做什么 | 结论 | v0.24 的实际行为、差异或复测点 |
| --- | --- | --- | --- | --- |
| [P13 · 04-analyzing](../../product/screens/04-analyzing.png) | R04、R18 | 等待解释前可识别视觉阶段，避免使用尚未生成的成果 | 可用 | 有五阶段进度、当前状态和操作门禁；开发站完成后要点「查看分析结果」，正式构建过渡行为另列。 |
| [P14 · 04b-partial-vision-ready](../../product/screens/04b-partial-vision-ready.png) | R04、R07 | 视觉结果已到、解释仍生成时，同屏先读五项 | 部分 | 保留先到的 Evidence 已有验证；主目录开发入口的进度态仍渲染阶段清单。以延迟解释复验用户无需退出进度即可读五项。 |
| [P15 · 05-result](../../product/screens/05-result.png) | R05、R08 | 整图「本次结果说明」带句子引用，下接依据与限制、勾连原图与右侧当前发现 | 部分 | 实页只有逐项机器稿、共同说明、教学问题和本地解释。缺本次研究的连贯总述。1440×900 首屏连解释标签都看不到。先补内容和身份，再调位置。 页头缺原型中的样例名、5/5 可用计数和集中「模型与来源／评价」入口；重新分析实际在运行历史区。 |
| [P16 · 05b-overlay-all](../../product/screens/05b-overlay-all.png) | R06、R07 | 主图可一键叠加全部区域并显示图例 | 依赖 | 独立全屏查看器支持经核区域和合成框；主结果画布没有同等叠加，五张真实样例没有核实区域。 |
| [P17 · 05c-overlay-selected](../../product/screens/05c-overlay-selected.png) | R06、R07 | 点选发现，仅显示对应区域；该项空则清除框 | 依赖 | 当前项入口在依据抽屉转全屏，合成验证有切换。普通主画布缺随选项切换；真实正例待证。 |
| [P18 · 05d-evaluation](../../product/screens/05d-evaluation.png) | R08、R17 | 点「评价」同时看来源正确、解释忠实、医学评价三项 | 部分 | 现有来源、工程 Check 和能力限制分散在不同位置。缺图中可从结果直接打开的三项评价说明及其各自的证据状态。 |
| [P19 · 05e-tooltip](../../product/screens/05e-tooltip.png) | R06、R19 | 工具悬停提示、复位、适应、全屏和阅读区展开控制 | 部分 | 缩放、复位、适应和查看原图已有；原型将影像及阅读区控制并列，实页为内嵌与全屏两套工具，需核对提示和阅读区展开。 |

## 证据与知识抽屉

[当前实现](../../../apps/web/src/KnowledgeDrawer.tsx) · [对应验证](../v0.19/LEAD-INTEGRATION.md)

| 图号 / 原图 | PRD | 原图可做什么 | 结论 | v0.24 的实际行为、差异或复测点 |
| --- | --- | --- | --- | --- |
| [P20 · 06-evidence](../../product/screens/06-evidence.png) | R05、R07 | 依据抽屉同时读原始输出、区域类型、侧别，底部提供后续动作 | 部分 | 现有原值、模型及原图入口，区域证据在另一查看器，侧别为固定无数据说明。与可用区域同一处核对的体验待补。 抽屉缺原型底部「回到解释／针对这项提问」两步快捷操作。 |
| [P21 · 06b-knowledge-drawer](../../product/screens/06b-knowledge-drawer.png) | R10、R11 | 知识抽屉有概念答案、来源、本图依据及「继续追问这个概念」 | 部分 | 实点气胸抽屉可看原文、切依据、加入摘要、转知识库。抽屉内没有接续问答输入框。 |
| [P22 · 06c-evidence-source](../../product/screens/06c-evidence-source.png) | R07、R11 | 展开同一抽屉读来源、完整散列、处理、坐标与快照 | 部分 | 详情有两份散列、预处理、Run 和时间；坐标与来源在全屏详情。缺一步内可读的完整链路，真实坐标另待资料。 |
| [P23 · 06d-knowledge-empty](../../product/screens/06d-knowledge-empty.png) | R11、R18 | 抽屉无匹配，保留问题，可重试，解释为何不能加入摘要 | 部分 | 条目暂缺或未配置会提示，缺条目时隐藏摘要操作；抽屉无对话输入，缺原问题、同处重试和禁用原因。独立库无匹配是另一状态。 |
| [P24 · 06e-knowledge-failed](../../product/screens/06e-knowledge-failed.png) | R11、R18 | 抽屉读取失败可重试，保留所问内容，错误不能入摘要 | 部分 | 有读取失败与重试，摘要受有效条目约束。缺抽屉内问题与其恢复，需和 P21 一并验。 |

## 核对与人工复核

[当前实现](../../../apps/web/src/Research.tsx) · [对应验证](../v0.20/LEAD-REPORT.md)

| 图号 / 原图 | PRD | 原图可做什么 | 结论 | v0.24 的实际行为、差异或复测点 |
| --- | --- | --- | --- | --- |
| [P25 · 07-checks](../../product/screens/07-checks.png) | R08、R19 | 待核对区区分证据缺口及核对动作，并可定位 | 部分 | 有工程问题列表、引用与数值规则和定位。当前列表以规则问题为主，未见原图两类任务及对低值误读的同屏核对引导。 |
| [P26 · 07b-checks-located](../../product/screens/07b-checks-located.png) | R08、R09 | 从问题跳到具体句子并在句下显示原值、区域、侧别、快照 | 部分 | 可切标签、高亮该 E 项并展示匹配编号和四位分数。定位键是发现编号；同项多句的精确定位及完整句下依据仍缺。 |
| [P27 · 08-review](../../product/screens/08-review.png) | R09、R12 | 五项四态复核、复核对象、理由及整体备注 | 可用 | 按发现逐项复核可用；实际为较长编辑卡，和原图五行意见表、图像常驻的密度不同。 |
| [P28 · 08b-review-doubt](../../product/screens/08b-review-doubt.png) | R12、R18 | 存疑后在本行写理由 | 可用 | 选项、理由和草稿持久化已有；实例说明与区域只能来自真实依据。需保持理由和选项相邻。 |
| [P29 · 08c-compare](../../product/screens/08c-compare.png) | R09、R19 | 对照机器与人工文字，识别逐句变化 | 可用 | 已有按发现的句级差异；入口在复核和历史，排布与原型的整段双栏对照不同。 |
| [P30 · 08d-interp-editing](../../product/screens/08d-interp-editing.png) | R09、R12 | 解释标签就地编辑，首个字符变化就切换到全局草稿 | 部分 | 句子编辑在人工复核；编辑器先保留局部输入，应用句子后进入父级正文。原图的首次键入全局联动需补。 |
| [P31 · 08e-interp-edited](../../product/screens/08e-interp-edited.png) | R09、R13 | 编辑后页头、解释、问答同时显示同一草稿身份 | 部分 | 有草稿、同步状态和可选正文。解释区继续显示机器原稿，追问使用显式选择；缺原图三处同一正文的即时提示。 |
| [P32 · 08f-checks-stale](../../product/screens/08f-checks-stale.png) | R08、R09 | 改稿后待核对标签显示旧检查失效 | 部分 | 检查绑定与草稿区提示已具备；实页待核对标签专门显示机器原稿 Check。需将当前看的正文与这个 Check 的适用对象放在一起。 |
| [P33 · 08g-review-reason-error](../../product/screens/08g-review-reason-error.png) | R12、R18 | 未填理由时就近报错并阻止保存 | 可用 | 有必填校验、保留输入与错误定位。视觉上对齐提示与该发现，不能只在页顶报错。 |
| [P34 · 08h-leave-unsaved](../../product/screens/08h-leave-unsaved.png) | R12、R18 | 离开编辑时留在原处、放弃或保存再离开 | 可用 | 有草稿导航守卫；重新分析、历史与路由适用流程有回归。确认框位置和动作次序按现交互约定。 |

## 追问与会话

[当前实现](../../../apps/web/src/Followups.tsx) · [对应验证](../v0.21/LEAD-REPORT.md)

| 图号 / 原图 | PRD | 原图可做什么 | 结论 | v0.24 的实际行为、差异或复测点 |
| --- | --- | --- | --- | --- |
| [P35 · 09-chat-empty](../../product/screens/09-chat-empty.png) | R10、R19 | 空会话标明正文身份，提供不带固定数值的建议问题 | 可用 | 正文选择、建议问题与输入可用；实页还有依据及外部验证区，空态层级较重。 |
| [P36 · 09b-chat-round1](../../product/screens/09b-chat-round1.png) | R07、R10 | 第一轮根据本 Run 作答，可打开所引依据 | 可用 | 样例 1 的 E4 回答和引用可回看。本地回答把原始长小数及限制再重复一次，数值正文和详情层级需调整。 |
| [P37 · 09c-chat-knowledge](../../product/screens/09c-chat-knowledge.png) | R10、R11 | 概念追问给出知识引用，可回原文 | 可用 | 本地知识与混合问答可打开 K 快照；真实服务质量和连续性另行核验，不由此屏证明。 |
| [P38 · 09d-chat-summary](../../product/screens/09d-chat-summary.png) | R10、R13 | 本条回答可加入、撤销摘要并同步状态 | 可用 | 实页样例 1 显示「撤销加入摘要」，版本内能读到该条；计数和入口位置与原图另对齐。 |
| [P39 · 09e-persistent-ask](../../product/screens/09e-persistent-ask.png) | R10、R19 | 人工复核时视窗底部始终可输入问题 | 部分 | 跨标签共用追问组件已有，入口在页面内容流。原型把当前正文和输入固定在阅读/编辑区底部，实页长内容下可见性不同。 |
| [P40 · 09f-persistent-answer](../../product/screens/09f-persistent-answer.png) | R10、R19 | 发出问题转到对应会话，给出该轮回答 | 可用 | 本地流程与对应正文切换已有；实际外部服务连续两轮单列待验。 |
| [P41 · 09g-chat-others](../../product/screens/09g-chat-others.png) | R10、R14 | 切回机器稿，提示其他正文还有多少对话 | 部分 | 可选正文与只读查看会话。原型的其他身份消息提示、当前会话旁计数及就地分区展示需单独核对。 |
| [P42 · 09h-summary-list](../../product/screens/09h-summary-list.png) | R11、R13 | 摘要清单能看类型、内容、来源并移除，避免重复 | 可用 | 有摘要清单和撤销、去重；清单主要在复核内，原型在对话中可直接展开弹层。 |
| [P43 · 09i-chat-others-expanded](../../product/screens/09i-chat-others-expanded.png) | R10、R14 | 展开其他版本的只读对话，保持当前上下文 | 可用 | 已有历史会话读取与引用，现通过正文选择及只读入口；原图是在当前对话下展开。 |
| [P44 · 09j-chat-pending](../../product/screens/09j-chat-pending.png) | R10、R18 | 已发待答时防重、显示等待 | 可用 | 已有等待与防重回归；普通站回复往往很快，本轮未人为延迟，没有同态实页截图。 |
| [P45 · 09k-chat-send-failed](../../product/screens/09k-chat-send-failed.png) | R10、R18 | 问题发送失败保留原文，可重试或删除 | 可用 | 可重试、删除失败问题，失败轮不进入有效上下文。故障沿用组件／隔离证据。 |
| [P46 · 09l-chat-retry-ok](../../product/screens/09l-chat-retry-ok.png) | R10、R18 | 重试成功后读取正常回答和引用 | 可用 | 本地成功重试已有回归。需对齐旧错误在会话中的可见方式；真实服务验收仍单列。 |

## 保存与检查

[当前实现](../../../apps/web/src/FormalSave.tsx) · [对应验证](../v0.20/LEAD-REPORT.md)

| 图号 / 原图 | PRD | 原图可做什么 | 结论 | v0.24 的实际行为、差异或复测点 |
| --- | --- | --- | --- | --- |
| [P47 · 10-save-checking](../../product/screens/10-save-checking.png) | R08、R13 | 保存成功先显示正式版，随后 Check 独立等待 | 可用 | 同版 Check 状态已有，实页在复核／版本区展示，瞬态采用保存回执及检查证据。 |
| [P48 · 10b-save-saved](../../product/screens/10b-save-saved.png) | R13、R14 | 正式版保存时间、检查完成及待核对数可查 | 可用 | 已保存状态与问题详情可读；当前复核页可同时出现重复的「最新正式版本」，应合并状态提示。 |

## 导出、历史与重新分析

[当前实现](../../../apps/web/src/Report.tsx) · [对应验证](../v0.22/LEAD-REPORT.md)

| 图号 / 原图 | PRD | 原图可做什么 | 结论 | v0.24 的实际行为、差异或复测点 |
| --- | --- | --- | --- | --- |
| [P49 · 11-export](../../product/screens/11-export.png) | R14、R16 | 导出预览锁定追溯信息，五项、AI 正文、人工意见可独立选择 | 部分 | 实页可选中／取消「影像来源和模型」，且以一个「五项结果和复核」栏目合并原型三项。版本及 Check 仍固定。需补锁定字段和独立裁剪。 |
| [P50 · 11b-history-menu](../../product/screens/11b-history-menu.png) | R14、R15 | 历史菜单按运行与版本分组 | 可用 | 分组和只读版本跳转都有；原型是标题栏就地菜单，现用运行历史区／版本入口。 |
| [P51 · 11c-history-banner](../../product/screens/11c-history-banner.png) | R13、R14 | 旧版横幅明确只读、有返回当前或续编路径 | 可用 | 有历史详情、返回最新和从旧版续编；原型在研究主面板内切换并用横幅标出。 |
| [P52 · 11d-export-scrolled](../../product/screens/11d-export-scrolled.png) | R16、R19 | 长报告逐条显示引用，可仅在本次排除，重开恢复默认 | 部分 | 可选摘要条目并保留快照；现按身份和 Check 在 sessionStorage 记住选择，有手动恢复完整展示。重新打开默认与原图不同。 |
| [P53 · 11e-export-draft](../../product/screens/11e-export-draft.png) | R13、R16 | 草稿态预览明确告知导出已保存版本，可返回保存 | 可用 | 实页报告先选正式版本和 Check，并提示草稿不纳入；入口路径比原图直接从草稿弹出更长。 |
| [P54 · 11f-rerun-modal](../../product/screens/11f-rerun-modal.png) | R04、R12 | 有草稿重跑前提示，取消或确认新增运行 | 可用 | 现有保存／放弃／取消和显式重新分析，旧成果保留；与图中主按钮措辞和排序不同。 |
| [P55 · 11g-run-b-analyzing](../../product/screens/11g-run-b-analyzing.png) | R04、R18 | 新一次运行有独立编号，旧结果保留，等待解释 | 可用 | 运行分组及新流程防串用已有；进度在独立区展示，旧图 A/B 改为运行次数。 |
| [P56 · 11h-run-b-result](../../product/screens/11h-run-b-result.png) | R04、R14 | 新运行有独立结果、解释总述和依据 | 部分 | Run、Evidence 和逐项解释独立；新 Run 同样缺对应本次影像的结果总述，随 P15 验两次运行。 |
| [P57 · 11i-history-two-runs](../../product/screens/11i-history-two-runs.png) | R14、R15 | 同图两个 Run，版本各自归属 | 可用 | 多个 Run 和各自版本读回有累计证据；现用分组区和版本页，原型为标题栏菜单。 |
| [P58 · 11j-export-print](../../product/screens/11j-export-print.png) | R16、R18 | 在导出窗切到纸张预览，随后打印／另存 PDF | 部分 | 已有 Chromium PDF 实物和打印动作；没有原图独立的印刷排版预览标签。v0.24 原生取消面板未测。 |
| [P59 · 11k-export-json](../../product/screens/11k-export-json.png) | R13、R16 | 可切到 JSON 看完整散列、原值和快照并下载 | 可用 | 有「查看 JSON」折叠及完整下载，实页还含展示选择元数据；视觉为报告内折叠。 |
| [P60 · 11l-export-failed](../../product/screens/11l-export-failed.png) | R16、R18 | 下载失败给重试和替代打印，记录不受损 | 可用 | 有下载、打印异常及授权再核；恢复有组件证据。需要在实际失败场景核对提示和两个操作是否同处。 |

## 影像记录

[当前实现](../../../apps/web/src/Images.tsx) · [对应验证](../v0.15/LEAD-REPORT.md)

| 图号 / 原图 | PRD | 原图可做什么 | 结论 | v0.24 的实际行为、差异或复测点 |
| --- | --- | --- | --- | --- |
| [P61 · 12-records](../../product/screens/12-records.png) | R14、R15 | 记录列表可按名称或编号搜，行内有缩略图，可直接回到最近保存成果 | 部分 | 当前有状态、来源、日期、版本与操作；实页无关键词框与缩略图，「查看」先去记录详情。缺关键词检索和快捷回最近正式版。 |
| [P62 · 12a-records-after-archive](../../product/screens/12a-records-after-archive.png) | R15、R18 | 归档一条后从活动列表消失，计数变化 | 可用 | 归档、确认和两个集合计数已有；截图的顶部短反馈与现页操作反馈待外观对齐。 |
| [P63 · 12b-records-archived](../../product/screens/12b-records-archived.png) | R15、R18 | 查看已归档列表，可恢复且不重复编号 | 可用 | 已归档切换及恢复可用。受当前账号约束，实际归档集合可为空。 |
| [P64 · 12c-records-filter](../../product/screens/12c-records-filter.png) | R15、R19 | 组合筛选和排序同时可配，支持记录关键词 | 部分 | 有状态、来源、创建日期和创建／更新时间排序；缺名称／编号条件，原图的保存时间口径也与现实现不同。 |
| [P65 · 12d-records-empty](../../product/screens/12d-records-empty.png) | R15、R18 | 按关键字或筛选后空结果，能清空条件 | 部分 | 筛选无匹配和初始空列表已区分；原图演示的关键字无匹配流程缺输入入口。 |
| [P66 · 12e-rename](../../product/screens/12e-rename.png) | R15、R19 | 改显示名，不动编号和历史 | 可用 | 行内启动重命名弹窗，身份与旧成果可追溯。弹窗层次和提交动作待对图。 |
| [P67 · 12f-rename-error](../../product/screens/12f-rename-error.png) | R15、R18 | 名称为空时报错，已输入内容保留 | 可用 | 有校验和错误恢复；隔离数据验证，未对用户现存记录制造失败。 |
| [P68 · 12g-records-restored](../../product/screens/12g-records-restored.png) | R15、R18 | 恢复成功明确告知数量，返回原集合后可查 | 可用 | 恢复和计数回查已有；原图顶部反馈含计数，实页用列表计数及操作反馈。 |
| [P69 · 12h-records-unarchived](../../product/screens/12h-records-unarchived.png) | R15、R19 | 回到未归档列表验证行和数量 | 可用 | 模式和计数保持，列表可重查。需保留同一记录身份作为复测键。 |
| [P70 · 12i-records-load-failed](../../product/screens/12i-records-load-failed.png) | R15、R18 | 读列表失败仍保留筛选并可重试，避免误示空表 | 可用 | 错误与空态分开，重试／无效游标恢复已有。沿用失败分支验证。 |

## 知识库与指南

[当前实现](../../../apps/web/src/KnowledgeLibrary.tsx) · [对应验证](../v0.21/LEAD-REPORT.md)

| 图号 / 原图 | PRD | 原图可做什么 | 结论 | v0.24 的实际行为、差异或复测点 |
| --- | --- | --- | --- | --- |
| [P71 · 13-knowledge](../../product/screens/13-knowledge.png) | R11、R19 | 独立知识问答、常用概念快捷项、引用与继续追问 | 部分 | 实页是关键词检索、条目阅读和来源，可带回研究。缺独立概念对话的继续追问及一组可点的常用概念。 |
| [P72 · 13b-knowledge-history](../../product/screens/13b-knowledge-history.png) | R11、R14 | 知识历史记录问题和回答，可重开并定位出处 | 部分 | 现有「我的阅读历史」能打开知识条目版本。条目访问与独立问题／答案会话有区别；后者随 P71 补验。 |
| [P73 · 14-guide](../../product/screens/14-guide.png) | R02、R17 | 指南给完整研究路径、边界与下一步 | 可用 | 已能从指南定位样例、实际运行、正式版报告。指南入口在工作台与账户菜单；原型使用侧栏常驻入口和时间线。 |
| [P74 · 14b-guide-lower](../../product/screens/14b-guide-lower.png) | R17、R19 | 指南下部有逐标签评价表、可展开 FAQ、数据处理说明 | 部分 | 有分数解释、故障及数据去向说明。缺五项评价对象／来源／数据范围／结果与限制表，以及原图 FAQ 条目。 |

## 上传与异常

[当前实现](../../../apps/web/src/Research.tsx) · [对应验证](DEV-REPORT.md)

| 图号 / 原图 | PRD | 原图可做什么 | 结论 | v0.24 的实际行为、差异或复测点 |
| --- | --- | --- | --- | --- |
| [P75 · 15-upload-error](../../product/screens/15-upload-error.png) | R02、R18 | 错误上传说明原因，可更换文件或改选样例 | 可用 | 有格式、解码、大小等失败和重选；原型在工作台上方显示整行错误，实页需保留替代入口可见。 |
| [P76 · 15b-upload-confirm](../../product/screens/15b-upload-confirm.png) | R02、R03 | 个人 PNG/JPEG 经确认后可同链分析 | 部分 | 上传、预览、权限和确认都有；普通应用 CV 只接收已登记 sample 来源，upload 路径不会拿到同样的真实结果。属 PRD 明文缺口。 |
| [P77 · 16-missing](../../product/screens/16-missing.png) | R05、R08 | 单项缺失明确原因、可用项数和独立评价，仍能读其余四项 | 部分 | 已有 null、缺失显示及 E3 隔离问答。实页缺 4/5 状态与原型同等明确的逐项评价，需核对机器稿和报告不将缺项写为零。 |
| [P78 · 17-interp-failed](../../product/screens/17-interp-failed.png) | R04、R18 | 解释失败时保留五项，显示无正文与重试 | 可用 | 同 Run 恢复有隔离证据。主目录进度页进入失败结果可读，重试按钮统一写「重试未完成阶段」。 |
| [P79 · 18-check-failed](../../product/screens/18-check-failed.png) | R08、R18 | Check 失败仍可人工复核保存，随后对正式版独立检查 | 可用 | 已有受条件约束的保存及独立检查；工程失败与保存回执分别显示。随 P15 总述补测有正文而 Check 失败。 |
| [P80 · 19-vision-failed](../../product/screens/19-vision-failed.png) | R04、R18 | CV 失败不产生解释，能重试或更换图片 | 部分 | 有失败阶段、同 Run 重试和技术错误。现结果失败区无图中并列的「更换图片」快捷动作，可回工作台重新选。 |
| [P81 · 19b-vision-failed-detail](../../product/screens/19b-vision-failed-detail.png) | R04、R18 | 展开失败详情看阶段、错误码和恢复方式 | 可用 | 有「查看错误详情」及可识别错误码；现放在结果失败区，开发进度视图需先切到结果。 |
