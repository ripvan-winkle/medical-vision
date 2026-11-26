# Medical Vision 当前任务

任务状态按[功能交付与完成标准](../AGENTS.md#功能交付与完成标准)记录。生产验收通过后标记「开发完成」，中间进度写明实际阶段与证据。

**2026-11-26 v0.56 同图聊天已接单，正在开发。** 主目录 `dev` 已快进到 `c4a6a37`，与 `origin/dev` 一致。原未提交文件已备份，v0.56 计划及 v0.54 历史记录已保留。Vision Dev 正实现普通问 E3 分数、增强问含义、独立检索出处及逐轮原文的首条路径，Lead 负责接口核对和独立验收。知识侧出处意图原来依赖父轮，新路径须在隔离服务验证。[版本开发包](versions/v0.56-image-chat.md)

- **首条隔离路径与实际 Milvus 配对联验通过。** Lead 复跑三条定向用例。Vision Dev 经同一普通会话的 API 验证两轮独立 RAG，无父操作读取。两轮分别读回签名进度和当轮原文，未重复提交。生成使用模型替身，浏览器与真实模型待验证。前端清理和边界用例仍在开发。
- **真实浏览器三轮已通过，长回答流式待验。** Lead 独立复跑前端 376 项及生产构建，封存补丁的后端和生产工厂 62 通过、5 跳过。同一普通账号的真实 Qwen、两次独立 Milvus RAG、逐轮原文及刷新同操作均通过。独立复核桌面和 390px 的快捷提问及旧按钮移除。两次真实 E3 各一段，另验真实长回答的多段流式及代理转发后再签收整版。
- **RAG 预览窄修已提交验收。** 旧候选可复现时间线落后导致首段无处渲染。Dev 的窄修在同操作上补过渡消息，隔离两跳回放已见 14 → 27 字，刷新同 ID 且仅一次 POST。Lead 独立复跑并协调一笔新真实隔离复验。旧操作保留，整版尚未签收。
- **真实复验被隔离测试台拦住。** 两侧对账无持久回合、无生成调用，许可已关闭。Dev 已修复临时发送保护，离线核实正确 ID 首次通过、重复拒绝、错 ID 与已过期许可拒绝。准备新记录与独立操作复验，原操作保留。
- **Lead 独立开发验收通过。** 新真实隔离 RAG 一次提交、两段均在应用终态前可见，逐条原文和刷新同操作通过。普通 Qwen 的真实增量、同图三轮、桌面与 390px、断线续读以及封存候选回归的证据已齐。生产部署与验收待完成。

**2026-11-26 追问等待反馈与真实流式输出。** 普通 Qwen 和修订后的 RAG 在各自真实样例中均有两次浏览器预览更新，刷新只读原操作。RAG 两条原文均为 200，供应商实际调用一次。生成中断线与刷新由分时模型替身单独验证。Lead 已验收 `b09916a` 上的集成候选，保留远端服务能力及旧回执修复。隔离复测前端 375 通过并完成构建，后端 61 通过、5 跳过。现有生产配置要求 RAG，另有 Owner 要求生产续问与原文通过后才签发 v0.55 构件。当前工作按 v0.54 冻结指令保留现网。[追问验收条件](versions/v0.55-demo-reading-flow.md#2026-11-26-owner-补充追问验收)

**2026-11-25 v0.55 研究结果阅读与报告直达立项。** Owner 要求整理知识增强可用性入口、成功结果阅读层次及报告自动展示。保留五项原始分数、逐项说明与依据。Owner 已冻结 v0.54 并要求立即开发 v0.55。dev 实现、自测、Lead 独立代码审查及普通账号样例 1 本机复验已完成。P100 只读发布检查为 `68b3123`、`0|0|1`，冻结的旧待结算操作使正式切换门禁未通过。v0.55 待生产部署和验收。[版本计划与验收条件](versions/v0.55-demo-reading-flow.md)

**v0.54 当前冻结。** 保留原操作与生产只读配置，暂停该版本的修复、切换和生产双轮验证。下列记录保留历史过程。

**2026-11-24 公网演示修复立项。** 已在公网样例 2 核对两路未配置和侧别问句答成分数。Vision Lead 按 v0.52 本图侧别、v0.53 公网 Qwen、v0.54 公网知识增强逐版交付，知识服务由 Medical LLM Lead 联验。[版本计划与公网验收](versions/v0.52-v0.54-public-demo.md)

- **v0.52 已发布并通过公网复验。** P100 仅更新 Vision API 到 `990865b`，远端 `main` 已快进。样例 2 的新侧别题直答现有资料无法判断左右，通用解剖对照答胸膜腔并可打开本机 K3。生产 Qwen 和知识增强后续单独接线，仍显示未配置。[发布与逐轮复验](versions/v0.52-v0.54-public-demo.md#2026-11-24-v052-公网发布与复验)
- **v0.53–v0.54 开发验收通过，目标发布和公网实测待验。** 生产工厂已支持私有 Qwen 配置及 TLS 签名知识服务。隔离环境通过首问、沿轮出处、原文、权限与断线查回。目标 API 容器仍需验证私有签名链路和 E3 资料后，才能从公网逐轮对账真实检索与生成。[开发验收](versions/v0.52-v0.54-public-demo.md#v053-与-v054-开发验收) · [部署配置](deployment/production-package-b.md#公网通用教学追问)

**2026-11-23 v0.51 账号重构交 Vision Lead 执行。** 管理员直接建号，移除推荐账号与邀请码流程，打通 admin/user 的同等业务权限。开发、生产的两号建号与实登分别验收。[实施计划与验收矩阵](versions/v0.51-account-management.md)

- **v0.51 本机双角色验收通过。** 原业务库已做配套备份并迁移至 027，两号保留原 ID 和密码。15173 分别以 admin 和 user 实登并完成本人样例 2 的真实 Qwen、RAG、原文及固定报告。生产部署包隔离验收通过。目标 HTTPS 的两号未全部达到预期，待受信生产运维入口到位。[Lead 验收](acceptance/v0.51/LEAD-REPORT.md)

**2026-11-22 v0.50 正式报告与跨项追问复验通过。** 按 Owner 确认，五项首屏保留原始分数。已正式保存的旧、新 v1 可直接从影像记录打开，新增未保存编辑仍有离开提示。普通账号用新样例 2 从气胸换问积液位置，原话和同义问在 Qwen、知识增强两侧均得到切题正文；沿知识回答问出处后，页面可打开本轮 NHLBI 原文。[逐轮结果与报告链接](acceptance/v0.50/REPORT-AND-CROSS-ITEM-RECHECK.md)

**2026-11-22 五项结果阅读收尾通过。** 首屏逐项说明术语及本图资料，区分示例原标注列出、原标注未列与本人上传。原分和展开原因在「查看模型解读」中核对。普通账号的样例 2 与同图无标注上传均已独立实测。此条取代旧测试卡对阈值配色的要求。[逐项验收及运行链接](acceptance/v0.50/FIVE-FINDINGS-READING.md) · [当前测试卡](acceptance/v0.50/TEST-CARD.md)

**2026-11-22 v0.50 三项收尾通过，已交 Winkle 统一测试。** 普通受邀账号在同一条新样例 2 关、开知识增强各问一次气胸表现与气短原因。Qwen 回答两部分；知识增强先答队列研究支持的症状，单列缺少机制资料。沿轮追问出处，正文直接给出文章和段落，两轮的原文均已实点核对。E4 复核暂存后离开、返回读回、再编辑时保护输入，以及正式 v1 报告返回后离开均通过。[本次运行](http://127.0.0.1:15173/runs/d4ed14b8-5f4f-4a0d-b65d-51f55b85226a) · [逐项验收](acceptance/v0.50/UNIFIED-SAMPLE-2.md) · [统一测试卡](acceptance/v0.50/TEST-CARD.md)

### v0.50 本机受邀候选已交付，待 Winkle 统一测试

2026-11-22，应用候选 `0d1912f`。普通受邀账号在统一入口实走样例 2，从登录、双路追问和当轮原文到复核、固定报告、JSON 与三页 A4 PDF；旧报告逐字节一致。实际知识服务中断后，同一正文可查回未送达的原问题并继续提问。数据库与影像成套恢复、隔离回退和候选镜像身份见工程记录。v0.49 保留为条件版，等统一测试或首次使用反馈再决定。[打开工作台](http://127.0.0.1:15173/) · [统一测试卡](acceptance/v0.50/TEST-CARD.md) · [Owner 穿行](acceptance/v0.50/OWNER-ACCEPTANCE.md) · [Lead 工程记录](acceptance/v0.50/LEAD-REPORT.md)

**首次使用反馈 02 · 本机可继续邀请试用。** 原用户连问两次气胸症状、两次只得 E4 分数的问题已在普通新邀请账号的样例 2 实测修复。关开关得到真实 Qwen 正文，开开关命中研究资料且能点回当轮原文。心影增大的额外问法也已浏览器复验。超阈值分数、五项依据解读和复核表单的页面回修已上线至本机；新用户是否更容易理解，继续观察。[复现与逐轮签收](acceptance/v0.48/FIRST-USE-02.md) · [日常试用与重启](operations/invited-followup-trial.md)

### 首次使用反馈与部署收尾（2026-11-22，v0.47 与 v0.48 已完成本机验收）

已记录 1 位首次使用者的自然追问、连续看片意愿及人工复核困惑。Vision Lead 带 Dev 先做 v0.47 双路三问，签收后推进 v0.48 人工复核。v0.49 暂缓到下一轮首次体验，部署准备可并行。正式三人主持任务沿用原计数。[反馈原话、分版及验收](versions/v0.47-v0.50-first-use.md)

v0.47 已通过 Owner 双路三问验收。真实开启侧两轮按各自操作回点到 E5 r3 原文，第二轮原失败经只读查回恢复，本图问答留在 Vision。[样例 1 六格签收](acceptance/v0.47/OWNER-ACCEPTANCE.md)

v0.48 已通过 Lead 桌面与 390px 工程复验。独立走通同图跳过、草稿保留、只评一项、保存及网页、JSON 与 A4 PDF 对账。首次使用者的理解情况待真人观察。v0.49 继续暂缓。[独立验收](acceptance/v0.48/LEAD-ACCEPTANCE.md)

Owner 在统一入口用普通账号复走样例 1，同图跳过可继续追问。只评 E4 后，固定报告与实下载 JSON 均保留机器原句、本人意见和理由。v0.48 工程验收收口，首次使用者观察待补。[Owner 验收](acceptance/v0.48/OWNER-ACCEPTANCE.md)

### 五项共用知识增强开关（2026-11-21 收口）

Owner 已批准 v0.44 五项资料入 Milvus、v0.45 关闭走 Qwen／开启走自由 RAG、v0.46 跨项续问和样例 2 双路验收。medical-llm Lead 与 Vision Lead 分别带 Dev 交付。E3 校准继续单独跟踪。[分版计划与 Owner 复走标准](versions/v0.44-v0.46-five-label-rag.md)

v0.44 检索资料已验收。Medical LLM V6.5 核对五份、十段，五项首位、跨项、无命中、精确原文与撤权均通过。已对齐专用身份和回点合同，正式签名 HTTP 与普通页面联合验收进入 v0.45。[v0.44 验收](acceptance/v0.44/CLOSEOUT.md)

早期关闭侧预验使用合成记录：真实北京 Qwen 请求 1 次，知识检索 0 次。该阶段同时验过开启侧服务尚未配置时的提示和输入保留。后续样例 2 的真实双路结果及 Owner 在统一入口的独立复核已归档。[单侧预验](acceptance/v0.44/VISION-QWEN-PREFLIGHT.md) · [Owner 复核](acceptance/v0.46/OWNER-SAMPLE2.md#owner-在统一入口的独立复核)

v0.45 关闭侧术语已通过隔离真调用和普通受邀账号在统一入口样例 2 的复走。两次语义复验均按「积液、气胸」顺序作答，出站分数均为空，知识查询均为 0。开启侧的真实服务已在同一样例接通。[术语验收及操作对账](acceptance/v0.45/QWEN-TERMS-PREFLIGHT.md)

V6.6 正式签名与引用接线已通过夹具复验。样例 2 开启侧前两个候选均命中 Milvus。首次答案结构未通过，第二次通过两条原文回点但气胸回答缺少直接定义。两个首问共生成 2 次、832 tokens，均保留原操作。[样例 2 结果与验收顺序](acceptance/v0.46/OWNER-SAMPLE2.md)

v0.46 同一普通受邀样例 2 双路通过，保留 `cde637a` 已核对的两项定义及两条原文。续问发布锁回修 `94ecd2a` 通过离线对照和同提交 CI。新增一次真实气胸出处续问，核对父轮绑定、E4 原文、390px 刷新及新旧记录，207 tokens，零自动重试。首问、关闭侧和失败回执沿用。发送窗口关闭。补充验证范围及未跑的额外真实场景见 [样例 2 验收记录](acceptance/v0.46/OWNER-SAMPLE2.md)。

### MVP 研究流程收尾（2026-11-21）

五包已通过 Lead 技术复验及 Owner 样例 2 业务验收。Owner 在主目录候选 `82809a9` 的统一入口重新建档，核对了跨项续问、研究记录、真实 E3 双轮和两版报告实物。首次使用者实测另记。[Owner 签收与实物](acceptance/v0.43/MVP-RESEARCH-OWNER-RESULT.md) · [本机逐步验收](acceptance/v0.43/MVP-RESEARCH-OWNER.md) · [逐包验收计划](versions/mvp-research-handoff.md)

| 包 | 负责人和当前状态 | 候选与复验 |
| --- | --- | --- |
| 1 · 报告及作者归属 | Vision Dev 已交付，Lead 独立复验通过 | 同一 Run 的 v1、v2 分别绑定第 1 次 Check，实际 PDF／JSON 一致，旧报告原始响应逐字节一致。[验收记录](acceptance/v0.43/MVP-RESEARCH-LEAD.md#第-1-包报告及作者归属) |
| 2 · 跨项、续问与记录维护 | Vision Dev 已交付，Lead 独立复验通过 | 两轮 E3／E4 各自回点，摘要及本人记录按顺序恢复并与正式报告 JSON 一致。[验收记录](acceptance/v0.43/MVP-RESEARCH-LEAD.md#第-2-包跨项续问与记录维护) |
| 3 · 人工复核与阅读层级 | Vision Dev 已交付，Lead 独立复验通过 | 桌面和 390px 验证 E4 原句、理由、报告首屏及原位重读 Check。新续问聚焦原标注，旧答保持原内容。[验收记录](acceptance/v0.43/MVP-RESEARCH-LEAD.md#第-3-包人工复核与阅读顺序) |
| 4 · 示例问题前移 | Vision Dev 已交付，Lead 独立复验通过 | 五张样例在工作台、确认与结果说明题目一致。本人上传走独立身份。[验收记录](acceptance/v0.43/MVP-RESEARCH-LEAD.md#第-4-包示例问题前移) |
| 5 · 受邀用户知识增强 | 独立真实双轮、整链及统一入口复验通过 | 普通受邀页面已验真实双轮、原文回点和普通本机回答。常用入口已核实 `review_a` 权限，样例库更新至 026。Lead 与 Medical LLM Dev 合计真实生成 4 次。[联调记录](acceptance/v0.43/MVP-RESEARCH-LEAD.md#第-5-包真实服务联调) |

首次统一入口复走发现 E4 复核正文绑定旧占位，以及追问记录入口在空清单时不可见。两点已回修，Lead 和 Owner 已复验。Owner 两次新建样例各产生 2 次真实生成，加上前期联调 4 次，共 8 次。[回修与对账](acceptance/v0.43/MVP-RESEARCH-LEAD.md#复核正文和追问记录回修)

同图追问合并已通过 Lead 技术复验。Ego Lite 在桌面及 390px 验证普通问答与历史 E3 答复按时间排列、原运行与 v1 标识、证据标签清除、跨图隔离及会话复核后草稿保留。隔离替身实点两条固定问题、原文引用及撤权。统一入口回读了此前真实生成的两轮和原文，另一账号返回 404，旧固定报告摘要值一致。本轮真实生成 0 次。通用检索尚未配置，默认本机答复。无需迁移。[本机复走步骤](acceptance/v0.43/MVP-RESEARCH-OWNER.md)

### 独立身份文档核对（2026-11-21）

基于 `aa050e7` 核对前端入口、API 路由、依赖、配置样例和运行装配。当前认证路由只注册 Vision 本地登录、退出、查询会话、账号设置和受邀开通。更新 PRD、功能路线、P01–P06 差距清单和运行包说明，以两端各自管理账号及会话为准。原型与历史验收记录按原始证据保留。E3 知识联动沿用隔离服务授权。[身份需求](PRD.md#已决边界) · [E3 验收](acceptance/v0.42/LEAD-REPORT.md)

定向前端 54 项、隔离后端 27 项通过。两个新建合成账号获得独立会话，异号访问拒绝，退出后旧会话失效，另一账号仍可访问自己的研究。E3 替身验证双轮原文回点和撤权，v0.42 归档只读结果逐字节一致。外部服务未参与本轮复验。

### E3 胸腔积液单项试点 · v0.41 起

**v0.43 已通过 Owner 对数据准入与原分回退的验收。** V43-01 准入核查、V43-04 原分回退和外部 16 位 PNG 的离线合成验证已完成。V43-02 拟合与 V43-03 封存终测各有 0 名已核合格患者，待数据放行。深圳 44 张积液标阳片与 88 张同院报告正常对照片已完成实跑，低／中／高分别为 17／12／15 和 81／7／0。132 张已逐片复算。[本机验收步骤](acceptance/v0.43/OWNER-ACCEPTANCE.md) · [开发收口](acceptance/v0.43/CLOSEOUT.md) · [对照验收](acceptance/v0.43/SHENZHEN-CONTROL-LEAD-REPORT.md)

第一版进入 MVP 收尾。Owner 在统一工作台从样例 2 新建研究，完成逐句回证、本机追问、复核、固定报告及 JSON 导出。已逐项核对 19 条 PRD、81 张原型，重点保留单项解释同文、追问与导出路径、三位首次使用者实测（0/3）。[本轮实测、逐图对照及收尾建议](acceptance/v0.43/MVP-OWNER-AUDIT.md)

#### MVP 收尾执行

候选从 `e2e80b2` 起步。功能范围冻结，A、B 两包均经现有 Dev 自验和 Lead 主目录 `dev` 独立复验，待 Owner 收尾验收。[本机复走与验收结果](acceptance/v0.43/MVP-CLOSEOUT.md)

| 包 | 当前状态 | 开发与复验 |
| --- | --- | --- |
| A · 重点项解读（R05、R07、R08） | Lead 独立复验通过 | Dev 在隔离环境实跑五例。Lead 从主目录用 Ego Lite 复查五例的 10 个重点项、分数、入选原因和原标注。原 Owner 报告快照 SHA-256 前后相同。定向前端 24 项、后端合同 14 项通过，覆盖分数边界与缺失。[Dev 自验](acceptance/v0.43/MVP-A-DEV-REPORT.md) |
| B · 追问与报告（R10–R14、R16） | Lead 独立复验通过 | E3／E4 的建议和实际本机回答引用同步切换。三种正常保存路径均可进历史，保存后再编辑仍受保护；未确认回执和并发有自动回归。唯一已完成 Check 预选，多条由用户选。样例 2 人工 v1／Check 1 的预览、实际 JSON 和三页 A4 PDF 字段一致。[Dev 自验](acceptance/v0.43/MVP-B-DEV-REPORT.md) |
| 首次使用者观察 | 已有主持稿，实际 0/3 | Owner 可安排 1 位，另 2 位待协调。记录三分钟内独立辨认输出、来源和下一步，以及实际导出和用时。[主持稿](acceptance/v0.33/USER-REVIEW.md#给首次使用者的一次任务) |
| 受邀账号 RAG | 普通交付配置未启用 | `review_a` 的普通模式接口返回知识增强和 Qwen 均未配置。本轮采用本机普通追问。若后续启用知识增强，使用对应受邀权限走 E3 双轮并逐轮回点原文。历史隔离检索证据见 v0.42。 |

E3 校准数据另线跟进，普通应用继续显示原始研究分数。[Owner 审核](acceptance/v0.43/MVP-OWNER-AUDIT.md#mvp-收尾顺序)

Owner 指出手册第 3 步的跳转和切项难以复走。该步骤已改为一次 E3 的追问和依据核对。点击「追问本项」在当前标签打开面板，建议和输入先展示，发送后定位本次回答。主目录桌面实走发送和回点，390px 模拟视口核对首屏。[更新后的验收步骤](acceptance/v0.43/MVP-CLOSEOUT.md#owner-本机复走)

2026-11-20 已按 Owner 审定的英文稿发送至论文指定的数据联系人 Joseph Chang，发件箱已核对收件人和主题。当前待回信，技术状态为**待补证**。论文报告 600 张（286 阳、314 阴），Vision 已核合格的开发和封存终测患者仍各为 0。收到回执后，由 Vision Lead 核对用途、可执行环境、患者独立性、逐片成人 PA、同片专家阳阴参考及抽样证据，并记录「可启动获准的片级探索／待补证／可提交正式开发准入评审」。资料须留在来源方时，沿用域内代跑与聚合回执。[回执模板](acceptance/v0.43/E3-EXTERNAL-PRESCREEN.md#第一封回信怎么收) · [三种处理状态](acceptance/v0.43/E3-EXTERNAL-PRESCREEN.md#三种处理状态) · [域内代跑](acceptance/v0.43/E3-EXTERNAL-PRESCREEN.md#域内代跑聚合回执)

深圳低分组的标注面积中位数更小，仍有大面积低分个案，留待有同片参考时按这两种情况核查。[低分复算与复核重点](acceptance/v0.43/CLOSEOUT.md#低分标阳的区域核查)

Chang 回信作为并行资料入口。已核 X-Raydar 与 PadChest-GR 的公开资料和正式准入缺项。对冻结 worker 的 16 位 PNG 直接输入灰阶坍缩，新增离线转换工具，合成梯度转换后与 8 位对照的预处理像素和五项分数完全一致。待获准真实资料后核对来源的灰阶映射。[本机执行预检](acceptance/v0.43/E3-EXTERNAL-PRESCREEN.md#本机执行预检) · [并行资料路径](acceptance/v0.43/E3-EXTERNAL-PRESCREEN.md#并行资料路径与高位深输入)

2026-11-20，Owner 确认先看 E3 一项。Vision lead 接 v0.41，拆给 Dev 启动专家判读清单核对与 RAG 接口准备，分别提交人数缺口和隔离验证证据；medical-llm lead 负责规划固定课题、低权限角色、E3 资料与跨服务联调条件。v0.42 以真实双轮回证收口，v0.43 依独立数据决定 E3 能否展示；后续各版分别独立验收。[本轮执行与验收](versions/v0.41-v0.43-e3-pilot.md) · [已有弱标签结果](acceptance/rag-calibration-feasibility/README.md)

v0.41 已完成 Dev 交付并通过 Lead 隔离复验，待 Owner 签收。Lead 核对续问无新命中时仍回证首轮两段原文、撤权停止展示、并发同键只发起一次，以及按原操作查回原生状态。独立复算了已探索的 1,500 人及剩余的 3,437 名候选，当前已核合格的独立开发和最终测试各 0 人。E3 继续使用原始研究分数。[开发执行单](versions/v0.41/development-handoff.md) · [独立复验](acceptance/v0.41/LEAD-REPORT.md) · [数据准入复核](acceptance/v0.41/LEAD-DATA.md)

v0.42 通过 A1–A4 本机技术复验，Owner 于 2026-11-20 签收并授权发布到 `origin/dev`。普通页样例 2 的双轮均能回点本图 E3 和逐轮 PDF 原文，超时按原操作精确恢复，两个并发同键仅发一次。实际撤权和恢复在独立副本通过，旧引用持续 409，新修订可读。953 字原答逐字回证，390px 两条引用均可完整打开。两份 E3 PDF 由本机 V6.4 实际检索，生成使用回环替身。公网和外部模型另行验收。[v0.42 独立复验与签收](acceptance/v0.42/LEAD-REPORT.md) · [本机回访](acceptance/v0.42/LOCAL-REVIEW.md) · [v0.42 执行单](versions/v0.42/development-handoff.md)

v0.42 代码和签收记录已快进推送 `origin/dev`，交付提交 `843fbd0`。Vision 已核最终候选、同机入口和既有样例 2 的 UI 归属。最终 LLM 候选的联合冒烟见 v0.43 复查记录。

v0.43 准入核对排除了与历史评测重叠的全部 3,437 名候选。样例 2 已用最终提交组合走通普通页，两轮均能回到同次 E3 和对应知识原文，生成使用本机回环替身。[数据核对](acceptance/v0.43/DATA-NEXT-STEP.md) · [样例 2 联合冒烟](acceptance/v0.43/LEAD-REPORT.md#最终候选联合冒烟)

### v0.34–v0.40 逐版技术交付

2026-11-19，依 [版本规划及逐版验收条件](versions/v0.34-v0.40-result-and-calibration.md)推进至 v0.40。Owner 本机验收并行。本轮真实服务验证和校准数据条件分别保留结论。

| 负责人 | 当前任务 | 交付与收口 |
| --- | --- | --- |
| Lead 收口 | v0.40 按零项通过路径交付研究评价。统一入口实跑样例 4，确认评价、追问、固定报告和旧快照保持原分。 | [研究分数验收及本机回访](acceptance/v0.40/LEAD-REPORT.md)。PDF 3 页都有正文，五项原值及固定报告身份与 JSON 一致。 |
| Lead 完成逐项评估 | v0.39 复核 E1、E2、E4、E5 的参考口径、来源与患者独立性。含 E3 在内实际可展示校准频率 0/5。 | [五项细分结论](acceptance/v0.39/LABEL-REVIEW.md)。 |
| Lead 完成准入判定 | v0.38 复算数据快照，E3 的开发、最终测试各 0 名合格患者，按协议暂缓拟合。 | [E3 放行条件和缺口](acceptance/v0.38/DATA-GATE.md)。 |
| Lead 完成非 RAG 收口 | v0.36 整图和首问沿用第二批通过记录。第三批基于 `c87b5fd` 实发一次第二轮，正文和 E3 引用通过。普通库保持 024。 | [本机验收和配置](acceptance/v0.36/LEAD-REPORT.md) · [单次真实续问复验](acceptance/v0.36/LIVE-ACCEPTANCE.md#第三批单次续问复验)。medical-llm RAG 联动后置。 |
| Lead 独立复验通过，Owner 并行验收 | v0.35 按胸片聚合聊天、三处划词引用、错误身份和正文拦截、同步草稿、重试、分页和旧报告均通过。普通库备份后升至 023。 | [执行单和 V35-01–04](versions/v0.35/development-handoff.md) · [Dev 交付](acceptance/v0.35/DEV-REPORT.md) · [Lead 复验及本机步骤](acceptance/v0.35/LEAD-REPORT.md)。 |
| Lead 独立复验通过，Owner 并行验收 | v0.34 三页界面、五例选择规则、句旁回证、草稿与部分复核、旧版与对应 Check 的绑定均通过技术复验。 | [Dev 交付和受控回修证据](acceptance/v0.34/DEV-REPORT.md) · [Lead 验收及本机步骤](acceptance/v0.34/LEAD-REPORT.md)。
| Lead 主责 | v0.37 五项盘点与 E3 协议已形成，待 Owner 审阅。E3 单片校准当前 NO-GO，两套合格独立患者各 0。 | NIH 已核 4,937 张每人一张的 PA 候选片，227 张带 E3 弱标签。正式开发最低缺 200 阳与 200 阴，三段测试最低缺 1,155 人且满足两类下界，正式量按独立判读、阳性率与分段覆盖复算。[E3 盘点和复算](acceptance/v0.37/E3-INVENTORY.md) · [五项表](acceptance/v0.37/FIVE-LABELS.md) · [试验协议](acceptance/v0.37/PROTOCOL.md) |

2026-11-19，Owner 确认继续推进至 v0.40，各版经技术复验后顺序推进，Owner 本机验收并行保留。外部调用仍按实际数据和授权范围核验。v0.38–v0.40 沿用各标签准入条件与缺数据的交付路径。

### 第一版范围冻结 · v0.25 起逐版收口

- v0.25「打开样例就能理解本次结果」通过 V25-01–04 独立技术复验。五例、25 项 Evidence、两张图各两轮本地续问、两个视口、新 v2 完整报告及实际下载通过，五份旧快照保持。隔离复跑第二次 Run、缺项、解释失败与 Check 失败保存通过。[独立复验与可回访步骤](acceptance/v0.25/LEAD-REPORT.md) · [缺口基线](acceptance/v0.24/OWNER-GLOBAL-REVIEW.md)
- 2026-11-19，Lead 和 Dev 已从主目录 `dev` 的 `12663c3acd5b0f9f178741a71877d5440de91113` 领取 V25-01–04。Lead 从统一入口核对了样例 1 的 E4 与原始标注，并只读留存五例的 Run、25 项分数和旧报告基准。候选与复验见本节验收记录。[统一执行单](versions/v0.25/development-handoff.md)
- v0.27「连续追问的来源与质量」已由 Owner 签收。普通站真实两轮通过，固定题跨三批线上累计 9/10，共 18 次。N08 以修复后逐字回放真实原答作为第十题的签收依据，原线上失败留存。签收新增调用 0 次，真实入口关闭。[真实十题验收与签收](acceptance/v0.27/LIVE-ACCEPTANCE.md) · [本地复验](acceptance/v0.27/LEAD-REPORT.md) · [逐版计划](versions/v0.25-v0.33-gap-closure.md)
- v0.28「读知识时继续问」已由 Owner 签收，应用候选 `b4cb6ee`。知识抽屉、独立问答、个人历史、摘要及失败恢复通过 K01–K08。普通样例站备份后升至 022，从统一入口复验桌面、390px 和 v0.27 原两轮。外部模型调用 0 次。[v0.28 复盘](versions/v0.28-retrospective.md) · [验收与本机步骤](acceptance/v0.28/LEAD-REPORT.md)
- v0.29「从待核对句写成个人版本」已由 Owner 签收，应用候选 `aad9c99`。J01–J08 覆盖句级回证、草稿身份、常驻追问和历史、正式保存及恢复。普通库仍为 022，旧问答、摘要、版本和报告读回一致，外部模型调用 0 次。[v0.29 复盘](versions/v0.29-retrospective.md) · [独立验收与本机步骤](acceptance/v0.29/LEAD-REPORT.md)
- v0.30「找回一条研究」已完成 L01–L08 技术验收，待 Owner 签收。普通入口已复验桌面与 390px 的样例搜索、缩略图和最近正式版往返。Owner 补充的 Ant 组件、字号、间距、工作面与整理弹层在 1440／820／390px 纳入测量。旧数据摘要一致，外部模型调用 0 次。[独立验收与本机步骤](acceptance/v0.30/LEAD-REPORT.md) · [执行单](versions/v0.30/development-handoff.md) · [统一前端规格](product/interaction-style-notes.md#统一前端规格2026-11-19-owner-更新)
- v0.30 四条结果页反馈通过独立复验。桌面和 390px 的问号、总体解读、原稿展开、逐项文案和核对定位已验收，外发 0 次。[结果页本机复验](acceptance/v0.30/RESULT-PAGE-LEAD-REPORT.md)
- v0.31「带走可追溯的精简报告」完成技术复验。长中文 A4 完整 8 页、精简 2 页，PDF 与 JSON 的正式版及 Check 一致。原生另存已验证，最终候选的独立原生取消留待复验。[验收与本机步骤](acceptance/v0.31/LEAD-REPORT.md)
- v0.32「在结果页看模型与评价」完成技术复验。统一本机入口的五例 25 项证据与五份固定报告快照一致。模型、工程核对与医学评价分别显示，独立医学评价仍为证据缺口。胸片坐标及相关叠加后置。[验收与本机步骤](acceptance/v0.32/LEAD-REPORT.md)
- v0.33「恢复与第一版总验收」完成技术交付。真实到期同号恢复、异号隔离、统一入口普通 API 五例及浏览器五对 PDF／JSON 复验通过，81 图与 19 条 PRD 按证据回填。首次使用者实测 0/3，Owner 可安排 1 位，另 2 位待安排，第一版体验签收待完成。[Lead 验收与复盘](acceptance/v0.33/LEAD-REPORT.md) · [本机逐步手册](acceptance/v0.33/USER-REVIEW.md) · [覆盖台账](acceptance/v0.33/DEV-COVERAGE.md)

- v0.26 应用候选 `16c01e5` 已进入 `origin/dev`。普通入口的 PNG／JPEG 从文件选择器到本机 CV、五项、人工 v1、Check 及固定报告均通过。隔离失败、恢复和合成资料验证已复跑。[Lead 验收](acceptance/v0.26/LEAD-REPORT.md) · [v0.27 执行单](versions/v0.27/development-handoff.md)

### v0.24 全局产品验收（2026-11-19）

- 应用候选 `cb562d8`。五例本机研究主链有实物，独立核对 25 个分数、10 个导出文件散列，前端回归 277/277。PRD 全范围及原型全功能仍有缺口。下一轮优先讨论整图结果说明、普通上传真实链、真实问答及来源追溯。[逐条 PRD 与收口顺序](acceptance/v0.24/OWNER-GLOBAL-REVIEW.md) · [81 张原型逐图记录](acceptance/v0.24/OWNER-SCREEN-AUDIT.md)

### P2 样例研究全流程 · v0.18–v0.24

- Owner 已授权按顺序推进至 v0.24。主目录 `dev` 对应 GitHub `origin/dev`，生产分支 `main` 另行发布。日常启动及 Owner 验收统一使用 [README 入口](../README.md#integrated-acceptance)。[PRD 主线](PRD.md#p2-样例研究全流程v018v024) · [七版执行计划](versions/v0.18-v0.24-delivery-plan.md)
- v0.18 技术验收完成，发布提交 `49e3634` 已进入 `origin/dev`。普通站五例本机 CV 及 25 项读数已核对，样例学习资料、390px 和既有正式版本读回已复验。[独立验收](acceptance/v0.18/LEAD-REPORT.md)
- v0.19 本地交付通过独立复验，三类依据和本地追问可用，真实发送默认关闭。冻结 30 格本地材料审阅全通过，新增真实固定十题累计 7/10。普通入口真实连续两轮待补验，原台账和完整验收分母保留。[独立复验](acceptance/v0.19/LEAD-INTEGRATION.md)
- v0.20 句级编辑、复核草稿、历史差异和版本保存通过 A01–A08。Ego Lite 实测两个正式版本、双标签冲突、失败回执、390px 及实际下载 JSON。沿用既有正文格式和报告绑定，零迁移。[Lead 验收](acceptance/v0.20/LEAD-REPORT.md)
- v0.21 知识库、阅读历史、多正文会话与历史摘要通过 A01–A08。备份后将本机样例库升级至 020，既有影像、Run 和正式版指纹一致。[Lead 验收](acceptance/v0.21/LEAD-REPORT.md)
- v0.22 报告裁剪、样例指南和本地账号设置通过技术验收。实际 PDF 和 JSON、390px、打印回调、两个会话的撤销与回滚均有证据。系统原生打印面板保留为未测。本机样例库备份后升至 021。[Lead 验收](acceptance/v0.22/LEAD-REPORT.md)
- v0.23 原图查看器通过普通样例桌面及 390px 复验，合成区域的来源、坐标、拖动、复位与读取失败重试已验证。五例真实区域仍待取得核实依据，零迁移。[Lead 验收](acceptance/v0.23/LEAD-REPORT.md)
- v0.24 本机五例完成研究、版本保存和导出，25/25 项分数、五对 PDF／JSON 及 390px 回访已核对。保留 v0.19 普通入口真实两轮、v0.23 真实坐标和 0/3 首次使用者待验。81 图行为已映射，视觉整改后置。[Lead 验收](acceptance/v0.24/LEAD-REPORT.md) · [本机手册](acceptance/v0.24/USER-REVIEW.md) · [执行单](versions/v0.24/development-handoff.md)

### v0.17 技术验收与 A/B/C 整体验收准备（2026-11-18）

- 旧版取稿、续编来源与保存基准、线性追加及 A/B/C 累积回归四组功能，按 18 组验收。[版本计划](versions/v0.17-plan.md) · [开发执行单](versions/v0.17/development-handoff.md)
- 候选为 `/private/tmp/medical-vision-v17-candidate`，基线为 v0.16 发布提交 `de28ce2f74bb96c39d584df0b44f838b2cf0227e`。Dev 已交付冻结候选。Lead 已核对 18 组，旧版续编及 C 阶段累积主链通过。草稿、回执、Check、权限、迟到报告、390px 导出与原生打印取消已补验。原生切标签重验缺证。Owner 已授权发布到 `origin/dev`，本地整体验收结果待记录。[复盘](versions/v0.17-retrospective.md) · [Lead 验收](acceptance/v0.17/LEAD-REPORT.md) · [本地验收](acceptance/v0.17/LOCAL-ACCEPTANCE.md)

- v0.17 源码与复盘已发布，应用提交为 `c08014a1562c6fcddbe31a00933fad38c3ae6bef`。历史技术证据归档，D/E/F 暂停。Owner 本地验收使用同一累计站，个人结论尚待记录。[整体验收](acceptance/v0.9-v0.17/USER-REVIEW.md) · [81 图矩阵](acceptance/v0.9-v0.17/PROTOTYPE-MATRIX.md) · [启动实核](acceptance/v0.9-v0.17/STARTUP-VERIFICATION.md)

### v0.16 签收与发布（2026-11-18）

- Owner 已签收。18 组本地验收通过，前端 242 项及隔离 PostgreSQL 回归 31 项通过。修复保存依据校验和放弃草稿显示，同候选 Ego Lite 实测防重、报告绑定及账号隔离。
- 已提交并推送到 `origin/dev` 的 `de28ce2f74bb96c39d584df0b44f838b2cf0227e`，包含 50 个文件。远端完整 SHA 与本地一致，发布工作区干净。[验收复盘](versions/v0.16-retrospective.md) · [独立验收](acceptance/v0.16/LEAD-REPORT.md)

### v0.15 签收与发布（2026-11-18）

- Owner 已确认验收。16／16 组本地技术验收通过，前端构建、lint、240 项及独立 PostgreSQL 回归 26 项通过。窄屏名称遮挡已修复并复验。
- 已提交并推送到 `origin/dev` 的 `e3d7f69c6fa98a1967f03453877737416db3f66b`，包含 40 个文件。已核对远端完整 SHA，发布工作区干净。[复盘](versions/v0.15-retrospective.md) · [独立验收](acceptance/v0.15/LEAD-REPORT.md) · [本地验收步骤](acceptance/v0.15/LOCAL-ACCEPTANCE.md)

### v0.14 本地技术验收完成（2026-11-18）

- v0.14已提交并推送origin/dev，SHA `611507e004bc9e30eeface2fc8d8e8947089b093`，50文件。远端dev相等，main仍f7e0070，v14独立发布区干净。[验收复盘](versions/v0.14-retrospective.md)

- 最近研究、重命名、归档/已归档及恢复已交付；Lead独立验收14/14组通过，Owner已授权收口、提交推送及v0.15开工。修复重验证丢输入、翻页旧行与请求中止卡busy，本地合成站恢复到A22/22及5条最近研究。
- 候选 `/private/tmp/medical-vision-v14-candidate`，分支 `codex/v0.14-record-organization`，基线f7e0070；原14文件冻结一致，补充QA未改业务源码。Dev前端238、PG12+7通过；补充QA3项由Lead独立重跑通过，浏览器补齐恢复异常、迟到写、真实切号、两种末页、390主链和两版报告往返。
- [最终报告](acceptance/v0.14/LEAD-REPORT.md) · [本地启动/登录/手工验收](acceptance/v0.14/LOCAL-ACCEPTANCE.md) · [计划](versions/v0.14-plan.md)。真机/触摸/键盘专项、生产及旧应用写入回退未验；旧v0.8.1待签收不变。未新增外部模型或真实CV；本版按Owner授权提交origin/dev，v0.15另开候选，主目录生产包及旧站点保留。

### v0.13 本地技术验收完成（2026-11-18）

- v0.13 已提交并推送 origin/dev，完整 SHA `f7e0070cd78f3530c42f37feef93e0bbdd42f862`。78 文件包含本版代码、验收及复盘，独立发布工作区干净，远端 SHA 一致。GitHub 0 工作流／0 检查／0 提交状态，空集合汇总 pending 不计为 CI 成功。

- 从已交付 v0.12 的 `2b3abad` 实现 v0.13，四组任务及 16 组本地技术验收已完成，问题与复核记录保留。覆盖两类摘要、两个正式版本及长中文多页 PDF／JSON 一致性。 [版本计划](versions/v0.13-plan.md) · [执行方案](versions/v0.13/development-handoff.md)
- 16/16 组本地技术验收通过，B 阶段本地主链收口。旧基准提示回修、两版保存、两号两图／迟到响应、390px 与累计回归通过。两版 CDP PDF 各 4 页；Owner 完成原生取消和另存 v2，Lead 独立核对原生 4 页、92 字段及返回后正文／Check／JSON 均一致。本版已按上方提交归档，原验收边界保留。 [最终验收](acceptance/v0.13/LEAD-REPORT.md) · [本地步骤](versions/v0.13/local-acceptance.md) · [复盘](versions/v0.13-retrospective.md)

### v0.12 交付（2026-11-18）

- 提交 `2b3abad22d11d09d7e7bf4e4f25a5859a5a7fec2` 仅收录 24 个 v0.12 文件，独立发布工作区干净。原始私有数据和主目录并行生产包保留。 [复盘](versions/v0.12-retrospective.md)
- 远端完整 SHA 已核对。GitHub 0 个 Actions 工作流、0 条运行、0 个检查及 0 条提交状态。汇总 pending 来自空状态集合，本次无 CI 成功结论。
- 从 v0.11 `d7229c6` 实现 v0.12 四组功能，12 组通过 Lead 独立验收。三处入口、知识／混合问答、精确原文快照、双视口与迟到响应均实测。前端 225 项、后端常规 144 项、专用 PostgreSQL 15 项通过。问题和上下文留在本地，无新增模型或真实 CV 请求，已推送 origin/dev 的 `2b3abad`。 [最终验收](acceptance/v0.12/LEAD-REPORT.md) · [本地复现](versions/v0.12/local-acceptance.md)

### v0.11 交付（2026-11-18）

- 本版提交为 `d7229c6c2048874ea56184769fc6e73cb6eadb62`，仅包含 25 个明确的 v0.11 文件。独立发布工作区干净。 [复盘](versions/v0.11-retrospective.md) · [迁移与回退](versions/v0.11/release-handoff.md)
- GitHub 无已配置的 Actions 工作流，本提交 0 条 workflow run、0 个 check run、0 条 commit status；汇总接口的 pending 对应空状态集合，本轮没有 CI 成功结论。生产部署包及其他未提交改动保留。
- 以已推送的 v0.10 `84bd1e5` 为基线，Dev 在独立候选实现 V11-01～04，Lead 助手已独立核对 12 格。Ego 补验了桌面读取和 390px 提交的跨 Run 迟到响应，两个 Run 的记录和操作均正确。前端 221 项、后端常规 142 项及专用 PostgreSQL 6 项通过。自由问题留在本地，已推送 origin/dev 的 d7229c6，远端完整 SHA 已核对。 [版本计划](versions/v0.11-plan.md) · [开发执行单](versions/v0.11/development-handoff.md) · [最终验收](acceptance/v0.11/LEAD-REPORT.md)

### v0.10 本地候选验收（2026-11-18）

- Lead 助手已独立验收 v0.10 本地候选。保留首笔 E1/K1，修复版 E2–E5 四条真实结构与内容通过，普通页双视口 5/5。首轮失败证据保留。前端 217 项，后端常规 141 项、专用 54 项通过。代码、验收和复盘已推送到 `origin/dev` 的 `84bd1e5`，远端已核对。 [最终验收](acceptance/v0.10/BAILIAN-COVERAGE-LEAD-REPORT.md)
- V10-04 阶段 A 本地累积回归通过。普通入口、合成 PNG/JPEG、草稿刷新与正式保存、历史选定 Check、固定报告／下载 JSON 及合成旧快照均已核对。前端 210 项、后端 117 项通过（89 项跳过）。候选保留本地。 [V10-04 Lead 复核](acceptance/v0.10/V10-04-LEAD-REPORT.md) · [本地复盘](versions/v0.10-retrospective.md)
- 历史首笔合成 E1 与公开 K1 真实请求 HTTP 200，结构、引用和材料支持通过。正文引用大小写补丁合入后独立复跑 14 项通过，首笔响应散列相同。 [首笔验收与补验](acceptance/v0.10/BAILIAN-E1-K1-LEAD-REPORT.md) · [来源与字段](versions/v0.10/bailian-source-review.md)
- V10-03 页面和失败恢复已通过独立复核。双视口可信关闭 10/10，重试双触发只发一次，切图和切号后释放的旧响应没有覆盖页面，隔离 Run／CV 尝试／版本计数相同。 [V10-03 Lead 复核](acceptance/v0.10/V10-03-LEAD-REPORT.md)
- V10-01 和 V10-02 在独立候选 `/private/tmp/medical-vision-v10-candidate` 通过 Lead 独立复核，基线 `710c67f`。检索 25 格命中、5 格无匹配；本地替身 30 格通过机器断言与 Lead 逐条语义核对，隔离合成数据库验证归属和错误引用。 [V10-01](acceptance/v0.10/V10-01-LEAD-REPORT.md) · [V10-02](acceptance/v0.10/V10-02-LEAD-REPORT.md) · [执行单](versions/v0.10/development-handoff.md)

### v0.9 交付状态（2026-11-17）

- v0.9 已完成助手代验并推送到 `origin/dev`（`710c67f`）。已验证一张获准样例本机 CV、五项原文、PNG／JPEG 输入、知识故障恢复、切号与保存报告；最终规则用已存 Evidence 回放，旧版兼容为合成回放。关闭补验为双视口 10/10 通过。 [Lead 复核](acceptance/v0.9/LEAD-REPORT.md) · [本机复现步骤](acceptance/v0.9/LOCAL-ACCEPTANCE.md) · [复盘](versions/v0.9-retrospective.md) · [v0.10 规划](versions/v0.10-plan.md)

### v0.9–v0.17 规划（2026-11-17）

- 九个小版本的功能、依赖和量化验收已列入 [交付总计划](versions/v0.9-v0.17-delivery-plan.md)、[PRD](PRD.md) 和 [81 图矩阵](versions/full-feature-screen-matrix-2026-11-17.md)，当前进度见上方交付状态。
- 实施顺序从 v0.9 开始，各版按范围独立交付。D/E/F 保留后续排期，v0.8.1 待签收与既有体验问题按原记录跟踪。
- 文档交付核对：九版共 36 个功能编号、81 图版本归属和 136 个规划文档相对链接已检查，文档差异检查通过。补齐快照兼容、正文/会话身份、摘要同步与旧版续编边界。本轮只维护规划，未执行应用测试、模型调用、迁移或业务开发；已有生产部署等在途改动保留。

### 完整功能评估与规划检查点（2026-11-17）

- 目标：按用户新要求规划 PRD 与 81 图完整功能，说明实际体验及 LLM/RAG 下一步。
- 已完成：基于 `c242355` 阅读代码/需求；浏览 81 图缩略图并逐图登记差距；复用已运行的 15173/18181/15490 环境，真实样例 1 五阶段、草稿同步与刷新恢复、v1 保存/检查、历史、报告预览/JSON 下载、记录和指南已体验。没有重跑全部验收。
- 结论：LLM 已接通但严格返回固定句，知识/追问/摘要尚缺；原型定位依赖真实区域模型，不能只靠 RAG 补齐。
- 交付：[完整路线](versions/full-feature-roadmap-2026-11-17.md)、[81 图差距](versions/full-feature-screen-matrix-2026-11-17.md)，PRD 增补长期目标。无业务代码改动、迁移、提交或推送。截图/JSON 留在忽略目录 `storage/local/product-review-20261117/`；现有服务保持原状。
- 当时建议优先实施 A/B；现已细分为九版，具体以本页上方计划为准。语料、新增外发范围和旧 SSO 冲突在相应版本开工前明确，真实定位仍保留在独立阶段。

以下保留先前版本的状态与交接记录；其候选、运行状态及“不做 P1/P2”均有原阶段边界，不覆盖上述新规划目标。

> v0.0 记录为历史；其中哈希和路径代表当时工件。目录迁移后脚本哈希会变化，以本轮候选为准。

**当前状态（2026-11-17）**：最新候选 `41a8d9e` 的 O081-02（R03.3/P10 确认前模型版本）通过 Owner 定向复验。72 个行为点及 10 个后台核对点已整理为用户功能手册；本机正式入口与 S01–S09 场景包已交付，用户审批全部未填，真机未测。后置功能不启动。 [用户手册](acceptance/v0.8.1-user-review/USER-REVIEW.md) · [最新复验](acceptance/v0.8.1-o081-02/OWNER-REPORT.md)

### 用户手动启动交接（2026-11-17）

按用户纠正，README 改为参考 medical-llm 的项目说明结构，提供 Docker、Uvicorn、Vite 分别手动启动命令；不新增启动脚本，不代用户启动。已停止先前 6 个验收进程和专用 PostgreSQL 容器，确认 15173、18181、15490、15190–15192、18290–18292 均空闲，账号和数据保留。当前入口为用户启动后的 http://127.0.0.1:15173/；三配置代理站和其故障注入入口未运行。README 的 shell 语法、引用路径与链接已静态核对，本轮未启动应用或调用模型。

### 本地发审环境交付检查点（2026-11-17）（历史）

本机站 15190 已准备并保留给用户。README 已更新为 start/status/stop，专属 PostgreSQL 15490、迁移 001–006、4 个账号、S01–S07、历史真实七格及本轮真实预检已交付。原15432/B站不覆盖。用户本次授权五张示例真实CV及百炼；Owner新跑样例1五阶段成功，新增1次外部调用。合成主链的浏览器登录/选图/确认/启动/复核/回执恢复/保存/JSON下载已实测，停止重启前后账号、草稿、版本和Evidence摘要一致。81图散列与50图P0映射完整，用户审批全部未填。当时保留运行；现已按上方用户手动启动交接停止，交付账号仍保留。详见[交付记录](acceptance/v0.8.1-local-handoff/OWNER-REPORT.md)。

### 当前交付与验收

- O081-02 已闭合：历史全局复核发现遗漏，候选 `41a8d9e` 经 Lead 回修独立检查后，Owner 复验三配置、两视口的确认前文案/顺序/宽度及实际构建，并独立通过后端 20 项定向测试。此前 P34/O081-01 仍通过；本机正式入口与场景包现已交付，不代签用户结果。

- O081-01 原 P0 局部回修通过 Lead 独立复核，冻结候选为 `2ca420f`。P20/P22 的 390px 和 1440px 抽屉均无横向溢出，两个摘要保留原值。原生关闭及切标签保草稿已复验。Owner 已定向复验通过并关闭 O081-01，按范围限定签收；Lead 停站后由 Owner 按已有直接授权完成隔离资源清理。 [O081-01 独立报告](acceptance/v0.8.1-o081-01/LEAD-REPORT.md)

- P34 已冻结新候选。Lead 独立复跑前端 191 项，并用 Chrome 原生后退、前进和刷新点验草稿保护、历史状态、保存失败、原键恢复、报告返回及切号隔离。Owner 已补验桌面核心链路；真机仍未测。 [P34 独立证据和复验步骤](acceptance/v0.8.1-p34/LEAD-REPORT.md)

### v0.8.1 A–E 过程检查点（历史）

- A 已核对同版同 Check 的影像与 PDF/JSON 绑定、打印等待、退出和迟到影像隔离，以及仅运行级核对失败时的草稿与保存。保留实际程序化 PDF 与前一构建原生取消边界。 [A 独立复核](acceptance/v0.8-owner-fix/REPORT.md#v081-a-包-lead-独立复核)
- B 核心工作区已派原 Dev。B 通过 Lead 技术复核后，Owner 可并行中验结果布局、解释／待核对／复核标签、Evidence 抽屉及交互状态。C、D、E 仍按序独立复核。
- B 中途自测已覆盖 1440px／390px 的结果、缺项、核对失败、解释失败和 CV 失败，以及 820px 宽度和标签往返保草稿。P15 的顶部历史／报告入口和 P34 的离开防丢失继续在 B 内修复。B 尚未提交 Lead 复核。
- B 自测交付后，Lead 复核页头入口、两宽度布局与 39 项定向测试，发现 Evidence 快照时间已有存储但未展示，另有草稿初始查询失败可能拦住离开的路径。已列同包回修和缺证项目，暂不交 Owner 中验。 [B 复核](acceptance/v0.8.1-b/REPORT.md#lead-复核与同包回修)
- B 回修后独立重建，57 项定向测试通过，实际隔离站确认两宽度布局、Evidence 原值与持久化时间、仅运行核对失败仍可复核。专用站留给 Owner。P34 应用内离开有三选一，同站浏览器前后退保留草稿而不弹窗，须 Owner 明确接受或退回。N02–N04 最终完整矩阵在 E 复验。 [B 中验步骤](acceptance/v0.8.1-b/REPORT.md#点按中验)
- C 由原 Dev 从 `c71f067` 开工，已检查 `Images.tsx` 和 `image_routes.py`，确认样例卡缺独立来源与放大入口，记录列表缺缩略图。按清单 C 的 18 行开发和自测，交回 Lead 独立复核后再安排 D。 [逐图清单](versions/v0.8.1/prototype-checklist.md)
- C 首轮独立复核补齐五张合成样例的两宽度来源／放大，确认浏览无写入，复验本人缩略图和跨账号拒绝。默认清单未接入已知处理信息，P08 退回同包，身份草稿恢复等待最终候选复验。 [复核证据](acceptance/v0.8.1-c/REPORT.md#lead-独立复核)
- C 最终复验覆盖默认形状下的样例来源、过期读写拒绝与身份切换、单次受邀、预览失败恢复和三类上传错误。D 可从 C 冻结候选接续历史与固定报告，按现有清单核验两版本和多 Check、同一次 JSON 与短／长 PDF，待可用 Dev 执行。 [D 计划](versions/v0.8.1-plan.md#开发包与交接门)
- D Dev 自测覆盖历史入口和只读页、报告弹窗及直达、两版本多 Check、权限与影像异常。短 PDF 3 页、长中文 PDF 7 页，均无空白，与各自下载 JSON 核对一致。待独立复核，E 未启动。 [D 实物与证据](acceptance/v0.8.1-d/REPORT.md)
- D P2 独立复核发现草稿守卫丢失报告来源。回修通过保存、放弃、取消、直达回退和未知回执定向用例，前端全量 185 项通过。回修候选待独立复验。 [回修证据](acceptance/v0.8.1-d/REPORT.md#p2-草稿守卫返回来源回修)
- D 回修独立复验通过，185 项项目测试加 1 项独立复现通过。原导出实物散列无变化，证据沿用。E 继续汇总逐项证据并补权限、草稿、保存和恢复矩阵。 [独立复验](acceptance/v0.8.1-d/REPORT.md#d-回修独立复验结论)
- 最终由 Owner 逐项验收适用的 50 图 P0 部分和 N01–N10。31 图排除。键盘暂停、断网暂缓，真机按实际设备单列。本轮 Git 交付范围由 Owner 确认为当前候选和材料。无新外发、迁现有库或上线发布。

- E 补证独立复核通过。28 张指定状态截图齐备，N04 同键操作追踪和 N09 前后六项读回散列已核实。冻结候选随后完成原生打印补验。P34 和真机仍待处理。 [独立结论](acceptance/v0.8.1-e/REPORT.md#e-补证独立复核结论) · [验收门](versions/v0.8.1-retrospective.md#下一步仍限已批准-p0)


### v0.5 历史检查点

v0.5 目标是五项人工复核与已同步草稿刷新恢复。A–C 技术复验完成，D 已汇总证据。最终静态构建用 Ego Lite 验证可信点击、带幂等键的一个 PUT、刷新回看、查原操作和两标签冲突。同号重登和异号 404 实测的受控导航/焦点边界见报告。Dev 此前两次无 PUT，根因仍未知，保留历史。合成隔离空库和旧测试库通过 004 演练，后端 81 项和前端 68 项、静态检查和构建通过。15432 未迁移，无新增 Qwen 外发，试用者理解和最终视觉待验证。 [C 验收](acceptance/v0.5-c/REPORT.md#lead-独立复验)

按 Owner 最新授权，以 PRD 和交付路线逐版推进至 v0.8。每版完成独立验收、复盘，并核对 Git 提交和远端同步后衔接下一版。最终视觉确认由用户完成。Vision 继续使用独立账号与会话，真实外发、凭据、费用、额外权限、实际数据库迁移、安全设置和重大产品取舍按各自确认范围执行。 [交付路线](versions/mvp-delivery-plan.md)

## v0.3 单图研究闭环

- 当前开发范围为本人记录上的研究运行、阶段持久化、五项 Evidence、解释和工程核对的测试替身链路。配置已识别为阿里云百炼兼容地址，继续准备本地 CV 和解释适配。真实服务联调待外发范围确认。 [实施与验收计划](versions/v0.3-plan.md)
- Lead 对照登记核验了 v0.15 manifest、权重和样例 1 私有副本散列。用既有单图探针及其登记原图完成两次 CPU 推理，输出形状 `[1, 5]`，值有限，最大差为 0。该探针与 v0.3 应用路径分别验证。首个候选独立复跑前端 30 项、后端 29 项和静态检查、前端构建通过。
- Lead 在独立 PostgreSQL 验证了从 v0.2 上传与确认进入 v0.3 显式启动、并发启动同一 Run、跨账号查看与重试拒绝、合成替身完整五阶段、缺项保持为空，以及未登记输入在 CV 未配置时失败且不产生伪造 Evidence。本轮专属数据库及凭据已清理。Dev 正接入 CPU 适配器及百炼协议，真实应用闭环和最终浏览器验收仍待验证。
- Lead 独立验证了百炼适配器的离线传输测试及 CPU 适配器的合成权重测试。另在本地以五项 v0.15 固定权重和样例 1 私有副本运行新 CPU 适配器两次，副本灰度像素与登记原图一致，重复推理及与旧探针五项对照的最大差均为 0。本轮未发出真实解释请求。
- Lead 在另一套隔离 PostgreSQL 实测真实样例 1 从预览、确认、显式启动到 CPU 推理及 Evidence 持久化。五项为真实 v0.15 原始分数，标记为非合成；解释服务关闭时运行明确停在解释阶段，重试及 PostgreSQL 重启后 Evidence 一致。隔离库、测试凭据和临时工件副本已清理。后端最新复跑 32 项及 Ruff、mypy 通过。真实解释调用和同候选最终浏览器复验仍未完成。
- 2026-11-15 Owner 授权的一次样例 1 百炼调用已用完。独立适配器 HTTP 200，返回五项，输出 229 tokens。结构化引用、标签和分数均一致。正文复核发现四项数值与界面约定的四位小数不一致，当前核对器未报告；该问题退回 Dev。此次真实调用与应用运行阶段仍分开记录。 [百炼联调记录](acceptance/v0.3-live/REPORT.md)
- Lead 使用留档的同一百炼响应离线运行新的正文检查，E1–E5 全部得到 `numeric_text_review`，结构化字段无报错。该保守提示覆盖正文另写数字并交人工核对，待同候选结果页复验。原 Dev 正继续并发重试、进程中断及全量回归。
- Lead 在隔离 PostgreSQL 和独立 Vite/API 上复测 390px 导航。密码框 Enter 登录成功，移动导航按钮收到浏览器可信键盘和点击事件，`aria-expanded` 从 false 变为 true，再在抽屉聚焦「影像记录」并按 Enter 跳到 `/records`，抽屉关闭。一次跨调用等待未通过，检查发现浏览器视口已恢复桌面，重新在单次调用内设置 390px 后通过。Dev 两次不通过与本次通过均保留，暂列间歇现象，真实系统切窗仍未验证。临时测试环境已清理。
- 当前候选独立复跑前端 31 项、后端 35 项，lint、类型检查、构建通过。版本独立验收仍在进行。
- Lead 已使用真实样例 1 和唯一一次百炼留档响应在隔离 PostgreSQL 复验应用五阶段。实际 CV 原始分数与留档逐值匹配后，经应用注入点离线回放解释。1440px 和 390px 结果页显示来源、四位小数和五项人工核对提示，刷新可回看。前端 35 项、后端 39 项与静态检查通过。应用进程内真实调用仍未实测，尚未进入 v0.4。 [离线复验报告](acceptance/v0.3-live/REPLAY.md)
- Lead 在独立 PostgreSQL 复跑含四项应用集成测试的后端 46 项、前端 35 项及静态检查与构建。默认网络关闭，单次许可对 Run/证据不匹配拒绝，并发与失败测试均只消费一次。实际外部许可尚未发放，未增加外发。 [单次许可补验](acceptance/v0.3-live/REPLAY.md#单次许可补验)

## v0.2 输入确认与本人记录（2026-11-13）

- Enter 登录和第五张本地样例已通过复验。Owner 退回的适应/复位裁图已由 Dev 修复，并经 Lead 与 Owner 独立复验通过。
- 已交付样例选择、单图上传、确认、私有保存与本人回看。当前从 `data/samples/approved/` 加载五张样例。 [实施与验收合同](versions/v0.2-plan.md) · [样例来源记录](versions/v0.2-samples.md)

## v0.0 独立开发验证

历史范围和边界见 [交付计划第 2 节](versions/mvp-delivery-plan.md#2-v00独立环境与关键风险开发验证)。需求基线为 [PRD v0.7](PRD.md)，复现入口见 [v0.0 探针运行说明](operations/v00-history.md)。

| 任务 | 负责人 | 状态与证据 |
|---|---|---|
| V00-A 环境与版本矩阵 | Lead 定案，Dev 核验 | 专属环境安装、依赖锁定与独立前缀重建已通过，详见下方复验。 |
| V00-B 独立环境与 PostgreSQL | Dev | **本地验证通过**。隔离卷下 TCP 密码认证、读写、重启与停启读回通过；本地两种子角色、密码校验及幂等通过。容器已停。 |
| V00-C 安全加载与单图推理 | Dev，Lead 复核 | **本地验证通过**。固定 v0.15 权重分别对合成体模和指定 NIH 单图完成重复 CPU 推理。公开展示和医学性能未验证。 |
| V00-D 契约与开工判断 | Lead，Dev 核对可测试性 | 已记录[契约和分版本准入](architecture/current-preparation.md#v00-d-技术契约与分版本准入)。 |

### 历史过程记录（以下早期结论已被末尾独立验收更新）

Lead 当时复核：**v0.0 本地开发验证完成，待独立验收**。核对了 Dev 交付的运行记录、关键文件散列、本地 Git 状态、忽略规则与已停止的探针容器。GitHub 目标仓库的认证只读查询返回空分支列表。本地 `dev` 尚无提交，未推送。v0.1 尚未启动。

### v0.0 Dev 验证记录（2026-11-13）

- 候选：尚无 Git 提交。`infra/v00/compose.yaml` SHA-256 `5a88a117bdf159238dae545baed5da2d3d4524b46cc14baa15457d9120ded3f8`；`infra/v00/probe.sql` `676d7a6358632f3c19f7cefe3aa3def7511a65dc7ced4a828b2268e11f1dc987`；`scripts/v00/model_probe.py` `bc6c7c9277ec441fc044ce41eb396f0b9aa6112006ade882c8cc06bca7b249d3`。输入 `docs/prototype/assets/phantom-2.png` `55428546044ab6642c71127e5d5a5cbbbc6735109e0b5d16cd3b5ee34566a79b`，仅合成体模。
- `shasum -a 256` 只读核对 v0.15 manifest `977fd45c190a68b62e5d8cdb3c8772096df2cca87910f8e83916327cba551ebd`、权重 `5784895c0c5f4bb15e73929e6b45d75ba0a48ceca5c106624c7babdcff1acfe4` 均匹配现有登记。历史修订 `f41154428dfe7a9298b7c87e6c1c512c01bd3bd6` 的模型结构、预处理与运行时 sigmoid 只读追溯；并未导入旧代码或加载权重。当前旧模型文件散列已与历史修订不同，因此以 manifest 绑定历史修订的结构为准；独立实现仍待严格等价和实际 state_dict 验证。
- `conda create ... python=3.12.14 pip`（完整命令见 [v0.0 探针运行说明](operations/v00-history.md)）解析/下载后执行事务因 `Operation not permitted: /Users/winkle/.conda/environments.txt` 退出 1、回滚；一次真实尝试，已停止，日志在忽略的 `.v00/conda-create.log`。不存在可用 `.v00/env/bin/python`。无实际安装锁、运行版本或兼容性结果。
- `docker manifest inspect postgres:17.12-bookworm` 查询到 linux/arm64/v8；`docker pull --platform linux/arm64 postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d` 成功，`docker image inspect` 返回 linux/arm64、同 digest。未创建容器或卷。`docker compose -f infra/v00/compose.yaml config --quiet` 用非真实文件路径和该 digest 解析通过；不是运行或认证验证。
- `PYTHONPYCACHEPREFIX=/private/tmp/vision-pycache python3 -m py_compile scripts/v00/model_probe.py` 通过。系统 Python 只用于语法及两个无依赖拒绝分支：无 `--license-confirmed` 拒绝；以 `/dev/null` 为 manifest/weights 且标记许可时哈希不符拒绝，均非权重加载测试。无已确认许可时绝不加载真实权重；未运行损坏图片、结构/张量形状不兼容、实际输出形状/值域/稳定性、耗时内存和真实图片。
- 下一步需 Owner 对创建一次性隔离数据库测试凭据与必要环境权限给出明确授权，并确定 v0.15 权重本地合成研究冒烟的权属/许可；解决后依 [v0.0 探针运行说明](operations/v00-history.md) 先固定完整依赖与凭据，再运行各自探针。两项阻塞互不替代，v0.1 是否启动由 Lead 判断。


### Lead 退回复验结果（2026-11-13，覆盖上方旧状态）

- V00-A：`CONDA_REGISTER_ENVS=false`、官方源、工作区缓存及新 `.v00/env-v2` 创建 Python 3.12.14 成功；安装 torch 2.14.1/Pillow 11.3.0。导出 `infra/v00/conda-osx-arm64.lock`、`infra/v00/pip-versions.lock`、`infra/v00/wheel-sha256.lock`；用新 `.v00/rebuild-check` 按锁重建、校验 wheel 和 `pip check`、合成测试均通过。完整命令见 [v0.0 探针运行说明](operations/v00-history.md)。首次失败日志保留；torch 警告未安装 NumPy，纯 tensor 测试可运行，NumPy 功能未验证。
- V00-C：修正为仅安全加载 format_version=1/state_dict/metadata 封套；校验 metadata 的 architecture_id/input_shape/labels，严格检查键、shape、dtype 和有限性。`tests/v00/test_synthetic.py` 固定种子生成临时合成封套：正常加载、错误版本/标签/缺键/形状/dtype/非有限值及损坏图片均通过。CPU 两次形状 [1,5]，数值范围 0.486064–0.512188、最大差 0（容差 1e-6），耗时约 0.0047/0.0039 秒，峰值 RSS 288227328 字节；重建环境亦通过。纯随机权重只验证工程路径，无研究/医学含义；没有打开真实权重或图像，实际候选结构兼容及性能仍未测。
- V00-B 保持暂停：配置无宿主端口、专属卷，[v0.0 探针运行说明](operations/v00-history.md) 要求 healthy 后走 TCP 密码认证写入，重启和停止/再启动后只读核对；没有实际启动或新凭据。Owner 授权测试凭据及权重许可仍待确认。

### Lead 独立复核（2026-11-13）

- 锁定的 13 个 wheel 散列匹配；在按锁重建的 `.v00/rebuild-check` 中运行 `pip check` 与 `tests/v00/test_synthetic.py` 均通过。输出为 CPU `[1, 5]`，两次最大差为 0；错误封套、元数据、张量与损坏图片被拒绝。PyTorch 提示未安装 NumPy，当前纯张量探针可运行，NumPy 路径未验证。
- 修正后的探针散列 `db53ee6a69d2b2d463aaf4766004e32cd2a882495beafb369a38216fe7b5b373`，合成测试脚本 `aa2d3534eef586299468dbe6daec5d20ed221392dba6c4bad46729305148d5dd`，与 Dev 交接一致。未加载 v0.15 权重、未读取真实影像。
- v0.0 完成仍依赖隔离 PostgreSQL 验证与获准的候选权重运行。v0.1 登录包还须确认受邀首次设置的安全交付、首版找回范围、目标部署边界及开工授权。

### 无缓存重建与 PostgreSQL 静态诊断（2026-11-13）

- 从不存在的 `.v00/clean-rebuild-20261113-b` 执行 `bash scripts/v00/rebuild.sh .v00/clean-rebuild-20261113-b`，创建专属 condarc、空 conda 缓存及 wheel 目录；conda explicit 安装，官方 PyPI `--no-cache-dir` 下载锁定版本，13 个 wheel SHA-256 全部匹配后离线安装，`pip check` 通过，作为重建末端验收合成探针通过。日志 `.v00/clean-rebuild-20261113-b/rebuild.log` 含 PyPI 文件 URL；conda 工件 URL 在 `infra/v00/conda-osx-arm64.lock`，此锁没有 conda 工件哈希。pip 提示系统默认缓存不可写但无缓存下载及安装成功；torch 提示 NumPy 未装。首次脚本尝试 `.v00/clean-rebuild-20261113` 因 `/dev/fd/62` Operation not permitted 在安装前退出；移除 shell 进程替换后使用新目录成功，未改权限。
- `docker context show` 为 `desktop-linux`；客户端/服务端均 29.5.3；固定 digest 镜像 inspect 为 linux/arm64、`sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d`。无凭据 Compose 静态 config 显示项目 `medicalvision-v00-probe`、专属卷 `medicalvision-v00-probe_probe_data`，服务无宿主端口。未创建密码、容器、卷，未验证健康、认证或持久化。
- [v0.0 探针运行说明](operations/v00-history.md) 具体列出待授权密码文件 `.v00/pg-probe-password`（仅当前用户可读）、专属卷、TCP 测试和仅本包回退；重启和再启动后须等待 healthy 再查询。权重+体模、权重+获准真实图、五图公网展示分别为三个门，以 Lead 的准备说明核查为准；本轮未打开权重或读取真实图。
- 候选：`scripts/v00/rebuild.sh` SHA-256 `3ae636e997c9ac5bad8d41b817a6d770d8b05b4cffba65ac022b6c709fa86d22`；`infra/v00/wheel-sha256.lock` `d13d583d94f37989420fe0539de4dfb04d75f5b654cf59bfcb11e56318995914`。wheel 锁仅将路径改为文件名，工件散列不变；上方旧版锁哈希和旧目录检验命令不再适用。

Lead 复核脚本语法、脚本与锁散列、从空目录重建日志及末端测试输出。环境重建通过。Docker daemon 和镜像可读，PG 仍待实际启动。已核对 v0.15 训练数据及划分摘要，并记录 NIH 图像条款和历史单图候选，详见[许可和单图证据复核](architecture/current-preparation.md#v00-许可和单图证据复核)。v0.0 整包仍部分完成，v0.1 未启动。

### 原包本地验证（2026-11-13）

- V00-B：固定 postgres 17.12 arm64 镜像，隔离卷 `medicalvision-v00-probe_probe_data`；首次初始化发现容器回环 TCP 错密仍可连接（默认 trust），未将其计通过。删除仅该次新建探针卷，Compose 增加 SCRAM 初始化后重建；healthy、错误密码拒绝、正确 TCP 认证、标记写读、容器重启同卷读回、停止/再启动读回均通过。服务版本 `17.12 (Debian 17.12-1.pgdg12+1)`；最终容器已停止，专属卷与 `.v00/pg-probe-password` 保留。无宿主端口或业务迁移。
- 本地种子：隔离表使用标准库 scrypt、随机盐；admin/admin 角色与 testuser/user 角色的正确与错误输入检查、重复执行哈希及角色不变、非本地开关拒绝、角色冲突全批拒绝及恢复、重启后认证均通过；未保存明文。仅作本地探针，短密码例外不改变正式要求。环境要求项目专属 Python；系统 Python 3.9 的 hashlib 不提供 scrypt，首次尝试失败且无种子写入，改用已锁定 Python 3.12 成功。
- V00-C：候选 manifest/权重及合成体模固定哈希核验后 CPU 安全加载；输出 [1,5]、有限、范围 0.281929–0.833949、两次差 0（容差 1e-6）、约 0.00480/0.00310 秒，峰值 RSS 262946816 字节。标签顺序：肺不张、心影增大、积液、气胸、肿块。候选由 Owner 授权本地研究验证，不推导公网/再分发权限。
- 唯一 NIH 单图按旧 v2.14 来源记载为 PA，常规路径无符号链接、SHA-256 `fd08e6475f2fbf1060c75a68917169259b20e2e49022cdbb7ec5696e5a185be6` 匹配，PNG 1024×1024 8 位灰度、元数据键和 EXIF 均空；人工查看全帧未见明显身份文字，但不等于对所有潜在标识的保证。固定入口 CPU 输出 [1,5]、有限、范围 0.003168–0.657603、重复差 0、约 0.00398/0.00317 秒，峰值 RSS 261537792 字节。未复制影像或权重，未外传；不构成模型性能或医学评价。
- Git：本地 dev 尚无提交；全部候选文件未跟踪，`.v00/` 已忽略，包括密码、环境和日志；数据库仅在 Docker 专属卷。未暂存、提交、推送。公网五图、解释服务和 v0.1 未执行。具体脚本及锁与文档由 Lead 独立审查。

### 协调方独立验收（2026-11-13）

结论：**v0.0 本地开发验证通过**，不代表业务登录、医学性能、公网展示或 v0.1 已实现。

- 独立复跑已锁定 Python 环境的 `pip check`、合成检查点与错误输入测试，全部通过。
- 独立复跑真实 v0.15 权重的合成体模及固定获准 NIH 单图探针：均输出 `[1,5]`、有限值、两次差 0；数值范围与 Dev 记录一致。NumPy 路径未验证，不能据此宣称全部科学计算依赖齐备。
- 使用已授权 Docker 执行权限复核专属容器，未修改 socket 或系统权限。无宿主端口；错误密码被拒绝；正确认证读取探针标记和两种子角色；两账号正确/错误密码哈希验证通过。
- 重启后重新确认 healthy，探针标记及两个种子仍可读。验收结束再次停止专属容器，保留卷与忽略目录内凭据。
- [v0.0 探针运行说明](operations/v00-history.md) 重建脚本、现有干净目录重建记录、独立依赖锁与 Git 忽略范围已核对。仓库为用户指定的私有 `ripvan-winkle/medical-vision`，远端分支列表为空；首次提交仅包含文档、合成原型素材及探针源码，不包含 `.v00`、凭据、真实影像、权重或环境。
- 后续门：业务包启动前按版本关闭账号交付/恢复与部署边界；五图公开许可、模型效果、解释服务、草稿和导出均按各自版本验收，不随本次验证自动通过。正式应用不得启用本地默认种子口令。

## v0.1-A 应用架构候选（2026-11-13）

以下历史记录中的根目录 web/、serve/ 路径为当时路径；当前入口见根 README 的 apps/ 路径。

以下先保留候选首次检查的记录，随后列出初审修复与实际数据库验证。v0.0 文档与工具已迁至 [探针运行说明](operations/v00-history.md)、`infra/v00/`、`scripts/v00/`、`tests/v00/`。历史哈希对应迁移前工件，旧环境与卷保留。

- 前端：Node 22.23.0/npm 10.9.8；React 19.3.1、React Router 8.5.1、Vite 8.3.8、TypeScript 5.9.3，具体版本及传递依赖见 `web/package-lock.json`（SHA-256 `36b852c3561b12acf713b65691d9fb1cd9eca5aaba55e66be59527d4788830d0`）。Vite 包声明 Node `^20.19.0 || >=22.12.0`。`npm run lint && npm run typecheck && npm test && npm run build` 通过（4 tests）；仅基础布局、404 和服务状态，无登录或占位业务。npm 默认用户缓存写入 EPERM，改用项目缓存，未更改用户目录权限。
- 后端：独立 Python 3.12.14 环境，FastAPI 0.162.5、Pydantic 2.14.3、SQLAlchemy 2.1.8、Psycopg 3.3.9、Uvicorn 0.54.0；全部实际解析版本 `serve/requirements.lock` SHA-256 `5083c428f6600a9de9a90dab425944c5a061eeb43fce529c355218d39977f3eb`，conda explicit 锁在 `serve/conda-osx-arm64.lock`。`ruff check app tests`、`mypy app`、`python -m pytest -q`（3 例）及 compileall 通过；其中就绪 200 为模拟，真实 PG 不可用测试为 503。直接调用 `pytest` 初次导入失败，使用项目根上下文的 `python -m pytest` 修正；Starlette 提示 httpx TestClient 弃用警告。依赖锁未做全新环境重建，Python 锁无工件哈希。
- 实际本机启动前后端并经 Vite 同源代理访问：`GET /api/health` 200 `{"status":"ok"}`，配置无服务的本地测试端口后 `/api/ready` 503 `{"status":"unavailable"}`，未泄漏数据库错误；两进程已停止。未获得真实 PG 正向 200、PG 停止后动态切换及浏览器视觉验收证据。浏览器尝试启动失败（Ego Lite `Connection invalid`），未请求额外权限。
- 独立 Compose 项目 `medicalvision-v01-app`，数据库 `vision_app`、卷 `medicalvision-v01-app_app_data`，与 v0.0 探针分离、不暴露数据库宿主端口；API 仅本机 18181。配置静态解析通过；未生成专属凭据、未创建卷或启动数据库。运行需获准创建独立 `.v01/` 受保护密码文件和仅本项目数据库卷，回退可停止容器并删除该专属卷及密码，不使用旧库/旧密码。官方 Python 3.12.14 linux/arm64 镜像清单摘要 `sha256:eb5be8e5b4d0a159c237946bbdd06356dda5d19c30fc4f7843e8046d3a590333`；一次 `docker build` 因 `/Users/winkle/.docker/buildx/activity/...` Operation not permitted 失败，未提权或修改目录权限。镜像构建、容器内密钥权限与整个容器方案尚未验证；当前 Dockerfile 为本地验证草案，其运行用户不应直接视为生产配置。
- 迁移后 `tests/v00/test_synthetic.py` 合成回归通过，`bash -n scripts/v00/rebuild.sh` 通过；未重新运行 v0.0 真实权重或真实图，未从空目录重复 v0.0 完整重建。`git diff --check` 通过；`.v00/`、`.v01/`、node_modules、缓存、凭据均忽略。基线 `c831d73`；保留了原先五份未提交的用户文档变更，迁移项在 Git 未暂存时显示删除与新增，实际文件候选见 `git status --short --untracked-files=all`。未暂存、提交或推送。

### v0.1-A Lead 初审修复

- 连接配置拒绝所有 URL 查询参数，防止 `host`、`hostaddr`、`port`、`dbname`、`service`、`options` 等覆盖已校验目标；使用解析后 URL 构造连接。纯配置负例不发网络请求，以上六项均被拒绝。后端 `ruff`、`mypy` 与 `python -m pytest -q` 通过（9 例）；仍有 TestClient 的 httpx 弃用警告。
- `.env` / `.env.*` 忽略，但保留可跟踪的 `.env.example`；`.v01/` 密码与缓存仍忽略。
- `BUILDX_CONFIG="$PWD/.v01/buildx" VISION_APP_PASSWORD_FILE="$PWD/.v01/not-created" docker compose -f infra/app/compose.yaml build api` 成功，日志 `.v01/v01-compose-build.log`；利用已有构建缓存，未更改权限或 Docker context，未创建数据库容器/凭据/卷。Dockerfile 的 Python 基础镜像参数已有固定有效默认值。`docker compose ps -a` 显示本项目无容器。先前写用户目录失败证据保留。
- 根 README 已补工作区准备、构建、授权后启动、health/ready、停止及仅专属卷清理命令；构建是实测，数据库启动、密钥访问、真实 PG 200 及停库 503 仍未执行，待 Owner 授权独立凭据与卷。未进入 v0.1-B/C。

### v0.1-A 应用专属 PostgreSQL 实测（2026-11-13）

Owner 已授权本项目专属本地随机密码和卷。预检 `desktop-linux`，`medicalvision-v01-app` 原无容器、专属卷原不存在；以独占方式创建 `.v01/app-db-password`，核对属主及 0600，文件被 Git 忽略。固定 PostgreSQL 17.12 ARM64 摘要和已构建 API 镜像启动，数据库无宿主端口，唯一数据卷为 `medicalvision-v01-app_app_data`，标签归属该 Compose 项目；未使用或修改 v0.0 凭据与卷。

- API 及 Vite 同源代理各实测：数据库可用时 health 200 `ok`、ready 200 `ready`；仅停止该数据库后 health 200、ready 503 `unavailable`；恢复后 ready 200。此为实际进程/数据库，非模拟。
- 在 `vision_app` 内创建仅验证用 `v01a_probe_only` 表并写入标记；数据库重启后同卷读回 `v01a-persistence`，随后删除该表，`to_regclass` 验证已不存在。无业务迁移。
- Ego Lite 在本机报 `Connection invalid` 未启动；改用 Codex 内置浏览器实际查看：首页顶部导航、左侧菜单、进程 `ok` / 数据库 `ready` 可见；访问未知路径显示“页面不存在”和返回链接。未做窄屏、键盘或完整视觉验收。
- 测试后停止 API 和数据库容器（均正常退出）、停止 Vite；专属卷及忽略的密码文件保留。需要回退时，使用 `VISION_APP_PASSWORD_FILE="$PWD/.v01/app-db-password" docker compose -f infra/app/compose.yaml down --volumes` 仅删除本项目容器、网络和专属卷，再按授权删除该专属密码文件；删除卷会丢失其中数据。v0.0 卷不得清理。
- 候选仍为未暂存改动，含 Lead 同期文档修改；未提交、推送或开始 v0.1-B/C。容器方案为本地验证用途，不代表生产部署或权限加固验收。

Lead 将安装、配置、启动和验证步骤保留在根 README，状态及实际证据归档于本记录。扫描 11 份 Markdown 的 53 个本地链接，文件路径与锚点全部有效，含 AGENTS 的旧项目教训链接。核对两容器已正常退出、专属卷归属、密码文件权限和 Git 忽略规则。

### v0.1-A 协调方独立验收（2026-11-13）

结论：本地应用架构包通过，不等于 v0.1 全部账号业务或公网部署通过。

- 复跑 web lint、typecheck、4 项测试及 build；serve ruff、mypy、9 项测试全部通过。保留 TestClient/httpx 弃用警告，后续升级时处理。
- 使用已授权 Docker 权限重新启动专属应用容器，实测 ready 200；只停 db 后 health 200、ready 503；恢复 db 后 ready 200。结束停止两个容器，保留专属卷和受保护凭据。未改 socket/系统权限。
- 已核对 Dev 的真实同卷持久性及浏览器首页/404 记录。本轮未独立重复浏览器视觉、窄屏和键盘验收；此包只接受基础架构，完整视觉仍属后续页面验收。
- README 为稳定运行入口；根 AGENTS.md 与迁移后的 docs/TASKS.md 已检查。v00 根目录移除，探针/测试/锁分别保留至 scripts/tests/infra；原 Git 基线可恢复。
- 新后端锁在现有独立环境与容器构建验证；尚未在第二个全空 Conda 前缀重建，不称全平台可复现。
- 后续从 dev 实施 v0.1-B/C；本次不启动账号业务、不发布公网。

### v0.1-A 后端重建与浏览器补充验收（2026-11-13）

候选为 `dev` 的 `82eca71497896a8a3080c406adad6a989ea1e16d`。本次只追加验收记录。

- **后端重建通过。** 在空前缀 `.v01/accept-82eca71-seuhFQ/env`，使用独立 Conda 与 pip 缓存、`serve/conda-osx-arm64.lock` 和 `serve/requirements.lock`，从官方源重建 macOS arm64 Python 3.12.14 环境。未修改全局登记或权限。 `pip check` 无依赖冲突，`python -m pytest -q` 9 项通过，仍有 TestClient/httpx 弃用警告。记录见同目录 `rebuild.log`。
- **新环境启动通过。** 以新前缀的 Python 启动 Uvicorn，绑定 `127.0.0.1:18182`。进程健康检查返回 200 `ok`，故意使用不可达本机数据库端口时就绪检查返回 503 `unavailable`。数据库就绪正例由下方 Compose 浏览器链路覆盖。临时进程已停止。
- **浏览器冒烟通过。** 使用该候选的本地 Vite、专属 Compose API 和 PostgreSQL。首页与浏览器刷新后均显示进程 `ok`、数据库 `ready`。直接访问未知路径和在该路径刷新均显示“页面不存在”；点击“返回工作台”恢复首页并重新取得就绪状态。API 启动前已打开的前端曾显示代理 502，API 就绪后刷新恢复。测试后关闭浏览器任务，停止 Vite 和两个专属容器，保留卷和凭据。
- 本次覆盖 macOS arm64 重建和浏览器基础路由。窄屏、键盘、完整视觉及 v0.1-B/C 业务不在本次补验范围。

协调方已复核上述重建日志和浏览器调用结果，并在新前缀独立复跑 `pip check` 与 9 项后端测试，通过。该补充关闭 macOS arm64 全新前缀重建及基础浏览器路由验证缺口；不扩大账号业务或完整视觉结论。

### v0.1-A 应用目录迁移与基础壳验证（2026-11-13）

基线 `1d078c77acaeebf2bdc6c9a8b93d5fdf16d8b7e7`，开发时工作区干净。`web/` 与 `serve/` 已移动至 `apps/web/`、`apps/serve/`，旧根目录无副本；README、AGENTS、版本计划、Git ignore 与 Compose build context 已同步。旧历史命令与散列保留为当时记录。无 `.github/workflows` CI 配置，本轮未新建。

- 新路径 `apps/web` 使用 `npm ci --cache ../../.v01/npm-cache` 成功；lint、typecheck、test（4 例）、build 均通过。
- 使用 `apps/serve/conda-osx-arm64.lock` 和新前缀 `.v01/serve-migration`、项目缓存重建 Python 环境并安装 `apps/serve/requirements.lock`；在 `apps/serve` 以该前缀执行 ruff、mypy、pytest（9 例）及 pip check 均通过。存在既有 Starlette TestClient/httpx 弃用警告；pip check 时系统默认缓存不可写但检查成功。日志 `.v01/migration-install.log`。
- 以项目内 Buildx 与迁移后 Compose context 重新构建 API 成功；使用原 v0.1 专属密码与卷启动。API `/api/health` 和 `/api/ready` 均 200，同源 Vite `/api/ready` 200，真实数据库连接；未使用 v0.0 卷或密码。结束时 API、DB 和 Vite 已停止，专属卷及凭据保留。
- Codex 内置浏览器模拟视口 375×812、768×1024、1440×900 查看首页与 404，文档宽度分别 375、768、1440，主内容宽度分别 375、560、1232 CSS px；导航、主要内容及 404 返回可见，无整页横向溢出。375px 下以实际 Tab 聚焦菜单和返回链接，浏览器默认焦点轮廓可见；Enter 分别返回首页。未知路径刷新仍显示 404；返回首页刷新后显示 `ok` / `ready`。这是桌面浏览器视口模拟，未做真机、读屏器或完整视觉验收。
- 候选包括目录迁移、`.gitignore`、AGENTS、README、版本计划、协作说明、Compose context 和本记录。`git diff --check` 通过；依赖、构建物、`.v01` 密码及缓存被忽略。Git 未暂存时显示旧路径删除、新 `apps/` 未跟踪；未提交或推送，等待 Lead/协调方独立验收，不进入 v0.1-B/C。

Lead 复核：21 个应用跟踪文件在新路径内容逐字节一致，旧目录无副本。新路径复跑前端 lint、类型检查、4 项测试及构建，后端依赖检查、lint、类型检查及 9 项测试均通过。Compose 配置可解析，直连 API 和 Vite 代理的真实 PostgreSQL 就绪均返回 200。内置浏览器独立复查未知路径刷新仍为 404、Tab 可聚焦返回链接、Enter 恢复首页及就绪状态。三种模拟宽度和 375px 焦点样式以 Dev 的实测记录为证。测试进程与容器已停止，候选交协调方验收。

## v0.1-B/C 登录与受邀开通候选（2026-11-13）

**状态：开发候选，真实 API 已局部验证；浏览器真实完整链路及独立安全/视觉验收未完成，不应宣称 v0.1 验收通过。** 承接基线 `1d078c7` 及原先未暂存的 apps/ 迁移，未覆盖 Lead 文档改动；未进入 v0.2。

- B：新增 `apps/serve/migrations/001_identity.sql`、显式迁移/本地引导命令，稳定 UUID 用户、加盐 PBKDF2-HMAC-SHA256 密码、仅保存 SHA-256 摘要的随机会话、7 天绝对有效期、不透明 HttpOnly SameSite Cookie、服务端退出撤销、登录同事务撤销旧 Cookie 会话；非回环部署默认 Secure。可信 Origin 在启动时显式校验，写操作要求完全匹配；错误响应不输出输入，身份响应 `Cache-Control: no-store`。登录失败按账号摘要持久计数，5 次锁 15 分钟，锁期重试不延长，过期后可恢复；无默认账号。仅本地显式配置可关闭 Secure。
- C：仅 admin 可列全量用户、受邀开通或重新签发待激活账号；一次性高熵设置码摘要保存、绝对 24 小时、原子消费；重签与消费按用户名同一事务锁串行，保持 UUID。已激活重置、账号停用、邮件、公开注册不实现。前端拆分会话入口和页面，提供登录、设置、用户列表/开通、退出、加载和错误状态；焦点/前台/过期时间重验，跨标签只发无身份信息的失效信号；校验中及服务不可用遮罩旧身份，迟到结果通过代次/取消丢弃。登录视觉依据可读取的 LLM 1440 截图方向重画；用户最新精确附件仍未取得，未做逐像素验收。
- 后端 `ruff check app tests`、`mypy app`、`python -m pytest -q` 共 11 项通过；前端 `npm run lint && npm run typecheck && npm test && npm run build` 通过（9 项），包含旧身份迟到结果、跨标签失效、服务失败恢复和过期遮罩的组件测试。TestClient 仍有既有 httpx 弃用警告。组件测试是模拟，不代替真实浏览器。
- 独立 Compose 项目 `medicalvision-v01bc-test`、专属一次性测试卷与随机凭据，未触及 `medicalvision-v01-app` 卷或密码。实际迁移/临时管理员、登录/刷新会话、切号撤销、Origin 拒绝、两角色 API、退出及旧 Cookie 拒绝、双消费一次成功、5 次限制/锁期不延长/过期恢复、重签与消费并发、邀请码到期、会话到期、重复退出、无缓存响应与校验不回显均已执行通过。测试脚本为 `.v01/integration-v01bc.py` 与 `.v01/integration-v01bc-advanced.py`（仅本地忽略文件，生成随机临时凭据）；一次数据库刚启动未就绪导致迁移连接拒绝，确认 `pg_isready` 后重试通过。最终重建后启动瞬间代理 502，等待就绪后 health/ready 均 200。未执行生产迁移。
- Ego Lite 启动时报系统连接无效；Codex 内置浏览器提示 Work 设置禁用本地浏览器，因此未完成真实浏览器 admin→首次设置→user 全链、窄屏与键盘验证。按 Lead 请求暂留此测试项目及 Vite：Compose 文件 `.v01/v01bc-test-compose.yaml`，密码 `.v01/v01bc-test-password` 均忽略；前端 `127.0.0.1:15173`，API `127.0.0.1:18181`，DB 无宿主端口。独立验收需清空**仅此一次性测试卷**后重新执行迁移和交互式 admin 引导，不能重用本测试账号。停止和清理仅此项目：`BUILDX_CONFIG="$PWD/.v01/buildx" VISION_APP_PASSWORD_FILE="$PWD/.v01/v01bc-test-password" docker compose -f .v01/v01bc-test-compose.yaml down --volumes`，另终止本轮 Vite；完成后删除仅此测试密码。保留 v0.1-A 数据和密码。
- 尚未推送、合并或开始 v0.2；未验证生产部署、可访问性、真实用户身份安全交付及完整 UI。最终状态由 Lead/协调方独立评估。
- 最后核验：当前同源代理 health/ready 均 200；仅停止临时测试数据库时带 Cookie 调用 `/api/auth/me` 返回 503、通用错误，恢复测试库后 ready 200。最终后端代码 SHA-256 `apps/serve/app/identity.py` `5c4158d5b4ce42e4109bfce7068e32d9f87d46f813ed1dedbed4c2c58467a00f`，迁移 `40f4e69a7f6d0e78d574dc32284c5f4c99223eeeabf0033c8a670abf0ad3f920`；前端锁 `95f20fc013d2b370a9de5be274597b481d3b52320281b82d5513f8ee0bf8dfff`。`git diff --check` 通过，apps 迁移及 Lead 同期文档改动仍未暂存。

### v0.1-B/C Lead 最终审阅修复（2026-11-13）

- `bootstrap-admin` 密码约束与登录 API 一致为 6–256 字符；测试先复现 257 字符错误进入数据库，再验证 257 拒绝、256 到达数据库步骤。后端 ruff、mypy、pytest 13 例通过，仍有既有 TestClient 弃用警告。
- `App.changed()` 原有 localStorage 异常捕获已存在；新增回归证明广播写入抛错时，已成功退出仍重验并清除旧身份。用户列表和开通请求在 401/503 时立即清空设置码/用户列表并关闭身份；列表成功回调检查取消，邀请和列表请求绑定组件生命周期，卸载后迟到结果丢弃。前端新增 401/503、旧码/列表清除、迟到列表与邀请以及广播失败测试；lint、typecheck、15 例测试和 build 通过，`git diff --check` 通过。
- README 账号初始化与手工启动 Origin 说明同步。测试 API 以修复后代码重新构建，临时 v01bc-test 栈与 Vite 保留给 Lead 接续，ready 200；未重复尝试已被 Work 设置禁用的浏览器。未进入 v0.2、未暂存/提交/推送。

### v0.1 Lead 独立复核（2026-11-13）

- 在最终候选复跑前端 lint、类型检查、15 项测试及构建，后端 Ruff、mypy 和 13 项测试，全部通过。保留 TestClient/httpx 弃用警告。
- 使用仅本机隔离项目 `medicalvision-v01bc-test`，从前端同源代理独立验证管理员开通、首次设置及重放拒绝、普通用户登录与稳定身份、管理员接口拒绝、退出及旧 Cookie 拒绝。另复跑真实 PostgreSQL 限流、锁期不延长、恢复、重签与消费并发、邀请码及会话到期、重复退出。未执行正式库迁移或使用真实账号。
- 管理页面增加长账号标识换行，构建通过。浏览器独立尝试确认 Work 设置禁用本地浏览器，真实账号页面操作、窄屏与键盘仍待复核。v0.1-A 既有壳测试证据不覆盖账号页面，用户最初提供的精确登录附件仍未取得。
- 临时 Vite、API、DB 已停止，测试项目和专属一次性卷与密码已清理。既有 `medicalvision-v01-app` 卷保留。候选留在 `dev` 工作区，未暂存、提交或推送。


### v0.1 Owner 独立验收（2026-11-13）

本轮用户授权一次性隔离卷、测试凭据、临时账号及迁移，并要求验后清理。已完成前端15项、后端13项测试、真实PG正反例与浏览器管理员→设置→普通用户主链；补390px三账号页面及局部键盘检查。发现F01重验证清空设置码/输入、F02导航当前项无视觉区分；F03登录视觉差异待收口。结论为核心主链通过、整包暂不签收，退回当前包，不自动进入v0.2。详细范围、复现与未验项见[报告](acceptance/v0.1/REPORT.md)。测试项目`medicalvision-owner-accept`的容器/网络/卷及临时凭据已删除，Vite和原型服务停止，浏览器任务关闭；未改业务代码或既有数据库。候选以报告目录的文件SHA-256清单绑定。

### v0.1 Owner 验收 F01/F02/F03 修复候选（2026-11-13）

按 `docs/acceptance/v0.1/REPORT.md` 退回意见修复，原报告和截图未覆盖；结果待 Lead/Owner 独立复核，未提交或推送，未启动 v0.2。

- **F01：** 普通 focus/visibility 重验保留已挂载的同 ID/同角色页面和内存输入；受保护页面等待期间用 `inert` 与可见性遮罩阻止操作，只有有效且相同身份恢复。身份变化、角色变化、401、503、显式切号/跨标签失效及到期仍清理旧状态；继续使用取消和代次防迟到响应。匿名登录与首次设置的普通重验不卸载表单。组件测试先复现旧设置码/匿名输入丢失，再验证同号保留设置码和输入、匿名两表单保留焦点、不同身份/同 ID 角色变化、后台 503、旧响应及过期失败关闭；设置码不持久化。
- **F02：** 仅 `aria-current=page` 的菜单使用蓝底选中，普通、hover 与焦点轮廓样式分别表达；浏览器在工作台/管理页 1440×900、390×844 检查 `aria-current` 与实际背景：每页仅当前项有蓝底，未选中透明，hover 显示浅灰蓝。页面无整页横溢出（文档宽分别为 1440、390）。桌面和窄屏截图存 `docs/acceptance/v0.1-fix/`；键盘导航在本次自动化未取得有效焦点证据，不能称通过。
- **F03：** 对照旧报告 `prototype-login.png`、`docs/prototype/key-pages.html#login`，登录页改为连续浅蓝至白渐变、右侧较窄卡、品牌图标与副标题、参考标题/按钮和间距，保留首次设置入口与研究用途说明。桌面及 390px 截图分别为 `docs/acceptance/v0.1-fix/login-desktop.png` 与 `login-mobile.png`；与认可原型仍有简化图标、未绘装饰线和底部能力区、登录卡辅助说明与窄屏纵向堆叠的差异，未宣称 Owner 签收。
- **实际真实链路：** 独立 `medicalvision-v01fix-test` PG/卷、随机本地账号，迁移后以浏览器完成 admin 登录、受邀开通、退出、首次设置、user 登录/刷新、无管理菜单及退出；受控连续 focus+visibility 后原设置码及用户名仍在，匿名首次设置及登录表单输入/焦点经 focus 保留。触发事件是受控模拟，不等于实际跨应用切窗已验。中途首次设置成功后 `text=返回登录` 匹配到提示和链接两项，改用明确链接继续，不是业务失败。
- **未完成：** 两次纯键盘登录尝试未进入工作台，第一次观察到焦点次序使用户名未填、密码框误填；第二次未达到目标，未确定原因，按同目标两次失败停止，不宣称纯键盘登录通过；其余鼠标/表单驱动链路成功。管理页键盘 Tab 在当前自动化未观测到目标链接焦点，焦点 CSS 已定义但本次不能宣称真实键盘验收。未验证真机、软键盘、读屏器、真实跨窗口切换或完整视觉。
- 前端 `npm run lint && npm run typecheck && npm test && npm run build` 通过（21 tests）；`git diff --check` 通过。Ego Lite 默认启动受限，按用户授权申请应用启动权限后使用。任务结束关闭浏览器、停止 Vite、删除仅本轮测试容器/网络/卷和临时随机凭据；既有 v0.0/v0.1-A 卷与密码未改。新截图为测试临时 admin，未包含密码或设置码。现有工作区改动、原始验收报告和截图保留。

#### Lead 独立复验

- 独立 Compose 项目 `medicalvision-v01fix-lead` 使用专属测试卷和临时随机账号。真实 PostgreSQL 下等待表单可见后，用 Tab 聚焦用户名、密码及提交按钮，以键盘输入并按 Enter，工作台出现用户管理入口。每步确认焦点或输入长度，未记录凭据值。管理页生成设置码并输入新用户名后，连续触发 focus 与 visibilitychange，码与输入均保持。真实跨应用切窗未实测。
- 管理页 1440×900 与 390×844 均只有当前项蓝底，未选中透明，无整页横向溢出；返回首页后工作台项选中。以程序聚焦确认 Enter 可激活侧栏链接。当前测试环境 Tab 未聚焦侧栏链接，侧栏 Tab 验收未确认。
- 对照 [认可原型](acceptance/v0.1/prototype-login.png)、[修复后桌面](acceptance/v0.1-fix/login-desktop.png) 和 [390px 截图](acceptance/v0.1-fix/login-mobile.png)。渐变、卡片位置和标题按钮已收口，简化图标、说明与窄屏堆叠保留，待 Owner 复看。真机、软键盘与读屏器未验。
- 独立复跑前端 lint、类型检查、21 项测试及构建，后端 Ruff、mypy 与 13 项测试均通过。关闭浏览器、停止本轮 Vite，清理专属容器、网络、卷及临时凭据，保留既有开发卷。原 Owner 报告不变，未提交或推送。


### Owner 第二次独立验收（2026-11-13）

F01/F02关闭，F03按认可方向通过，接受图标/装饰/辅助文案的已列差异。实际Tab可到达退出和两侧栏链接，键盘输入+Space登录通过；Enter激活未稳定确认，保留定位。受控focus/visibility重验保留码和输入；原生切窗后状态仍在，但未捕获可信焦点事件，不宣称已验证真实切窗触发重验。停库遮蔽和恢复重试通过。完整证据、限定范围与截图见[第二次报告](acceptance/v0.1-recheck/REPORT.md)。本轮隔离资源已清理，无业务代码修改。

### v0.1 Owner 签收（2026-11-13）

Owner 确认验收通过并授权推送。代码基线 `0bb5842`，签收时核对了第二次验收清单中的 35 个文件。历史报告的结论保留为当时记录。Enter 激活与跨应用事件等保留项见[复盘](versions/v0.1-retrospective.md)。[v0.2 规划](versions/v0.2-plan.md)已准备，未派工。

### v0.2 Dev 开发候选（2026-11-13）

状态：开发候选，**五张样例未齐备，未完成验收，不进入 v0.3**。实现样例/PNG/JPEG 共用暂存、确认、本人列表与回看，显式 002 迁移、私有影像卷、24 小时过期清理、每人五个暂存及 1 GiB 配额、带归属校验的图片接口、确认事务幂等和前端缩放/平移/复位。确认页展示来源、尺寸、视位证据、候选模型和本步数据去向；不调用模型。运行方式见 README，逐张来源、散列及限制见 [样例审查](versions/v0.2-samples.md)。

- 后端在 `apps/serve` 执行 `ruff check app tests`、`mypy app`、`python -m pytest -q`：18 项测试通过；保留既有 TestClient 弃用警告。覆盖大小/像素上限拒绝、动图及损坏文件拒绝、EXIF 方向和元数据移除、注入文件重命名失败后无残留。前端 `npm run lint && npm run typecheck && npm test -- --run && npm run build` 通过，21 项既有组件测试通过；这些组件测试并非对新页面的完整自动化覆盖。
- 使用专属 `medicalvision-v02-test` 容器、一次性 PostgreSQL/私有图片卷和随机账号：合成样例及 PNG/JPEG 上传、伪装扩展名、损坏文件、样例不可用/散列不匹配、超 10 MiB、五个未确认上限、未勾选拒绝、并发确认与重复请求返回同一记录、A/B/无归属管理员隔离及匿名拒绝通过。四张经初查的本地 PA 样例逐一暂存、确认、重复确认、去元数据；重启 API 与 PG 后四张私有副本散列及列表仍可读，显式过期清理不影响确认记录。测试完成已删除该隔离容器、网络、专属测试卷和临时凭据，保留 `.v02/samples/` 本地副本及原 `ex/`，未修改旧数据库或卷。
- 浏览器使用临时 user 与合成图完成上传、确认、记录和回看；工作台、确认、列表以桌面及 390px 模拟检查无整页横向溢出；受控 focus/visibility 重验保留确认状态。两次 Enter 登录尝试未达到目标，原因未定位；不宣称键盘回归通过。未独立覆盖真实跨应用切换、真机、读屏器、全部错误恢复及逐状态原型对照。
- 第五张 `00000004_000.png` 的本地来源清单为 AP，含 XMP 和画面遮挡，编辑经过待复核；未进入真实图像链路，须补证或替换。四张的 NIH 来源为本地文件和清单证据，未用官方原始文件散列独立核验；人工全帧初查不等于去标识保证。尚未实测 1 GiB 配额边界、启动时过期清理、精确大小/像素上限接受边界、实际切号迟到响应，未进行独立 QA 和 Owner 验收。存在样例卡无缩略图等原型视觉差异，须由 Lead 逐项复核。
- 未暂存、提交、推送或发布。Lead 负责独立复核并决定第五张素材处理及剩余验收，保留既有工作区改动。

### v0.2 Lead 独立复核与退回（2026-11-13）

**结论：当前候选退回修复，暂不提请 Owner 签收。** Lead 在当前工作区独立复跑前端 21 项测试、lint、类型检查和构建，以及后端 18 项测试、Ruff 和 mypy，全部通过。以下额外复现使用合成输入和临时测试。隔离 PG、重启和实际浏览器主链仍引用 Dev 的实测记录，待修复后对同一候选独立复验。

| 项目 | 证据与修复验收 |
| --- | --- |
| F01 换图沿用上一张的确认 | 用组件测试从 `/confirm/a` 切到 `/confirm/b`，延迟 B 的详情响应。界面仍显示 A 的来源及已勾选确认项，此时提交会向 B 的确认接口发送 `confirmed: true`。切换输入时重置来源、勾选、预览和请求状态，B 就绪后要求重新确认。记录详情切换也须清除上一条内容和错误，覆盖迟到响应及切号。 |
| F02 私有副本丢失灰度层次 | 合成 16 位 PNG 的五个像素值为 `0, 255, 256, 2000, 65535`，保存后的值为 `0, 255, 255, 255, 255`。保留可支持输入的像素信息，去除元数据并正确应用方向。确实无法无损接收的输入须在保存前明确拒绝。 |
| F03 接口未拒绝多文件 | 同一 multipart 请求提交两个 `file` 字段，仍进入文件保存和数据库写入路径。拒绝多文件、重复选择字段及样例和文件混用，并验证超限请求在写入私有卷前被拒绝。 |
| F04 影像失败恢复与界面差异 | 代码复核发现图片加载失败无专门提示，普通影像存储 503 与会话失败共用退出视图。补充预览失败、暂存过期、存储异常的可达恢复，确保未加载有效预览时不能确认。按认可工作台方向补齐已准入样例缩略图，核对记录的状态、来源、版本语义与时间。 |
| F05 样例交付差一张 | 四张 PA 图已有本地匹配及初查记录。第五张因编辑经过、画面遮挡和素材证据未闭合，继续保持不可用。按规划优先用可核验的去标识 PA 素材补位，逐张记录来源、许可、署名、视位、处理及散列。当前 AP 视位记录本身不作为拒收依据。 [逐张证据](versions/v0.2-samples.md) |

Dev 在同一修复候选补验桌面和 390px、原型适用页面与错误状态、Enter 操作、并发确认、实际切号、应用与 PG 重启、启动与显式清理、大小和像素边界以及 1 GiB 配额。核对清理失败时能否重试、配额拒绝前是否已有持久文件写入，并记录结果。五张准入齐备后提交 Lead 独立复验，Owner 签收后再推进下一版。

### v0.2 Lead 退回后的 Dev 修复候选（2026-11-13）

**待 Lead 独立复验，五张样例准入仍未闭合；未提请 Owner 签收。** 此记录不覆盖上面的退回结论，候选与用户既有文件均保留在当前工作区。

- F01：确认和记录详情按路由 ID 重建状态，输入切换立即丢弃来源、勾选、预览、错误和提交状态；卸载时中止旧请求并忽略迟到结果。组件回归复现 A→B 加载间旧信息和勾选残留，修复后验证隔离、重新勾选和旧详情迟到。真实浏览器完成 B 登录/确认，再退出并用 A 登录尝试直达 B 的详情，显示错误且没有影像。
- F02：对 16 位灰度 PNG 保留原始灰度值和方向、剥离元数据；不能由当前解码器无损处理的 16 位彩色、灰度透明 PNG 在存储前拒绝，保留普通 PNG/JPEG 输入。回归以 0、255、256、2000、65535 五级像素验证，另测彩色 16 位拒绝；隔离 PG 中实际上传和读回五级像素一致。
- F03：在读取及保存前检查 multipart 所有同名字段，重复 file、重复样例、样例与文件混用均拒绝。API 及隔离 PG 回归覆盖；10 MiB 接受、10 MiB + 1 字节拒绝、4000×4000 接受、4001×4000 拒绝实测通过。临时精确大小文件通过在有效 PNG 后附零字节构造，测试实际文件大小，不表示真实业务图像的质量验证。
- F04：确认须等预览成功加载；图片加载失败给出重试和重新选择路径，过期提示重新选择，普通影像存储 503 不再切换为身份失效视图。已准入样例通过鉴权、散列核验后提供缩略图；记录详情展示实际状态、来源、创建/更新时间，并明确模型尚未运行。浏览器实际移动私有测试图触发加载失败、勾选后确认仍禁用；恢复文件后重试成功并允许确认。过期后显示可返回工作台。工作台、确认、列表桌面及 390px 截图放在忽略的 `.v02/evidence/`（含私有样例，不提交）；记录列表与页面在测量宽度下无整页横向溢出。截图仅供本地 Lead 复核，不代表对原型每个页面状态逐项通过。
- 同一修复候选重新在专属 `medicalvision-v02-test` 隔离 PG/图片卷跑通合成上传、并发确认/重试、本人/其他用户及无归属管理员隔离、四张现有真实样例逐个暂存确认、API/PG 重启后四张副本散列与列表一致。1 GiB 验证通过修改测试数据库的计数字段模拟配额已满，确认拒绝前后私有卷文件数不变；没有实际写入 1 GiB 数据。过期暂存应用启动清理和显式命令清理均通过，已确认记录保留。删除文件失败时保留数据库行，单元测试注入失败后再次清理成功。文件重命名失败测试确认无持久残留。数据库和私有卷跨事务/文件系统不是原子系统，意外断电导致的孤儿文件恢复尚未验证。
- 键盘 Enter：登录账号与密码已输入、焦点在 password，表单校验通过、提交按钮未禁用；两次 Enter 的 keydown 被捕获，但未观察到 submit 事件。相同浏览器的最小原生 HTML 表单可由 Enter 触发 submit；因此不能把问题简单归因于浏览器工具，也未定位应用页面的根因，不宣称 Enter 通过。未实测真机、读屏器、真实跨应用切换事件、所有错误状态及完整原型逐项视觉验收。
- 第五张原图继续不可用；AP 标签本身不是拒收理由。新查 PA 候选及第三方镜像、本地元数据、散列和独立官方原图比对缺口详见 [素材记录](versions/v0.2-samples.md)。Google NIH 原 PNG 桶要求请求者计费，未使用计费项目；未将候选加入清单或公开分发。
- 验证：`apps/serve` 的 Ruff、mypy、pytest 26 项通过（保留既有 TestClient 弃用警告）；`apps/web` 的 lint、typecheck、25 项测试和 build 通过；`git diff --check` 通过。新增测试覆盖路由切换、预览失败、16 位灰度和不支持的彩色、重复 multipart、写入与清理失败及配额拒绝。测试项目及一次性凭据在交接前清理，忽略目录中的本地样例、副本、候选及验收截图保留；未提交、推送或进入 v0.3。

### v0.2 Lead 第二轮独立复验（2026-11-13）

**核心链路复验通过，整包待补验。** 独立复跑前端 25 项、后端 26 项及 lint、类型检查、前端构建。换图后重新确认、16 位灰度、重复 multipart、预览失败、配额拒绝与清理失败回归均在本轮测试中通过。

- 独立隔离 PostgreSQL 上迁移及登录通过。四张已启用样例均可预览和确认，并发确认返回同一记录。无归属管理员和未登录请求无法读取本人图像。重启 API 和 PostgreSQL 后四条记录及影像散列一致。真实浏览器完成点击登录、选样例、确认、保存和回看，390px 记录详情无横向溢出。未逐页复做全部原型状态或重新模拟 1 GiB 占用。
- **Enter 仍未通过。** 在独立浏览器会话中，密码框获得焦点，表单校验通过，提交按钮可用。观测到可信 `keydown` 和 `keyup`，未观测到 `submit`，仍停留在登录页。点击同一提交按钮可正常登录。后续应定位键盘提交链，并以真实浏览器记录键盘登录和按钮提交回归。
- **第五张仍未准入。** 已定位 NIH Box 上的 [原始归档](https://nihcc.app.box.com/v/ChestXray-NIHCC/file/219764235225) 及 [官方元数据](https://nihcc.app.box.com/v/ChestXray-NIHCC/file/219760887468)。本轮未取得原图完成比对。可沿该路径核验现有替代候选，或提供另一张来源与去标识证据完整的素材。 [素材记录](versions/v0.2-samples.md)
- 本轮浏览器页面、Vite、隔离容器、卷及临时凭据已清理。候选业务代码未改，整包暂未提请 Owner 签收。

### v0.2 Enter 与第五张素材补修（2026-11-13）

**Dev 修复及本地五张准入证据已交付，待 Lead 独立复验；未提请 Owner 签收。** 本次只收口第二轮退回的 Enter 和第五张素材。

- Enter 事件定位：有效表单密码框收到可信 keydown/keyup，keydown 捕获阶段 `defaultPrevented=false`、到 window 冒泡阶段变为 `true`，默认提交因此未产生；应用表单没有注册业务键盘阻止代码，事件取消的具体来源尚未证实。同浏览器最小原生表单 Enter 可提交。登录表单以捕获阶段对输入框 Enter 调用原生 `requestSubmit()`，保留浏览器原生必填验证；忽略输入法组合、229 和重复按键，通过同步标记防止请求未完成时重复提交。新增组件测试先复现失败再通过，覆盖有效 Enter、必填无效事件、IME 与重复/待响应。真实浏览器通过键盘输入、Tab 到密码框、Enter 登录；退出后以按钮点击登录也通过。合成输入法事件不等于真机 IME 验证。
- 第五张改用 NIH 官方归档 `00001075_000.png`。官方元数据给出唯一 PA 匹配；原图和私有副本散列、下载来源、逐项初查、署名及局限见 [样例记录](versions/v0.2-samples.md)。原 `00000004_000.png` 不启用，AP 标签本身不作为拒收依据。五张样例在隔离 PG 逐张通过可用状态、缩略图、暂存、确认和重复确认；重启 API/PG 后五条图片散列一致。浏览器实际选择第五张、确认并打开记录。
- `apps/web` lint、typecheck、27 项测试与 build 通过；`apps/serve` Ruff、mypy、26 项测试通过，保留 TestClient 既有弃用警告。未改其他业务功能，不运行模型，不对外发布。真实键盘验证来自自动化浏览器的可信事件，不替代真机、读屏器或真实输入法验收。
- 官方候选提取时只保存单张原图；搜索过程及 Box 下载取消限制详见样例记录。临时测试容器、卷和账号密码在交付前清理；本地忽略目录保留样例、来源证据和截图。未提交或推送，不进入 v0.3。

### v0.2 Lead 最终独立复验（2026-11-13）

**本地交付范围通过 Lead 独立复验，待 Owner 签收。** 在当前候选独立复跑前端 27 项测试、lint、类型检查与构建，后端 26 项测试、Ruff 与 mypy，全部通过。保留既有 TestClient 弃用警告。

- **键盘与真实浏览器。** 用临时受邀普通用户，在真实浏览器中输入用户名、Tab 至密码框、输入密码并按 Enter。观察到一次可信 `submit` 并进入工作台。退出后点击登录按钮可再次进入。第五张样例在真实浏览器完成选择、预览、确认和回看。工作台、确认页和记录列表在 1440px 与 390px 无整页横向溢出，确认页放大与复位通过。输入法组合仅有组件模拟覆盖。
- **影像与 PostgreSQL。** 在独立项目中迁移，五张样例均通过预览、暂存与并发确认，合成 PNG 和 JPEG 亦走同一确认链路。第二个普通用户、无归属管理员及未登录请求均不能获取记录影像。重启 API 和 PostgreSQL 后，七条记录及副本散列一致。
- **素材。** 独立核对五个副本的清单散列及空元数据。第五张替代图的本机原文件和官方 CSV 散列与交接记录一致，编号在 CSV 中唯一匹配 PA，去元数据副本与原图解码像素一致。本轮复核 Dev 留存的官方来源证据，未重新获取完整归档。原第五张仍停用，样例及原件仅留在 Git 忽略目录。 [逐张素材证据](versions/v0.2-samples.md)
- **原型与验证边界。** 工作台保留上传、五卡及记录入口。上传使用原生文件控件，原型拖放区外观及工作台内的最近研究表未实现，回看由独立记录页提供。核对了这些差异及适用页面的尺寸和主要操作，完整错误状态视觉、真机、读屏器与真实输入法未独立覆盖。上轮 Dev 的边界、启动清理和模拟配额证据保留。
- 已关闭本轮浏览器测试、Vite，删除专属测试容器、卷及临时凭据。候选留在工作区，等待 Owner 签收后再处理版本归档与后续开发。


### v0.2 Owner 独立验收（2026-11-13）

核心链路通过，整包不通过，退回当前包。独立前端27项、后端26项及静态检查/构建通过；真实PG验证五张样例、PNG/JPEG、幂等并发确认、对象隔离、分页、大小/像素边界、配额注入、显式/启动清理与21条记录重启散列一致。浏览器登录和确认Enter通过，预览失败禁确认及重试恢复通过。

新发现O02-01（P1）：1440px下1024方图适应后显示768×768，而区域高520，底部248px被隐藏；390px下200×800合成纵图亦超出360px区域。复位仅清零变换，未保证完整图落入区域，违反R06。详细复现、候选散列、局限与截图见[报告](acceptance/v0.2/REPORT.md)。Dev修复后独立复验，不自动进入v0.3。

本次未改业务代码。隔离项目medicalvision-v02-owner的容器/网络/PG与图片测试卷和临时凭据已清理，Vite及浏览器停止；真实样例截图只留在忽略目录，不随代码提交。


### Owner 下放 O02-01 修复任务（2026-11-14）

用户本轮明确要求：如仍存在问题，由 Owner 与本项目 Lead 沟通并下放修改任务。当前 O02-01 未关闭，查看器相关 CSS 仍与失败候选一致。任务交给本项目 `lead`：组织 Dev 修复完整图适应/复位，按 Owner 报告覆盖确认页和详情、横/方/纵三种比例、1440px与390px，记录首次加载和复位后图片四边界均在容器内的实际尺寸及截图；复查缩放、平移、预览失败、换图重置、Enter和同身份重验。只处理当前包及直接回归，不重开已通过需求，不进入v0.3，不提交/推送或扩大真实数据/发布权限。Lead独立复验后在本任务记录交付候选与证据，交回Owner复验；当前整包仍未签收。详细输入见 `docs/acceptance/v0.2/REPORT.md`、`fit-measurements.json` 及其中截图链接。

### O02-01 Dev 修复候选与合成图复验（2026-11-14）

**已交 Lead 独立复验，Owner 原验收结论保留，v0.2 尚未签收。** 在同一共享工作区仅修改 Viewer、其样式及相关回归：查看区域使用固定容器内的显式网格轨道，限制图片以原比例完整适应；查看区域实际尺寸变化时恢复 100%/零偏移。Owner 验收候选的 46 个文件中仅 `Images.tsx`、`Images.test.tsx`、`style.css` 散列变化；新候选的逐文件散列见 [清单](acceptance/v0.2-fit-dev/candidate-manifest.json)。

- 专属隔离 PostgreSQL/图片卷、临时管理员和 3 张四角彩色标记合成图，真实浏览器覆盖确认页与记录详情 × 1440×900 / 390×844 × 横 800×200、方 1024×1024、纵 200×800，共 12 组；每组分别记录首次、放大 125% 并拖移 35×25、复位的图片/容器完整坐标及 transform，保存首次和复位共 24 张截图。首次及复位全部四边在容器内，保持比例；基于各组坐标检查截图中的四个颜色标记均可见。[测试说明、矩阵、合成图片、截图及测量文件](acceptance/v0.2-fit-dev/README.md)。
- 同一页面实际从桌面切换窄屏、详情从窄屏切换桌面后，均自动恢复完整适应；同身份会话重验成功后已勾选状态和缩放保持。实际换图后勾选清零、transform 为单位矩阵。移走测试图注入加载失败后即使已勾选也不能确认；还原后重试图片及确认恢复。键盘输入后 Tab 到密码框、Enter 登录，以及复选框 Tab 到确认按钮、Enter 创建记录通过。focus 重验为受控事件，不声称真实系统切窗；真机、读屏器和真实输入法未验。
- 前端 `npm run lint && npm run typecheck && npm test && npm run build`：28 项测试通过；后端 Ruff、mypy、pytest：26 项通过，保留既有 TestClient 弃用警告。`git diff --check` 通过。本轮仅使用合成图，未访问额外真实素材或运行模型。浏览器、Vite、测试容器/网络、专属 PG 和图片卷及临时凭据已清理；没有提交、推送或进入 v0.3。

- 补验说明：首轮方图为 512×512，发现无法直接覆盖 Owner 的 1024×1024 裁切边界后，改用 1024×1024 方图并重跑全部 12 组和 24 张截图，已更新证据；桌面方图实际为 520×520，四角可见。Lead 复验服务正在使用默认端口，补验另用 15174/18184 和专属容器；测试代理改写 Origin 至后端允许的本机值，本轮不据此验收 Origin 安全配置。其余回归在原 15173/18181 隔离环境实测。

### O02-01 Lead 独立复验与交回 Owner（2026-11-14）

Lead 对同一修复候选核对了 46 个文件散列，独立复跑前端 28 项、后端 26 项及检查与构建。确认页和详情、1440px/390px、横/方/纵图共 12 组，首次与拖移后复位的图片四边均在查看区域内，24 张截图的四角色块均可见。独立复验了视口切换、换图清状态、受控 focus 同身份重验、预览失败禁确认及重试、Enter 登录和确认。真机触控、读屏器、真实输入法及系统切窗未覆盖。仅本次隔离资源和临时凭据已清理。修复通过 Lead 复验，交回 Owner，整包仍未签收。 [报告、测量和候选散列](acceptance/v0.2-fit-lead/REPORT.md)


### O02-01 Owner复验与v0.2签收（2026-11-14）

O02-01关闭，v0.2在已批准的本地研究交付范围内通过Owner验收。46文件散列匹配，前端28项及检查/构建通过；独立真实浏览器12组首次/复位全帧通过，24张合成截图、尺寸测量及范围说明见[报告](acceptance/v0.2-fit-owner/REPORT.md)。Enter登录/确认及视口切换适应通过。未变化的后端、样例、隔离与持久化结论沿用前次Owner验证；没有冒称本轮全部重跑。测试浏览器、Vite、专属容器/卷及临时凭据已清理。原退回报告保留为历史，不自动进入v0.3，未提交推送。

## 2026-11-14 全仓目录重整候选

按 Owner 指定计划将后端迁至 `apps/api/src/medical_vision_api/`，本地与 v0.0 Compose 迁至 `deployment/`，探针锁与测试归入 `scripts/`，并分类迁移技术准备、交付计划、协作和运行文档。原 PRD、任务记录、认可原型和验收证据路径保留。迁移前 216 个已跟踪及未跟踪文件的快照和散列分别位于本机 `/private/tmp/vision-before-restructure.tar` 与 `/private/tmp/vision-before-restructure-sha256.json`，逐项检查均有对应文件，SQL、依赖锁、前端源码和验收证据散列一致。

前端 lint、typecheck、28 项测试及 build 通过。迁移前后后端 Ruff、mypy、26 项测试及 pip check 通过，测试环境使用独立临时 Python 3.12 环境与现有依赖锁。v0.0 合成探针、脚本语法和两个 Compose 配置解析通过。API 镜像构建、新包入口与迁移文件定位通过。独立临时 Compose 项目执行两项 SQL 迁移，通过前端代理验证 health、ready、登录、合成图上传、确认和记录回看，测试容器和临时卷已清理。保留既有 Starlette 弃用提示及 v0.0 NumPy 提示。本次候选等待 Lead/QA 独立复核。

### Medical UI 基准包接入（2026-11-14）

已在 Vision 真实路由迁移 `medical-ui-contract@0.1.0` 的外壳、主题、基础组件和页型。工作台先完成浏览器验证，随后推广至确认、记录、详情和用户管理。使用隔离数据完成主要视口、上传状态、确认和权限抽查，等待独立验收。已签收的 v0.2 证据保留。[来源、实测截图和验证边界](acceptance/ui-contract-0.1.0/REPORT.md)

## 2026-11-14 本地文件归位候选

- 原始图片、审核样例和待审核候选迁至 `data/samples/`。5 张原图、5 张审核副本及原容器样例清单共 11 个文件，迁移前后散列一致。宿主机样例清单已按新绝对路径生成，容器仍通过 `/approved-samples/` 读取。
- API Conda 环境与 v0.0 探针环境按锁重建至 `storage/envs/api/` 和 `storage/probes/v00/baseline/env/`。缓存、运行配置、旧版本证据分别归入 `storage/cache/`、`storage/local/`、`storage/archive/`。旧环境及本地验收脚本归档为历史快照。活动入口中移除了对旧目录的依赖。
- 平移后从根目录和 `apps/api/` 执行 Ruff 均通过，缓存位置为 `storage/cache/ruff/`。API 26 项测试、前端 28 项测试及 lint、typecheck、构建通过。v0.0 重建核对 wheel 散列、依赖与合成探针通过。
- 两份 Compose 配置解析通过。停止态 Compose 容器已更新凭据和样例绑定，保留数据库卷。当前本机 API 已从新 Conda 环境启动，经前端代理的 `/api/ready` 返回 200。既有本地库仍使用 `medicalvision-v02-local-pg-data`，只读核对时有 0 条影像记录。独立临时库通过重复迁移、管理员引导、登录、五张样例可用及合成图上传、确认、回看，临时数据库和测试凭据已清理。
- Git 忽略 `data/` 和 `storage/`，旧根目录已归档或清理。等待独立复核。

### v0.2 归档关闭（2026-11-14）

Owner 授权提交当前工作区。归档包含 v0.2 实现与验收证据、后续目录重整、Medical UI 接入及本机样例默认配置。归档前独立复跑前端 28 项、后端 27 项和静态检查、前端构建；新建隔离 PostgreSQL 实测默认加载五张样例，并逐张暂存、确认、重复确认与本人回看。Owner 签收结论及 UI 接入的独立验收边界按各自报告保留。 [v0.2 复盘](versions/v0.2-retrospective.md)

## v0.3 Dev 离线候选与 P0 回归（2026-11-15）

当前未提交候选及前序 v0.3 改动均保留；[Dev 报告](acceptance/v0.3-dev/REPORT.md)包含 P0 测量、截图、文件/数据库恢复、并发/归属、测试范围和遗漏。锁定 UI 的 1440/992/991/769/768/390 稳定布局、登录 Enter、桌面菜单 Enter 通过；**本次 390px 移动菜单按钮 Enter 两次未打开；Lead 独立环境复测可打开并完成菜单 Enter 跳转，暂列间歇现象**。未捕捉可信系统切窗事件，不宣称该项通过。

研究运行离线候选提供本人显式启动、持久状态、不可变 Evidence 和阶段重试；同标识并发重试只执行一次，孤儿运行在锁可获取且确为运行中时可恢复。解释正文数字新增人工核对提示，保留原始数值与四位显示；该筛查保守且无法覆盖所有数字写法或语义。隔离 PG 验证了文件缺失与恢复、数据库停启、并发及权限，局限详见报告。

前端 lint/typecheck/32 tests/build、后端 Ruff/mypy/35 tests、合成 CPU 测试通过。未读取密钥、未重新发起百炼请求，Lead 一次真实调用的额度已用完；离线适配器未连接应用真实解释，真实响应也未回放或绑定 Run，v0.3 真实闭环尚未完成。保留 `docs/acceptance/v0.3-live/` 原报告，未提交或推送。测试容器/卷及临时凭据在交付前清理；不得影响现有开发服务和数据库。

### v0.3 解释阶段注入与离线应用测试（2026-11-15）

解释适配器已通过应用工厂注入到真实 Run 的解释阶段，不再只有脱离运行流程的独立适配器测试。**默认服务没有解释能力，也不读取配置文件或将环境变量、回放、已有调用记录作为授权；没有新真实请求。** 当前也没有开放回放文件导入入口，Lead 可在隔离测试 harness 中独立验证真实留档，不得将其标为应用真实外发。

- 注入 `test_transport` 必须使用 `httpx.MockTransport`，模拟调用的结果标记为“模拟传输（未外发）”；无注入时合成测试结果标记“本地测试替身”；经明确权限能力运行的外部结果标记“外部解释”。解释阶段持久化来源、提供方、模型和提示词版本；结果页展示这些字段，不展示密钥。历史无标记结果明确显示“来源未标记”，不推断其真实性。
- 外部调用没有通过环境变量自动开启：必须由可信应用装配代码明确提供配置、授权及一次性许可；许可绑定单个 Run 和五项精确结构化证据摘要，线程安全地仅允许一次尝试，失败或超时仍消耗该许可，跨 Run/证据不同不能使用。进程级许可不持久化，服务重启后不会自动恢复授权；当前没有授权创建入口，也没有调用真实服务。配置对象的打印表示不包含密钥。真实外发仍须 Owner/Lead 明确另行批准。
- 新增可选隔离 PG 应用集成测试 `apps/api/tests/test_research_integration.py`：新建临时账号及合成图，经真实认证、上传、确认、运行、Evidence 和 MockTransport 解释/检查，覆盖首次成功、HTTP 失败后重试、超时后重试；检查每次解释请求只有 E1–E5 引用、固定标签和原始分数/缺失，无文件名或图片；成功上游各一条 Attempt、失败解释两条 Attempt，重试前后 Evidence 一致。用 fake CV/环境变量检查默认应用仍不调用适配器，配置变量本身不授予调用权限。另有未授权无请求、重定向/超时、单次权限并发、跨 Run/证据拒绝、敏感错误不泄露及来源不能误标的单元测试。测试完全通过 `MockTransport`；未读取或回放 Lead 私有响应。
- 后端在专属 `medicalvision-v03-explainer-dev-pg`（127.0.0.1:15435）中 `ruff check src tests`、`mypy src` 和含隔离 PG 集成测试的 pytest **46 项通过**；不提供 `VISION_V03_INTEGRATION_URL` 时四项 PG 集成测试会明确跳过。前端 lint、typecheck、35 项测试及 build 通过；结果页来源三种标记均有组件测试。保留既有 TestClient 弃用和 Vite 大包提示。测试数据库容器、卷和随机凭据在交付前删除；不触碰开发库、Lead 环境或解释配置。真实外部调用、服务端授权交付方式及跨进程/持久化额度治理尚未验收；不提交、推送或进入 v0.4。

### v0.3 Qwen 关闭思考参数小修（2026-11-15）

按 Lead 指定范围，解释适配器对模型 ID **精确等于** `qwen3.8-flash` 的 HTTP 请求体顶层加入 `enable_thinking=false`；其他模型 ID 不添加该字段，保持 `stream=false`、`max_tokens=512`、默认不外发和一次性许可机制。提示词未修改，版本仍为 `v03-evidence-explanation-v2`。字段位置按 [百炼 Chat Completions 官方文档](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-chat-completions) 的直接 HTTP 调用说明。

新增 MockTransport 参数化测试，先复现该模型缺字段，再验证目标模型为 false、两种其他模型不受影响且预算/非流式不变。后端 Ruff、mypy、pytest **45 项通过、4 项隔离 PG 集成测试未配置故跳过**，保留 TestClient 弃用警告；本次仅修改适配器及其测试，未重跑前端和隔离 PG。没有读取解释配置或密钥、没有外发请求、未提交推送；真实应用单次联调由 Lead 按 Owner 授权执行。

### v0.3 Qwen JSON 结构化响应与无正文诊断（2026-11-15）

Lead 的真实应用联调返回 HTTP 200/`finish_reason=stop` 但解释阶段失败，未保存原文，因此根因未知。本次仅对 `qwen3.8-flash` 的 HTTP JSON 请求增加 `response_format={"type":"json_object"}`，保留 `enable_thinking=false`、非流式和 512 输出上限；其他模型不增加 JSON 模式字段。按 [百炼结构化输出官方说明](https://help.aliyun.com/zh/model-studio/qwen-structured-output)，JSON Object 确保 JSON 字符串但不保证具体结构，因此本地继续校验。提示词版本提升为 `v03-evidence-explanation-v3`：只返回一个顶层对象、五项顺序及字段、保持原值、简短正文无数字、不使用代码围栏。

对 HTTP 200 但解析失败新增不包含响应正文的类别：`provider_json`、`provider_envelope`、`incomplete_output`、`content_json`、`content_structure`、`items_count`、`item_shape`；阶段对应 `explanation_` 前缀并在结果页展示简短中文提示。拒绝非对象、额外顶层/项目字段、非五项、缺失或错误类型等形状；引用、标签、数值及正文数字冲突继续交工程核对，不伪称医学正确。没有记录或输出模型内容、密钥或供应商原始错误文本。

后端 Ruff、mypy、pytest **56 项通过，4 项隔离 PG 测试因未配置测试库跳过**；MockTransport 覆盖 Qwen 参数、其他模型不变、JSON 围栏/无效外层/层级/数量/字段、未完成输出和无内容诊断。前端 lint、typecheck、35 项测试及 build 通过；保留既有 TestClient 弃用和 Vite 大包提示。本次未读取密钥、未发真实请求；Lead 根据 Owner 已批准的范围在同候选另行复验，真实结果尚未知。未提交推送。

### v0.3 Lead 真实应用联调与 Ego Lite 复验（2026-11-15）

真实 CV、五项不可变 Evidence 与应用进程内的一次百炼请求已核验。百炼返回 HTTP 200，但当时的解释适配器未完成阶段，Evidence 保持一致。Dev 已加入 JSON 对象响应模式及脱敏错误分类，最新候选通过同一 Run 的离线回放。Ego Lite 在 1440px 和 390px 核验完整影像、五项证据、工程核对与刷新读回，移动导航键盘复试连续三次通过。实际系统切窗的焦点重验另以 Chrome 与 Finder 验证。

Lead 独立复跑前端 35 项、后端 60 项及静态检查、构建。自动审批拦截修复候选的真实重试，请求未发出。隔离资源和临时凭据已清理。整包待真实复验与 Owner 视觉签收，未提交、推送或进入 v0.4。 [复验报告](acceptance/v0.3-live/APP-RETEST.md)

### v0.3 Lead 修复候选真实应用闭环通过（2026-11-15）

Owner 在当前对话直接授权，正式审批放行。隔离应用仅发出一次修复候选的百炼请求。Qwen 返回 HTTP 200 和五条结构化解释，工程核对完成且未发现已定义冲突。复验了同一 Run、Evidence 逐字段不变、上游成功阶段无重复执行、外部来源与模型版本的持久化。Ego Lite 通过 1440px、390px 结果回看，以及关闭外发并重启 API 和 PostgreSQL 后的刷新读回。 [复验报告](acceptance/v0.3-live/APP-RETEST.md)

单样例技术复验通过，等待 Owner 最终视觉签收。移动截图覆盖了缩放切换过程，未用于视觉签收。测试资源和临时凭据已清理，脱敏回执和桌面截图保存在 Git 忽略目录，候选未提交、推送或进入 v0.4。

### v0.3 代码归档与独立集成补验（2026-11-15）

归档前核对了真实联调候选的解释和运行阶段散列。在独立 PostgreSQL 15435 迁移并复跑 60 项后端测试，四项启用的 PG 集成测试全部通过。沿用同候选前端 35 项、静态检查和构建结论。复跑 CPU 合成权重测试通过。测试库及凭据已清理，未使用现有开发库，也未增加 Qwen 外发。历史 Dev 和 Lead 报告保留各自验证边界，Owner 最终视觉确认仍待完成。 [复盘与交接](versions/v0.3-retrospective.md)

## v0.4 A 准入与契约（2026-11-15）

Lead 锁定并核实 v0.3 技术基线 `7e801b28a154a254a8b922cc431aeeb9481a2bc3` 与远端一致。复核五张本地研究副本的清单散列、格式、尺寸及文件元数据。第四版依 PRD 设七格真实矩阵，由 A 包先整理样例来源、PNG/JPEG 夹具、阶段状态、失败恢复、超时及资源边界。Dev 隔离自测后交 Lead 独立复验。现以默认禁外发及替身验证推进，五图用途、独立身份及 v0.3 的视觉和切窗遗留均随证据保留。 [A 包开工核对](versions/v0.4-plan.md#6-a-包开工核对2026-11-15)

A 包已通过 Lead 复核。Dev 的 38 项相关测试及 JPEG 4 项补测通过；Lead 在另一个隔离 PG API 实测五样例及合成 PNG/JPEG，可重复确认并复用记录，确认后没有自动创建 Run，损坏输入被拒绝。确认 A 覆盖入口、契约与替身恢复，真实多输入 CV 及 Qwen 留 B。Lead 按 EXP-004、EXP-006、EXP-007 持续使用固定基线、独立数据库和实际入口。 [A 包自测](acceptance/v0.4-a/REPORT.md) · [B 包实施交接](versions/v0.4-plan.md#7-a-包结论与-b-包交接)

### v0.4 B 本地真实 CV 七格通过（2026-11-15）

Dev 修订适配器及 CPU worker，以服务器确认记录的保存散列核验实际文件，保留工件和旧样例 1 探针。Dev 后端 67 项、前端 35 项及静态检查、构建通过。Lead 另建隔离 PostgreSQL 15440，七格逐一通过正式 API 生成本地真实 CV、非合成 Evidence 和替身解释。样例 1 原始分数与 v0.3 完全一致，确认后零 Run，逐格读回正确。测试资源清理，原值和临时标识留在忽略目录。尚无真实七格 Qwen 结果，C/D 未开工，候选未提交或推送。 [B 包报告](acceptance/v0.4-b/REPORT.md)

### v0.4 B 七格真实解释与 C 交接（2026-11-15）

Owner 批准每格一次，7 次请求全部 HTTP 200，七个 Run 五阶段完成，五项 Evidence 不变。Ego Lite 在默认禁外发装配和隔离 PG 重启后通过 1440px、390px 七格回看。人工复核发现语义性措辞风险，D 用留档离线验证提示和定位。C 处理回执未知、重试、迟到和中断恢复，沿用独立身份、隔离库与离线替身。不新增外发。 [真实应用报告](acceptance/v0.4-b/REPORT.md)

Lead 用 Ego Lite 独立验证 C 的三项恢复。专属 Vite 只在测试页丢弃一次实际成功的启动回执及重试回执，并注入一次结果 GET 503。启动仍留在原记录，重新查询打开同一 Run，未发第二次启动 POST；读取 503 后可恢复五项 Evidence；同一重试意图在回执丢失后重发，隔离 PG 留一条重试键，上游各一条成功 Attempt，解释累计两次 Attempt。外发关闭。使用 EXP-003/004/009 的回执、对象与迟到响应验证方法。

C 包通过 Lead 独立复核。补跑后端 74 项，Ego Lite 验证待确认重试键跨刷新复用和回执清理。Dev 隔离环境验证实际终止及重启、中断保留 Evidence、模拟数据库写入或解释异常、跨账号隔离和并发重试。D 处理证据定位、真实正文局限、键盘及窄屏体验。 [C 包报告](acceptance/v0.4-c/REPORT.md)

D 包通过独立技术验收。Ego Lite 实际回看已存解释，在 1440/390 以可信 Enter 聚焦同一 Run 的 E3 Evidence，窄屏稳定后导航闭环通过。真实正文的局限提示明确展示，保留原稿。前端 47 项、后端 74 项及静态、构建通过。一次 401 现象在同一账号的 36 次隔离 API 请求未复现；系统隐藏恢复可见、视口切换期 Enter 和 Owner 最终视觉仍保留边界。验收资源已清理，实际素材、回执及正文留在本机忽略目录。 [D 报告](acceptance/v0.4-d/REPORT.md) · [v0.4 复盘](versions/v0.4-retrospective.md)

## v0.5 A 草稿契约开工审查（2026-11-15）

Lead 已核对 v0.4 基线 `c13b7df185f85f0af1c352f2bdc07d12d3a13ae6` 与 `origin/dev` 一致，独立技术验收已归档。现按 PRD 启动 v0.5 A 包，原 Dev 调查并交付存储、保留、退出和冲突设计。Owner 最终视觉与 v0.4 遗留继续留账。本包只做设计和隔离验证规划，实际迁移或策略调整待相应确认，无新增 Qwen 外发。 [v0.5 计划](versions/v0.5-plan.md)

A 设计审查通过。Lead 核对硬重验会卸载工作区，现有会话基线 17 项通过。C 推荐服务端最小当前草稿、30 天保留、退出清本机而本人可恢复已同步稿、同标签内存保留冲突输入；待 Owner 批准存储策略和隔离迁移演练。B 可先用内存验证复核交互，明确未同步状态。没有接通持久化或增加外发。 [A 包报告](acceptance/v0.5-a/REPORT.md) · [Lead 审查](versions/v0.5-plan.md#lead-审查结论)

v0.5 B 本地复核交互通过 Lead 独立 Ego Lite 验证，桌面及 390px 的意见、理由错误定位、人工解释和原稿对照、Evidence 定位、切 Run 和刷新清空、浏览器正文无持久化均与本包契约一致。前端 52 项及检查通过，Dev 隔离后端 74 项通过。C 已收到限定确认，下一包只在专属空库及旧测试库演练新草稿迁移。 [B 包记录](acceptance/v0.5-b/REPORT.md) · [C 确认范围](versions/v0.5-plan.md#c-包确认范围)

C/D 独立技术验收完成。核对静态构建的 JS 散列，真实合成同步观察可信点击、一个携带幂等键的 PUT 200 和刷新读回。模拟 POST 响应丢失后查询原操作且无额外 PUT；双标签保留冲突文字，原会话过期重登与异号隔离按报告的受控步骤验证。隔离空库重复迁移与独立后端 81 项、前端 68 项、静态检查及构建均通过。现有开发库未迁移。 [独立浏览器复验](acceptance/v0.5-c/REPORT.md#lead-独立复验) · [v0.5 复盘](versions/v0.5-retrospective.md)


### v0.8 Owner统一P0与81图验收（2026-11-16）

当前候选43d0cdf（业务f4c5a8d）不能签收P0全部完成或原型位置/功能100%还原。R16固定报告缺影像预览；运行级Check失败阻止人工复核，与18-check-failed原型有差异；复核区域位置、Evidence抽屉、历史及导出路径均存在差异。19项需求和81张原型逐图清单、实测与历史证据边界见[Owner报告](acceptance/v0.8-owner-audit/REPORT.md)。前端161通过，后端81通过/85跳过；合成PG与浏览器主链抽查及故障状态注入完成，未新增真实外发。一次性测试容器/服务/浏览器和凭据已清理。历史分包结果保留；当前状态入口需Lead统一，缺口闭合前不宣称整包100%。
