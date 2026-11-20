# v0.43 Owner 验收与第一版功能冻结

2026-11-20，在主目录 dev 的 `3a3c717`、统一工作台 15173 和本机 API 18181 验收。以 [PRD](../../PRD.md) 的 19 条和后续已定行为判定功能，以 [81 张状态图](../../product/screens) 核对每张图的操作意图。当前产品适合受邀研究试用。v0.43 的数据准入和原分回退通过，E3 拟合和独立终测仍待数据。建议冻结第一版功能，单项解释质量、报告路径和真实首用体验保留为收尾项。

## 从一张片到一份成果

在普通账号新建「NIH 研究样例 2」。工作台有五个样例、来源和上传入口。查看原标注，确认正位后启动本机分析，五阶段完成。结果页三签为解释、人工复核和追问。原资料列肺不张、胸腔积液、胸膜增厚，前两项与固定五项重合。五项输出依次为 0.5845、0.0503、0.6880、0.9316、0.8275。按最高一项与严格大于 0.5 的并集，实际展开 E1、E3、E4、E5，保留原顺序。

- **解释与追问。** 总述点到 E3 原值 0.6880325675010681 及模型来源，从该句发起「E3 的分数和来源是什么？」，本机回答回到同次 E3。最高响应是气胸 E4；当前总述强调的是资料和模型均能回证的积液 E3。四个重点项的正文逐字相同，读者还得自己推断两种选择的原因。
- **复核与保存。** 在 E3 选「存疑」，空理由被拦截，填入「MVP 验收：已核对 E3 来源与原值，单片未提供侧别。」后保存人工 v1，第一次工程检查完成。随即走版本历史，过程中又遇到草稿保护；放弃当时的草稿后，已保存的 v1 和理由均可回看。观察到了提示顺序，触发它的具体脏字段仍待定位。
- **导出与回访。** 选择唯一已完成的检查，进入「固定报告 · 人工 v1」。浏览器实际下载 JSON，解码核对五项、E3 原值、复核理由和记录／运行／版本绑定。打开 A4 纸张预览。此次未走系统打印面板，既有实际 PDF 见 [v0.40](../v0.40/LEAD-REPORT.md)。记录页用编号前八位定位到这份正式版，另以无匹配关键词验证空态与清空。 [本次报告](http://127.0.0.1:15173/runs/cae24a7d-3396-4de7-b281-5182c1536028/history/848d158b-5b9e-4fc2-b3c2-dc8299254ad2/report)
- **知识与异常。** 在积液知识抽屉问资料外的问题，原问保留，页面提示改问定义、原文或适用范围。无答案的这一轮没有加入摘要按钮，抽屉底部仍有整个知识条目的「加入摘要」，容易混淆对象。仅在验收浏览器为本项读取模拟一次 503，看到失败提示，恢复真实请求后点击重试，原条目的概念、来源和追问入口恢复。在独立知识库检索积液，再从「我的知识问答」重开已存的肺不张问答，展开引用，回到 NCI 的具体词条及首句位置。
- **视口与回归。** 390px 模拟视口稳定后，结果页主内容和文档宽均为 390px，三个标签所在区域为 366px。此次使用桌面 Chromium 与窄屏模拟。结果、报告及追问前端定向 108 项通过，知识组件另 9 项通过，后端及离线定向 58 项通过。上述自动检查支持对应分支，真实首次使用者仍为 0/3。

## v0.43 的独立判定

| 交付项 | 本次判定 | 理由 |
| --- | --- | --- |
| V43-01 准入 | 通过 | 重新生成的准入汇总与归档一致。3,437 名候选均与既往评测重叠，当前合格开发、终测患者各 0 人。 |
| V43-02 拟合、V43-03 封存终测 | 暂缓 | 深圳探索组的 44 张积液标阳片中，低／中／高分各 17／12／15；88 张同院报告正常对照片为 81／7／0。低分标阳 17/44（38.6%）。两组入选条件不同，缺同一抽样框、逐片 PA 及独立同片 E3 阳阴参考。可继续争取数据，当前保留研究原分。 |
| V43-04 原分回退、旧版本兼容 | 通过 | 只读回放与归档逐字节一致，核对五项原值和本地解释、旧版两轮记录与固定报告，12 次只读 SQL、零写入、零外部 HTTP。新建样例的结果页、追问、JSON 也读回同一 E3。 |
| 外部高位深输入 | 合成条件下通过 | 离线 16 位梯度转换后保持 192 个灰阶，五项输出与 8 位基准相同。真实来源须另核灰阶映射。 |
| 解释与检索服务 | 有条件可用 | 本次统一工作台实际使用本机规则。v0.36 有获准的 Qwen 实发记录；v0.42 有本机 medical-llm 从两份 E3 PDF 实际检索、两轮逐字回证以及撤权复验，生成端为回环替身。普通受邀账号在拟交付配置下的外部生成与检索组合仍待验。 |

数据分段为低 [0,0.2)、中 [0.2,0.5)、高 [0.5,1]。0.5 在分段与重点项选择中承担不同用途。五项可展示校准结果仍为 0/5。[深圳复核](SHENZHEN-CONTROL-LEAD-REPORT.md) · [准入与回退](CLOSEOUT.md) · [只读回归证据](ordinary-regression-evidence.json) · [Qwen](../v0.36/LIVE-ACCEPTANCE.md) · [RAG 联动](../v0.42/LEAD-REPORT.md)

## PRD 逐条结论

| 条款 | 目前能做什么 | 本次证据及边界 |
| --- | --- | --- |
| R01 身份 | 独立受邀账号登录及对象授权 | 本次登录。邀请、停用和异号恢复沿用身份专项。 |
| R02 输入 | 上传一张 PNG/JPEG 或从五例选一张，查看来源 | 实走样例 2。两种上传及真实本机推理见 [v0.26](../v0.26/LEAD-REPORT.md)。 |
| R03 确认 | 确认预览、视位和数据去向后开始 | 本次从勾选到创建研究。 |
| R04 运行 | 阶段持久、同次恢复、不同次独立 | 本次实际运行完成。延迟、故障与重跑沿专项。 |
| R05 五项 | 原值可查、固定顺序、重点项规则 | 样例 2 对上五项与报告；五例、缺项和边界见 [v0.34](../v0.34/LEAD-REPORT.md)。 |
| R06 看图 | 原图与影像工具可用 | 查看器有[专项](../v0.32/LEAD-REPORT.md)。两张主画布区域联动原型后置。 |
| R07 依据 | 从句子定位本次输出，区分模型、样例标注与通用知识 | 本次从总述到同次 E3，核对原值、来源和固定报告。 |
| R08 解释与核对 | 有总述、单项、句旁核对和版本检查 | 入口与选择规则成立；四项同文使「解释这一项」只得到部分满足。工程核对只覆盖定义过的规则。 |
| R09 编辑 | 机器初稿只读，人工逐项编辑、查看差异与旧检查绑定 | 句级编辑和改稿见 [v0.29](../v0.29/LEAD-REPORT.md)，本次只保存一条复核理由。 |
| R10 追问 | 从本图句子提问、回看该轮引用，按图保存对话 | 实走本机一轮。跨次运行、引用及检索分别见 [v0.35](../v0.35/LEAD-REPORT.md) 与 [v0.42](../v0.42/LEAD-REPORT.md)。 |
| R11 知识 | 五项概念、来源抽屉、追问、独立库与个人问答历史 | 实走检索、重开、无匹配及读取失败恢复。 |
| R12 复核 | 四态、理由、部分保存和草稿保护 | 本次存疑必填及保存可回读。另三态和同步沿 v0.34。 |
| R13 保存 | 正式版本固定正文、意见及随后检查 | 本次人工 v1、检查 1 与导出一致。重复提交与摘要沿既有专项。 |
| R14 历史 | 按图、运行、正式版回访 | 本次结果和记录均可定位 v1；多运行与续编沿 [v0.30](../v0.30/LEAD-REPORT.md)。 |
| R15 记录 | 按名称／编号、状态等找回成果，可归档恢复 | 实走编号检索、零命中与重置；归档和排序沿 v0.30。 |
| R16 导出 | 绑定正式版与检查，预览、下载 JSON 或打印 | 本次 JSON 实物和纸张预览；报告前置步骤偏多。 |
| R17 指南 | 有研究路径、模型评价与 FAQ | 本次打开使用指南；各项评价内容沿 v0.32 与 v0.40。 |
| R18 异常 | 按失败阶段提供恢复，保护已存内容 | 本次复核缺理由、草稿离开、抽屉 503 重试。会话到期、并发、下载失败等沿专项。 |
| R19 界面 | 共用外壳，桌面与窄屏可访问研究流程 | 本次 390px 结果页。逐页真机和三位首用观察尚未覆盖。 |

## MVP 收尾顺序

1. **先让普通配置的解释有用（P15、P20、P35）。** 复用五项原值、样例登记标签和句旁依据。每个重点项写清为什么入选、源资料对该项写了什么、读者可以点哪里核对。样例 2 应能分别说明 E3 的原标注明确写了积液，E4 的本次原值最高而原标注列表未列气胸；不能把后者写成专家已判阴性。共同限制集中一次。五例同测，低于阈值时最高项仍可读，缺分时保持缺失。
2. **再缩短追问与交付路径（P23、P35、P48、P49、P53）。** 追问默认露出当前引用、输入框及与本项相关的两三个问题；把服务预检收进详情，知识条目与问答的摘要操作写清对象。调查保存后草稿保护的触发字段，分别复验无新修改和确有新修改。只有一个已完成检查时可默认选中并展示绑定，多个检查仍可手选。验收用同一正式版本、检查和下载实物逐项核对。
3. **按真实受邀体验签收。** 沿已有主持稿，让三位首次使用者独立回答「输出是什么、从哪里来、下一步做什么」，前三分钟记录三项，再记能否自行导出和用时。若下一批受邀者会看到知识增强，另用其实际权限与交付配置完成两轮 E3，分别回点片上原值和知识原文。校准队列单列等待资料，不影响研究版冻结。[首次使用者主持稿](../v0.33/USER-REVIEW.md)

## 81 张原型逐图核对

按每张图的主要状态互斥计数：本轮实走 27 张，历史专项 46 张，按现行 PRD 调整 6 张，区域联动后置 2 张。实走列仅覆盖末栏点明的子动作；历史列为有专项记录、此次未重新制造该状态。此数衡量证据覆盖，不能直接换算为完成率。每行保留原图、PRD 和相应验收入口。

| 原图 | PRD | 图上要做什么 | 证据归类 | 当前入口、结果或差异 |
| --- | --- | --- | --- | --- |
| [P01 · 01-login](../../product/screens/01-login.png) | R01、R18 | 共用账号，登录后返回工作台 | 范围调整 | 本次独立受邀登录成功，原图中的跨应用登录已由独立身份取代。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P02 · 01b-login-loading](../../product/screens/01b-login-loading.png) | R01、R18 | 居中登录卡显示正在校验跨应用会话 | 范围调整 | 本地登录等待与重复提交受控，原图校验跨应用会话的步骤已取消。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P03 · 01c-login-error](../../product/screens/01c-login-error.png) | R01、R18 | 认证不可用，重试并保留原研究位置 | 历史专项 | 隔离身份服务实际 503 后重试保留原查询与锚点。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P04 · 01d-login-expired](../../product/screens/01d-login-expired.png) | R01、R18 | 到期后同号重登，回原位置处理原草稿 | 历史专项 | 真实到期同号重登可恢复原稿，异号回本人工作台。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P05 · 01e-account-menu](../../product/screens/01e-account-menu.png) | R01、R17 | 账户菜单有用户设置、切应用、退出 | 范围调整 | 账户菜单保留设置、指南、退出，跨应用切换已移出范围。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P06 · 01f-account-settings](../../product/screens/01f-account-settings.png) | R01、R19 | 统一设置说明弹窗，介绍切换、返回和联合退出 | 范围调整 | 现用独立账号设置，联合退出不在本版约定中。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P07 · 02-workspace](../../product/screens/02-workspace.png) | R02、R15 | 上传、五例、最近研究表在一个工作台 | 本轮实走 | 本次实见上传、五张样例及最近研究，从样例 2 进入。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P08 · 02b-sample-source](../../product/screens/02b-sample-source.png) | R02、R07 | 从示例卡查看来源及散列 | 本轮实走 | 打开来源，确认原标注、PA 和资料出处。 [v0.24](../v0.24/LEAD-REPORT.md) |
| [P09 · 02c-sample-zoom](../../product/screens/02c-sample-zoom.png) | R02、R06 | 放大示例，关闭回卡片，预览不分析 | 历史专项 | 只读放大预览和返回卡片沿既有验收。 [v0.24](../v0.24/LEAD-REPORT.md) |
| [P10 · 03-confirm](../../product/screens/03-confirm.png) | R02、R03 | 确认图像、范围、拟用模型、演示场景 | 范围调整 | 本次普通确认页有原片、模型与范围，故障演示分流至隔离站。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P11 · 03b-confirm-checked](../../product/screens/03b-confirm-checked.png) | R03、R04 | 确认正位后启用开始 | 本轮实走 | 勾选视位确认后启动本次真实分析。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P12 · 03c-confirm-payload](../../product/screens/03c-confirm-payload.png) | R03、R17 | 展开外发内容，列出区域、影像身份等字段 | 范围调整 | 本次查看数据去向，本地规则运行；实际外发范围依授权配置。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P13 · 04-analyzing](../../product/screens/04-analyzing.png) | R04、R18 | 等待解释前可识别视觉阶段，避免使用尚未生成的成果 | 本轮实走 | 本次看到五阶段完成，点击查看结果；等待中门禁沿既有专项。 [v0.25](../v0.25/LEAD-REPORT.md) |
| [P14 · 04b-partial-vision-ready](../../product/screens/04b-partial-vision-ready.png) | R04、R07 | 视觉结果已到、解释仍生成时，同屏先读五项 | 历史专项 | 隔离延迟状态可展开先到的 E 项；当前入口默认收起，本次真实运行未停在此态。 [v0.34](../v0.34/LEAD-REPORT.md) |
| [P15 · 05-result](../../product/screens/05-result.png) | R05、R08 | 整图「本次结果说明」带句子引用，下接依据与限制、勾连原图与右侧当前发现 | 本轮实走 | 总述、句旁回证、继续追问可用。四个重点项正文逐字相同，单项解释待收口。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P16 · 05b-overlay-all](../../product/screens/05b-overlay-all.png) | R06、R07 | 主图可一键叠加全部区域并显示图例 | 后置 | 真实样例没有经核区域，主结果画布的全区域叠加和图例后置。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P17 · 05c-overlay-selected](../../product/screens/05c-overlay-selected.png) | R06、R07 | 点选发现，仅显示对应区域；该项空则清除框 | 后置 | 主画布的单项定位、框与侧别后置；有证据的全屏／合成验证不能替代真实样例。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P18 · 05d-evaluation](../../product/screens/05d-evaluation.png) | R08、R17 | 点「评价」同时看来源正确、解释忠实、医学评价三项 | 历史专项 | 评价入口区分来源、工程忠实度与医学评价。可展示校准项 0/5。 [v0.32](../v0.32/LEAD-REPORT.md) |
| [P19 · 05e-tooltip](../../product/screens/05e-tooltip.png) | R06、R19 | 工具悬停提示、复位、适应、全屏和阅读区展开控制 | 历史专项 | 原图缩放、复位、适应及全屏工具沿查看器专项。 [v0.32](../v0.32/LEAD-REPORT.md) |
| [P20 · 06-evidence](../../product/screens/06-evidence.png) | R05、R07 | 依据抽屉同时读原始输出、区域类型、侧别，底部提供后续动作 | 本轮实走 | 实读 E3 原始响应和模型，侧别和定位无来源。 [v0.25](../v0.25/LEAD-REPORT.md) |
| [P21 · 06b-knowledge-drawer](../../product/screens/06b-knowledge-drawer.png) | R10、R11 | 知识抽屉有概念答案、来源、本图依据及「继续追问这个概念」 | 本轮实走 | 实开积液概念、来源、同图依据入口；在抽屉发出概念问题。 [v0.28](../v0.28/LEAD-REPORT.md) |
| [P22 · 06c-evidence-source](../../product/screens/06c-evidence-source.png) | R07、R11 | 展开同一抽屉读来源、完整散列、处理、坐标与快照 | 本轮实走 | 实开 E3 来源详情和长小数；真实坐标随 P16、P17 后置。 [v0.32](../v0.32/LEAD-REPORT.md) |
| [P23 · 06d-knowledge-empty](../../product/screens/06d-knowledge-empty.png) | R11、R18 | 抽屉无匹配，保留问题，可重试，解释为何不能加入摘要 | 本轮实走 | 本次抽屉真实无匹配保留原问、可改问；整条概念仍可入摘要，按钮对象需写清楚。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P24 · 06e-knowledge-failed](../../product/screens/06e-knowledge-failed.png) | R11、R18 | 抽屉读取失败可重试，保留所问内容，错误不能入摘要 | 本轮实走 | 仅在浏览器定向模拟 E3 条目 503，见失败和重试、无条目摘要。恢复真实响应后同抽屉读回积液；既有问题逐字恢复未单验。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P25 · 07-checks](../../product/screens/07-checks.png) | R08、R19 | 待核对区区分证据缺口及核对动作，并可定位 | 历史专项 | 独立「待核对」并入句旁，保存版可回看同版检查。 [v0.34](../v0.34/LEAD-REPORT.md) |
| [P26 · 07b-checks-located](../../product/screens/07b-checks-located.png) | R08、R09 | 从问题跳到具体句子并在句下显示原值、区域、侧别、快照 | 历史专项 | 核对定位到句及关联证据；真实区域和侧别随可用材料展示。实际冲突句沿隔离复验。 [v0.34](../v0.34/LEAD-REPORT.md) |
| [P27 · 08-review](../../product/screens/08-review.png) | R09、R12 | 五项四态复核、复核对象、理由及整体备注 | 本轮实走 | 新研究进入人工复核，仅对 E3 保存意见。四态组合沿 v0.34。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P28 · 08b-review-doubt](../../product/screens/08b-review-doubt.png) | R12、R18 | 存疑后在本行写理由 | 本轮实走 | 选存疑后，本行填写理由并随版本读回。 [v0.29](../v0.29/LEAD-REPORT.md) |
| [P29 · 08c-compare](../../product/screens/08c-compare.png) | R09、R19 | 对照机器与人工文字，识别逐句变化 | 历史专项 | 机器原稿与人工修改可在复核、历史对照。 [v0.29](../v0.29/LEAD-REPORT.md) |
| [P30 · 08d-interp-editing](../../product/screens/08d-interp-editing.png) | R09、R12 | 解释标签就地编辑，首个字符变化就切换到全局草稿 | 历史专项 | 当前在人工复核编辑，原图的编辑入口已移动；首字符和草稿同步沿改稿专项。 [v0.29](../v0.29/LEAD-REPORT.md) |
| [P31 · 08e-interp-edited](../../product/screens/08e-interp-edited.png) | R09、R13 | 编辑后页头、解释、问答同时显示同一草稿身份 | 历史专项 | 草稿身份与跨页签正文关联沿专项。历史答复保留当轮正文身份。 [v0.35](../v0.35/LEAD-REPORT.md) |
| [P32 · 08f-checks-stale](../../product/screens/08f-checks-stale.png) | R08、R09 | 改稿后待核对标签显示旧检查失效 | 历史专项 | 旧检查跟随正文版本，句旁或版本页回看，已取消独立标签。 [v0.34](../v0.34/LEAD-REPORT.md) |
| [P33 · 08g-review-reason-error](../../product/screens/08g-review-reason-error.png) | R12、R18 | 未填理由时就近报错并阻止保存 | 本轮实走 | 留空理由提交遭拦截；补填后保存成功。 [v0.29](../v0.29/LEAD-REPORT.md) |
| [P34 · 08h-leave-unsaved](../../product/screens/08h-leave-unsaved.png) | R12、R18 | 离开编辑时留在原处、放弃或保存再离开 | 本轮实走 | 已保存后走历史又出现草稿保护，选择放弃仍能读到已保存的 v1。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P35 · 09-chat-empty](../../product/screens/09-chat-empty.png) | R10、R19 | 空会话标明正文身份，提供不带固定数值的建议问题 | 本轮实走 | 从解释进入追问有快捷问题和引用；入口同时展示服务验证，首用层次偏重。 [v0.25](../v0.25/LEAD-REPORT.md) |
| [P36 · 09b-chat-round1](../../product/screens/09b-chat-round1.png) | R07、R10 | 第一轮根据本 Run 作答，可打开所引依据 | 本轮实走 | 本机回答引用本图 E3，与抽屉和报告一致。 [v0.25](../v0.25/LEAD-REPORT.md) |
| [P37 · 09c-chat-knowledge](../../product/screens/09c-chat-knowledge.png) | R10、R11 | 概念追问给出知识引用，可回原文 | 历史专项 | 本机两轮 RAG 有实际检索 PDF 和引用快照，生成使用替身。普通配置实用效果仍待验。 [v0.42](../v0.42/LEAD-REPORT.md) |
| [P38 · 09d-chat-summary](../../product/screens/09d-chat-summary.png) | R10、R13 | 本条回答可加入、撤销摘要并同步状态 | 历史专项 | 单轮纳入及撤销摘要沿专项。 [v0.28](../v0.28/LEAD-REPORT.md) |
| [P39 · 09e-persistent-ask](../../product/screens/09e-persistent-ask.png) | R10、R19 | 人工复核时视窗底部始终可输入问题 | 历史专项 | 常驻入口在，本次只从解释句转追问；复核页长内容下的使用沿专项。 [v0.28](../v0.28/LEAD-REPORT.md) |
| [P40 · 09f-persistent-answer](../../product/screens/09f-persistent-answer.png) | R10、R19 | 发出问题转到对应会话，给出该轮回答 | 历史专项 | 既有跨页签发问和对应会话切换以专项为据。 [v0.28](../v0.28/LEAD-REPORT.md) |
| [P41 · 09g-chat-others](../../product/screens/09g-chat-others.png) | R10、R14 | 切回机器稿，提示其他正文还有多少对话 | 历史专项 | 现按图聚合，再标记运行和正文身份；其他正文仍为只读。 [v0.35](../v0.35/LEAD-REPORT.md) |
| [P42 · 09h-summary-list](../../product/screens/09h-summary-list.png) | R11、R13 | 摘要清单能看类型、内容、来源并移除，避免重复 | 历史专项 | 摘要条目、来源、去重与移除沿专项。 [v0.28](../v0.28/LEAD-REPORT.md) |
| [P43 · 09i-chat-others-expanded](../../product/screens/09i-chat-others-expanded.png) | R10、R14 | 展开其他版本的只读对话，保持当前上下文 | 历史专项 | 同图跨运行历史保留原正文和当轮快照。 [v0.35](../v0.35/LEAD-REPORT.md) |
| [P44 · 09j-chat-pending](../../product/screens/09j-chat-pending.png) | R10、R18 | 已发待答时防重、显示等待 | 历史专项 | 等待及并发同键单发见专项；本次没有人为延迟发送。 [v0.42](../v0.42/LEAD-REPORT.md) |
| [P45 · 09k-chat-send-failed](../../product/screens/09k-chat-send-failed.png) | R10、R18 | 问题发送失败保留原文，可重试或删除 | 历史专项 | 失败问题及显式重试沿专项。 [v0.27](../v0.27/LEAD-REPORT.md) |
| [P46 · 09l-chat-retry-ok](../../product/screens/09l-chat-retry-ok.png) | R10、R18 | 重试成功后读取正常回答和引用 | 历史专项 | 按原操作恢复，既有回答引用保持；E3 服务恢复另见 v0.42。 [v0.42](../v0.42/LEAD-REPORT.md) |
| [P47 · 10-save-checking](../../product/screens/10-save-checking.png) | R08、R13 | 保存成功先显示正式版，随后 Check 独立等待 | 历史专项 | 正式保存后检查独立执行，本次未观察到等待瞬间。 [v0.29](../v0.29/LEAD-REPORT.md) |
| [P48 · 10b-save-saved](../../product/screens/10b-save-saved.png) | R13、R14 | 正式版保存时间、检查完成及待核对数可查 | 本轮实走 | 人工 v1 已保存，第一次检查完成，并能按该组合打开报告。 [v0.34](../v0.34/LEAD-REPORT.md) |
| [P49 · 11-export](../../product/screens/11-export.png) | R14、R16 | 导出预览锁定追溯信息，五项、AI 正文、人工意见可独立选择 | 本轮实走 | 实际选择正式版、检查，打开固定报告；栏目裁剪组合沿 v0.31。 [v0.31](../v0.31/LEAD-REPORT.md) |
| [P50 · 11b-history-menu](../../product/screens/11b-history-menu.png) | R14、R15 | 历史菜单按运行与版本分组 | 历史专项 | 历史按不同运行与对应版本分组。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P51 · 11c-history-banner](../../product/screens/11c-history-banner.png) | R13、R14 | 旧版横幅明确只读、有返回当前或续编路径 | 历史专项 | 只读历史可回到相同研究或从旧版本续编。 [v0.29](../v0.29/LEAD-REPORT.md) |
| [P52 · 11d-export-scrolled](../../product/screens/11d-export-scrolled.png) | R16、R19 | 长报告逐条显示引用，可仅在本次排除，重开恢复默认 | 历史专项 | 分页及栏目、摘要排除和重开的完整默认值沿报告专项。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P53 · 11e-export-draft](../../product/screens/11e-export-draft.png) | R13、R16 | 草稿态预览明确告知导出已保存版本，可返回保存 | 本轮实走 | 经草稿保护回访正式 v1，导出绑定正确；仅一个检查也要另行选择。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P54 · 11f-rerun-modal](../../product/screens/11f-rerun-modal.png) | R04、R12 | 有草稿重跑前提示，取消或确认新增运行 | 历史专项 | 有草稿时重跑的保护及新 Run 编号沿专项。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P55 · 11g-run-b-analyzing](../../product/screens/11g-run-b-analyzing.png) | R04、R18 | 新一次运行有独立编号，旧结果保留，等待解释 | 历史专项 | 同图重新运行保留此前成果；本次只新增一次运行。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P56 · 11h-run-b-result](../../product/screens/11h-run-b-result.png) | R04、R14 | 新运行有独立结果、解释总述和依据 | 历史专项 | 每个 Run 有独立依据、整图总述；二次运行沿专项。 [v0.25](../v0.25/LEAD-REPORT.md) |
| [P57 · 11i-history-two-runs](../../product/screens/11i-history-two-runs.png) | R14、R15 | 同图两个 Run，版本各自归属 | 历史专项 | 历史菜单以分组区承接，一个研究可有多个 Run 及各自版本。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P58 · 11j-export-print](../../product/screens/11j-export-print.png) | R16、R18 | 在导出窗切到纸张预览，随后打印／另存 PDF | 本轮实走 | 打开 A4 预览并见打印入口；实际 PDF 和系统打印结果沿前期专项。 [v0.40](../v0.40/LEAD-REPORT.md) |
| [P59 · 11k-export-json](../../product/screens/11k-export-json.png) | R13、R16 | 可切到 JSON 看完整散列、原值和快照并下载 | 本轮实走 | 浏览器实下 JSON 并解码，核对五项、E3 长小数、复核理由与绑定字段。 [v0.33](../v0.33/LEAD-REPORT.md) |
| [P60 · 11l-export-failed](../../product/screens/11l-export-failed.png) | R16、R18 | 下载失败给重试和替代打印，记录不受损 | 历史专项 | 注入导出 503，保留预览选择，重试成功见报告专项。 [v0.31](../v0.31/LEAD-REPORT.md) |
| [P61 · 12-records](../../product/screens/12-records.png) | R14、R15 | 记录列表可按名称或编号搜，行内有缩略图，可直接回到最近保存成果 | 本轮实走 | 按记录编号前八位找到唯一命中，缩略图和查看入口指向本次 v1。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P62 · 12a-records-after-archive](../../product/screens/12a-records-after-archive.png) | R15、R18 | 归档一条后从活动列表消失，计数变化 | 历史专项 | 归档后活动数减少、归档数增加的证据在记录专项。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P63 · 12b-records-archived](../../product/screens/12b-records-archived.png) | R15、R18 | 查看已归档列表，可恢复且不重复编号 | 历史专项 | 归档列表恢复后保持原编号与保存时间。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P64 · 12c-records-filter](../../product/screens/12c-records-filter.png) | R15、R19 | 组合筛选和排序同时可配，支持记录关键词 | 本轮实走 | 本次只验关键词命中，多条件、排序及分页沿 v0.30。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P65 · 12d-records-empty](../../product/screens/12d-records-empty.png) | R15、R18 | 按关键字或筛选后空结果，能清空条件 | 本轮实走 | 本次输入无匹配关键词，页面显示无匹配和清空筛选，随后再次查到本条。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P66 · 12e-rename](../../product/screens/12e-rename.png) | R15、R19 | 改显示名，不动编号和历史 | 历史专项 | 重命名保留历史身份与保存时间。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P67 · 12f-rename-error](../../product/screens/12f-rename-error.png) | R15、R18 | 名称为空时报错，已输入内容保留 | 历史专项 | 空名校验与输入保留沿既有专项。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P68 · 12g-records-restored](../../product/screens/12g-records-restored.png) | R15、R18 | 恢复成功明确告知数量，返回原集合后可查 | 历史专项 | 恢复后集合计数与记录归属沿专项。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P69 · 12h-records-unarchived](../../product/screens/12h-records-unarchived.png) | R15、R19 | 回到未归档列表验证行和数量 | 历史专项 | 返回活动集合按原编号查回的证据在记录专项。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P70 · 12i-records-load-failed](../../product/screens/12i-records-load-failed.png) | R15、R18 | 读列表失败仍保留筛选并可重试，避免误示空表 | 历史专项 | 列表失败保留筛选，和零匹配区分的 503 沿专项。 [v0.30](../v0.30/LEAD-REPORT.md) |
| [P71 · 13-knowledge](../../product/screens/13-knowledge.png) | R11、R19 | 独立知识问答、常用概念快捷项、引用与继续追问 | 本轮实走 | 本次在独立库输入胸腔积液，找到有版本原文；追问及出处入口可达。 [v0.28](../v0.28/LEAD-REPORT.md) |
| [P72 · 13b-knowledge-history](../../product/screens/13b-knowledge-history.png) | R11、R14 | 知识历史记录问题和回答，可重开并定位出处 | 本轮实走 | 重开已存肺不张问题与答案，展开到 NCI 词条、版本和首句位置。 [v0.28](../v0.28/LEAD-REPORT.md) |
| [P73 · 14-guide](../../product/screens/14-guide.png) | R02、R17 | 指南给完整研究路径、边界与下一步 | 本轮实走 | 打开指南，看见实际流程、模型评价、FAQ 与分数解读。 [v0.32](../v0.32/LEAD-REPORT.md) |
| [P74 · 14b-guide-lower](../../product/screens/14b-guide-lower.png) | R17、R19 | 指南下部有逐标签评价表、可展开 FAQ、数据处理说明 | 历史专项 | 逐项评价、数据范围与 FAQ 展开沿专项。 [v0.32](../v0.32/LEAD-REPORT.md) |
| [P75 · 15-upload-error](../../product/screens/15-upload-error.png) | R02、R18 | 错误上传说明原因，可更换文件或改选样例 | 历史专项 | 上传校验、坏文件、重选及资料替代入口沿专项。 [v0.26](../v0.26/LEAD-REPORT.md) |
| [P76 · 15b-upload-confirm](../../product/screens/15b-upload-confirm.png) | R02、R03 | 个人 PNG/JPEG 经确认后可同链分析 | 历史专项 | 实际文件选择器 PNG/JPEG 均经确认、本机 CV、复核、导出。来源身份保持为上传。 [v0.26](../v0.26/LEAD-REPORT.md) |
| [P77 · 16-missing](../../product/screens/16-missing.png) | R05、R08 | 单项缺失明确原因、可用项数和独立评价，仍能读其余四项 | 历史专项 | 单项缺失、可用计数、报告保持缺失沿隔离专项；本次样例五项齐全。 [v0.25](../v0.25/LEAD-REPORT.md) |
| [P78 · 17-interp-failed](../../product/screens/17-interp-failed.png) | R04、R18 | 解释失败时保留五项，显示无正文与重试 | 历史专项 | 解释失败保留已有结果及同 Run 重试，沿隔离专项。 [v0.25](../v0.25/LEAD-REPORT.md) |
| [P79 · 18-check-failed](../../product/screens/18-check-failed.png) | R08、R18 | Check 失败仍可人工复核保存，随后对正式版独立检查 | 历史专项 | 工程检查失败后保存及对版本另行检查，沿隔离专项。 [v0.25](../v0.25/LEAD-REPORT.md) |
| [P80 · 19-vision-failed](../../product/screens/19-vision-failed.png) | R04、R18 | CV 失败不产生解释，能重试或更换图片 | 历史专项 | 真实 worker 隔离故障和恢复已有专项，普通运行本次成功。 [v0.26](../v0.26/LEAD-REPORT.md) |
| [P81 · 19b-vision-failed-detail](../../product/screens/19b-vision-failed-detail.png) | R04、R18 | 展开失败详情看阶段、错误码和恢复方式 | 历史专项 | 展开失败阶段、错误码与恢复方式沿隔离专项。 [v0.26](../v0.26/LEAD-REPORT.md) |
