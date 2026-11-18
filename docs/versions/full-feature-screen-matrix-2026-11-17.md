# 81 张原型完整功能差距清单

2026-11-17 · 对应代码 c242355。此表是全量规划，不是逐图通过签名。全量浏览原图缩略图并核对旧映射/说明；实际点击范围见[体验与路线](full-feature-roadmap-2026-11-17.md)。

“已有”指当前代码与既有证据包含对应基础行为。本轮未重新验证所有故障、身份与设备状态。旧表的 50 张 P0 部分和 31 张排除按原范围保留。下表列出各图适用于 [v0.9–v0.17 哪些版本](v0.9-v0.17-delivery-plan.md)，一个图可以只承担当版部分行为或回归。D/E/F 的剩余范围另排版本号。

2026-11-18 开工覆盖说明：下表“当前能力”保留原 c242355 评估时点，不充当新版本签收。v0.9–v0.13 实际成果见任务记录；v0.14 仅实施 P07、P61–P64、P66–P69 中的最近研究、命名、归档和恢复，P64 的筛选／排序仍属 v0.15。v0.14的14组本地技术验收完成并已提交611507e；v0.15现获批实施P61、P63–P65、P70中的筛选/排序/分页及恢复，16 组本地技术验收通过。 [执行单](v0.14/development-handoff.md)

| ID | 原型 | 当前能力范围 | 剩余工作或冲突 | 版本与后置阶段 |
| --- | --- | --- | --- | --- |
| P01 | [01-login.png](../product/screens/01-login.png) | 独立身份对应流程已有 | 保留独立登录；加载、失败、到期按当前候选复验；旧 SSO 与 PRD 冲突待明确 | 后置 D/F |
| P02 | [01b-login-loading.png](../product/screens/01b-login-loading.png) | 独立身份对应流程已有 | 保留独立登录；加载、失败、到期按当前候选复验；旧 SSO 与 PRD 冲突待明确 | 后置 D/F |
| P03 | [01c-login-error.png](../product/screens/01c-login-error.png) | 独立身份对应流程已有 | 保留独立登录；加载、失败、到期按当前候选复验；旧 SSO 与 PRD 冲突待明确 | 后置 D/F |
| P04 | [01d-login-expired.png](../product/screens/01d-login-expired.png) | 独立身份对应流程已有 | 保留独立登录；加载、失败、到期按当前候选复验；旧 SSO 与 PRD 冲突待明确 | 后置 D/F |
| P05 | [01e-account-menu.png](../product/screens/01e-account-menu.png) | 菜单部分已有；旧统一设置未做 | Vision 设置、账号停用及应用跳转；是否恢复 SSO/联合退出单独决策 | 后置 D/F |
| P06 | [01f-account-settings.png](../product/screens/01f-account-settings.png) | 菜单部分已有；旧统一设置未做 | Vision 设置、账号停用及应用跳转；是否恢复 SSO/联合退出单独决策 | 后置 D/F |
| P07 | [02-workspace.png](../product/screens/02-workspace.png) | 输入已有 | 补最近研究；统一普通上传运行配置，保留来源和失败状态 | v0.9、v0.14 |
| P08 | [02b-sample-source.png](../product/screens/02b-sample-source.png) | 来源/放大已有 | 本次来源已点击；放大全量复验，真实样例替代旧合成体模 | 后置 F |
| P09 | [02c-sample-zoom.png](../product/screens/02c-sample-zoom.png) | 来源/放大已有 | 本次来源已点击；放大全量复验，真实样例替代旧合成体模 | 后置 F |
| P10 | [03-confirm.png](../product/screens/03-confirm.png) | 确认流程已有 | 本次勾选启动真实成功；完整展开数据范围；知识/追问新增外发字段另行明确 | v0.9、后置 F |
| P11 | [03b-confirm-checked.png](../product/screens/03b-confirm-checked.png) | 确认流程已有 | 本次勾选启动真实成功；完整展开数据范围；知识/追问新增外发字段另行明确 | v0.9、后置 F |
| P12 | [03c-confirm-payload.png](../product/screens/03c-confirm-payload.png) | 确认流程已有 | 本次勾选启动真实成功；完整展开数据范围；知识/追问新增外发字段另行明确 | v0.9、后置 F |
| P13 | [04-analyzing.png](../product/screens/04-analyzing.png) | 运行阶段已有 | 普通运行与验收故障配置分离，检索解释显示等待及状态 | v0.9、v0.10 |
| P14 | [04b-partial-vision-ready.png](../product/screens/04b-partial-vision-ready.png) | 运行阶段已有 | 普通运行与验收故障配置分离，检索解释等待时保留已完成的影像证据 | v0.9、v0.10 |
| P15 | [05-result.png](../product/screens/05-result.png) | 结构与五项已有；解释为固定句 | 有来源的解释、知识、追问与摘要；本图事实和通用知识分开 | v0.9、v0.10、v0.11、v0.12、v0.13 |
| P16 | [05b-overlay-all.png](../product/screens/05b-overlay-all.png) | 区域联动未实现 | 真实区域/侧别模型依赖，当前/全部区域、图例、无区域状态；不得合成假框 | 后置 E |
| P17 | [05c-overlay-selected.png](../product/screens/05c-overlay-selected.png) | 区域联动未实现 | 真实区域/侧别模型依赖，当前/全部区域、图例、无区域状态；不得合成假框 | 后置 E |
| P18 | [05d-evaluation.png](../product/screens/05d-evaluation.png) | 工程状态已有 | 核对影像 Evidence 和知识解释的材料支持；医学与定位评价仍需独立依据 | v0.10、后置 E/F |
| P19 | [05e-tooltip.png](../product/screens/05e-tooltip.png) | 缩放/适应/复位已有 | 补全屏与区域工具说明；不可暗示尚不存在的定位能力 | 后置 E |
| P20 | [06-evidence.png](../product/screens/06-evidence.png) | Evidence/来源已有 | 本次可查原值、模型与哈希；新增真实区域/侧别后贯通追溯 | v0.10、后置 E/F |
| P21 | [06b-knowledge-drawer.png](../product/screens/06b-knowledge-drawer.png) | 知识服务未实现 | 知识抽屉、原文引用、无结果/失败/重试；无可靠回答禁入摘要 | v0.9、v0.10、v0.13 |
| P22 | [06c-evidence-source.png](../product/screens/06c-evidence-source.png) | Evidence/来源已有 | 本次可查原值、模型与哈希；新增真实区域/侧别后贯通追溯 | v0.10、后置 E/F |
| P23 | [06d-knowledge-empty.png](../product/screens/06d-knowledge-empty.png) | 知识服务未实现 | 知识抽屉、原文引用、无结果/失败/重试；无可靠回答禁入摘要 | v0.9、v0.10 |
| P24 | [06e-knowledge-failed.png](../product/screens/06e-knowledge-failed.png) | 知识服务未实现 | 知识抽屉、原文引用、无结果/失败/重试；无可靠回答禁入摘要 | v0.9、v0.10 |
| P25 | [07-checks.png](../product/screens/07-checks.png) | 字段工程核对已有 | 补语义支持、证据缺口及可执行核对动作，不以字段一致代替医学正确 | v0.10、v0.12、后置 D |
| P26 | [07b-checks-located.png](../product/screens/07b-checks-located.png) | 按发现定位已有 | 补句级定位/高亮/就近引用；实际区域联动另依赖 E | 后置 D/E |
| P27 | [08-review.png](../product/screens/08-review.png) | 复核/必填理由已有 | 本次操作与提示可见；新增解释、句子与知识后复验；不把意见当医学标签 | v0.12、后置 D/F |
| P28 | [08b-review-doubt.png](../product/screens/08b-review-doubt.png) | 复核/必填理由已有 | 本次操作与提示可见；新增解释、句子与知识后复验；不把意见当医学标签 | 后置 D/F |
| P29 | [08c-compare.png](../product/screens/08c-compare.png) | 按发现机器/人工对照已有 | 句级差异高亮；窄屏对照与长文 | 后置 D |
| P30 | [08d-interp-editing.png](../product/screens/08d-interp-editing.png) | 按发现草稿及身份已有 | 句级编辑即失效旧检查；聊天上下文随正文身份切换 | v0.11、v0.12、后置 D |
| P31 | [08e-interp-edited.png](../product/screens/08e-interp-edited.png) | 按发现草稿及身份已有 | 句级编辑即失效旧检查；聊天上下文随正文身份切换 | v0.11、v0.12、后置 D |
| P32 | [08f-checks-stale.png](../product/screens/08f-checks-stale.png) | 按发现草稿及身份已有 | 句级编辑即失效旧检查；聊天上下文随正文身份切换 | v0.11、v0.12、后置 D |
| P33 | [08g-review-reason-error.png](../product/screens/08g-review-reason-error.png) | 复核/必填理由已有 | 本次操作与提示可见；新增解释、句子与知识后复验；不把意见当医学标签 | 后置 D/F |
| P34 | [08h-leave-unsaved.png](../product/screens/08h-leave-unsaved.png) | 离开守卫已有 | 核对重新分析与旧版续编的草稿处置；既有保存后提示问题按原记录跟踪 | v0.16、v0.17、后置 D |
| P35 | [09-chat-empty.png](../product/screens/09-chat-empty.png) | 追问未实现 | 当前 Run/保存正文追问、常驻输入、自动切标签、E 引用及缺失回答 | v0.11 |
| P36 | [09b-chat-round1.png](../product/screens/09b-chat-round1.png) | 追问未实现 | 当前 Run/保存正文追问、常驻输入、自动切标签、E 引用及缺失回答 | v0.11 |
| P37 | [09c-chat-knowledge.png](../product/screens/09c-chat-knowledge.png) | 知识追问未实现 | 概念问题检索 K 引用；混合问题区分模型事实与知识 | v0.12 |
| P38 | [09d-chat-summary.png](../product/screens/09d-chat-summary.png) | 研究摘要未实现 | 加入/撤销/去重/清单/来源快照；保存后报告可读 | v0.13 |
| P39 | [09e-persistent-ask.png](../product/screens/09e-persistent-ask.png) | 追问未实现 | 当前 Run/保存正文追问、常驻输入、自动切标签、E 引用及缺失回答 | v0.12 |
| P40 | [09f-persistent-answer.png](../product/screens/09f-persistent-answer.png) | 追问未实现 | 当前 Run/保存正文追问、常驻输入、自动切标签、E 引用及缺失回答 | v0.12 |
| P41 | [09g-chat-others.png](../product/screens/09g-chat-others.png) | 跨正文会话未实现 | 草稿、机器稿、历史/跨版本身份隔离；其他会话仅回看 | 后置 D |
| P42 | [09h-summary-list.png](../product/screens/09h-summary-list.png) | 研究摘要未实现 | 加入/撤销/去重/清单/来源快照；保存后报告可读 | v0.13 |
| P43 | [09i-chat-others-expanded.png](../product/screens/09i-chat-others-expanded.png) | 跨正文会话未实现 | 草稿、机器稿、历史/跨版本身份隔离；其他会话仅回看 | 后置 D |
| P44 | [09j-chat-pending.png](../product/screens/09j-chat-pending.png) | 追问状态未实现 | 等待、发送失败、问题保留、删除失败项、显式重试及操作防重 | v0.11 |
| P45 | [09k-chat-send-failed.png](../product/screens/09k-chat-send-failed.png) | 追问状态未实现 | 等待、发送失败、问题保留、删除失败项、显式重试及操作防重 | v0.11 |
| P46 | [09l-chat-retry-ok.png](../product/screens/09l-chat-retry-ok.png) | 追问状态未实现 | 等待、发送失败、问题保留、删除失败项、显式重试及操作防重 | v0.11 |
| P47 | [10-save-checking.png](../product/screens/10-save-checking.png) | 保存及版本 Check 已有 | 本次 v1 保存及检查成功；保存摘要与引用快照，绑定新的正文/会话身份 | v0.13、v0.17、后置 D |
| P48 | [10b-save-saved.png](../product/screens/10b-save-saved.png) | 保存及版本 Check 已有 | 本次 v1 保存及检查成功；保存摘要与引用快照，绑定新的正文/会话身份 | v0.13、v0.17、后置 D |
| P49 | [11-export.png](../product/screens/11-export.png) | 固定报告已有 | 摘要/选中回答及逐条引用、栏目选择和本次排除 | v0.13、v0.17、后置 D |
| P50 | [11b-history-menu.png](../product/screens/11b-history-menu.png) | 单 Run 正式版本历史已有 | 多 Run 分组、旧版新建修订、跨版本会话回看 | v0.16、v0.17、后置 D |
| P51 | [11c-history-banner.png](../product/screens/11c-history-banner.png) | 单 Run 正式版本历史已有 | 多 Run 分组、旧版新建修订、跨版本会话回看 | v0.16、v0.17、后置 D |
| P52 | [11d-export-scrolled.png](../product/screens/11d-export-scrolled.png) | 固定报告已有 | 摘要/选中回答及逐条引用、栏目选择和本次排除 | v0.13、v0.17、后置 D |
| P53 | [11e-export-draft.png](../product/screens/11e-export-draft.png) | 草稿与固定报告区分已有 | 加入摘要后仍不得混草稿；用户可准确判断本次导出的正文及问答 | v0.13、后置 D |
| P54 | [11f-rerun-modal.png](../product/screens/11f-rerun-modal.png) | 完整多运行未实现 | 重新分析确认、草稿处置、A/B 独立证据与版本、运行分组历史 | v0.16 |
| P55 | [11g-run-b-analyzing.png](../product/screens/11g-run-b-analyzing.png) | 完整多运行未实现 | 重新分析确认、草稿处置、A/B 独立证据与版本、运行分组历史 | v0.16 |
| P56 | [11h-run-b-result.png](../product/screens/11h-run-b-result.png) | 完整多运行未实现 | 重新分析确认、草稿处置、A/B 独立证据与版本、运行分组历史 | v0.16 |
| P57 | [11i-history-two-runs.png](../product/screens/11i-history-two-runs.png) | 完整多运行未实现 | 重新分析确认、草稿处置、A/B 独立证据与版本、运行分组历史 | v0.16、v0.17 |
| P58 | [11j-export-print.png](../product/screens/11j-export-print.png) | 打印/JSON/失败恢复已有 | 扩充所选问答、摘要及引用快照；同候选实际长文 PDF/下载/取消复验 | v0.13、v0.17、后置 D/F |
| P59 | [11k-export-json.png](../product/screens/11k-export-json.png) | 打印/JSON/失败恢复已有 | 扩充所选问答、摘要及引用快照；同候选实际长文 PDF/下载/取消复验 | v0.13、v0.17、后置 D/F |
| P60 | [11l-export-failed.png](../product/screens/11l-export-failed.png) | 打印/JSON/失败恢复已有 | 扩充所选问答、摘要及引用快照；同候选实际长文 PDF/下载/取消复验 | v0.13、v0.17、后置 D/F |
| P61 | [12-records.png](../product/screens/12-records.png) | 本人列表/基本分页已有 | 可读名称、复核状态、筛选/排序、归档操作及稳定分页 | v0.14、v0.15、v0.17 |
| P62 | [12a-records-after-archive.png](../product/screens/12a-records-after-archive.png) | 归档恢复/命名未实现 | 重命名空值校验、归档/已归档/恢复、计数与身份不变 | v0.14 |
| P63 | [12b-records-archived.png](../product/screens/12b-records-archived.png) | 归档恢复/命名未实现 | 重命名空值校验、归档/已归档/恢复、计数与身份不变 | v0.14、v0.15 |
| P64 | [12c-records-filter.png](../product/screens/12c-records-filter.png) | 筛选/重命名未实现 | 状态/复核/来源/时间/排序组合及重命名 | v0.14、v0.15 |
| P65 | [12d-records-empty.png](../product/screens/12d-records-empty.png) | 无记录空态已有 | 补筛选无匹配条件说明和清空；不能与真正无记录混淆 | v0.15 |
| P66 | [12e-rename.png](../product/screens/12e-rename.png) | 筛选/重命名未实现 | 状态/复核/来源/时间/排序组合及重命名 | v0.14 |
| P67 | [12f-rename-error.png](../product/screens/12f-rename-error.png) | 归档恢复/命名未实现 | 重命名空值校验、归档/已归档/恢复、计数与身份不变 | v0.14 |
| P68 | [12g-records-restored.png](../product/screens/12g-records-restored.png) | 归档恢复/命名未实现 | 重命名空值校验、归档/已归档/恢复、计数与身份不变 | v0.14 |
| P69 | [12h-records-unarchived.png](../product/screens/12h-records-unarchived.png) | 归档恢复/命名未实现 | 重命名空值校验、归档/已归档/恢复、计数与身份不变 | v0.14 |
| P70 | [12i-records-load-failed.png](../product/screens/12i-records-load-failed.png) | 加载失败已有 | 保留筛选状态并重试，不伪装为空数据 | v0.15、后置 F |
| P71 | [13-knowledge.png](../product/screens/13-knowledge.png) | 独立知识库/个人历史未实现 | 独立检索页面、历史、出版信息/页码/原文查看及引用持久化 | 后置 D |
| P72 | [13b-knowledge-history.png](../product/screens/13b-knowledge-history.png) | 独立知识库/个人历史未实现 | 独立检索页面、历史、出版信息/页码/原文查看及引用持久化 | 后置 D |
| P73 | [14-guide.png](../product/screens/14-guide.png) | 简短指南已有 | 完整路径、FAQ、模型评价分栏、知识和追问边界、数据处理说明 | 后置 D/F |
| P74 | [14b-guide-lower.png](../product/screens/14b-guide-lower.png) | 简短指南已有 | 完整路径、FAQ、模型评价分栏、知识和追问边界、数据处理说明 | 后置 D/F |
| P75 | [15-upload-error.png](../product/screens/15-upload-error.png) | 上传校验及确认已有 | 保留上传校验与输入确认回归；真实运行按输入授权核验 | v0.9、后置 F |
| P76 | [15b-upload-confirm.png](../product/screens/15b-upload-confirm.png) | 上传校验及确认已有 | 保留上传校验与输入确认回归；真实运行按输入授权核验 | v0.9、后置 F |
| P77 | [16-missing.png](../product/screens/16-missing.png) | 五项缺项状态已有 | 新解释/追问/摘要保持缺项，不补零、不借知识补造本图结果 | v0.9、v0.10、v0.11、v0.12、后置 F |
| P78 | [17-interp-failed.png](../product/screens/17-interp-failed.png) | 解释失败保留证据已有 | 新解释服务保持上游不重跑，知识失败局部降级 | v0.10、后置 F |
| P79 | [18-check-failed.png](../product/screens/18-check-failed.png) | 运行/版本检查失败已有 | 回归新解释失败或等待时成果保留；扩展语义核对与全量回归另排 | v0.10、后置 D/F |
| P80 | [19-vision-failed.png](../product/screens/19-vision-failed.png) | CV 失败及详情已有 | 定位模型/普通配置扩展后保持可恢复，错误脱敏 | v0.9、后置 E/F |
| P81 | [19b-vision-failed-detail.png](../product/screens/19b-vision-failed-detail.png) | CV 失败及详情已有 | 定位模型/普通配置扩展后保持可恢复，错误脱敏 | v0.9、后置 E/F |

## PRD 额外要求

81 张图没有覆盖完独立受邀账号、账号停用撤销、逐对象授权、并发保存/草稿冲突、迟到响应、重启恢复、权限变化后的引用可访问性。这些继续按 R01–R19 及现有 N01–N10 追溯，不能因为无图就删除。

旧 SSO/联合退出、合成演示开关与当前独立身份/真实处理链存在冲突；对应行保留决策状态。全量承诺须先明确这些差异的实现或接受方式，不能将其标为已完成。
