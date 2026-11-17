# v0.10 通用知识 v2：Dev 离线交接

候选 `/private/tmp/medical-vision-v10-candidate`；仅实现和离线验证，未发起真实百炼、未运行真实 CV、未提交推送。v1 15568 台账只读观察：A01 为 `pending_review/200`，A04、A07 为 `pending_review/200`，A10 为 `invalid_response/200`；A13 无历史记录。原数据、原响应及已保存报告未改写或删除。A04/A07 正文存在将模型分数写成图像检出的问题，不能发布；A10 旧响应结构不通过。旧工厂已禁用，旧普通 GET 不再读取旧正文。旧记录可通过设置 `VISION_V10_LEAD_REVIEW=YES` 的 `lead_review_legacy_v1.py` 在 15568 只读查看。

## 新合约与发布边界

- v2 独立合约 `vision-v10-knowledge-only-v2` 及独立尝试表，不覆盖 v1。四个固定用例 A04/A07/A10/A13 均支持本地替身解析；真实操作工厂必须通过 `VISION_V10_KNOWLEDGE_CASE` 明确选定且只选定其中一项；启动缺参、未知或多选均拒绝。A01 永久禁止重发。
- 出站数据仅包含已核实固定 K 短句，实际编码请求独立对比冻结白名单；没有 E 分数、图像、账号、历史或用户文字。提示要求 JSON 中仅有 `knowledge_text` 和对应 K `references`，每句必须受短句支持，不讨论图像或模型结果。局部规则拒绝“模型检测到心影增大（E2）”“模型检测到积液（E3）”、本图判断、未发送编号等；规则不能判定所有语义，Lead 逐句核对仍是发布前提。
- 真实/替身返回通过结构后为 `pending_review`，普通 GET 只返回状态、不返回正文。格式或规则失败仅存脱敏分类、HTTP 状态和响应散列，不存原始响应。超时为 `unknown`，数据库提交唯一领取在先，重复、并发、超时或未知不自动再发。
- 独立 `vision_v10_knowledge_approved_v2` 固定审核快照；普通用户只能看到该表的正文和来源。`lead_review_knowledge_v2.py show CASE` 仅限本机受控审阅；Lead 逐句核对原文后，必须显式设置 `VISION_V10_LEAD_APPROVAL=YES`，以 `approve CASE --sha256 <show输出的正文散列> --note <材料核对说明>` 发布。散列不匹配、非待审或重复发布均拒绝；原待审记录不改写。
- A01 按 Lead 首笔记录与原响应文件 SHA-256 双校验、权限和正文引用校验后，只读映射已审核的通用知识句；原 E1 数值不从模型文本展示，而由目标 Run 的本地 Evidence 显示，页面固定提示未经校准、非概率、非诊断。15570 新库中 A01 已审核；Lead 随后独立完成 A13，以及 A04、A07、A10 的 v2 尝试与审核；只读状态核对显示四项各有一条尝试和审核快照。

## 验证与交付状态

- `scripts/acceptance/v10/run_bailian_offline.sh`：独立随机标记的 15566 测试库和 MockTransport，54 项通过。包含四项新合约编码与引用、旧缺陷措辞、未授权引用、跨账号、旧正文与待审正文不泄露、审核快照独立性、并发、超时及 429 不重发、单项配置、跨用例拒绝与保存态不重发。仅 Starlette/httpx 弃用提示。
- 全量前端 19 个文件 / 217 项通过；typecheck、构建、定向 ESLint、Ruff 和 `git diff --check` 通过。构建有现存 JS chunk >500 kB 提示。
- 实际浏览器仅连接 15571 假数据站和 MockTransport：A13 显式操作后显示待审核而不显示正文；在 15571 创建标注 `synthetic_mock` 的测试审核快照后，页面展示通用正文和 K5 原文，刷新仍恢复且不能重复发送。此模拟审核不是对真实材料的审批。
- `verify_knowledge_v2_readonly.py` 在禁止外部 HTTP 的 TestClient 中校验 A01 发布内容、当时 A13 未发送及普通 app 不能 POST（此检查发生在 Lead 执行 A13 之前），前后台账一致。

## Lead 后续操作准备（Dev 未执行真实请求）

新专用库为 `medicalvision-v10-knowledge-v2-pg` / 127.0.0.1:15570，账号文件在 `storage/v10-knowledge-v2/accounts.json`（0600）。准备脚本拒绝覆盖现存目录/容器。仅 Lead 在完成独立审查后，设置自己的 `VISION_V10_BAILIAN_BASE_URL`、`VISION_V10_BAILIAN_KEY_FILE` 与单个 `VISION_V10_KNOWLEDGE_CASE`，从候选运行 `scripts/acceptance/v10/start_knowledge_v2_operator.sh`；另在 `apps/web` 运行 `npx vite --config vite.v10-knowledge-v2-operator.config.ts`。启动仅监听 18246/15246，不主动发请求；所选 case 的合成账号需显式点击才会发起。端点与密钥不会被脚本覆盖。Lead 已独立完成 A04、A07、A10、A13 的 v2 尝试并建立审核快照；这些已登记用例均不得重发。

受控审核脚本使用相同专用库的 `VISION_DATABASE_URL` 与 `PYTHONPATH=apps/api/src`；先 `show <所选case>` 对照资料逐句审核、记录散列，再由 Lead 明确决定是否 `approve`。未通过则不发布；不自动重试。

Dev 未对真实服务调用，也未对未知状态做浏览器故障注入，也未单独做 v2 独立进程崩溃恢复实测；持久领取/重启拒绝重复的安全性质仍应由 Lead 独立复核。不要把替身通过视为真实模型正文或医学有效性通过。
