# v0.8 Owner 同包回修 · Dev 交付

2026-11-16。基线 HEAD `43d0cdfe80579cc977c2d184697fbd45aee7e478`，业务基线 `f4c5a8d`；本报告交 Lead 独立复核，不代表 Owner、G2/G3 或 P0 全部签收。仅实现 O08-01、O08-02；未修改 O08-03 原型位置清单、O08-04 状态范围或新版本，未执行键盘/断网专项、真实模型外发、生产库迁移、提交、推送和发布。采用 EXP-003/004/006/009/010；全部新数据为合成。

## O08-01 固定报告影像

- 新增所选 Run/版本/Check 下的私有 image 读取：沿用本人、记录、版本和 Check 归属及摘要校验，再将版本保存的输入 ID/保存散列与该 Run 的不可变 Evidence 和记录输入比对，验证私有图片实际字节 SHA-256 后返回 PNG，`no-store`。文件缺失、损坏或绑定不可用返回 410；有效会话仍可读报告。跨账号/无归属管理员 404、匿名或注销/到期 401。报告快照及下载 JSON 的字段契约不增加像素或路径。
- 前端仅为当前本人、会话代次、固定报告对象和所选 Check 加载图片，使用可撤销 blob URL；切换、注销、到期、旧响应或跨账号不沿用旧图。加载和解码结束前禁止打印，缺图或解码失败显示可见状态且保留可打印报告。图片在屏幕和打印均完整适应；打印仍先进行原有的服务端权限核对。
- 专用合成 PostgreSQL、API 和站点实测：本人图片 200；异账号/无归属 admin 404，匿名 401；临时移走或损坏该测试图分别 410，snapshot 仍为 200，恢复文件后图片可重新加载。独立测试会话在 logout 或数据库定向到期后，image、snapshot、access 全为 401。浏览器中本人登出后旧图、报告、JSON 按钮消失；以另一个本包用户登录直达时显示权限变化，未显示旧图或报告。上述切号浏览器检查使用前一构建 `index-Dy-UzOzl.js`，之后变更仅为 Research 复核入口的 Evidence 校验，报告影像代码未变；仍需 Lead 在最终构建独立复核。前端延迟图片的切号和切换 Check、加载/解码前不可打印、缺图/解码失败及打印门槛有定向自动化测试；不是网络层受控迟到的独立浏览器验收。
- Ego Lite 空间 59，最终构建在 1440×900 和 390×844 仿真下读取同一 v1/Check 的 360×240 合成影像；390 等待导航收起过渡结束后显示 276×184、根宽 390 无溢出。Chromium `Page.printToPDF` 生成真实 PDF：1440 结果 3 页 A4，逐页栅格化检查，首页完整显示合成图、来源和同一 Run/版本/Check，其他页有正文；390 也生成 PDF。前一构建通过页面按钮打开原生打印预览，Owner 点击 Cancel 并将控制权交回后，报告和图像仍可见；最终构建未重复原生取消。PDF 为浏览器协议生成的实物；未再次执行原生“Save as PDF”保存文件，不能将两种生成路径混称。
- 页面实际下载 `final-report.json`；核对顶层字段集合、记录/Run/版本/Check、来源摘要、五项原始分数与所选服务端快照一致，未嵌入图像或像素。结果文件只含合成数据。

## O08-02 仅运行级 Check 失败时人工复核

- 服务端草稿读取/写入和正式保存继续共用 `owned_base`：仅当 Run `failed` 且恰好 prepare/CV/Evidence/explanation 均成功、运行级 check failed，并且五项不可变 Evidence 与非空机器原稿引用、标签、分数完整一致时放行；明确拒绝布尔分数冒充数值。其他失败、未就绪、缺失或不一致继续 409，异账号/无归属 admin 404。原本成功 Run 的路径保留。
- 页面使用同等阶段及五项可定位约束，明确提示“本次运行的工程核对失败；仍可人工复核与保存。正式版本检查另行执行。”不会把运行级失败伪装成正式版本 Check 成功。
- 隔离 API 通过 `VISION_V03_TEST_FAIL_STAGE=check` 对合成图实际触发运行级 Check 失败，前四阶段成功。经实际 API 验证草稿读、同步及读回、正式 v1 保存与独立版本 Check 完成；合成故障条件下注入 explanation failed、原稿标签不匹配、缺项、CV 失败，均对新草稿读取和新正式保存返回 409；运行中状态亦返回 409。该临时状态只在本包 Run 上注入并恢复。已有正常成功 Run 的草稿入口返回 200。
- 最终构建 Ego 页面可打开该失败 Run 的人工复核，保留运行级失败提示；在本包已有 v1 上选择保留输入继续，填写合成备注、点击同步、刷新后读回，再显式保存 v2。页面与 API 均显示人工 v2 已保存、正式版本检查 completed，同时原 Run 的 check 仍为 failed。文本输入通过自动化填充，按钮为浏览器点击，不计键盘验证。

## 检查与本地证据

- `npm test`：15 文件、170 项通过；`npm run lint`、`npm run typecheck`、最终 `npm run build -- --outDir ../../storage/local/v08-ownerfix/web/dist --emptyOutDir` 通过，构建有既有大包提示。
- 后端 `PYTHONPATH=apps/api/src storage/envs/api/bin/python -m pytest -q apps/api/tests`：89 passed、87 skipped（跳过不计通过），1 项现有 Starlette/httpx 弃用提示；Ruff 与 `git diff --check` 通过。两项新增 PG 集成测试在本包 15456 运行 2 passed：为避免触碰占用的历史 15435，将测试和 fixture 复制到本包忽略目录，只把该临时 fixture 的隔离端口断言改为 15456，应用源码未改。另有 `exercise.py`、`negative-save.py` 的实际 HTTP/PG 证据。
- 最终前端 `index-siReuhmq.js` SHA-256 `beee6bebba85dafd266852ae0cf73a10963986318c282e9f7aa7e0a6620dc6fb`；CSS `index-hAbpwF7B.css` `c942e5435311dcc975d5d2829dfa69d7303ca0a4f56be5692339c51e32a9d6ef`。
- 本地 Git 忽略证据根 `storage/local/v08-ownerfix/evidence/`：`final-report-1440.pdf` SHA-256 `db0d28ffa91f73fee1bebf4ce160a04ef4bf7b481d34a776522f79bb02618b7a`；`final-report-390.pdf` `d38d92222e6ff22bb19bce8fbf63f08e4bd1383ecd21407168e168ec4d3fd20b`；实际下载 `final-report.json` `1f46ae44ab1f8f717b01b5a60e6988aca250d7eb2ad270adb959995955dfe8da`；`api-results.json` `75e9a74082d44690c2af660d43b2521c72aa774802c81e035550a5f4d62d7b98`；`negative-save.json` `e5f47e1e36e1be0f63be6d92a04b03dff4315e1764e14207903a39c19f207c8f`；`session-check.json` `55cc67495fc653aabe4ae21210437309dfea5d8b786a0c62436f0056e8a99093`；`final-report-390.png` `92d7ee92dc6b0163da9224e7c15f381ca6800fb5c891b1a6b423853753a3653f`。`final-report-1440-page1.png` 和 `final-page-2.png`、`final-page-3.png` 为逐页核对图。凭据、数据库和图片均只在本包忽略目录或专用卷。

本包专用 `medicalvision-v08-ownerfix-pg` / `medicalvision-v08-ownerfix-data`（15456）、API 18256、Web 15156 和同库独立 Cookie 测试代理 15157、Ego 空间 59 留供 Lead 复核，均为本机测试来源映射，不代表生产部署。`exercise.py` 会创建版本，不应在现有测试数据上盲目重复。复核后只停止本包 API、两个代理及该容器，保留卷和证据；不得操作其他环境。影像请求没有单独设置超时，连接若永久悬挂将继续显示加载并禁止打印；断网专项按指令暂停。真实设备、独立 Lead 复核、网络级迟到与 Owner 最终验收尚未完成。

## v0.8.1 A 包 Lead 独立复核

**A 通过，允许派发 B。** 基线 `43d0cdf` 加 10 个未提交应用文件。本机 `storage/local/v08-ownerfix/evidence/lead-a-source.json` 保存文件散列，清单 SHA-256 `86d3ec64121832c69273bdcf5922353858384693bb9296978473a7a4293af94c`，独立重建 JS/CSS 与上文最终构建逐字节一致。部署和仓库脚本与基线一致。

- 独立复跑前端定向 32 项及类型检查，后端定向 9 项通过、23 项需隔离 PostgreSQL 的用例跳过。本包隔离 API 复验本人图片字节散列等于固定来源，响应 no-store，跨号图片／快照及草稿拒绝，退出后影像为 401。仅运行级 Check 失败时本人草稿可读取。
- 独立检查两份 Chromium PDF，1440 和 390 均为 3 页、每页有正文且首页有图，版本、Run 和 Check 绑定与实际下载 JSON 相等。原生取消沿用 Dev 前一构建证据，打印媒体实物沿用同一最终构建。
- 最终构建独立 Chromium 149：延迟交付实际返回 200 的本人影像，打印按钮保持禁用。真实退出后原地址显示登录界面，影像接口 401；用另一专用账号登录并触发身份重验，原影像访问 404。释放迟到响应后，旧图和导出入口均未出现。测试使用可控的响应延迟和身份触发事件，记录在私有 `lead-a-delayed-image.json`。
- Dev 实测草稿同步、刷新与正式 v2 保存，以及独立版本 Check 完成。Lead 复核成功与失败 Run 的既有证据、缺损图 410、原稿及上游失败 409、注销及到期 401。真机与 Owner 项按后续计划。

独立复核后停止 A 专用 API、两个代理及 15456 容器，保留本机卷和证据。候选未提交或推送。
