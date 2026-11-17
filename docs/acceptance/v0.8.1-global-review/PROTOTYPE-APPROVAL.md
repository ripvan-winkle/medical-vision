# 81 张原型的 P0 审批范围

50 张含适用 P0 部分，31 张按批准范围排除。排除不计失败。原图中混有 P1/P2 的控件也不恢复。**当前 P10 确认前模型版本不符合；其他行保留累计结构核对结论，用户尚未逐项审批。** 不以 49/50 推算功能完成百分比。

[原批准目标](../../versions/v0.8.1/prototype-checklist.md) · [既有图册](../v0.8.1-owner-final/index.html) · [工程状态矩阵](../v0.8.1-e/MATRIX.md)

| ID | 原图 | P0 目标／排除依据 | 本次全局判断 | 对照 |
|---|---|---|---|---|
| P01 | 01-login.png | 保留当前独立账号左右登录页；账号、密码、登录、受邀设置入口；不改回SSO居中卡。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-owner-preflight/screens/P01-login-1440.png) |
| P02 | 01b-login-loading.png | 登录按钮显示进行中且防重复；不出现其他项目会话校验。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-owner-preflight/screens/P02-login-loading-390.png) |
| P03 | 01c-login-error.png | 错误在登录表单附近，输入可纠正、服务失败可重试，不显示敏感错误。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-owner-preflight/screens/P03-credentials-1440.png) |
| P04 | 01d-login-expired.png | 过期停止访问/写入并登录；同号校验后恢复合法上下文，异号清除；不承诺未同步草稿永久保留。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/screens/expired-390.png) |
| P05 | 01e-account-menu.png | 顶栏头像菜单保留本人身份、退出；管理员管理入口依角色；无切应用或联合退出。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-owner-preflight/stable/screens/P05-account-admin-390.png) |
| P06 | 01f-account-settings.png | 旧共用账户设置不实现；当前独立受邀/admin用户管理由新增项覆盖。 | 排除，不进入完成率 | — |
| P07 | 02-workspace.png | 主内容从上传区到五样例卡；来源/放大/选择分别可达；不加入最近研究(P1)。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/screens/workspace-1440-final.png) |
| P08 | 02b-sample-source.png | 每张可用样例卡提供来源入口，浮层显示本图来源/视位证据/处理及摘要；未知如实标注。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/final-lead-screens/source-1440.png) |
| P09 | 02c-sample-zoom.png | 卡片放大入口打开只读图片弹窗，关闭回原卡；不暂存、不创建记录、不启动Run。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-owner-preflight/stable/screens/P09-sample-5-390.png) |
| P10 | 03-confirm.png | 左完整影像、右来源/范围/模型/发送范围及确认操作；保留创建待分析记录后显式启动两步，不照搬演示开关。 | 退回 O081-02：模型版本缺失 | [实际代表图](../v0.8.1-c/screens/sample-confirm-1440-final.png) |
| P11 | 03b-confirm-checked.png | 未勾选或预览失败不能确认；勾选后可创建一条记录，重复提交幂等。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/screens/confirm-checked-390.png) |
| P12 | 03c-confirm-payload.png | 右侧展开数据去向说明，区分本步本地保存与后续解释；仅显示实际字段白名单/提供方配置，不展示凭据，不表示已授权外发。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/screens/confirm-1440.png) |
| P13 | 04-analyzing.png | 同一结果工作区上方紧凑状态条，左影像右五项占位，下方解释/核对等待；禁止提前显示成功结果。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/waiting-1440.png) |
| P14 | 04b-partial-vision-ready.png | CV/Evidence成功即右侧显示真实已得项；下方解释等待，检查未完成不得装饰为通过；不允许未就绪原稿进入复核。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/partial-390.png) |
| P15 | 05-result.png | 页头和紧凑限制/状态条下直接为左影像右五项；下方三个标签：解释、待核对、人工复核；历史/报告操作在工作区头部。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/shape-wide-1440.png) |
| P16 | 05b-overlay-all.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P17 | 05c-overlay-selected.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P18 | 05d-evaluation.png | 页头可查看来源/工程忠实性/医学评价的分开展示；无医学评价则写未验证，不合并成总体通过。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P18-evaluation-390.png) |
| P19 | 05e-tooltip.png | 影像工具靠查看区上沿；缩放、适应、复位含可理解名称/提示；全屏及全部区域仍排除。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/shape-tall-390.png) |
| P20 | 06-evidence.png | 右侧五项和解释引用可打开右侧只读Evidence抽屉，显示所选项原值/缺失、引用和模型；关闭回原操作位置。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-o081-01/owner-source-1440.png) |
| P21 | 06b-knowledge-drawer.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P22 | 06c-evidence-source.png | 抽屉内展开来源详情显示记录/Run、完整摘要、模型/预处理、快照时间等真实字段；没有区域/侧别即标未提供。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-o081-01/owner-source-390.png) |
| P23 | 06d-knowledge-empty.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P24 | 06e-knowledge-failed.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P25 | 07-checks.png | 下方待核对标签显示检查状态与逐项事项，数量只来自当前适用快照；未完成/失败不显示零问题通过。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/issues-1440.png) |
| P26 | 07b-checks-located.png | 点事项定位到对应发现的解释块，切换解释标签并突出该块，在块旁/下展示匹配依据；无合法引用禁定位，不实现句级编辑。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/issues-390.png) |
| P27 | 08-review.png | 复核在影像下方标签；桌面五行四态/理由，按发现展开人工正文；总体备注与同步/保存区在本工作区，影像不移到复核下方。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P27-review-1440.png) |
| P28 | 08b-review-doubt.png | 存疑/不同意的原因就近显示，原值与机器稿可对照；输入保留。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P28-reason-390.png) |
| P29 | 08c-compare.png | 按发现展示机器原稿与人工稿并排只读/可编辑对照，窄屏上下排列；不做句级差异高亮。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P29-compare-1440.png) |
| P30 | 08d-interp-editing.png | 编辑一项即标未保存人工草稿；机器原稿只读，标签切换不丢编辑。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P30-edit-390.png) |
| P31 | 08e-interp-edited.png | 页头正文身份与复核状态一致，区分未同步/已同步/未正式保存；同步成功不冒充版本保存。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P31-synced-1440.png) |
| P32 | 08f-checks-stale.png | 人工草稿变化后旧Check不适用于草稿；机器稿及历史Check保持各自身份，不显示草稿已检查。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P32-stale-check-390.png) |
| P33 | 08g-review-reason-error.png | 存疑/不同意原因缺失时就近报错并阻止正式保存，其他字段不清空。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/reason-error-390.png) |
| P34 | 08h-leave-unsaved.png | 离开/切历史遇草稿时给保存后继续、明确放弃、取消；保存失败留在原处，跨标签冲突不静默覆盖。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-owner-final/p34-forward-synced.png) |
| P35 | 09-chat-empty.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P36 | 09b-chat-round1.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P37 | 09c-chat-knowledge.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P38 | 09d-chat-summary.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P39 | 09e-persistent-ask.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P40 | 09f-persistent-answer.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P41 | 09g-chat-others.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P42 | 09h-summary-list.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P43 | 09i-chat-others-expanded.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P44 | 09j-chat-pending.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P45 | 09k-chat-send-failed.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P46 | 09l-chat-retry-ok.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P47 | 10-save-checking.png | 正式保存成功立即显示版本号/时间，版本Check单独显示检查中；不等待Check才报保存成功。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/version-queued-1440.png) |
| P48 | 10b-save-saved.png | Check完成区分有事项/无已定义冲突；失败亦保留正式版本，支持正确版本上的重试。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/version-retry-completed-390.png) |
| P49 | 11-export.png | 结果/历史顶部报告入口打开固定报告大弹窗，显式选版本Check；展示完整影像与来源；无栏目勾选和问答。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-d/screens/report-v1-1440.png) |
| P50 | 11b-history-menu.png | 结果区顶部历史入口下拉列本Run正式版本与时间；可进入完整分页列表；不显示多运行切换。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P50-history-menu-390.png) |
| P51 | 11c-history-banner.png | 选择旧版本后仍在影像+五项+下方正文结构中，顶部醒目标历史只读；返回最新才能修改，不重推理。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P51-history-readonly-390.png) |
| P52 | 11d-export-scrolled.png | 报告正文内部滚动、末端限制可读，导出操作保持可达；不恢复选中问答/栏目排除。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P52-long-report-bottom-1440.png) |
| P53 | 11e-export-draft.png | 有草稿时明确报告绑定所选已保存版本，不混入草稿或静默保存；无正式版则提示先保存。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P53-draft-guard-390.png) |
| P54 | 11f-rerun-modal.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P55 | 11g-run-b-analyzing.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P56 | 11h-run-b-result.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P57 | 11i-history-two-runs.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P58 | 11j-export-print.png | 同一固定报告打印含完整影像、追溯、五项/解释/意见/备注/Check与限制；长文不截断，无仅页眉页脚空页。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-owner-final/pdf-pages.png) |
| P59 | 11k-export-json.png | 报告中提供只读JSON查看与下载，保原值/空值、完整摘要与版本/Check绑定；不要求嵌入像素。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-owner-final/report-v3-check2.png) |
| P60 | 11l-export-failed.png | 下载/打印失败在报告内反馈并可重试，取消不改绑定、不报已保存；图片失败可见，不允许静默打印缺图的成功报告。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-e/supplement/P60-missing-image-390.png) |
| P61 | 12-records.png | 表格左侧影像缩略图，随后来源/运行状态/正式版本/更新时间/查看；保持分页；无筛选/重命名/归档。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/screens/records-1440.png) |
| P62 | 12a-records-after-archive.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P63 | 12b-records-archived.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P64 | 12c-records-filter.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P65 | 12d-records-empty.png | 无本人记录时清晰空态与回工作台入口，不展示未实现的筛选条件。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/screens/records-empty-390.png) |
| P66 | 12e-rename.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P67 | 12f-rename-error.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P68 | 12g-records-restored.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P69 | 12h-records-unarchived.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P70 | 12i-records-load-failed.png | 列表加载失败与空态分开，可重试；不把失败计为零条。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/screens/records-error-390.png) |
| P71 | 13-knowledge.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P72 | 13b-knowledge-history.png | 按现行PRD后置，不提供入口、不纳入本版完成率。 | 排除，不进入完成率 | — |
| P73 | 14-guide.png | 保留帮助入口的短指南：按实际选图→确认→运行→复核→保存→报告顺序；不恢复知识库菜单。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/screens/guide-1440.png) |
| P74 | 14b-guide-lower.png | 说明分数/检查/医学评价差异、发送范围与限制；不新增完整FAQ系统。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/screens/guide-data-390.png) |
| P75 | 15-upload-error.png | 上传区附近展示格式/大小/损坏拒绝与纠正入口；选有效图可继续，错误不启动Run。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/final-lead-screens/corrupt-390.png) |
| P76 | 15b-upload-confirm.png | 与样例同一确认组件和布局；标本人上传/未知视位/本地处理，不出现合成演示开关。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-c/screens/upload-confirm-1440-final.png) |
| P77 | 16-missing.png | 右侧固定五项中缺项留位并显示缺失；缺失原因有来源才展示，不补零、不输出区域或阴性结论。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/shape-wide-1440.png) |
| P78 | 17-interp-failed.png | 影像和已得五项保留；解释标签显示失败/重试，不能显示不存在的机器原稿；重试不重跑成功CV。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/error-detail-explanation-390.png) |
| P79 | 18-check-failed.png | 解释成功且Evidence合法时允许复核/保存；运行级Check失败与版本Check失败分别表达，失败Check不冒充通过。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/version-failed-1440.png) |
| P80 | 19-vision-failed.png | 原图保留，五项未产生则显示不可用；阶段错误与重试靠近右侧状态区，无伪造解释/原稿。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/error-detail-cv-1440.png) |
| P81 | 19b-vision-failed-detail.png | 错误区可展开阶段/脱敏错误码和恢复说明；不显示堆栈、路径、凭据或他人信息。 | 累计结构证据已复核；待用户审批 | [实际代表图](../v0.8.1-b/repair-screens/error-detail-cv-390.png) |
