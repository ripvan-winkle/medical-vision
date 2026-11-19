# v0.33 · 81 图及 19 条 PRD 覆盖

以 [v0.24 的 81 图](../v0.24/OWNER-SCREEN-AUDIT.md) 和 [PRD](../../PRD.md) 为分母。候选、尺寸及操作证据见 [开发自验](DEV-REPORT.md)。本轮实点仅指该行明确列出的子动作，布局像素对照和首次使用者体验另计。

| 本轮实点 | 历史证据 | 既定取舍 | 后置 | 未测 | 总数 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 14 | 56 | 6 | 2 | 3 | 81 |

## P01–P81

| 原图 | PRD | 原型主动作 | 类别 | 当前复现或限制 |
| --- | --- | --- | --- | --- |
| [P01 · 01-login](../../product/screens/01-login.png) | R01、R18 | 共用账号，登录后返回工作台 | 既定取舍 | 独立受邀账号，本轮实点 A/B 登录。 |
| [P02 · 01b-login-loading](../../product/screens/01b-login-loading.png) | R01、R18 | 居中登录卡显示正在校验跨应用会话 | 既定取舍 | 独立身份校验和恢复已复测，跨应用会话属既定取舍。 |
| [P03 · 01c-login-error](../../product/screens/01c-login-error.png) | R01、R18 | 认证不可用，重试并保留原研究位置 | 本轮实点 | 隔离身份 API 实际返回 503，重试恢复原查询和锚点。 [P33-01](DEV-REPORT.md#p33-01) |
| [P04 · 01d-login-expired](../../product/screens/01d-login-expired.png) | R01、R18 | 到期后同号重登，回原位置处理原草稿 | 本轮实点 | 真实到期同号重登，原研究和草稿恢复。异号回本人工作台。 [P33-01](DEV-REPORT.md#p33-01) |
| [P05 · 01e-account-menu](../../product/screens/01e-account-menu.png) | R01、R17 | 账户菜单有用户设置、切应用、退出 | 既定取舍 | 本地菜单、指南与退出。本轮实点退出，跨应用切换属既定取舍。 |
| [P06 · 01f-account-settings](../../product/screens/01f-account-settings.png) | R01、R19 | 统一设置说明弹窗，介绍切换、返回和联合退出 | 既定取舍 | 本地账号设置，联合退出和跨应用总设置属既定取舍。 |
| [P07 · 02-workspace](../../product/screens/02-workspace.png) | R02、R15 | 上传、五例、最近研究表在一个工作台 | 本轮实点 | 从普通工作台选择五张批准样例。上传支路沿历史证据。 [P33-03](DEV-REPORT.md#p33-03) |
| [P08 · 02b-sample-source](../../product/screens/02b-sample-source.png) | R02、R07 | 从示例卡查看来源及散列 | 历史证据 | 沿 [v0.24 技术记录](../v0.24/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P09 · 02c-sample-zoom](../../product/screens/02c-sample-zoom.png) | R02、R06 | 放大示例，关闭回卡片，预览不分析 | 历史证据 | 沿 [v0.24 技术记录](../v0.24/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P10 · 03-confirm](../../product/screens/03-confirm.png) | R02、R03 | 确认图像、范围、拟用模型、演示场景 | 既定取舍 | 五例实点批准内置样例的确认和实际运行；沿用已决定的素材及演示边界。 |
| [P11 · 03b-confirm-checked](../../product/screens/03b-confirm-checked.png) | R03、R04 | 确认正位后启用开始 | 本轮实点 | 五次勾选确认并启动实际本地 CV。 [P33-03](DEV-REPORT.md#p33-03) |
| [P12 · 03c-confirm-payload](../../product/screens/03c-confirm-payload.png) | R03、R17 | 展开外发内容，列出区域、影像身份等字段 | 既定取舍 | 默认本地规则解释，本轮外部生成 0 次。沿用已决定的外发范围。 |
| [P13 · 04-analyzing](../../product/screens/04-analyzing.png) | R04、R18 | 等待解释前可识别视觉阶段，避免使用尚未生成的成果 | 历史证据 | 沿 [v0.25 技术记录](../v0.25/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P14 · 04b-partial-vision-ready](../../product/screens/04b-partial-vision-ready.png) | R04、R07 | 视觉结果已到、解释仍生成时，同屏先读五项 | 历史证据 | 沿 [v0.25 技术记录](../v0.25/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P15 · 05-result](../../product/screens/05-result.png) | R05、R08 | 整图「本次结果说明」带句子引用，下接依据与限制、勾连原图与右侧当前发现 | 本轮实点 | 五例结果说明和五项 Evidence 与对应报告一致；区域联动后置。 [P33-03](DEV-REPORT.md#p33-03) |
| [P16 · 05b-overlay-all](../../product/screens/05b-overlay-all.png) | R06、R07 | 主图可一键叠加全部区域并显示图例 | 后置 | Owner 后置主画布全部区域、图例和坐标。 |
| [P17 · 05c-overlay-selected](../../product/screens/05c-overlay-selected.png) | R06、R07 | 点选发现，仅显示对应区域；该项空则清除框 | 后置 | Owner 后置主画布单项框、选择联动和侧别。 |
| [P18 · 05d-evaluation](../../product/screens/05d-evaluation.png) | R08、R17 | 点「评价」同时看来源正确、解释忠实、医学评价三项 | 历史证据 | 沿 [v0.32 技术记录](../v0.32/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P19 · 05e-tooltip](../../product/screens/05e-tooltip.png) | R06、R19 | 工具悬停提示、复位、适应、全屏和阅读区展开控制 | 历史证据 | 沿 [v0.32 技术记录](../v0.32/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P20 · 06-evidence](../../product/screens/06-evidence.png) | R05、R07 | 依据抽屉同时读原始输出、区域类型、侧别，底部提供后续动作 | 历史证据 | 沿 [v0.25 技术记录](../v0.25/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P21 · 06b-knowledge-drawer](../../product/screens/06b-knowledge-drawer.png) | R10、R11 | 知识抽屉有概念答案、来源、本图依据及「继续追问这个概念」 | 历史证据 | 沿 [v0.28 技术记录](../v0.28/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P22 · 06c-evidence-source](../../product/screens/06c-evidence-source.png) | R07、R11 | 展开同一抽屉读来源、完整散列、处理、坐标与快照 | 历史证据 | 沿 [v0.32 技术记录](../v0.32/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P23 · 06d-knowledge-empty](../../product/screens/06d-knowledge-empty.png) | R11、R18 | 抽屉无匹配，保留问题，可重试，解释为何不能加入摘要 | 未测 | 本轮未实点知识无匹配状态。 |
| [P24 · 06e-knowledge-failed](../../product/screens/06e-knowledge-failed.png) | R11、R18 | 抽屉读取失败可重试，保留所问内容，错误不能入摘要 | 未测 | 本轮未对知识抽屉注入错误。 |
| [P25 · 07-checks](../../product/screens/07-checks.png) | R08、R19 | 待核对区区分证据缺口及核对动作，并可定位 | 历史证据 | 沿 [v0.25 技术记录](../v0.25/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P26 · 07b-checks-located](../../product/screens/07b-checks-located.png) | R08、R09 | 从问题跳到具体句子并在句下显示原值、区域、侧别、快照 | 历史证据 | 沿 [v0.29 技术记录](../v0.29/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P27 · 08-review](../../product/screens/08-review.png) | R09、R12 | 五项四态复核、复核对象、理由及整体备注 | 本轮实点 | 从五次结果进入人工复核并填总体备注；四态逐项组合沿历史证据。 [P33-03](DEV-REPORT.md#p33-03) |
| [P28 · 08b-review-doubt](../../product/screens/08b-review-doubt.png) | R12、R18 | 存疑后在本行写理由 | 历史证据 | 沿 [v0.29 技术记录](../v0.29/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P29 · 08c-compare](../../product/screens/08c-compare.png) | R09、R19 | 对照机器与人工文字，识别逐句变化 | 历史证据 | 沿 [v0.29 技术记录](../v0.29/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P30 · 08d-interp-editing](../../product/screens/08d-interp-editing.png) | R09、R12 | 解释标签就地编辑，首个字符变化就切换到全局草稿 | 历史证据 | 沿 [v0.29 技术记录](../v0.29/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P31 · 08e-interp-edited](../../product/screens/08e-interp-edited.png) | R09、R13 | 编辑后页头、解释、问答同时显示同一草稿身份 | 历史证据 | 沿 [v0.29 技术记录](../v0.29/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P32 · 08f-checks-stale](../../product/screens/08f-checks-stale.png) | R08、R09 | 改稿后待核对标签显示旧检查失效 | 历史证据 | 沿 [v0.29 技术记录](../v0.29/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P33 · 08g-review-reason-error](../../product/screens/08g-review-reason-error.png) | R12、R18 | 未填理由时就近报错并阻止保存 | 历史证据 | 沿 [v0.29 技术记录](../v0.29/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P34 · 08h-leave-unsaved](../../product/screens/08h-leave-unsaved.png) | R12、R18 | 离开编辑时留在原处、放弃或保存再离开 | 本轮实点 | 样例 2 离开草稿时实见保护对话框，放弃草稿后可回读已保存 v1。 [P33-03](DEV-REPORT.md#p33-03) |
| [P35 · 09-chat-empty](../../product/screens/09-chat-empty.png) | R10、R19 | 空会话标明正文身份，提供不带固定数值的建议问题 | 历史证据 | 沿 [v0.25 技术记录](../v0.25/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P36 · 09b-chat-round1](../../product/screens/09b-chat-round1.png) | R07、R10 | 第一轮根据本 Run 作答，可打开所引依据 | 历史证据 | 沿 [v0.25 技术记录](../v0.25/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P37 · 09c-chat-knowledge](../../product/screens/09c-chat-knowledge.png) | R10、R11 | 概念追问给出知识引用，可回原文 | 历史证据 | 沿 [v0.28 技术记录](../v0.28/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P38 · 09d-chat-summary](../../product/screens/09d-chat-summary.png) | R10、R13 | 本条回答可加入、撤销摘要并同步状态 | 历史证据 | 沿 [v0.28 技术记录](../v0.28/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P39 · 09e-persistent-ask](../../product/screens/09e-persistent-ask.png) | R10、R19 | 人工复核时视窗底部始终可输入问题 | 历史证据 | 沿 [v0.28 技术记录](../v0.28/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P40 · 09f-persistent-answer](../../product/screens/09f-persistent-answer.png) | R10、R19 | 发出问题转到对应会话，给出该轮回答 | 历史证据 | 沿 [v0.28 技术记录](../v0.28/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P41 · 09g-chat-others](../../product/screens/09g-chat-others.png) | R10、R14 | 切回机器稿，提示其他正文还有多少对话 | 历史证据 | 沿 [v0.29 技术记录](../v0.29/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P42 · 09h-summary-list](../../product/screens/09h-summary-list.png) | R11、R13 | 摘要清单能看类型、内容、来源并移除，避免重复 | 历史证据 | 沿 [v0.28 技术记录](../v0.28/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P43 · 09i-chat-others-expanded](../../product/screens/09i-chat-others-expanded.png) | R10、R14 | 展开其他版本的只读对话，保持当前上下文 | 历史证据 | 沿 [v0.29 技术记录](../v0.29/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P44 · 09j-chat-pending](../../product/screens/09j-chat-pending.png) | R10、R18 | 已发待答时防重、显示等待 | 历史证据 | 沿 [v0.27 技术记录](../v0.27/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P45 · 09k-chat-send-failed](../../product/screens/09k-chat-send-failed.png) | R10、R18 | 问题发送失败保留原文，可重试或删除 | 历史证据 | 沿 [v0.27 技术记录](../v0.27/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P46 · 09l-chat-retry-ok](../../product/screens/09l-chat-retry-ok.png) | R10、R18 | 重试成功后读取正常回答和引用 | 历史证据 | 沿 [v0.27 技术记录](../v0.27/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P47 · 10-save-checking](../../product/screens/10-save-checking.png) | R08、R13 | 保存成功先显示正式版，随后 Check 独立等待 | 历史证据 | 沿 [v0.29 技术记录](../v0.29/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P48 · 10b-save-saved](../../product/screens/10b-save-saved.png) | R13、R14 | 正式版保存时间、检查完成及待核对数可查 | 本轮实点 | 五例保存正式版，独立 Check 完成后明确选择。 [P33-03](DEV-REPORT.md#p33-03) |
| [P49 · 11-export](../../product/screens/11-export.png) | R14、R16 | 导出预览锁定追溯信息，五项、AI 正文、人工意见可独立选择 | 本轮实点 | 五例预览锁定 Run、版本、Check、模型及摘要；裁剪组合沿 v0.31。 [P33-03](DEV-REPORT.md#p33-03) |
| [P50 · 11b-history-menu](../../product/screens/11b-history-menu.png) | R14、R15 | 历史菜单按运行与版本分组 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P51 · 11c-history-banner](../../product/screens/11c-history-banner.png) | R13、R14 | 旧版横幅明确只读、有返回当前或续编路径 | 历史证据 | 沿 [v0.29 技术记录](../v0.29/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P52 · 11d-export-scrolled](../../product/screens/11d-export-scrolled.png) | R16、R19 | 长报告逐条显示引用，可仅在本次排除，重开恢复默认 | 本轮实点 | 样例 5 以 36 段长记录生成 4 页并读到末段；逐项排除沿 v0.31。 [P33-03](DEV-REPORT.md#p33-03) |
| [P53 · 11e-export-draft](../../product/screens/11e-export-draft.png) | R13、R16 | 草稿态预览明确告知导出已保存版本，可返回保存 | 本轮实点 | 草稿保护后从样例 2 导出已保存的正式 v1，绑定与预览一致。 [P33-03](DEV-REPORT.md#p33-03) |
| [P54 · 11f-rerun-modal](../../product/screens/11f-rerun-modal.png) | R04、R12 | 有草稿重跑前提示，取消或确认新增运行 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P55 · 11g-run-b-analyzing](../../product/screens/11g-run-b-analyzing.png) | R04、R18 | 新一次运行有独立编号，旧结果保留，等待解释 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P56 · 11h-run-b-result](../../product/screens/11h-run-b-result.png) | R04、R14 | 新运行有独立结果、解释总述和依据 | 历史证据 | 沿 [v0.25 技术记录](../v0.25/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P57 · 11i-history-two-runs](../../product/screens/11i-history-two-runs.png) | R14、R15 | 同图两个 Run，版本各自归属 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P58 · 11j-export-print](../../product/screens/11j-export-print.png) | R16、R18 | 在导出窗切到纸张预览，随后打印／另存 PDF | 本轮实点 | 实际生成五份 A4 PDF，另复测已展开下拉及稳定纸张。原生取消保留独立专项。 [P33-03](DEV-REPORT.md#p33-03) |
| [P59 · 11k-export-json](../../product/screens/11k-export-json.png) | R13、R16 | 可切到 JSON 看完整散列、原值和快照并下载 | 本轮实点 | 实际下载五份 JSON，核对 PDF 中的同一版本、Check 及摘要。 [P33-03](DEV-REPORT.md#p33-03) |
| [P60 · 11l-export-failed](../../product/screens/11l-export-failed.png) | R16、R18 | 下载失败给重试和替代打印，记录不受损 | 历史证据 | 沿 [v0.31 技术记录](../v0.31/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P61 · 12-records](../../product/screens/12-records.png) | R14、R15 | 记录列表可按名称或编号搜，行内有缩略图，可直接回到最近保存成果 | 本轮实点 | 390px 按名称筛出样例 5，从命中行回人工 v1、报告及 Check；查询在回访路由保持。 [P33-03](DEV-REPORT.md#p33-03) |
| [P62 · 12a-records-after-archive](../../product/screens/12a-records-after-archive.png) | R15、R18 | 归档一条后从活动列表消失，计数变化 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P63 · 12b-records-archived](../../product/screens/12b-records-archived.png) | R15、R18 | 查看已归档列表，可恢复且不重复编号 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P64 · 12c-records-filter](../../product/screens/12c-records-filter.png) | R15、R19 | 组合筛选和排序同时可配，支持记录关键词 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P65 · 12d-records-empty](../../product/screens/12d-records-empty.png) | R15、R18 | 按关键字或筛选后空结果，能清空条件 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P66 · 12e-rename](../../product/screens/12e-rename.png) | R15、R19 | 改显示名，不动编号和历史 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P67 · 12f-rename-error](../../product/screens/12f-rename-error.png) | R15、R18 | 名称为空时报错，已输入内容保留 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P68 · 12g-records-restored](../../product/screens/12g-records-restored.png) | R15、R18 | 恢复成功明确告知数量，返回原集合后可查 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P69 · 12h-records-unarchived](../../product/screens/12h-records-unarchived.png) | R15、R19 | 回到未归档列表验证行和数量 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P70 · 12i-records-load-failed](../../product/screens/12i-records-load-failed.png) | R15、R18 | 读列表失败仍保留筛选并可重试，避免误示空表 | 历史证据 | 沿 [v0.30 技术记录](../v0.30/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P71 · 13-knowledge](../../product/screens/13-knowledge.png) | R11、R19 | 独立知识问答、常用概念快捷项、引用与继续追问 | 历史证据 | 沿 [v0.28 技术记录](../v0.28/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P72 · 13b-knowledge-history](../../product/screens/13b-knowledge-history.png) | R11、R14 | 知识历史记录问题和回答，可重开并定位出处 | 未测 | 本轮未实点独立知识历史完整回访。 |
| [P73 · 14-guide](../../product/screens/14-guide.png) | R02、R17 | 指南给完整研究路径、边界与下一步 | 历史证据 | 沿 [v0.32 技术记录](../v0.32/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P74 · 14b-guide-lower](../../product/screens/14b-guide-lower.png) | R17、R19 | 指南下部有逐标签评价表、可展开 FAQ、数据处理说明 | 历史证据 | 沿 [v0.32 技术记录](../v0.32/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P75 · 15-upload-error](../../product/screens/15-upload-error.png) | R02、R18 | 错误上传说明原因，可更换文件或改选样例 | 历史证据 | 沿 [v0.26 技术记录](../v0.26/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P76 · 15b-upload-confirm](../../product/screens/15b-upload-confirm.png) | R02、R03 | 个人 PNG/JPEG 经确认后可同链分析 | 历史证据 | 沿 [v0.26 技术记录](../v0.26/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P77 · 16-missing](../../product/screens/16-missing.png) | R05、R08 | 单项缺失明确原因、可用项数和独立评价，仍能读其余四项 | 历史证据 | 沿 [v0.25 技术记录](../v0.25/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P78 · 17-interp-failed](../../product/screens/17-interp-failed.png) | R04、R18 | 解释失败时保留五项，显示无正文与重试 | 历史证据 | 沿 [v0.25 技术记录](../v0.25/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P79 · 18-check-failed](../../product/screens/18-check-failed.png) | R08、R18 | Check 失败仍可人工复核保存，随后对正式版独立检查 | 历史证据 | 沿 [v0.25 技术记录](../v0.25/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P80 · 19-vision-failed](../../product/screens/19-vision-failed.png) | R04、R18 | CV 失败不产生解释，能重试或更换图片 | 历史证据 | 沿 [v0.26 技术记录](../v0.26/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |
| [P81 · 19b-vision-failed-detail](../../product/screens/19b-vision-failed-detail.png) | R04、R18 | 展开失败详情看阶段、错误码和恢复方式 | 历史证据 | 沿 [v0.26 技术记录](../v0.26/LEAD-REPORT.md) 与 [原始差异台账](../v0.24/OWNER-SCREEN-AUDIT.md)。本轮没有完整重放。 |

## R01–R19

| 条款 | 类别 | 本轮范围与证据边界 |
| --- | --- | --- |
| R01 | 本轮实点 | 实际 A/B 登录、读取失败、验证到期与同号恢复。邀请、停用及 admin 权限沿既有验收。 |
| R02 | 本轮实点 | 从普通工作台选取五张批准样例。PNG/JPEG 上传沿 v0.26。 |
| R03 | 本轮实点 | 五例确认正位胸片后启动。输出的数据去向依既定取舍。 |
| R04 | 本轮实点 | 五次真实本地 CV、独立 Run 与阶段持久化。各运行阶段的故障注入沿历史。 |
| R05 | 本轮实点 | 五例各五项与原值对应。缺分态沿 v0.25/v0.32。 |
| R06 | 后置 | 原图工具可用，实测沿 v0.32。坐标、叠加、侧别和图例后置。 |
| R07 | 本轮实点 | 五个 Evidence 的模型、预处理、来源匹配与固定报告追溯。 |
| R08 | 本轮实点 | 五例本地规则解释和完成的工程 Check。语义与医学评价范围依 v0.32 边界。 |
| R09 | 历史证据 | 句级编辑、差异与旧检查沿 v0.29。本轮只改总体备注。 |
| R10 | 历史证据 | 各正文追问、等待、失败与回访见 v0.27–v0.29。本轮仅实测旧正文隔离。 |
| R11 | 历史证据 | 概念、出处与本图事实分离沿 v0.28。无匹配、失败本轮未注入。 |
| R12 | 本轮实点 | 实测同步草稿、同账号恢复及异号隔离。全套人工意见和理由沿 v0.29。 |
| R13 | 本轮实点 | 五例保存与 Check；正式回执未知后查回，重复保存不增版。摘要编辑沿既有记录。 |
| R14 | 本轮实点 | 五例回访同一只读正式版和 Check。多运行分组、从旧版续编沿 v0.30 及早期验收。 |
| R15 | 本轮实点 | 390px 本人记录名称筛选和直达样例 5 的正式版。其他筛选组合、分页及归档沿 v0.30。 |
| R16 | 本轮实点 | 五对实际 PDF 和 JSON；绑定字段及浮层回修通过。裁剪组合和原生取消看专项。 |
| R17 | 历史证据 | 模型、研究范围、FAQ 及返回见 v0.32。本轮未重做完整指南。 |
| R18 | 本轮实点 | 503、到期、异号、迟到读取和正式写入回执未知已测；其他异常沿专项。 |
| R19 | 本轮实点 | 桌面与 390px 的登录、记录回访和报告有浏览器证据。其余页面像素和真机逐图限历史或未测。 |

首次使用者计 0/3。Owner 可安排 1 位，另 2 位待安排。[场次步骤](USER-REVIEW.md#给首次使用者的一次任务)
