# v0.8.1 B 自测交接（待 Lead 复核及 Owner 中间检查）

2026-11-16。基线 `43d0cdf` 加 Lead 冻结的 A 回修；开始 B 前 10 个应用文件散列均与 `storage/local/v08-ownerfix/evidence/lead-a-source.json` 一致。当前候选的应用文件散列见 [source-sha256.txt](source-sha256.txt)。B 未提交、未推送。此记录只陈述 Dev 自测，不代表全部 B 行验收通过；下列不足应由 Lead 判断和继续安排。

## 实现与路径

结果页先显示简短研究限制与状态、左影像右固定五项，下方为解释、待核对、人工复核标签；390px 顺序堆叠。五项和合法解释引用可打开只读抽屉，摘要与模型、预处理等来自本人 Run 响应；未提供的区域、侧别和证据快照时间明确标记。固定五项列表四位小数，抽屉保留完整原始数值。待核对合法引用可定位至解释块并就近显示匹配依据。复核分五项四态、理由及按项展开的机器稿/人工稿对照；标签切换保留挂载的草稿组件。

页头“历史”和“查看报告（选择版本）”都经既有历史列表路径，报告需选择正式版本后打开既有报告入口；D 的弹窗与历史承载未做。复核状态由同一草稿保护处理页头 RouteButton、侧栏及标题/帮助等应用内跳转：未处理内容时给保存后继续、明确放弃或取消。退出身份沿用原有安全处理；浏览器前进后退/关闭不是本轮页面内跳转的完整验收。

## 实际页面与自动化

专用本机合成 PNG、独立 PG/API/站点，未外发模型或使用真实病人数据。测试时站点 `http://vision-v081-b.localhost:15158`，运行入口 `/runs/<合成 Run ID>`；站点仅作为当时的本机环境，清理后不再可访问。用 Ego Lite 真实浏览器、仿真视口；稳定后截图。最终构建 JS `index-DoRcJ4Ww.js`，CSS `index-DrvNfTO4.css`。

- 正常且 E3 缺失：[1440](screens/succeeded-1440-final.png)、[390](screens/succeeded-390-final.png)；抽屉展开来源：[1440](screens/drawer-1440-final.png)、[390](screens/drawer-390-final.png)。点击 E1 的抽屉实际显示原始 `0.123456789`，未按列表四位舍入。
- 运行级 Check 失败：[1440](screens/check-failed-1440-final.png)、[390](screens/check-failed-390-final.png)；解释失败：[1440](screens/explanation-failed-1440-final.png)、[390](screens/explanation-failed-390-final.png)；CV 失败：[1440](screens/cv-failed-1440-final.png)、[390](screens/cv-failed-390-final.png)、[820 冒烟](screens/cv-failed-820-final.png)。这三种失败由专用 API 进程的合成阶段注入，不是实际模型或外部服务故障。
- 人工复核：[1440](screens/review-1440-final.png)、[390](screens/review-390-final.png)；历史入口的草稿选择：[1440](screens/guard-1440-final.png)、[390](screens/guard-390-final.png)。最终构建实测取消、切标签后草稿保留；另通过页面内返回记录的“保存后继续”实际产生正式版本并到达对应记录。前一构建在 390 实测明确放弃后继续、另一客户端创建竞争版本后保存出现基准冲突并保留输入、理由缺失时阻止保存并保留输入，分别见 [放弃提示](screens/leave-dialog-390-final.png)、[基准冲突](screens/base-conflict-final.png)、[理由错误](screens/validation-error-final.png)；之后改动为预挂载以保护刷新后的同步草稿和抽屉精度，最终构建的同类正负例还需独立复核。预挂载后另实测已同步草稿刷新后，直接点页头历史先进入处理提示，内容保留。
- 根文档在 1440、390 和 820 测得宽度等于视口宽度；390 是模拟视口，不是真机。首屏截图不是全页触达、设备或无障碍验收。
- 前端最终候选 `npm test`：15 文件、175 项通过；`npm run lint`、`npm run typecheck`、`npm run build`、`git diff --check` 通过。构建报告既有大包提示。后端全量 89 passed、87 skipped，跳过不计通过；A 的报告影像关联与仅 Check 失败复核/保存两项在本包独立 PG 上 2 passed。`Research.location.test.tsx` 合成检查事项到对应解释和缺失依据的定位；导航测试包含保存 201、过期基准 409、未知结果 500、取消与放弃。合成 Mock、页面实测和独立 PG 测试不可混称。

## 按 B/A+B 清单逐项自测及差异

| 条目 | 自测结果与边界 |
|---|---|
| P13、P14 | 阶段轮询与占位逻辑保留，未取得受控运行中/部分就绪的最终构建截图；待复验。 |
| P15 | 1440 首屏可见全帧、五项、三标签；页头有历史及需选版本的报告入口。390 顺序堆叠；等待 Lead/Owner 对结构判定。 |
| P18 | 阶段/限制可展开并写医学评价未验证；来源和工程核对在不同区域可查，原图要求的独立评价面板结构尚未逐项对齐。 |
| P19 | 原有缩放与适应/复位控件保留；截图可见；本轮未完成全图形比例的拖移、缩放与复位矩阵。 |
| P20、P22 | 两种入口可打开只读抽屉；实际缺项、完整摘要和无区域/侧别可见；已知没有单独证据快照时间，明确写未提供。解释入口自动化覆盖，桌面/390 详见抽屉图。 |
| P25、P26 | 未完成/失败不显示零问题通过；合法引用定位和旁边依据由模拟数据组件测试验证；最终构建尚无真实浏览器事项定位截图。 |
| P27–P30 | 五项四态及原因、展开对照和草稿保留实现；截取复核区，浏览器完成标签往返；未逐行完成原型桌面/390 交互比对。 |
| P31、P32 | 标识复核已打开、保留既有同步/保存状态；运行 Check 明示仅适用于机器稿。完整的同步、正式保存与重载身份组合需 Lead 再测。 |
| P33 | 前一候选实际触发必填理由错误并保留内容；最终候选该分支仍需浏览器复测，现有测试通过。 |
| P34 | 最终候选浏览器验证取消、切标签保留、保存后继续及两视口对话框；明确放弃、失败及并发基准冲突有前一候选浏览器和最终代码自动化证据。页面内标题、侧栏、帮助及 RouteButton 使用共享保护；浏览器前进后退、非 RouteButton 的未来新增内部导航未证明覆盖。 |
| P47、P48 | 保留既有正式保存和版本 Check 组件；A 隔离 PG 测试通过，本轮未完成全部 Check 状态两视口截图与重试实操。 |
| P77–P81 | E3 缺失、仅运行 Check 失败、解释失败、CV 失败和错误摘要有最终候选页面图；错误详情可展开，未逐项完成最终构建两视口错误详情与重试不重跑 CV 的浏览器实操。 |
| N02–N04、N08（B/E） | 最终代码单测与部分浏览器场景见上；刷新同步草稿、切标签保留、冲突保留有局部验证。两标签迟到、同键未知回执、各种影像比例及全量同步/保存恢复矩阵尚未重新完成。 |

键盘专项、断网、真实设备及最终独立验收未做。合成图仅验证流程与布局，不能证明模型性能或医学正确性。留给 Lead：复核 P15/P34 及上述明确未覆盖项，再决定是否可交 Owner 中间检查；不自动进入 C/D。

## Lead 复核与同包回修

**本候选暂不交 Owner 中验。** 应用文件与交接清单散列一致。独立复跑结果、Evidence 定位、历史与复核定向测试共 39 项，类型检查通过。复核 1440 和 390 的成品截图，P15 的基础位置和页头入口符合 B 的阶段范围。D 的历史菜单、报告弹窗和路由承载保持后置。

| 项目 | 回修或补证 |
| --- | --- |
| P22 来源时间 | PostgreSQL 的 `vision_research_evidence.created_at` 是已存的不可变 Evidence 时间，读取本人 Run 的接口当前未返回，抽屉固定显示「未提供」。返回并展示该真实字段，测试归属与时间一致，无须迁移。 |
| P34 离开保护 | `ConnectedReview.tsx` 在预挂载阶段尚无草稿条目时阻止导航。草稿查询失败又只渲染重查按钮，用户可能无法退出此路径。用无本地输入而初始查询返回 503 的例子复现，保证可按明确的退出／留在原处处理；有输入、未知回执、冲突时仍保护内容。对最终构建补齐保存成功、放弃、取消、失败留原处，并核对同站点浏览器前后退的实际行为。 |
| P18、P31–P33 | 页头显示可查看的来源、工程忠实性与医学评价，医学评价保留「未验证」。页头正文身份应反映未同步、已同步但未正式保存等差别，沿用现有草稿与正式保存状态。复测草稿／检查适用性、必填理由出错后保留输入。 |
| P13、P14、P26、P47、P48 | 在同一构建用可控隔离合成状态取等待／部分就绪、合法事项定位、保存成功后检查中、版本检查完成和失败重试的实际页面及行为。标注合成注入点，保留 1440 和 390 的独立证据。 |
| P19、N08 及异常 | 补影像缩放、拖移和复位的实际矩阵，以及 B 行尚未完成的错误详情与重试实操。A 的报告图像、运行级失败仍可复核等已验路径需保持。 |

本轮只继续 B，Owner 中验和 C、D、E 等待 B 回交并独立复核。

## Lead 复核后的同包回修与补证（Dev，2026-11-16）

当前构建 `index-UlTbZZ7L.js` / `index-DrvNfTO4.css`；当前候选散列为 [repair-source-sha256.txt](repair-source-sha256.txt)，此前清单保留为历史。A 原冻结文件中除 B 已改动的 Research 页面及其测试外，其余八个散列仍相等。新增 Run 响应字段是本人有权读取的现有 Evidence `created_at`，未迁移；本人响应时间与隔离 PG 持久值相等，异账号与无归属管理员均 404。

- **P22**：抽屉实际展示完整分数、模型、预处理、摘要及真实持久化快照时间：[1440](repair-screens/source-time-1440.png)、[390](repair-screens/source-time-390.png)。无区域/侧别仍明确未提供。
- **P34（503）**：本人 Run 有效、预挂载草稿 GET 由隔离代理在上游身份校验通过后注入 503；本地没有条目和待确认键时，点击返回可选择“留在此处”或“确认离开”，两种实际行为均验证：[1440](repair-screens/outage-1440.png)、[390](repair-screens/outage-390.png)。含未知草稿操作键的 503 组件测试确认不会提供空数据离开选项；实际已有输入和未知回执维持保护/重查，不将服务端未知状态称为无草稿。
- **P18/P31–P33**：页头可展开现有来源、运行级工程核对及医学评价未验证；实际先见未同步，再同步显示“草稿已同步，未代表正式保存；尚无正式版本”，另在已有 v1 的 Run 显示“正式版本 v1 已保存”。[820 同步状态](repair-screens/header-synced-820.png)；存疑无理由时保存被阻止、旁边报错且既有备注保留：[1440](repair-screens/reason-error-1440.png)、[390](repair-screens/reason-error-390.png)。未新增医学评价或 P1。
- **P13/P14**：实际 API 会把没有执行锁的 running Run 恢复为中断，故通过专用代理对本人已授权的 Run GET 响应做明确合成覆盖：等待时五项等待、无原稿；部分就绪时五项显示合成 Evidence、解释与检查等待，不开放复核。等待：[1440](repair-screens/waiting-1440.png)、[390](repair-screens/waiting-390.png)；部分就绪：[1440](repair-screens/partial-1440.png)、[390](repair-screens/partial-390.png)。这是受控 UI 状态证据，不是实际运行耗时或执行器并发证据。
- **P25/P26**：在专用数据库为合成 Run 的运行 Check 结果注入 E1 数字核对事项，实际点击待核对的定位按钮后切换解释并高亮对应块、展示匹配依据：[1440](repair-screens/issues-1440.png)、[390](repair-screens/issues-390.png)。未做句级定位。
- **P47/P48**：专用 API 关闭版本 Check 消费者；页面实际保存合成 v1 后独立检查仍排队：[1440](repair-screens/version-queued-1440.png)、[390](repair-screens/version-queued-390.png)。随后调用应用的 `claim/check_work/complete` 执行真实规则，检查完成：[1440](repair-screens/version-completed-1440.png)、[390](repair-screens/version-completed-390.png)。另一合成 v1 用同一 `complete` 注入失败：[1440](repair-screens/version-failed-1440.png)、[390](repair-screens/version-failed-390.png)；页面点击重试并再次运行应用检查，核对新 attempt 与原 v1 绑定、ID 不同，结果完成：[1440](repair-screens/version-retry-completed-1440.png)、[390](repair-screens/version-retry-completed-390.png)。故障注入与真实完成明确区分。
- **P34**：同构建实际测试：带草稿切历史可取消并保留备注；普通返回点击保存后继续实际到对应记录；另一个合成 Run 明确放弃后继续。双视口保护提示：[1440](repair-screens/leave-guard-1440.png)、[390](repair-screens/leave-guard-390.png)。缺理由保存失败留在原处；并发正式版本 409 的自动化测试断言冲突和输入保留，上一构建也有实际冲突图，**同构建未重复实际并发冲突截图**。模拟未知回执 500 的自动化留在原处。以页面 History API 实际触发同站前进/后退：记录与结果 URL 可往返，未同步备注在同一会话返回后保留，但此路径不弹三选一提示；不能据此声称浏览器历史导航已有阻断，刷新/关闭仍以既有 beforeunload 为界。原有历史和报告 URL 本人直接打开，报告列出失败及完成的检查尝试；未更换路由体系。
- **P19/N08**：横 480×240、方 256×256、纵 240×480 三张独立合成图，在 1440 与 390 首次图像边界完整落在查看区；逐一实际放大到 1.25、拖移 30×20，再复位到 1 倍且完整落入查看区。复位截图：[横 1440](repair-screens/shape-wide-1440.png)、[横 390](repair-screens/shape-wide-390.png)、[方 1440](repair-screens/shape-square-1440.png)、[方 390](repair-screens/shape-square-390.png)、[纵 1440](repair-screens/shape-tall-1440.png)、[纵 390](repair-screens/shape-tall-390.png)。这是浏览器仿真视口和鼠标行为，不是真机点按。
- **P78/P80/P81**：两个专用进程按阶段注入合成失败，错误详情分别显示允许的阶段和脱敏码：[解释 1440](repair-screens/error-detail-explanation-1440.png)、[解释 390](repair-screens/error-detail-explanation-390.png)、[CV 1440](repair-screens/error-detail-cv-1440.png)、[CV 390](repair-screens/error-detail-cv-390.png)。页面实际分别重试成功；解释失败重试后数据库 attempt 计数 CV=1、解释=2，未重跑成功 CV。P79 的运行级 Check 失败仍可复核及 A 报告影像绑定，另以隔离 PG 定向测试复跑。

最终前端 15 文件 176 项通过、lint/typecheck/build 通过；后端常规 89 passed、88 skipped（跳过不计通过），隔离 PG 的 Evidence 时间和归属、A 的仅运行 Check 失败保存、A 的报告影像绑定共 3 passed。`git diff --check` 通过。该轮仅 Dev 自测；自动化、模拟响应、故障注入、真实规则执行与浏览器仿真分别列示，不替代 Lead 独立复核。未测真机、键盘专项、断网、真实外发；历史前进后退的上述保护边界及 N02–N04 的完整多标签/未知回执矩阵仍需 Lead 决定后续处理。未提交、未推送、未进入 C/D。

## Lead 独立复核与 Owner 中验入口

**B 可交 Owner 中间结构验收。** 核对 24 个应用文件的修订散列，独立重建与交付构建同名，验收站实际 JS SHA-256 为 `b8bf64fd6cc8baf129b12d284d47863828c22234bbff74d44074921986f2da73`。57 项定向测试和类型检查通过。

Ego Lite 空间 75 对独立合成站实测。1440px 影像在左、固定五项在右，390px 顺序堆叠，三标签在下方且无根横溢出。两种宽度均点开 Evidence 抽屉，展开来源读到完整原值和证据快照时间。新隔离库的实际 API 响应时间与持久化值相等，异号返回 404。独立浏览器另实测仅运行级 Check 失败仍可进入复核。证据在 `storage/local/v081-b-owner-review/evidence/lead-browser.json`。Dev 的受控等待／部分就绪、发现级定位、版本检查正负例和三形状拖移复位证据见上节。

**需 Owner 决定的 P34 差异。** 应用内离开或切历史有「保存后继续／放弃／取消」，保存失败保留输入。同站浏览器前后退仍保留该会话未同步内容，当前不会弹三选一。请在中验中明确接受该差异，或退回 B 补齐。并发基准冲突在当前候选有自动化，实际截图来自前一构建；N02–N04 的最终多标签、身份和未知回执矩阵在 E 统一复验。

### 点按中验

1. 打开 Ego Lite 的 `v081-b-owner-review`（空间 75），或从同一台 Mac 打开 [B 专用验收站](http://vision-v081-b-review.localhost:15160/)。普通测试账号在本机 `storage/local/v081-b-owner-review/users.json` 的 `a` 项。此站使用独立合成 PostgreSQL 15460 与 API 18260，保留至中验结束。
2. 打开 [正常结果](http://vision-v081-b-review.localhost:15160/runs/0f198285-12d3-41ee-951b-e4041b2af536)，核对桌面影像／五项／三标签及 390px 顺序；点「查看依据」并展开「来源详情」，核对原值、模型、摘要和真实快照时间。
3. 从「开始人工复核」修改任一条或总体备注，切到解释再回人工复核，核对未同步输入。点页头「历史」检查三选一并取消。若要核对前后退差异，用浏览器返回后再前进，检查同会话草稿保留。
4. 对照 [运行核对失败](http://vision-v081-b-review.localhost:15160/runs/7e1fedaa-a4a1-48c3-8ce4-afa6f0561689)、[解释失败](http://vision-v081-b-review.localhost:15160/runs/4a212683-f80a-41f9-949b-bd2f18e59e52) 和 [CV 失败](http://vision-v081-b-review.localhost:15160/runs/38b4fff2-82df-468d-9e1a-56acf4d228c2)。只有保有完整原稿的运行核对失败允许人工复核。

Owner 中验可与 C 开发并行。P34 差异待决，真机点按待独立验证。
