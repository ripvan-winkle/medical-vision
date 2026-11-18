# v0.9–v0.17 原型覆盖矩阵

核对基准为 2026-11-18 的 v0.17 发布提交 `c08014a1562c6fcddbe31a00933fad38c3ae6bef`。逐张核对原型 PNG 和[原型目录][SCREENS]，沿用[历史矩阵][OLD]的图号，按[现行 PRD][PR]、[九版交付计划][PLAN]、[后置路线][ROAD]、版本验收报告和候选源码更新结论。本矩阵记录主行为覆盖与已知差距，整体验收签收另行记录。

[按版本操作与勾选](USER-REVIEW.md) · [本地启动实核](STARTUP-VERIFICATION.md)

| 覆盖 | 部分覆盖 | 未实现 | 不在本次范围 | 总数 |
| ---: | ---: | ---: | ---: | ---: |
| 54 | 21 | 5 | 1 | 81 |

- **覆盖**表示当前应用和已有证据支持获批范围内的主要行为。**部分覆盖**表示主流程可用，但原图的具体行为、界面或者验证证据有缺口。
- **未实现**表示原图所示能力尚未交付。**不在本次范围**表示原图属于当前 PRD 范围外的旧方案。旧图 SSO 和联合退出需单独决策。
- **基础**包括 v0.1–v0.8.1 已有能力。**A** 为 v0.9–v0.10 的影像、解释与知识；**B** 为 v0.11–v0.13 的追问与摘要；**C** 为 v0.14–v0.17 的记录、Run、版本和续编。**D/E/F** 分别表示后置的编辑与知识体验、影像与模型、稳定性与引导。版本栏同时标注交付依据和遗留归属。
- [v0.9][A1] 的真实 CV 证据、[v0.10][A2R] 的有限合成输入供应商证据与 [v0.17][C4] 的累积回归各自沿用原报告范围。v0.17 A04 应用重验证通过，原生切标签触发仍待验证；A12 已实测原生打印取消和 Chromium Save as PDF。

| 图号 | 原型 | 核对能力 | PRD | 交付版本与后置范围 | 状态 | 证据与差距 |
| --- | --- | --- | --- | --- | --- | --- |
| P01 | [01-login.png](../../product/screens/01-login.png) | 独立受邀登录，进入工作台 | R01/R19 | 基础 v0.1；F | 覆盖 | [身份][I]、[登录源码][P]。旧图共用 Medical-LLM 账号与现 PRD 冲突。 |
| P02 | [01b-login-loading.png](../../product/screens/01b-login-loading.png) | 登录中，禁用按钮防重复 | R01/R18 | 基础 v0.1；F | 覆盖 | [登录源码][P] 有忙碌态和提交互斥；无需旧跨应用校验。 |
| P03 | [01c-login-error.png](../../product/screens/01c-login-error.png) | 登录失败与服务不可用，可重试 | R01/R18 | 基础 v0.1；F 恢复动线 | 部分覆盖 | [登录源码][P] 区分 503 与通用失败；不承诺按旧图自动恢复研究位置。 |
| P04 | [01d-login-expired.png](../../product/screens/01d-login-expired.png) | 会话失效，保护草稿后重新认证 | R01/R12/R18 | 基础 v0.1/v0.5；F | 部分覆盖 | [会话][G]、[v0.17 A04/A13][C4]。同账户重验保输入与真正过期不同，未同步稿仅标签内存，原生切标签仍待验。 |
| P05 | [01e-account-menu.png](../../product/screens/01e-account-menu.png) | 账户菜单、设置和退出 | R01/R17/R19 | 基础 v0.1；D/F | 部分覆盖 | [菜单源码][P] 有身份、指南和退出；没有图中用户设置及切换应用入口。 |
| P06 | [01f-account-settings.png](../../product/screens/01f-account-settings.png) | 统一设置占位、返回应用和联合退出 | R01/R19 | D 本地设置；SSO 另议 | 不在本次范围 | [PRD][PR] 要求独立账号；图亦标原型未接入，Vision 本地设置另排。 |
| P07 | [02-workspace.png](../../product/screens/02-workspace.png) | 单图上传、五样例、最近研究 | R02/R15/R18 | 基础 v0.2；A v0.9；C v0.14/v0.16 | 覆盖 | [输入][IM]、[v0.9 A01/A02][A1]、[v0.14 A01/A02][C1]。最多五条本人未归档研究。 |
| P08 | [02b-sample-source.png](../../product/screens/02b-sample-source.png) | 样例来源、SHA-256 | R02/R07 | 基础 v0.2；A v0.9；F 全量复核 | 覆盖 | [输入][IM]、[v0.2 复盘][V2]。旧图合成体模不作为准入。 |
| P09 | [02c-sample-zoom.png](../../product/screens/02c-sample-zoom.png) | 样例只读放大，关闭不启动分析 | R02/R06/R18 | 基础 v0.2/v0.4；F 设备 | 覆盖 | [输入][IM]、[查看器证据][VIEW]；真机另验。 |
| P10 | [03-confirm.png](../../product/screens/03-confirm.png) | 确认来源、模型、校准及发送范围 | R03/R07/R18 | 基础 v0.2/v0.4；A v0.9 | 覆盖 | [输入][IM]、[v0.9 A02][A1]；旧演示开关不在现目标。 |
| P11 | [03b-confirm-checked.png](../../product/screens/03b-confirm-checked.png) | 勾选正位胸片后启用开始 | R03/R04/R18 | 基础 v0.2/v0.4；A v0.9 | 覆盖 | [输入][IM]、[v0.9 A01/A02][A1]。 |
| P12 | [03c-confirm-payload.png](../../product/screens/03c-confirm-payload.png) | 展开解释服务的接收字段 | R03/R07/R08/R18 | 基础 v0.4；A v0.9/v0.10；E/F | 部分覆盖 | [输入][IM] 列必要结构字段；旧图区域、影像身份等不按图外发。[真实调用边界][A2R]。 |
| P13 | [04-analyzing.png](../../product/screens/04-analyzing.png) | 分析真实阶段，成果未就绪时阻止操作 | R04/R18/R19 | 基础 v0.4；A v0.9/v0.10；C v0.16 | 覆盖 | [运行][RU]、[v0.4][V4]、[v0.16 A08][C3]。 |
| P14 | [04b-partial-vision-ready.png](../../product/screens/04b-partial-vision-ready.png) | 视觉就绪而解释生成中，上游成果保留 | R04/R05/R07/R18 | 基础 v0.4；A v0.9/v0.10；F | 部分覆盖 | [运行][RU] 有阶段状态；原图等待时同步展开完整五项的页面编排待 F 对照。 |
| P15 | [05-result.png](../../product/screens/05-result.png) | 影像与五项结果、解释、知识和追问 | R04–R08/R10/R11/R19 | 基础 v0.4/v0.8.1；A/B v0.9–v0.13；E | 部分覆盖 | [运行][RU]、[A/B 累积][C4]；原图区域叠加留 E。 |
| P16 | [05b-overlay-all.png](../../product/screens/05b-overlay-all.png) | 真实全部区域、图例联动 | R06/R07/R19 | E 待排 | 未实现 | [运行][RU] 无区域叠加；[路线][ROAD] 要求可验证定位输出。 |
| P17 | [05c-overlay-selected.png](../../product/screens/05c-overlay-selected.png) | 只显示当前发现区域，缺区域不画框 | R06/R07/R19 | E 待排 | 未实现 | [运行][RU] 有选中 Evidence，无真实单项区域标注模式。 |
| P18 | [05d-evaluation.png](../../product/screens/05d-evaluation.png) | 分别展示来源、解释忠实度和医学评价 | R07/R08/R17 | 基础 v0.7；A v0.10；E/F | 部分覆盖 | [指南][H] 区分工程与医学；[v0.10][A2R] 是限定材料核对，不等于逐病例评价。 |
| P19 | [05e-tooltip.png](../../product/screens/05e-tooltip.png) | 查看器工具提示、全屏与复位 | R06/R19 | 基础 v0.2/v0.8.1；E/F | 部分覆盖 | [输入][IM] 有缩放、适应与复位；全屏及区域工具未见。 |
| P20 | [06-evidence.png](../../product/screens/06-evidence.png) | 依据抽屉原值、模型和区域身份 | R05/R07 | 基础 v0.4/v0.8.1；A v0.9/v0.10；E | 部分覆盖 | [运行][RU] 有原值和模型；真实区域、侧别待 E。 |
| P21 | [06b-knowledge-drawer.png](../../product/screens/06b-knowledge-drawer.png) | 通用知识抽屉与本图证据分开，原文与出处 | R07/R08/R11/R18 | A v0.9/v0.10；B v0.13 | 覆盖 | [知识抽屉][K]、[v0.9][A1]、[v0.10][A2R]、[v0.17 A17][C4]。 |
| P22 | [06c-evidence-source.png](../../product/screens/06c-evidence-source.png) | 输入、完整哈希、模型、时间及坐标追溯 | R06/R07 | 基础 v0.4/v0.8.1；A v0.10；E/F | 部分覆盖 | [运行][RU] 可看身份与哈希；真实坐标及空间映射待 E。 |
| P23 | [06d-knowledge-empty.png](../../product/screens/06d-knowledge-empty.png) | 知识无匹配或缺失有对应状态，不能入摘要 | R08/R11/R13/R18 | A v0.9/v0.10；B v0.13 | 覆盖 | [知识抽屉][K] 报条目缺失；本地解释卡可重新读取。[v0.9][A1]、[v0.13 A03][B3]。 |
| P24 | [06e-knowledge-failed.png](../../product/screens/06e-knowledge-failed.png) | 知识读取失败并重试，错误不入摘要 | R08/R11/R13/R18 | A v0.9/v0.10；B v0.13 | 覆盖 | [知识抽屉][K]、[v0.13 A03][B3]。 |
| P25 | [07-checks.png](../../product/screens/07-checks.png) | 待核对状态及证据缺口、核对动作 | R05/R07/R08/R18 | 基础 v0.4/v0.8.1；A v0.10；D | 部分覆盖 | [运行][RU] 已定义工程规则；[v0.10][A2R] 为限定语义证据，句级和扩展评测留 D。 |
| P26 | [07b-checks-located.png](../../product/screens/07b-checks-located.png) | 定位到解释和 Evidence 并标高亮 | R06–R09/R19 | 基础 v0.8.1；D/E | 部分覆盖 | [运行][RU] 可定位发现；按句高亮和区域联动留 D/E。 |
| P27 | [08-review.png](../../product/screens/08-review.png) | 五项人工复核及四态意见 | R09/R12/R19 | 基础 v0.5/v0.8.1；B v0.12 | 覆盖 | [复核][RV]、[基础草稿][DRAFT]、[v0.12][B2]。 |
| P28 | [08b-review-doubt.png](../../product/screens/08b-review-doubt.png) | 存疑时填写理由 | R05/R12/R18 | 基础 v0.5/v0.8.1 | 覆盖 | [复核][RV]、[v0.17 A07][C4]。示例理由不代表已交付侧别。 |
| P29 | [08c-compare.png](../../product/screens/08c-compare.png) | 机器与人工正文对照，逐句差异 | R09/R12/R19 | 基础 v0.5；D | 部分覆盖 | [复核][RV] 可按发现对照，逐句差异未做。 |
| P30 | [08d-interp-editing.png](../../product/screens/08d-interp-editing.png) | 首次编辑切草稿，旧核对不能沿用 | R09/R12/R13/R18 | 基础 v0.5；B v0.11/v0.12；D | 部分覆盖 | [草稿][CR] 按发现编辑；句级编辑及全站草稿正文身份待 D。 |
| P31 | [08e-interp-edited.png](../../product/screens/08e-interp-edited.png) | 未保存草稿身份及提问框当前依据 | R09/R10/R12/R18 | 基础 v0.5；B v0.11/v0.12；D | 部分覆盖 | [草稿][CR]、[追问][FO]。提问限机器稿或当前保存版，不使用未保存稿。 |
| P32 | [08f-checks-stale.png](../../product/screens/08f-checks-stale.png) | 正文改动后旧 Check 不适用 | R08/R09/R12/R13/R18 | 基础 v0.5/v0.6；B v0.12；D | 部分覆盖 | [草稿][CR] 有本地未经核对提示；句级失效与全局联动待 D。 |
| P33 | [08g-review-reason-error.png](../../product/screens/08g-review-reason-error.png) | 缺必填理由时阻止保存并提示 | R12/R13/R18 | 基础 v0.5/v0.6；C v0.17 | 覆盖 | [复核][RV]、[保存][SAVE]、[v0.17 A07/A10][C4]。 |
| P34 | [08h-leave-unsaved.png](../../product/screens/08h-leave-unsaved.png) | 有未保存内容时取消、放弃、保存后继续 | R09/R12–R14/R18 | 基础 v0.8.1 P34 补验；C v0.16/v0.17；F | 覆盖 | [P34 专项][GUARD]、[v0.16][C3]、[v0.17 A03/A04][C4]。不替代旧版整体签收或原生切标签验证。 |
| P35 | [09-chat-empty.png](../../product/screens/09-chat-empty.png) | 追问空态、当前依据、建议问题 | R07/R10/R14/R18 | B v0.11/v0.12 | 覆盖 | [追问][FO]、[v0.11][B1]、[v0.12][B2]。 |
| P36 | [09b-chat-round1.png](../../product/screens/09b-chat-round1.png) | 首轮 Evidence 追问，缺侧别如实说明 | R05/R07/R10/R18 | B v0.11/v0.12 | 覆盖 | [追问][FO]、[v0.12 A03/A04][B2]；不能根据通用知识填本图缺项。 |
| P37 | [09c-chat-knowledge.png](../../product/screens/09c-chat-knowledge.png) | 知识及混合提问、E/K 引用和原文 | R07/R10/R11/R18 | B v0.12 | 覆盖 | [追问][FO]、[v0.12][B2]、[v0.17 A17][C4]。 |
| P38 | [09d-chat-summary.png](../../product/screens/09d-chat-summary.png) | 回答加入摘要、撤销和去重 | R10/R11/R13 | B v0.13 | 覆盖 | [摘要][SM]、[v0.13 A01/A04][B3]。 |
| P39 | [09e-persistent-ask.png](../../product/screens/09e-persistent-ask.png) | 解释、待核对和复核共享提问入口 | R09–R12/R19 | B v0.12；D 草稿正文 | 覆盖 | [运行][RU]、[追问][FO]、[v0.12][B2]；按允许的正文身份发送。 |
| P40 | [09f-persistent-answer.png](../../product/screens/09f-persistent-answer.png) | 复核区发送后进入追问标签 | R10/R12/R18/R19 | B v0.12 | 覆盖 | [运行][RU] 有发送后切换逻辑；[v0.12][B2]。 |
| P41 | [09g-chat-others.png](../../product/screens/09g-chat-others.png) | 切回机器原稿后隔离其他正文会话 | R09/R10/R14 | B v0.11/v0.12；D 历史分区 | 部分覆盖 | [追问][FO] 可切机器稿与保存版本但无完整其他正文只读分区。 |
| P42 | [09h-summary-list.png](../../product/screens/09h-summary-list.png) | 摘要清单的内容、引用、移除及恢复 | R10/R11/R13/R16 | B v0.13 | 覆盖 | [摘要][SM]、[v0.13 A01–A06][B3]。 |
| P43 | [09i-chat-others-expanded.png](../../product/screens/09i-chat-others-expanded.png) | 展开其他版本只读对话，不混入当前上下文 | R10/R14/R19 | D 待排 | 未实现 | [追问][FO] 的正文筛选不是跨正文历史浏览器；[路线][ROAD]。 |
| P44 | [09j-chat-pending.png](../../product/screens/09j-chat-pending.png) | 已发送待答，防重复生成 | R04/R10/R18 | B v0.11 | 覆盖 | [追问][FO]、[v0.11][B1] 的延迟和防重。 |
| P45 | [09k-chat-send-failed.png](../../product/screens/09k-chat-send-failed.png) | 发送失败保留问题，可重试或删除 | R10/R18 | B v0.11 | 覆盖 | [追问][FO]、[v0.11][B1]，失败轮次不进入有效上下文。 |
| P46 | [09l-chat-retry-ok.png](../../product/screens/09l-chat-retry-ok.png) | 显式重试后读回正常对话 | R10/R18 | B v0.11 | 覆盖 | [追问][FO]、[v0.11][B1] 的故障复验。 |
| P47 | [10-save-checking.png](../../product/screens/10-save-checking.png) | 保存正式版后新 Check 排队 | R09/R13/R14/R18 | 基础 v0.6/v0.7；B v0.13；C v0.17；D | 覆盖 | [保存][SAVE]、[v0.17 A06/A11][C4]。其他会话分区见 P43。 |
| P48 | [10b-save-saved.png](../../product/screens/10b-save-saved.png) | 正式版本、保存时间与检查完成状态 | R08/R13/R14/R18 | 基础 v0.6/v0.7；B v0.13；C v0.17 | 覆盖 | [保存][SAVE]、[v0.13][B3]、[v0.17 A11/A12][C4]。 |
| P49 | [11-export.png](../../product/screens/11-export.png) | 固定报告、影像及追溯信息预览 | R07/R13/R14/R16 | 基础 v0.7/v0.8.1；B v0.13；C v0.17；D | 覆盖 | [报告][RP]、[v0.17 A11/A12][C4]；自由栏目见 P52。 |
| P50 | [11b-history-menu.png](../../product/screens/11b-history-menu.png) | 按 Run 与正式版本分组的历史导航 | R04/R14/R19 | 基础 v0.7；C v0.16/v0.17；D | 覆盖 | [分组][RG]、[历史][RH]、[v0.16 A09][C3]；用分组路由替代旧菜单。 |
| P51 | [11c-history-banner.png](../../product/screens/11c-history-banner.png) | 旧版正文只读，可显式从旧版建立新稿 | R09/R13/R14/R18 | 基础 v0.7；C v0.16/v0.17 | 覆盖 | [历史][RH]、[续编][CO]、[v0.17 A01–A10][C4]。 |
| P52 | [11d-export-scrolled.png](../../product/screens/11d-export-scrolled.png) | 逐条引用与本次排除、报告栏目定制 | R10/R11/R13/R16 | B v0.13；C v0.17；D | 部分覆盖 | [报告][RP]、[v0.13 A11][B3] 固定摘要和引用；本次不导出及复杂栏目未做。 |
| P53 | [11e-export-draft.png](../../product/screens/11e-export-draft.png) | 有草稿时仍仅能导出明确选定的正式版 | R09/R12–R14/R16/R18 | 基础 v0.7/v0.8.1；B v0.13；D/F | 覆盖 | [报告][RP]、[v0.13 A11][B3]。进入历史按草稿守卫处置。 |
| P54 | [11f-rerun-modal.png](../../product/screens/11f-rerun-modal.png) | 重新分析确认，先保存、放弃或取消草稿 | R04/R09/R12–R14/R18 | C v0.16 | 覆盖 | [分组][RG]、[草稿][CR]、[v0.16 A02–A07][C3]。 |
| P55 | [11g-run-b-analyzing.png](../../product/screens/11g-run-b-analyzing.png) | 新 Run 进度和旧成果保留 | R04/R07/R14/R18 | C v0.16 | 覆盖 | [运行][RU]、[v0.16 A02/A08][C3]。 |
| P56 | [11h-run-b-result.png](../../product/screens/11h-run-b-result.png) | 新 Run 独立 Evidence、解释及已有成果 | R04–R08/R10/R13/R14 | C v0.16；E 区域 | 覆盖 | [运行][RU]、[v0.16 A10–A12][C3]；图中叠加区域另见 P16/P17。 |
| P57 | [11i-history-two-runs.png](../../product/screens/11i-history-two-runs.png) | 两 Run 各有版本，切换和逐级返回 | R04/R14–R16/R19 | C v0.16/v0.17 | 覆盖 | [分组][RG]、[v0.16 A09/A12][C3]、[v0.17 A18][C4]。 |
| P58 | [11j-export-print.png](../../product/screens/11j-export-print.png) | 固定报告打印/PDF，影像、五项与引用 | R07/R13/R16/R18 | 基础 v0.7；B v0.13；C v0.17；F | 覆盖 | [报告][RP]、[v0.17 A12/A15][C4] 有实际另存及取消；原图单页是示意。 |
| P59 | [11k-export-json.png](../../product/screens/11k-export-json.png) | JSON 预览和下载，完整哈希、原值、身份 | R05/R07/R13/R16/R18 | 基础 v0.7；B v0.13；C v0.17 | 覆盖 | [报告][RP]、[v0.13][B3]、[v0.17 A12][C4]。 |
| P60 | [11l-export-failed.png](../../product/screens/11l-export-failed.png) | 读取、下载或打印失败时恢复 | R13/R16/R18 | 基础 v0.7/v0.8.1；B v0.13；C v0.17；F | 部分覆盖 | [报告][RP] 有提示及重试，可保留有效预览；真实文件写失败和完整替代动作待 F。 |
| P61 | [12-records.png](../../product/screens/12-records.png) | 本人列表、当前 Run、复核状态和分页 | R14/R15/R18/R19 | 基础 v0.2；C v0.14–v0.17 | 覆盖 | [列表][LIST]、[v0.15][C2]、[v0.16 A13][C3]；每条记录一行。 |
| P62 | [12a-records-after-archive.png](../../product/screens/12a-records-after-archive.png) | 归档成功后列表和计数更新 | R14/R15/R18 | C v0.14/v0.15 | 覆盖 | [整理][ORG]、[v0.14 A05/A06][C1]。 |
| P63 | [12b-records-archived.png](../../product/screens/12b-records-archived.png) | 已归档列表、唯一记录及恢复入口 | R14/R15/R18 | C v0.14/v0.15 | 覆盖 | [整理][ORG]、[v0.14 A06–A12][C1]、[v0.15][C2]。 |
| P64 | [12c-records-filter.png](../../product/screens/12c-records-filter.png) | 四类条件组合、排序及分页联动 | R15/R18/R19 | C v0.15 | 覆盖 | [列表][LIST]、[v0.15][C2]；正式复核依当前 Run 最新版。 |
| P65 | [12d-records-empty.png](../../product/screens/12d-records-empty.png) | 无匹配与无记录区分，可清空筛选 | R15/R18/R19 | C v0.15 | 覆盖 | [列表页面][IM]、[v0.15][C2]。 |
| P66 | [12e-rename.png](../../product/screens/12e-rename.png) | 改显示名，不改原来源、记录与 Run | R07/R14/R15/R18 | C v0.14 | 覆盖 | [整理][ORG]、[v0.14 A03/A11][C1]。 |
| P67 | [12f-rename-error.png](../../product/screens/12f-rename-error.png) | 空名就近报错及保留输入 | R15/R18/R19 | C v0.14 | 覆盖 | [整理][ORG]、[v0.14 A03/A13][C1]。 |
| P68 | [12g-records-restored.png](../../product/screens/12g-records-restored.png) | 恢复到未归档并更新计数 | R14/R15/R18 | C v0.14/v0.15；F | 覆盖 | [整理][ORG]、[v0.14 A07][C1]；以目标列表和计数验证，原图横幅样式留 F。 |
| P69 | [12h-records-unarchived.png](../../product/screens/12h-records-unarchived.png) | 返回未归档看到恢复条目及总数 | R14/R15/R18 | C v0.14/v0.15 | 覆盖 | [列表页面][IM]、[v0.14 A12][C1]、[v0.15][C2]。 |
| P70 | [12i-records-load-failed.png](../../product/screens/12i-records-load-failed.png) | 加载失败保留筛选与重试，不伪装为空 | R15/R18/R19 | C v0.15；F | 覆盖 | [列表页面][IM]、[v0.15][C2] 的 503 和游标恢复。 |
| P71 | [13-knowledge.png](../../product/screens/13-knowledge.png) | 独立知识库检索、阅读与引用 | R11/R19 | D 待排 | 未实现 | [路由][P] 无独立知识库；A 的运行内抽屉见 P21。 |
| P72 | [13b-knowledge-history.png](../../product/screens/13b-knowledge-history.png) | 个人知识历史和出版、定位详情 | R10/R11/R14 | D 待排 | 未实现 | [路由][P] 无个人历史；运行内出处可读，见 [v0.10][A2R]。 |
| P73 | [14-guide.png](../../product/screens/14-guide.png) | 指南的完整研究路径和限制 | R17/R18/R19 | 基础 v0.7；D/F | 部分覆盖 | [指南][H] 有选图、草稿、历史、导出及边界；A/B/C 新入口完整说明需补。 |
| P74 | [14b-guide-lower.png](../../product/screens/14b-guide-lower.png) | 五项评价、FAQ 与数据处理 | R08/R17/R18 | 基础 v0.7；D/F | 部分覆盖 | [指南][H] 有校准、医学未验证、数据范围和故障说明；缺完整 FAQ、逐项评价表。 |
| P75 | [15-upload-error.png](../../product/screens/15-upload-error.png) | 上传格式或解码失败，修正后重新选择 | R02/R03/R18 | 基础 v0.2/v0.4；A v0.9；F | 覆盖 | [输入][IM]、[v0.9 A02][A1] 有坏文件后恢复。 |
| P76 | [15b-upload-confirm.png](../../product/screens/15b-upload-confirm.png) | 个人 PNG/JPEG 确认、来源与发送范围 | R01–R03/R07/R18 | 基础 v0.2/v0.4；A v0.9；F | 覆盖 | [输入][IM]、[v0.9 A02][A1]；旧演示开关不作要求。 |
| P77 | [16-missing.png](../../product/screens/16-missing.png) | 单项缺失保留其他值且不补零 | R05/R07/R08/R10–R11/R18 | 基础 v0.4；A v0.9/v0.10；B v0.12/v0.13 | 覆盖 | [运行][RU]、[v0.12 A03][B2]、[v0.17 A02/A12][C4]；独立医学评价见 P18。 |
| P78 | [17-interp-failed.png](../../product/screens/17-interp-failed.png) | 解释失败保留 Evidence，只重试未完成阶段 | R04/R07/R08/R18 | 基础 v0.4；A v0.10；C v0.16；F | 覆盖 | [运行][RU]、[执行][API]、[v0.4][V4]；[v0.10][A2R] 的故障证据限各自范围。 |
| P79 | [18-check-failed.png](../../product/screens/18-check-failed.png) | 运行核对失败可复核保存，正式 Check 另列 | R08/R09/R12/R13/R18 | 基础 v0.8.1；C v0.17；D/F | 覆盖 | [运行][RU]、[P0 技术][BASE]、[v0.17 A11][C4]。 |
| P80 | [19-vision-failed.png](../../product/screens/19-vision-failed.png) | CV 失败不假称已生成机器稿，可恢复 | R04/R05/R07/R18 | 基础 v0.4；A v0.9；C v0.16；E/F | 覆盖 | [运行][RU]、[执行][API]、[v0.16 A08][C3] 的合成失败与重试。 |
| P81 | [19b-vision-failed-detail.png](../../product/screens/19b-vision-failed-detail.png) | 视觉失败展开阶段及安全错误码 | R04/R18/R19 | 基础 v0.4；C v0.16；E/F | 覆盖 | [运行][RU]、[v0.4][V4]、[v0.16 A08][C3]；只显示已映射错误。 |

[A1]: ../v0.9/LEAD-REPORT.md
[A2R]: ../v0.10/BAILIAN-COVERAGE-LEAD-REPORT.md
[API]: ../../../apps/api/src/medical_vision_api/research.py
[B1]: ../v0.11/LEAD-REPORT.md
[B2]: ../v0.12/LEAD-REPORT.md
[B3]: ../v0.13/LEAD-REPORT.md
[BASE]: ../v0.8.1-b/REPORT.md
[C1]: ../v0.14/LEAD-REPORT.md
[C2]: ../v0.15/LEAD-REPORT.md
[C3]: ../v0.16/LEAD-REPORT.md
[C4]: ../v0.17/LEAD-REPORT.md
[CO]: ../../../apps/web/src/ContinueRevision.tsx
[CR]: ../../../apps/web/src/ConnectedReview.tsx
[DRAFT]: ../v0.5-c/REPORT.md
[FO]: ../../../apps/web/src/Followups.tsx
[G]: ../../../apps/web/src/App.tsx
[GUARD]: ../v0.8.1-p34/LEAD-REPORT.md
[H]: ../../../apps/web/src/Help.tsx
[I]: ../v0.1-recheck/REPORT.md
[IM]: ../../../apps/web/src/Images.tsx
[K]: ../../../apps/web/src/KnowledgeDrawer.tsx
[LIST]: ../../../apps/api/src/medical_vision_api/record_listing.py
[OLD]: ../../versions/full-feature-screen-matrix-2026-11-17.md
[ORG]: ../../../apps/web/src/RecordOrganization.tsx
[P]: ../../../apps/web/src/pages.tsx
[PLAN]: ../../versions/v0.9-v0.17-delivery-plan.md
[PR]: ../../PRD.md
[RG]: ../../../apps/web/src/RunGroups.tsx
[RH]: ../../../apps/web/src/RevisionHistory.tsx
[ROAD]: ../../versions/full-feature-roadmap-2026-11-17.md
[RP]: ../../../apps/web/src/Report.tsx
[RU]: ../../../apps/web/src/Research.tsx
[RV]: ../../../apps/web/src/Review.tsx
[SAVE]: ../../../apps/web/src/FormalSave.tsx
[SCREENS]: ../../product/screens/README.txt
[SM]: ../../../apps/web/src/SummaryButton.tsx
[V2]: ../../versions/v0.2-retrospective.md
[V4]: ../v0.4-b/REPORT.md
[VIEW]: ../v0.2-fit-owner/REPORT.md
