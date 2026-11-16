# v0.8 B 合成首批 · 验收记录

2026-11-16。**合成首批通过独立技术验收。** 同包最小打印样式修复通过实物核对。失败恢复批次、真机与自然指针／键盘全链、真实五样例和外部模型仍待对应阶段验证。按 EXP-003/004/005/006 绑定固定快照、实际产物与候选，保留原始失败记录。

## Lead 独立验收结论（2026-11-16）

- 已核对 `db921d7` 之后的候选差异。应用、部署和项目脚本里只有 `apps/web/src/report/print.css` 变动，修复限制在打印媒体的末卡与末段下边距。15149 实际 JS/CSS 和工作树散列与 Dev 回交一致。已复跑前端 158 项、类型检查及 Lint，全部通过。
- 只读复核 15449 的 2 个输入、2 条记录、2 个成功 Run 和 2 个保存版本。两 Run 的五阶段均成功，实存修后 JSON 的 Revision、两个摘要和完成 Check 与数据库一致。浏览器侧上传、草稿同步及刷新、历史往返使用本包 Dev 实际证据。
- 原始短版为 3 页，独立复核修后 2 页 A4，正文行数为 `25 / 23`，空白尾页消失。长版仍 6 页 A4，160 段完整有序，每页有正文。去除浏览器页眉页脚后，短版保留的 2 页和长版的全部 6 页正文渲染均与修前像素一致。版本、Check、分数、来源和正文与各自同次 JSON 相符，两份修后 JSON 与修前逐字节一致。取消打印后的固定预览保持引用 Dev 修后原生操作回执。
- 当前构建及本包服务留存供后续复验。该结论覆盖合成首批的实际页面、服务和输出文件，G2 整体仍需后续失败恢复及按授权执行真实矩阵。

### 合成首批复盘与归档

- EXP-003/004。PDF 和 JSON 从同一保存版本及 Check 取证。短报告尾页只有浏览器页眉页脚，检查正文才能识别。后续打印回归保留同一短报告、长中文、浏览器页眉页脚开启和各自实际 JSON，分别核对每页正文与绑定。
- EXP-004/006。隔离窗口焦点竞争时，先核对页面可见、会话稳定、图片解码和按钮启用，再通过原页面控件激活表单，核对真实 HTTP 和落库。此取证覆盖业务路径。自然指针、键盘全链和真机保持待验。
- EXP-005/010。本次归档只包含打印 CSS、本报告、专项产物校验脚本及 v0.8 规划。临时环境脚本、实际 PDF/JSON、数据库和凭据留在本机。后续失败恢复使用本报告矩阵，在隔离库按相同候选核对可见反馈、数据恢复与防重，保留首批实物和原报告记录。

## Dev 同包回修：短报告空白末页（当前候选）

Lead 留存的同一 B 记录 v1 PDF 第 2 页末行报告文字下边界为 778.6 pt；第三页只有浏览器页眉页脚。打印媒体的实际计算样式显示最后 `.surface-card` 下外边距 `18.8976px`（5 mm），最后段落下边距 `14px`，其内容区还有 `3.77953px` 下内边距。为排查而在同一已打开 v1 上临时注入样式并用 CDP 导出：基线为 `25/23/0` 正文块；仅将末卡下外边距设零、仅将末段下边距设零、两者同时设零，三种情况均为 `25/23`。对比支持尾随空白参与溢出产生末页的定位；诊断 PDF 在 `storage/local/v08-b/evidence/diagnostic-{baseline,card,paragraph,tail}.pdf`，不是最终原生另存证据。

最小修复只在打印媒体下移除报告**最后一张卡片**的下外边距和其中**最后一段**的下边距，其他卡片间距、报告专用命名 A4/14 mm、页眉页脚、权限与固定快照实现均未改。新构建从同一 `db921d7` 加上 `apps/web/src/report/print.css` 工作树改动生成：该文件 SHA-256 `4cbf816e399e88c0212df28306dc1aa20955c8373ba5b94a361a4c893689c898`；JS `index-7yG7FYcj.js` `e6508eec3c2bb936f84f2c4d11a9e0e85ffd9041b9a9b74ab9e5a15cab1aaf90`，CSS `index-4mdcQX-A.css` `26e2ce8969409e39eb0fda9aaaab6de4ba5c43c6f051072e71043be1bc72dcbb`。15149 实际 HTTP 资源散列一致。修前入口保留为 `storage/local/v08-b/evidence/pre-fix-index.html`，原资源、PDF 和 JSON 均未覆盖；当前 B 静态入口使用修复构建。

同一 B 账号、记录、已完成 Check、真实 API 与浏览器页面按钮，下载 JSON 并调用 Ego Lite 原生打印，`Save as PDF`、全部页面、默认边距、每张 1 页、**页眉页脚开启**：

| 快照 | 修后同次 JSON SHA-256 | 修后实际 PDF SHA-256 | A4 / 页面正文块 |
| --- | --- | --- | --- |
| v1 短版，Check `22be7f90-6e64-4f4a-9bef-df90cecf3edb` | `7269eb4eb7141b3f761e2a70ee206758fe86abc6bf7d721c3619ce5c684a9a7c` | `330e29bc89429c30abedb71f511e62b2a405cd07580519d62ab6a53ac539a940` | 2 页 / 25、23 |
| v2 长版，Check `6f8fd239-bee7-4664-84aa-1b6dd64c7cfa` | `795acdacc2a685d14d619631c91edd6b50886ce725e5165e375bddca81a2bfc1` | `fc4e560111dd05d1673eb8c8946c589f970b1727389fc16aaa468542c6741dbf` | 6 页 / 25、29、46、46、46、15 |

文件依次在 `storage/local/v08-b/evidence/v1-short-fixed.json`、`v1-short-fixed.pdf`、`v2-long-fixed.json`、`v2-long-fixed.pdf`；`v1-short-fixed-pages.png`、`v2-long-fixed-pages.png` 为逐页渲染合图。检查了所有页合图，正文可读、未见空白或明显裁切／重叠。两份修后 JSON 与各自修前 JSON 完全相同；将 PDF 与同次 JSON 对照了绑定、来源、原始和人工正文、五项值及 E3 缺失、意见、时间、Check、备注和限制；长版 160 个段落标记完整有序。`python3 docs/acceptance/v0.8-b/verify-fixed-pdf.py` 可复验：其排除上下 40 pt 页眉页脚来识别正文，是针对本次 Chrome A4 工件的检查，不是所有页型的通用算法，也不把特定页数作为产品规则。

重新从 v2 固定报告打开原生预览后取消，页面仍显示 v2、原 Check `6f8fd239-bee7-4664-84aa-1b6dd64c7cfa` 和打印按钮。页面控制通过已获批的 DOM 按钮激活，打印及保存面板通过原生 UI 操作；不声称自然指针／键盘全链验收。`npm run typecheck`、`npm run lint`、报告及帮助测试 16 项通过。Ego task space 37 已保留 v2 报告页、B 服务和专用库留给 Lead；未操作 CTMS、其他用户页面或真实数据，未运行真实模型，未暂存、提交、推送或进入下一批。

## Dev 续测：两种输入、复核与 JSON（2026-11-16）

Lead 已解除上文确认阻塞。沿用空间 37，仅认领并操作 B origin 的 `p1`；基线仍 `db921d7`。本轮在页面可见、会话非 inert 且控件可用后，用页面 DOM 激活按钮／复选框、表单 `requestSubmit` 和标准文件选择调用，均触发真实前端、HTTP 和数据库；**这是程序化页面激活，不能作为自然指针或键盘验收**。

| 路径 | 实际结果 |
| --- | --- |
| PNG | Lead 已确认的记录 `502794ca-57bc-4547-b4e1-cff54240fe61` 由页面启动 Run `8550baba-c161-45ee-a7a6-3c3ecfa60019`；页面和数据库均显示五阶段成功、Evidence 为合成替身。 |
| JPEG | 页面选择 `synthetic.jpg`、提交上传、确认并创建记录 `bfc6faf0-d9ef-4279-ad82-2fe5f83fb1e2`；页面启动 Run `c8391d43-63b6-4f65-89e3-41b9fc5bd14b`，结果页及数据库显示五阶段成功、合成 Evidence；从记录页重新打开可见「查看研究运行」。 |
| 人工复核 | PNG Run 五项各选择“认可”、保存短中文备注，页面同步草稿；刷新后重新打开人工复核，备注和“草稿已同步”恢复。连续保存人工 v1 和 v2：v2 的总体备注为 160 个有序中文段落。页面随后提示版本工程检查完成。此过程为合成流程验证，不代表医学认可。 |
| 历史与报告 | 历史列表显示 v1/v2；v2 只读页保留五项、E3 缺失、来源和长备注。分别明确选择各版本第 1 次已完成检查并打开固定报告；v1 报告返回历史版本已实际验证。 |
| 下载 JSON | v1 短版 `storage/local/v08-b/evidence/v1-short.json` SHA-256 `7269eb4eb7141b3f761e2a70ee206758fe86abc6bf7d721c3619ce5c684a9a7c`；v2 长版 `storage/local/v08-b/evidence/v2-long.json` SHA-256 `795acdacc2a685d14d619631c91edd6b50886ce725e5165e375bddca81a2bfc1`。两份均由当前页面按钮和浏览器下载事件取得；核对同一记录／Run、不同正式版本及各自所选 Check、原值 `[0.123456789, 0.234567891, null, 0.456789123, 0.567891234]`、合成来源、三条限制；v2 的 160 个段落标记完整有序。 |

只读数据库复核：2 输入、2 记录、2 Run、2 正式版本、2 Check；两 Run 各 prepare/cv/evidence/explanation/check 均为 `succeeded`。结果分别绑定上述记录；没有真实数据或外发请求。运行时仍使用 B 专用 API 18249、数据库 15449 和 Web 15149；先前的 Origin 测试代理限制不变。

**Dev 回交时待补**：本包 PDF、打印取消和短／长分页。Chrome 当前打开用户已有页面，未转移 Ego 会话或凭据。Ego 空间 37 专用页与隔离服务留给 Lead。后续失败恢复矩阵尚未执行。当前 PDF 结果见下文 Lead 核对。

## 当前候选与隔离环境

HEAD `db921d703ed9e53f276c7b61813056d3d0f98c4a`；`git diff b5d7719 -- apps/api apps/web` 为空。Node 构建的 JS `index-JKkmENBM.js` SHA-256 `e6508eec3c2bb936f84f2c4d11a9e0e85ffd9041b9a9b74ab9e5a15cab1aaf90`，CSS `index-PcdJ9UuN.css` `e7902256ccb3a7484b0b136007ea56752b6a577650e9e5cd345ec143a393791c`。

全新 `medicalvision-v08-b-pg` 和 `medicalvision-v08-b-pg-data` 使用本机 PostgreSQL 15449，已应用迁移 1–6。API 18249，隔离静态 Web 和测试代理 15149。两条 `/api/ready` 均为 ready。`proxy.mjs` 将 15149 来源映射到 API 硬编码的 15173 开发来源，验证范围为本机测试。数据库与凭据均为新建，本包未连接或迁移 15432、15437 或 A 库。本包密码保存在 0600 的忽略目录。`env.sh` 指向本包库和图片目录，样例清单禁用，输入散列白名单只含本包合成图。API 未配置外部模型。直接使用现有锁定 API 环境 `storage/envs/api`，Web 从当前源码重新构建。`bootstrap.py`、`env.sh`、`proxy.mjs` 为本机复验辅助，留在当前工作区。

合成文件：`storage/local/v08-b/fixtures/synthetic.png` SHA-256 `d9ebc3a24c8db14b3b52928e9caeb1064342ac2f66ddcd4a352e06d8f9982dfe`；`synthetic.jpg` SHA-256 `38799b4664ef6aaa4e951ee14e3987788989bba9d694223c9ca0472e7b8df5ca`。这两图只是合成纯色体模；只使用文件散列进入项目内测试替身路径。

## 首轮观察与阻塞（历史）

- **通过**：新库、独立服务启动就绪；Ego Lite 独立 task space 37 用本包新账号登录。通过页面文件选择 PNG，浏览器动作实际提交并进入 `/confirm/...`；确认页显示上传来源、128×96、视位未知及本步不运行模型。脱敏页面快照：`storage/local/v08-b/evidence/confirm-page.txt`。
- **阻塞 / 待确认**：多次通过 Ego 页面点击「查看并确认」及确认勾选时，工具触发「正在验证会话」并未可靠完成原点击；使用原生无障碍点击后 PNG 的上传动作成功进入确认页。尝试点击确认勾选时，原生工具反馈 `cannotClickOffscreenElement`；Ego Lite 同一窗口的无障碍树还包含另一正在使用的 CTMS 页面，屏幕前台是该其他页面。仅据此不能判断是产品缺陷还是工具窗口/焦点问题，不能以程序化数据库写入替代浏览器主链。按角色流程，同一目标反复失败后停止，保留现场交 Lead 复核，不改业务代码。
- **核对**：当前 B 库用户 1、输入 1、记录 0、Run 0、正式版本 0。因此 PNG 尚未创建记录或启动运行，JPEG 尚未从浏览器上传；五阶段、人工复核、草稿刷新、v1/v2、Check、历史、报告、返回、取消、JSON/PDF 及长短中文均为**待验**。没有本包 JSON/PDF 实物，不沿用 v0.7 文件充当 B 证据。

当时保留专用页面、库、API 和 Web，空间 37 的 `p1` 停在确认页。`storage/local/v08-b/` 保存本包凭据、夹具、图片和构建。以下在保有本机辅助脚本和 B 专用环境时使用。

```bash
# 若已停止，先仅启动 B 容器，再分别在项目根目录的终端启动：
docker start medicalvision-v08-b-pg
source docs/acceptance/v0.8-b/env.sh
storage/envs/api/bin/python -m uvicorn medical_vision_api.main:create_app --factory --host 127.0.0.1 --port 18249
# 另一个终端
node docs/acceptance/v0.8-b/proxy.mjs
```

本次没有执行停止与重启验收；现场保留不等于服务的停止验证。

## 真实资源和授权边界（只读盘点）

依 [A 资源核验](../v0.8-a/REPORT.md#资源盘点仅只读未用于本包推理) 和 [样例登记](../../versions/v0.2-samples.md)，五张样例的本机清单、散列及 NIH 来源有历史记录；当地研究使用、来源链与去标识检查均有记载，不能把人工初查当作完全去标识，也不自动授予公网展示。本轮未读取图像像素、载入样例或使用其推理。v0.15 `five_label_cnn_v2` 权重及 manifest 身份见 A 报告，仅历史核验，本包未加载或核验可运行性。Qwen 历史授权与额度不自动继承；v0.3 方案拟发送五项标签、原始值／缺失及引用，原图、身份、原文件名、路径和散列留本机。本批没有新一轮适用授权和请求上限，未读取密钥或调用；真实样例/CV/Qwen 的用途、发送字段、额度及失败处理留 G2 待决。

## 失败与恢复后续执行矩阵

| 情景 | 拟执行和需保留证据 |
| --- | --- |
| 非法格式 / 坏文件 | 页面拒绝及错误文案；确认无新记录、Run，恢复选择有效合成图 |
| 阶段失败 / 显式重试 | 注入对应本地测试阶段失败，记录失败阶段、成功上游 Evidence、显式重试入口与新 Attempt；核对不生成重复 Run |
| 重启读回 | 确保完成或中断状态落库，分别停止并重启 B API/DB，原账号回看记录及上游数据 |
| 双标签草稿冲突 | 同账号两标签从相同基线编辑，确认冲突反馈、输入保留与恢复，不覆盖对方数据 |
| 保存结果未知 / 查询原键 | 丢失响应后以同一操作键查询；保留请求和回执状态，核对不重复创建正式版本 |
| Check 与固定报告 | 旧/新 Check 变化后按明确选择绑定版本及原值；失败时保留可见错误、旧预览不误称成功 |
| 下载/打印失败与恢复 | 授权失效、网络或浏览器取消分别观察反馈和可恢复入口；有实际 JSON/PDF 后检查每页报告正文，排除只有浏览器页眉页脚的空页 |

未运行真实数据、CV、Qwen 或外发。工作台 Enter 与断网专项范围沿用原约定。

## Lead 解除首批确认阻塞（2026-11-16）

同一 `db921d7`、Ego Lite 空间 37 的 B 专用页和真实 API。读取原确认页面后，校验图片已解码、页面可见且会话区未处于 `inert`。确认框起初未勾选，提交按钮禁用。只在该页面使用 DOM 激活正常确认框，等待按钮启用，再调用原表单的 `requestSubmit()`。浏览器正常进入 `/records/...`，只读查询 15449 证实原 PNG 输入创建了恰好一条记录，计数为 1 输入、1 记录、0 Run。未重复上传，未直接写库或替换请求。证据 `storage/local/v08-b/evidence/lead-confirm.json`。

当窗口焦点竞争影响指针操作时，以上证据可继续核对真实浏览器页面与 API 主链。它覆盖程序化激活的真实 React 表单。原生指针和键盘仍按各自实际证据记录，未据此定位应用缺陷。B 专用记录标签已保留，原 CTMS 页与原 Chrome 会话未操作。首批继续由 Dev 从已创建的 PNG 记录开始，JPEG、运行、人工复核、正式版、报告及 PDF/JSON 仍待验。

## Lead 原生打印复核（2026-11-16）

**v0.8 B 首批因短报告空白尾页暂缓签收。** 在 `db921d7` 同一隔离服务、Ego Lite 空间 37 使用原 B 专用会话。在页面按钮触发原生打印后，仅操作该报告的打印和系统保存面板，选择「Save as PDF」，没有发送实体打印。现有 Chrome 和其他标签留存，未复制会话或凭据。

- **取消通过。** v2 已选第 1 次完成 Check，打开原生预览后点击 Cancel，页面仍为同一 v2 固定报告与同一 Check，打印入口恢复。
- **真实 v1 短 PDF 复现缺陷。** 输出 3 页 A4，排除浏览器页眉页脚后的正文行数为 `25 / 23 / 0`。第 3 页只有浏览器日期、标题、URL 和页码。第 2 页末行底界约 778.6 pt，供回修排查末块碎片、内外边距和剩余打印空间。
- **真实 v2 长 PDF 通过。** 输出 6 页 A4，6 页都有正文，160 个中文段落标记完整、有序。逐页查看未发现空白页、裁切或重叠。
- 两份实际 PDF 与各自下载 JSON 的版本、Check 标识及已完成状态、五项原值与 E3 缺失、来源、机器及人工正文、意见、备注、时间和限制相符。JS/CSS 沿用已冻结构建。具体文件为 `storage/local/v08-b/evidence/v1-short.pdf`、`v2-long.pdf` 和同名 JSON。逐页合图及 `lead-pdf-evidence.json` 留在同一目录。PDF SHA-256 分别为 `79a179d8afb00164c93f8d21a09c3dae767309de2a82353e2f56d1e3d020a162` 和 `8b65c0bd6faedc68d75e657a6d4ee7abc1197ee9be9d72a12f313ed4172d5923`。

回修使用同一个 v1 已完成 Check 与同一个 v2 长报告。保留正常打印入口、报告专用纸型和原有授权，每一页须含可读的报告正文。修后再次实际另存并与原 JSON、修后同次 JSON 对照。v0.7 的排版修复已在该基线生效，额外尾页仍在此 B 短样例复现，不能由之前的不同短样例替代。本轮未修改业务代码，原生点按与键盘全链、后续失败恢复及真实数据仍按原边界。

## 合成失败与恢复续测（2026-11-16，部分完成）

候选 HEAD `3f1b92e12dbd973f45e59a50b54dfef9950ad0b5`；保留首批 B 的 15449 / 18249 / 15149、记录及 PDF/JSON。另建专用 `medicalvision-v08-br-pg`、卷 `medicalvision-v08-br-pg-data`、本机 15450，空库迁移 1–6；API 18250，普通测试代理 15150，回执与导出故障代理 15151。Ego 专用空间 39 使用独立随机账号。仅该全新库的合成数据、白名单图片和本地替身；测试代理作 Origin 映射，仅限隔离本机，不等于生产安全结论。程序化 DOM 激活经可见、非 inert 和可用控件检查，不等于自然指针／键盘验收。

| 项目 | 实际结果及边界 |
| --- | --- |
| 非法 / 坏文件 | 浏览器选择 `bad.txt` 和伪造 `bad.png` 并提交，均显示“图片损坏或超过像素限制”；创建有效对象前输入、记录、Run 均为 0。随后页面成功选择并确认有效 PNG。`bad.txt` 的通用损坏提示并非单独格式提示。 |
| 阶段失败与显式重试 | 专用 `harness_app.py` 的 `fail-explanation` 标志仅在隔离装配对解释阶段注入 `synthetic_test_failure`；页面显示失败及“已完成的证据会保留”。移除标志后从页面点击“重试未完成阶段”，同一 Run `7ac4cc83-c50e-4b26-a0a6-123622432bdc` 成功；重复 POST 启动返回同一 Run，库中该记录 Run 计数 1。失败前后 Evidence JSON 一致；库中 prepare/CV/Evidence/check 各成功一次，explanation 失败一次、成功一次。文件 `storage/local/v08-br/evidence/failed-before.json`、`retry-after.json`。 |
| API/PG 中断和重启 | 用另一个合成 JPEG 对象及 `hold-explanation` 标志暂停专用进程，证实 Run running 且 Evidence 已保存；仅杀死本包 18250 API，停止并重启本包 15450 PostgreSQL，再启动 API。先前完成的 Run 仍 succeeded，暂停 Run `b9a3be0c-a539-4bc5-8b96-f32a2be0f6e6` 变为 interrupted，Evidence 前后一致；两次 GET 真实 HTTP 200。文件 `interrupted-before.json`、`after-restart.json`。未把 interrupted 说成已重试成功。 |
| 双标签冲突与恢复 | 同账号 p1/p2：甲输入未同步文本，乙从原基线同步不同文本；甲页面显示“草稿或基准已变化；本标签输入仍保留”，显示服务端乙文本，甲输入仍在。点击“基于最新草稿继续编辑”后甲文本不丢失，再同步成功。乙原先已成功同步，之后无本地未同步修改，重新聚焦后可见甲的新服务端文本；未声称双向未同步冲突已独立验证。 |
| 保存响应未知 / 查原键 | 专用 15151 代理仅对指定 Run 的一次版本 POST 真实接收 API 的 201 回执后销毁浏览器连接；页面显示“保存结果未知，请先查询原保存结果”，未丢输入。代理留档 `dropped-save-receipt.json`：操作键 `f9291d6c-5290-4415-9956-40854caac3b8`、201、created v1。查询原保存结果后页面显示“人工 v1 已保存”；库中查询前后该 Run 都只有一个正式版本，对应 operation 记录 HTTP 201。后续有意另建 v2 用于 Check 测试，不是该查询产生的重复版本。 |
| 旧／新 Check 和导出 | 同一合成 v2 的 Check 1 使用隔离 harness 的 `fail-check` 注入失败，页面显示版本已保存但检查失败，并显式重试；移除标志后 Check 2 完成，真实 POST 202，库中保留尝试 1 failed `98d046dc-b552-4df7-9078-51b2442413ec` 与尝试 2 completed `b717b768-b3e3-4b31-8c04-17a7c462d33c`。Check 2 完成后，已打开的 Check 1 固定报告仍显示尝试 1 失败；在专用代理上对该版本的 `/access` 暂时返回 503，页面显示“下载未完成，请检查访问权限后重试”且固定预览仍在；移除标志后实际下载 `check-old.json`，其 Check ID/status 为旧尝试/failed。切到新尝试后，真实 API 日志显示新 snapshot 和 access 均 200；Ego 在下载过程中报告浏览器权限或设备选择提示，移交用户控制，**新 Check 的实际 JSON 文件尚未取得**。独立 HTTP 只读查询两种 snapshot 均 200、各自状态正确，留 `api-old-snapshot.json`、`api-new-snapshot.json`；不得把 API 响应冒充新 JSON 下载证据。 |

### 控制、待办与清理

`harness_app.py` SHA-256 `f33a653d39397276df88c354ea4659dc84513b0f9f9f1546b6cf6ad0fcf65b34`；一次性故障 `loss-proxy.mjs` SHA-256 `98900e69590a973851a20fe57703b62aae315bf49a9d5bc9ea6ea1d75ff357ca`，位于忽略目录。失败／暂停／丢回执／导出标志已移至 `storage/local/v08-br/evidence/*-used`，无激活故障标志；日志与合成数据留原地。`check-old.json` SHA-256 `bc237915304ad6d403f5586f25aa4c14e1122ae04063b8342d31f577d7627449`。故障只针对专用进程和指定合成 Run／版本，未更改业务源码。

当前 Ego space 39 因浏览器权限或设备选择提示交还用户；保持当前界面与环境，不自行接受权限，不重试或接管。**待用户在该专用空间处理提示并确认后**，按 ego-browser 技能用 `takeOverTaskSpace(39)` 恢复，核实页面状态，再实际下载新 Check JSON、比较两次固定导出及恢复。该阻断已回交 Lead；用户确认前不能声称该项完整通过。结束独立复核后，退出本包 API 18250、代理 15150/15151，再 `docker stop medicalvision-v08-br-pg`；保留专用库、测试标志证据及快照，不删除卷，不停止 B 首批服务。当前仅实测 503 导出恢复到旧 JSON，打印失败和真实鉴权撤销未验。

续测使用合成输入、本地模型替身及隔离合成库，无外发。工作台 Enter 专项已移除，断网恢复暂缓。

### 用户处理提示后的复核

用户回复已处理后，恢复 space 39 的 p3。页面实际显示尝试 2 已完成、固定报告绑定 `b717b768-b3e3-4b31-8c04-17a7c462d33c`，所以新检查已显式切换；再次通过页面下载按钮触发 `/access` 200，但等待下载事件超时。Ego Lite 地址栏可见 **Download blocked**，本次并未生成新 JSON。未调整浏览器权限或尝试绕过限制；已请用户确认是否允许该本地测试页下载。旧 Check JSON 和两次后端只读快照仍保留，真实新 JSON 下载比较待这一决定之后。

用户随后选择允许本地下载。浏览器拦截窗口显示针对 `http://127.0.0.1:15151` 的“Always allow ... multiple files”和 Done；尝试选择时窗口焦点变化、控件失效，未观察到设置成功。已请用户在该本地测试页自行选择并确认，未擅自更改其他站点设置，下载仍待复验。

### 用户允许本地下载后的最终复验

用户明确选择允许 `127.0.0.1:15151` 的本地测试下载，并确认处理后，恢复专用空间 39：页面显示同一正式 v2 的检查尝试 2 已完成，重新点击“下载 JSON”后实际浏览器下载事件成功，保存 `storage/local/v08-br/evidence/check-new.json`，SHA-256 `c5ecbdf4d1c33e14dcee51b855f2f7f47c77402a9adf9197b09986635f4f5364`。用户允许仅涉及该本地站点下载，不表示扩大其他权限。

与之前页面实际下载的 `check-old.json` 对照：两文件的记录、Run、正式版本、正文及来源摘要、来源、五项内容和原始数值、备注、限制一致；旧文件绑定 Check 1 / failed，新文件绑定 Check 2 / completed，E3 均为 null。此前 503 反馈保留原预览，移除受控故障后两个选择均取得了各自真实 JSON。空间 39 的四个专用页保留；故障标志保持关闭，隔离服务和数据库继续保留供 Lead 独立复核。**本批 Dev 验证完成，待 Lead 独立验收；不代表 G2 整体通过。**

### Lead 独立复核

按 EXP-003/004/006/009/010，在候选 `3f1b92e` 独立核对落盘证据。两份浏览器下载的 SHA-256 与记录一致，各自绑定与对应后端快照完整相等。同一 v2 的五项、正文、备注、来源和限制一致，E3 均为 null。Check 1 保持 failed，Check 2 保持 completed。另核对丢回执的 HTTP 201 与 v1 创建结果、同一 Run 从 failed 到 succeeded，以及 API/PG 重启前后完成和中断 Run 的标识及 Evidence 一致。

已验收上述合成路径与 503 后恢复下载。坏文件、双标签冲突和页面提示沿用 Dev 浏览器现场证据。真实鉴权撤销后的导出、打印失败、基础键盘操作及真实资源矩阵仍待对应验收，G2 保持开放。已停止本次 15150/15151 代理、18250 API 和 15450 PostgreSQL 容器，保留卷与取证文件。

### 合成失败恢复复盘

- 丢回执和阶段失败都要保留故障前后的证据。原操作键配合同一次创建的 201 回执能区分找回既有 v1 与误建新版本。重启后的 Run 标识和 Evidence 用于核对数据库恢复结果。
- 下载授权 200 只证明后端允许当前选择。两次真实下载、文件散列和各自后端快照才能验证用户带走的是所选 Check。浏览器拦截时保留现场并交由用户处理该测试站点设置。
- 将合成故障放在独立数据库和代理，首批 PDF 与浏览器现场仍可复查。真实鉴权、打印失败和模型资源门各留独立证据，延期的断网专项和已移除的工作台 Enter 不计本批阻断。

## v0.8 当前候选：真实本机 CV 七格与外发阻断（2026-11-16）

Owner 暂停全部键盘专项；本批不做键盘、真机或断网专项。依据 EXP-002/004/006/007/008，在独立库及私有文件根执行真实本机 CV；解释服务外发尚未获平台审批，**不代表 G2 完成**。执行开始时 HEAD `9a51af6` 加既有 C 回修三文件，Lead 随后将同一修复提交为 `9d4a433187fc3a436588d1a597e4aead8cf00b73`；检查时 apps 工作区相对该 HEAD 无差异。新构建 JS `index-BZeBN0th.js` SHA-256 `7b20d863b4027a0bd70ede76b86de99de057a9c66ed7dcc6dc6d8d9c2d42c01e`；CSS `index-4mdcQX-A.css` `26e2ce8969409e39eb0fda9aaaab6de4ba5c43c6f051072e71043be1bc72dcbb`。

- 本次新建 `medicalvision-v08-real-pg` / `medicalvision-v08-real-data`，独立 PostgreSQL `127.0.0.1:15455`、API `18255`、本机隔离 Web/代理 `15155`、私有根 `storage/local/v08-real/images`，新建专用账号，源库迁移版本 1–6。代理将独立 `.localhost` 来源映射为 API 本地可信来源，仅为测试装配。未使用 A/B/C/D 库或端口。
- 五张获准私有样例、清单和 v0.15 CV manifest/权重散列重新匹配 A 及样例登记。样例 1–4 的本地来源链与人工去标识初查、样例 5 官方归档来源及限制仍见 v0.2 登记；人工初查不保证绝对去标识。按 v0.4 方法从样例 2 派生 PNG、样例 3 派生 JPEG；不提交图像或凭据。
- 通过专用账号及真实 API 对五样例和两个派生上传分别暂存、确认、启动一次 Run；七格 `prepare`、真实本机 `cv`、`evidence` 均成功，`is_synthetic=false`，模型 `v0.15-five-label-cnn-v2`、预处理 `grayscale-bilinear-224-div255-v1`。每格核对输入散列、私有保存图片字节散列、Evidence 绑定及五项原始数值；本次 35 项均有值，无 null。样例 2 和派生 PNG 原值相同，JPEG 归一化后保存散列与输入不同，详见私有证据。默认未注入外部解释服务，七格解释均为 `failed/explanation_unavailable`，Check 为 queued；没有把它们记成五阶段成功。
- 停止并重启本包 API 和 PostgreSQL 后，专用账号逐条读回七个相同 Run：Evidence、五项原值、状态及阶段与重启前一致。Ego Lite 独立空间 49 使用常规点击从记录列表进入样例 1 记录及其运行，看到真实模型、E1–E5 原始证据、解释不可用和已完成证据保留的提示；不把页面失败误记为真实解释通过。
- 本地 MockTransport 使用当前 `explainer.py` 逐格拦截七份实际 Evidence 的组包，逐项匹配 `reference`、`label`、`score`，用户消息无其他业务字段；另核对固定系统提示、`qwen3.8-flash`、关闭思考、JSON、512 tokens 和非流式参数。此为本地拦截，外部调用数 **0**；HTTP 真实服务另含认证及通常网络元数据。
- 为样例 1 准备了绑定 Run 与 Evidence 指纹的单次外部调用脚本和不可重复预留标记。平台自动审批拒绝了向百炼 Qwen 发送医学影像衍生标签和研究分数的动作，理由为未认定当前可信用户指令明确授权该载荷与目的地；未执行调用、未生成 attempt 标记、未绕过审批。需获得适用的明确授权并通过平台审批，才能继续首格；首格真实正文、引用和工程 Check 通过后才可逐一考虑余六格，每格至多一次、失败算一次。真实回包与语义正确性当前均未知。

本地忽略证据：`storage/local/v08-real/evidence/local-cv.json` SHA-256 `67f7f734f649b7ab7e2570c2a3f2a14ce37d8ea9db068678785fa17e3ccca022`；`intercept.json` `be2999243ce2760f8d1be909a9ee98fd615b89d8170eee2d8f830ff2a5fae7b6`；`readback.json` `3b63bc020efbab906a6e72076a25dbdaf3b3b9a3b184657a8c127c4852b7d275`；`sample-1-browser.txt` `cc4e4e3c0aa84650b07bf3d343ea35e1d80894cf51672fce8a3d4923c8ea5477`。前者含原始分数和本机 ID，不应公开。专用库、API、代理和 Ego 空间 49 保留供 Lead 复核；未停止或修改既有环境，未提交、推送或发布。

### 样例 1 单次真实解释与无外发回修

Owner 在 Lead 对话明确授权本轮七格仅发送各自五项引用、标签、原始分数或 null 至百炼 `qwen3.8-flash`，先样例 1、通过后余六格；随后平台批准样例 1 的单次调用。该调用使用原 Run 和 Evidence 绑定的一次性许可，结果五阶段均 succeeded，E1–E5 顺序、标签和原始数值一致，正文无数字字符，工程 Check 无已定义冲突。

**内容未通过人工核对，停止其余六格外发。** 实际正文含“证据显示存在肺不张迹象”“证据强烈支持气胸可能性”“证据显著指向肿块存在”，将未校准的研究分数表述成影像迹象、存在或强烈支持，违反本次只凭分数不能判定影像事实的边界；结构检查通过不代表语义正确。该单次回包已持久化，API/专用 PG 重启后整条 Run 与 Evidence、真实回包完全一致；Ego 空间 49 普通点按回看能看到对应风险正文、模型及 E1–E5。**历史结果不会因下面的新接收规则自动改变或删除**，需以此作为既有有风险的本机证据处理。样例 1 调用预留标记 1 个，其余六格标记 0 个；本轮没有重复或并行请求。

Lead/Owner 随后要求本批仅做无外发最小回修：

- 提示词版本升级为 `v03-evidence-explanation-v4`。外部返回只接受两句可判定的研究范围文本：分数有值时“该项为未校准的研究模型输出，仅供研究。”；缺失时“该项分数缺失，仅供研究。”任何其他文本以 `explanation_content_unsafe` 失败，不保存为新解释结果；UI 明示内容超出研究范围且证据已保留。这是有意收窄的输出契约，会拒绝其他即使语义看似安全的句子，不代表一般自然语言语义审查。
- 同一 external 严格模式还在持久化前按 Evidence 顺序核对每项 reference、label 和 score，延续数值非 bool 及有限值检查，不一致以 `explanation_content_mismatch` 失败并提示。保留原始值和 null，不改历史；`test_transport` 与本地 synthetic stub 不套用此新契约，原工程 Check 冲突提示流程保留。
- 将本机保存的首格真实返回作为 MockTransport 回放，结果为 `content_unsafe`，无外发。另在同一专用 PostgreSQL 的独立空库 `vision_replay` 和独立 `replay-images` 根使用合成图与 MockTransport 验证实际 API：模拟越界正文时解释阶段 `explanation_content_unsafe`、CV/Evidence 不变且结果不落盘；使用新的本地模拟许可和安全文本显式重试后成功、Check 完成。该测试有 2 次本地 mock，外部请求 0 次；不复用真实首格许可或标记。
- 后端全量 `pytest -q apps/api/tests`：81 passed、85 skipped（跳过不计通过）；定向 adapter/service 38 passed；Ruff 通过。前端全量 161 passed、lint/typecheck 通过；构建通过，保留原有大包提示。回修构建为另存的 `index-CkgROzOo.js` SHA-256 `86fa534762326f14bca55a43c93bf6faa59397be3bb95389ab51c03177372404`，不是现有 15155 首格旧构建；该构建验证先于最终测试文件的新增，业务源码未再变化。

私有证据：`external-sample-1.json` SHA-256 `7741941450c46a0c5290ea74ad2948fed4e19e727e05957e0f1db90ebda8c6b5`；`readback-after-first.json` `d1230289b93fa55b98083c4a3c1c9e14e797104a16fb8441eab4a37ac6c8c804`；`sample-1-external-browser.txt` `5583821e424b86052bd731a1493f12fb38938585f3df04e4a4273f5089a8a42c`；`replay-first.json` `c78f2f89b53ca1165b181e0f88d044dcc2443b2f0299527eb15bd05fe80c4eac`；`replay-recovery.json` `a28a5dd54243ddeabf8057a81578c1552735aafaae0d9cf468308fcb8310ca7c`。真实正文及原始分数留 Git 忽略目录。回修后真实服务是否能稳定遵循严格格式、产品解释的可用性及余六格仍待后续明确安排；本批未再调用 Qwen、未做键盘专项、未提交或推送。

### v4 七格真实解释复验

Owner 明确额外授权修复版样例 1 一次，成功后按原授权执行其他六格，发送字段和目的地不变；适用平台审批分别通过首格与其余六格。候选 HEAD `f4c5a8d57984b4d5ed751fec5c1951e675819eb9`，apps 无工作区差异；API 使用该候选重启，独立 Web 使用 `index-CkgROzOo.js` SHA-256 `86fa534762326f14bca55a43c93bf6faa59397be3bb95389ab51c03177372404` 和 `index-4mdcQX-A.css` `26e2ce8969409e39eb0fda9aaaab6de4ba5c43c6f051072e71043be1bc72dcbb`，15155 代理仍仅为本机测试来源映射。

- 保留旧首格和其风险正文；新建样例 1 的独立输入、记录、Run `5290781f-76ab-4a80-b07e-f8412d8daf25`，重新运行真实 CV，其输入/保存散列与五项原值均与旧首格一致。其余六格使用原本已由真实 CV 生成的各自 Run 与 Evidence。所有本地 Evidence 经当前 v4 adapter 的 MockTransport 拦截，核对仅发送各自五项 `reference/label/score`、固定系统提示、关闭思考、JSON、非流式及 512 tokens；没有在该拦截步骤外发。
- 首格绑定新 Run 及 Evidence 指纹、独立一次性许可并实际请求一次。五阶段成功，真实来源 `external`、provider `aliyun-bailian-beijing`、模型 `qwen3.8-flash`、提示词 `v03-evidence-explanation-v4`；E1–E5 顺序、标签与未改原值相等，五条正文均为有值固定研究句，工程 Check 无已定义冲突，真实 API 读回与保存回包相等。通过上述首格门禁后，其余样例 2–5、样例 2 派生 PNG 和样例 3 派生 JPEG 串行各一次；每格使用各自 Run/Evidence 的许可和不可重复标记，无失败、超时或重试。七格本次各一次，共 7 次；加上先前保留的 v3 风险首格，累计 8 次。服务商 token/费用明细本批未取得，不据此估算。
- 再次停止并重启本专用 API 与 PostgreSQL 后，通过实际 API 逐格核对：七格均为五阶段成功，provider/model/提示词正确，五项引用、标签、原值和对应固定研究正文完全相等，Check issues 为空，读回与各自请求后的持久化结果一致；旧 v3 首格读回也与旧证据相等，未被覆盖。所有 35 个分数在本矩阵有值，缺失句式由上节本地测试覆盖，不能说真实矩阵覆盖了 null。
- Ego 空间 49 在此构建展示记录列表后，普通点击新样例 1 的记录入口两次未完成导航，保留为本次交互未通过证据，不推定产品原因，未继续重复。改用直接 URL 打开样例 1 新 Run 和 JPEG Run：两页实际加载上述 v4 前端 JS，均显示 5 条固定研究句、外部解释来源及工程核对；样例 1 还观察到 E1–E5。该抽查是直接导航读回，**不能记为常规点按链通过**。没有执行键盘专项。

私有证据（不含密钥，实际结果文件包含分数与本机 ID，不公开）：`sample-1-v4-cv.json` SHA-256 `0a908fb96707728fdca4a4531d3bb992ab6988c7cb6422492bf701c011d0447a`；`intercept-v4.json` `0b6f5b3d6b14bac83ae094ae311dbc8b30d35ffda751d8bb310ce9631598fb67`；`external-v4-sample-1-v4.json` `8756fd98c0da1b3f3d47fc1be4daa3aba1f0c717d67160a7d02493d68d4af9c9`；`gate-v4.json` `2947633ce976084c542d4b29271ab1073db0e76b86ed5806658b6c0ca21afa0f`；`matrix-v4-verified.json` `1cc675c79f7ceb9233e0df63eb5c1881ec5cebd81964e7322c0b15c4ea1b95ae`；`v4-sample1-browser.txt` `ceec56d4a33f525dfa3156a879db112f33c5e1f4117feeca93ab99d077a1013d`；`v4-jpeg-browser.txt` `d9e67f3578191aed83d9188e812c953d024911f30625d854854af80fb29c5b46`。`external-v4-once.py` SHA-256 `f6df762b5352640a91e8aca2aeec9993d6f20cf0b2a61f07dba1524aea10d044`；`verify-v4-matrix.py` `b06024d246b497d24cb0202330474276fb5bd7514119ff56730e9b46524ff5d1`。

该批验证了有限固定句式下的七次真实提供方响应、结构和本机持久化，不证明医学正确、广泛语言表达质量、生产环境性能或 G2/G3 整体验收。常规点按抽查、打印失败及既有其他缺口保留给 Lead 判断。专用源服务、库及私有证据保留供复核，未提交、推送或发布。

### Lead 首格风险与回修复核

七格 CV 和 Evidence 的历史复核覆盖四份证据散列、七条唯一 Run、35 个原值、阶段状态与重启读回。应用打印异常后的反馈和重试已由 C 补验。 [C 当前候选补验](../v0.8-c/REPORT.md#lead-当前候选安全与打印补验)

本轮独立核对真实首格、重启、页面与离线回放五份证据散列，核准唯一真实调用标记和余六格零调用。真实首格的工程 Check 成功，正文越界，首格仍未通过产品验收。回修独立复跑后端定向 38 项、全量 81 项通过（85 项隔离集成跳过）、Ruff，前端 161 项、Lint 及构建通过，JS/CSS 与 Dev 回修构建逐字节相同。按 EXP-008 验收接收侧防护及无外发失败恢复。新候选按研究范围的两句固定文本生成解释，字段或正文偏离即保留 Evidence 并提示解释失败。历史首格证据保留。原首格一次额度已用完，重新开启首格实测需额外明确授权及平台审批。余六格仅在新首格通过后继续。

### Lead 最终 v4 复核

独立通过真实 API 比对七个已保存的 Run、Evidence 和回包。全部五阶段成功，35 项引用、标签和原始分数逐一相等，正文符合固定研究句，工程 Check 无已定义冲突。比对七个 v4 一次性标记，旧 v3 首格及其唯一标记原样保留。Lead 未发起新外部请求。

Dev 的 Ego Lite 点按未跳转保留为历史记录。Lead 在独立 Chromium 149 的 1440px 浏览器内用可信点击进入同一条真实样例 1 记录，页面跳转成功，再用「查看研究运行」打开原 Run，观察到五条固定研究文本和工程 Check。证据留 `storage/local/v08-real/evidence/lead-v4-sample1-click.json`。当前候选 G2 通过。真机及最终视觉留 Owner 验收。 [候选收口](../../versions/v0.8-retrospective.md)

15155 代理、18255 API 和 15455 专用容器已停止，隔离卷及私有证据保留。
