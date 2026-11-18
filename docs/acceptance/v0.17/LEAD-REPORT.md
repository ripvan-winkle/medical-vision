# v0.17 Lead 独立验收记录

2026-11-18。候选为 `/private/tmp/medical-vision-v17-candidate`，基线为 v0.16 发布提交 `de28ce2f74bb96c39d584df0b44f838b2cf0227e`。已校验 Dev 冻结清单中 30 个文件的 SHA-256，独立复验后全部吻合。开发自测、独立复验及本地步骤均对应这个候选。[冻结清单](source-sha256.json) · [Dev 自测](DEV-REPORT.md) · [本地验收](LOCAL-ACCEPTANCE.md)

**结论：v0.17 旧版续编与 C 阶段累积主链通过，可进入 Owner 本地验收。** 18 组均已核对。补验完成草稿处置、回执恢复、Check 状态、权限、迟到报告隔离、390px 导出和 macOS 系统打印取消。A04 的应用重验证通过，原生切标签触发仍缺证据。候选保留在本地，C 阶段待 Owner 签收。

## 18 组核对

| 组 | 本候选结果 | 证据边界 |
| --- | --- | --- |
| A01 入口和只读 | 通过。Dev 浏览器实际进入当前 Run 的旧版并取消。PostgreSQL 验证拒绝最新正式版和其他 Run。 | B 和无归属管理员实测历史无法读取，页面没有续编入口。 |
| A02 内容复制 | 通过。PostgreSQL 验证来源 v1 的正文、意见、理由、备注及摘要，Evidence 仍属同 Run，E3 为缺失。 | 逐字段对照由存档和报告支撑。新 Check 与旧 Check 分别保留。 |
| A03 已有草稿 | 通过。Ego Lite 实测返回已有稿，修改后取消离开，未同步备注仍在且持久稿完全相等。同步后取消替换也保留原稿，显式确认替换才推进草稿代次。 | 并发的陈旧替换 409 由隔离 PostgreSQL 回归核实。[草稿证据](lead-evidence/supplement/supplement-draft-create.json) |
| A04 恢复与身份 | 应用重验证通过，原生触发待验。保持实际 `/api/auth/me` 200，遮罩及 inert 生效，放行后未同步备注、来源、基准和持久稿保持。Dev 同候选完成刷新回读。 | 实际请求由注入焦点事件触发。Dev 两次原生探针未观测到可靠事件。本轮准备新原生操作时 Ego Lite 控制权为用户所有，自动化按硬停止处理。[重验证证据](lead-evidence/a04-revalidation.json) |
| A05 创建与同步防重 | 通过。桌面和 390px 的双击各只发一次创建请求。实际成功丢回执只查一次原键。发送前断开的浏览器用例读到 missing，确认后同键同请求体写入 200。 | 隔离 API 验证同键同内容、异意图 409 和仅一条成功回执。[浏览器重试](lead-evidence/supplement/supplement-draft-create.json) |
| A06 线性追加 | 通过。两种视口的合成 Run 均实现 v1 → v2 → 从 v1 续编 v3。v3 来源 v1、父版 v2、沿用原 Run 且仅一个初始 Check。 | PostgreSQL 对照确认 v1/v2 的既有报告不变，Lead 另打开 v3 选择固定 Check。 |
| A07 无差异和校验 | 通过。等同当前正式头提示无变化。v1 与 v2 不同时可续编。缺必填理由或错误证据基准不提交，实际 422 后当前输入和版本头保持。 | 必填字段组合由 API 覆盖。 |
| A08 保存竞争 | 通过。两个实际认证会话验证过期基准 409 并保留输入。明确采用最新基准后可继续追加，续编来源保持。 | 两个前端标签的所有竞争时序未逐一执行。 |
| A09 Run 与证据基准 | 通过。跨 Run 来源、非当前 Run、错误证据摘要均被拒绝。新建 Run 后旧续编稿仍可核对，旧基准不能提交。 | 使用陈旧摘要验证防护。 |
| A10 保存回执 | 通过。Ego Lite 实测真实 422、发送前断开、同键重发、实际 201 回执丢失和原键查回。输入留存，正式头只从 v4 推进到 v5，新版只有一个初始 Check。 | 422 通过对本机请求体注入无效值触发。隔离 API 还复核过期基准 409 的回执可读回。[保存证据](lead-evidence/supplement/supplement-formal-save.json) |
| A11 报告和 Check | 通过。v1/v2/v3 及各自 Check 绑定一致。历史和预览显示新增 Check 的等待及失败，较早已完成的 Check 保持可选，报告快照逐字相等。 | 浏览器状态来自隔离库注入的临时第 2 次 Check，验证后清理。生产领取和完成路径另在一次性 PostgreSQL 执行，失败为显式注入。[等待](lead-evidence/supplement/supplement-check-queued.json) · [失败](lead-evidence/supplement/supplement-check-failed.json) |
| A12 真实导出 | 通过。桌面 v3 第 1 次 Check 的 Chromium 和 macOS 系统打印面板分别取消，预览均保留。再通过浏览器 Save as PDF 实际保存，3 页均有正文，与同次 JSON 的六个绑定字段、续编来源、父版、五项结果、1,289 字备注及摘要引用一致。 | 实际保存使用浏览器的 Save as PDF 和系统保存面板。浏览器默认页眉和页脚随导出呈现。[实际 PDF](lead-evidence/supplement/medical-vision-v17-native.pdf) · [字段对照](lead-evidence/supplement/supplement-native-pdf.json) |
| A13 权限 | 通过。实际登录 A、B、无归属管理员并退出到匿名。仅 A 能查看固定报告，B 和管理员无法取历史、续编或导出。到期会话尝试导出得到 401、清空预览且无文件。 | 仅对当前 A 合成会话的数据库有效期做了到期注入。写入、查回和跨 Run ID 由 PostgreSQL 验证。[账号](lead-evidence/supplement/supplement-account.json) · [会话到期](lead-evidence/supplement/supplement-expired.json) |
| A14 迟到与范围 | 通过（报告）。真实报告 200 被暂挂后切版本、切同图另一 Run、切另一条记录、切换账号。释放旧响应时，请求已中止，当前视图/预览或所选 Check 保持，无旧报告显示。 | 浏览器覆盖报告响应。草稿/回执沿用独立回执及作用域证据，未逐对象重复挂起。[跨范围证据](lead-evidence/supplement/supplement-late-scope.json) |
| A15 双视口 | 通过。桌面与 390px 走完续编、同步、保存及历史路线。390px 真实下载 JSON 并生成 2 页浏览器 PDF，字段一致，报告不横向溢出，逐级返回成功。 | 真机、触摸和物理键盘专项未运行。[窄屏 JSON](lead-evidence/supplement/narrow-report.json) · [窄屏 PDF](lead-evidence/supplement/narrow-report.pdf) |
| A16 旧数据与启动 | 通过。015 新建库和隔离升级回归通过。真实 v0.16 建两 Run 后重复升级，五份旧报告快照保持相等。 | 生产环境停写和回退未执行。 |
| A17 A/B 累积主链 | 通过（本地合成）。同一 Run 实测五项知识入口、知识卡与解释原文、连续两轮追问、追问原文及摘要增删。第一轮引用 E1/K1，第二轮引用 E1。 | A/B 同候选回归 15＋28 项覆盖异常恢复、持久化和版本隔离。真实调用沿用历史验收。 |
| A18 C 累积主链 | 通过。Ego Lite 分场景覆盖最近研究、改名、跨页、归档/恢复、同图两 Run、旧版续编、版本和固定报告。独立回归 v0.15 7 项、v0.16 5 项、v0.17 5 项通过。 | 排序组合与计数由同候选数据库复核。C 阶段功能主链技术验收完成，Owner 签收状态单列。 |

浏览器探针首轮误把关闭后保留的不可见抽屉节点当作仍然打开。按可见状态等待后，知识与追问主链完成。固定报告的迟到响应验收也补上了等待 Check 列表实际加载的条件。上述探针调整未改动候选业务源码。

[同账号重验证](lead-evidence/a04-revalidation.json) · [A/B 浏览器回归](lead-evidence/abc-browser.json) · [固定报告预览](lead-evidence/live-report.json) · [迟到报告](lead-evidence/late-report.json) · [PDF 对照结果](lead-evidence/pdf-json.json) · [实际下载 JSON](dev-v3-report.json) · [三页 PDF](dev-v3-report.pdf)

独立检查为隔离 v0.17 5 项、v0.15 7 项、v0.16 5 项、A 阶段 15 项、B 阶段 28 项，共 60 项通过。Dev 同候选前端构建、lint、242 项前端测试和 Ruff 通过。现有 Starlette TestClient 弃用提示保留。历史真实模型使用证据见 [v0.10 真实调用覆盖](../v0.10/BAILIAN-COVERAGE-LEAD-REPORT.md)。

补验的早期探针曾因 Ant 按钮空格、历史页面控件选择器、已生成草稿的离开守卫和报告对话框拦截而提前结束。按实际页面状态修正后，相关功能均有成功证据。原生切标签保持未测。补验未修改业务源码或接入外部模型，隔离站仅推进窄屏合成 Run；临时 Check 已清理。

另有两项离线补验通过，覆盖 A05/A10/A11。前述 60 项与本轮新增两项分别统计。使用同一 30 文件冻结候选，业务源码的 SHA-256 再次吻合。[离线补验](lead-evidence/supplement/QA-SUPPLEMENT.md) · [输出](lead-evidence/supplement/offline-verification.log)
