# v0.13 Lead 验收记录

2026-11-18。**16/16 组本地技术验收通过，B 阶段本地主链收口。** 原生取消和另存由 Owner 操作并确认，Lead 独立核对原生实物及返回后的预览；区分操作人和验证方法。Owner 已授权本轮归档，Git 实际交付状态见任务记录。

候选 `/private/tmp/medical-vision-v13-candidate`，分支 `codex/v0.13-research-summary`，基线 `2b3abad22d11d09d7e7bf4e4f25a5859a5a7fec2`。冻结 16 组分母全部保留，[方案](../../versions/v0.13/development-handoff.md)、[29 个文件散列](source-sha256.json)、[Dev 自测](DEV-REPORT.md)按实际候选解读。

## 逐项结果

| 编号 | 结果和证据 |
| --- | --- |
| A01 | 通过。成功 E3/K3 混合回答加入、撤销、重加；重复登记同一来源返回同一身份，始终保持 E3 null。 [加入与刷新](lead-add-refresh.json) |
| A02 | 通过。追问保存原文及独立通用知识均能加入和撤销；正式版本保留准确 K2/K4 片段、出处、版次、许可；两种内容来源分开。[加入](lead-add-refresh.json)、[版本](lead-versions-mobile.json) |
| A03 | 通过。处理中、失败、无匹配和读取失败均不能加入；接口拒绝不可靠／伪造来源。知识读取失败显式重试，来源登记 503 后显式重试与撤销恢复正常。[失败矩阵](lead-failure-legacy.json)、[知识恢复](lead-b-stage-regression.json)、[来源重试](lead-source-retry-final.json) |
| A04 | 通过。移除知识后同步刷新，保留一条回答；随后加入 K2/K4，顺序和数量正确。[加入与刷新](lead-add-refresh.json)、[恢复](lead-recovery.json) |
| A05 | 通过。离开取消保留 3 条摘要；422 拒绝保留编辑；丢弃实际成功同步的回执后查询原操作恢复，无额外实际写入。[恢复](lead-recovery.json) |
| A06 | 通过。A 第二图从页面保存 v1，再于 390px 移除 K2、加入 E4 回答并保存 v2。两版各 3 条且组成不同，旧版只读，后续草稿与正式内容分开。[两版](lead-versions-mobile.json) |
| A07 | 通过。独立一次性 PostgreSQL 覆盖同键并发、陈旧基准冲突、版本／Check／回执原子回滚及同键恢复；页面重复确认及同步未多出 v3。[最终来源检查](lead-source-retry-final.json) |
| A08 | 通过。真实成功的来源响应延后至实际页面切图或切号后释放，旧控制器中止，摘要和新输入不串用。B 的 14 项逐项对应其自己的正式版本；旧正式正文 GET 延后至机器稿加载后释放，不覆盖输入或会话。[切图](lead-late-run.json)、[切号](lead-late-account.json)、[依据切换](lead-late-basis.json) |
| A09 | 通过。独立 PostgreSQL 全操作归属矩阵拒绝异号／错 Run 来源、草稿、变更、版本和报告；浏览器切号后的隔离见 A08。 |
| A10 | 通过。隔离接口实测资料目录变更、旧问答删除后已保存快照不变，旧展示散列被拒；已保存 K2/K4 内容固定，导出 E3 仍为空。 |
| A11 | 通过。固定 v2 预览打开后，同源真实 PUT 更新后续草稿，预览正文和再次下载的 JSON 都不变。[固定预览](lead-fixed-report.json) |
| A12 | 通过。实际下载两个正式版本各自选定 Check 的 JSON，与保存快照、状态、摘要及引用核对。v1 导出失败不下载，显式重试仍得同一 JSON。 [两版结果](lead-reports.json)、[PDF 展示字段](lead-pdf-verification-final.json) |
| A13 | 通过。两版 CDP PDF 各 4 页，89／92 展示字段一致；Owner 原生另存 v2 实物另有 4 页，Lead 全部逐页阅读，92 展示字段与同次 JSON 一致，无多余空白页、截断或重叠。[原生核验](lead-native-pdf-verification.json) |
| A14 | 通过。导出授权 503 与注入打印异常恢复通过。Owner 确认先取消、再原生另存并归还；Lead 独立核对返回后正文散列、v2／第 1 次 Check、导出按钮和再次下载 JSON 均未变化。[返回核验](lead-native-return.json) |
| A15 | 通过。桌面与 390px 完成摘要、同步、保存、历史、所选报告与 JSON。最终清单宽 276px、范围 57–333，报告正文 318px，无横向溢出；移除使用统一 Button。 [清单](mobile-summary-final.png)、[报告](mobile-report.png)、[边界](lead-mobile-final-bounds.json) |
| A16 | 通过。三入口保留输入、连续三轮与刷新恢复、正式版本／机器稿会话分离、旧 v0.11 回答、无摘要旧报告实际 JSON 导出，以及草稿／保存／历史主链。[累积回归](lead-b-stage-regression.json) |

## 检查与实物

Lead 独立常规后端 **145 通过、143 跳过**，本版一次性 PostgreSQL **7 通过**，Ruff 与后端 39 源文件 mypy 通过。跳过项需要其各自的专用环境，不能计为通过。Dev 另有 v0.12 专用 15 项通过。

导航提示修复后，Lead 前端全量 **228 通过**、lint／构建通过。最后仅将“移除摘要”换成统一 Button，Dev 定向 41 项、typecheck／lint 通过，Lead 复核真实窄屏按钮并重建，最终产物为 `index-DDtI2Hr6.js`、`index-BZEDlHMg.css`。保留原 TestClient 弃用与构建体积提示。未重复与改动无关的后端检查。

Lead 的新 [v1 JSON](lead-v1.json) 与 [v2 JSON](lead-v2.json)对应各自的 [v1 CDP PDF](lead-v1-cdp.pdf) 与 [v2 CDP PDF](lead-v2-cdp.pdf)。[复核脚本](verify-lead-pdfs.py)逐字段比较，说明已目视确认的 PDF 字体提取映射（NFKC、空白、⻚→页、⻓→长、⻅→见；completed 显示为“已完成”）。未修改业务数据。分页允许连续段落跨页，未发现裁切或重叠。

两份 PDF 生成于导航提示和统一按钮小修前。报告、打印 CSS、快照适配未改；SummaryList 的最后改动只影响有 onRemove 的编辑区，报告没有该动作。最终候选实际固定预览及同次 JSON 已再次核对，原实物的来源边界保留。Dev 最初的 8 页实物和原记录保留，不与 Lead 两份 4 页实物混写。

## 缺陷修复及未通过的测试尝试

独立验收发现，已同步草稿基于 v1、正式头为 v2 时，“保存后继续”无提示地停止。Dev 用相同数据库状态复现并补充具体原因，保留 CAS 保护。Lead 在实际页面核对提示→取消→明确选择最新基准→再次保存后导航成功。[修复证据](lead-navigation-repair.json)

早期程序化 POP 触发草稿保护，两次未导航，随后真实入口也暴露上述提示问题。修复过程的 HMR 使旧竞态过程失效，已废弃原结果并在冻结候选通过真实记录入口重跑。测试还纠正了“人工 v1／已保存版本 v1”文案、B 无草稿时应读取自身正式头而非零条、侧别回答应拒绝推断且可无引用等测试预期；保留在对应记录。窄屏首次截到侧栏边距过渡，初设宽度阈值忽略了卡片内边距；最终按真实视口边界和可读宽度复核，没有修改布局凑测试。

一次跨标签预览测试在身份重验证的暂时隐藏期读取 DOM，脚本中断，未计为通过。A11 采用同一预览中的真实草稿 API 更新；该跨标签脚本未验证原生取消；原生操作证据另见下方完成记录。真机与键盘专项沿用既有未测／暂停状态，v0.8.1 旧待签收项未被本版覆盖。

[本地启动及复现步骤](../../versions/v0.13/local-acceptance.md)。

## 原生打印完成记录

Owner 在 Ego Lite 空间 179 的 p2 按交接步骤操作，回复“已另存并归还”。原生操作由 Owner 完成，Lead 没有观察取消瞬间或代点原生控件。接回后，Lead 实测正文 SHA 与打印前相同，所选 Check 未变化，下载／打印按钮可用，再次实际下载 JSON 与同次 v2 JSON 逐字段完全一致。[打印前](lead-native-before.json)、[返回后](lead-native-return.json)、[返回后截图](native-return-preview.png)。

实际文件保存在下载目录，名称为 `Medical Vision.pdf`，没有使用预拟名称。Lead 按内容核验所有绑定和摘要后原样复制为 [原生 v2 PDF](lead-v2-native.pdf)，原下载文件保留未改。文件 SHA-256 为 `4f75a94dd2ba68e9a527b577dd2070cd66b8a1e717e02bf6cc30e369d935cac5`。

原生实物 4 页均渲染阅读，无额外空页、重叠或裁切。[第一页](native-page-1.png)、[第二页](native-page-2.png)、[第三页](native-page-3.png)、[末页](native-page-4.png)。92 个展示字段与对应 v2 JSON 一致，E3 仍为 null。原生打印开启了浏览器日期、标题、URL 和页码；复核逐页校验这两条附加文字，确认 URL 对应同一 Run／版本和页码后，才从正文拼接中排除。未忽略任何业务文字或更改 PDF。[结果](lead-native-pdf-verification.json)、[可复现脚本](verify-native-pdf.py)、[原生打印后再次下载的 JSON](lead-v2-after-native.json)。

Ego 专用窗口已完成验证并关闭。站点仍为 `http://127.0.0.1:15274`，API 18274，合成 PG 15602，账号和测试记录保留用于本地复现。运行状态以实际进程为准，分开启动命令见[本地步骤](../../versions/v0.13/local-acceptance.md)。

## 交付边界

本地合成研究功能通过，未新增真实 CV 或外部模型调用，普通应用／生产库未迁移。真机、键盘专项及既有 v0.8.1 待签收项按原记录保留。未将本地技术验收扩展为医学有效性或生产发布结论。

主目录 20 个并行生产包文件散列保持一致；账号和私有原始数据留在候选忽略目录，未写入代码。本轮仅归档独立候选中 v0.13 的实现和证据，主目录并行 WIP 保留。此前远端 main／dev 合并到 v0.12 的记录与本版未提交改动分开。[复盘](../../versions/v0.13-retrospective.md)
