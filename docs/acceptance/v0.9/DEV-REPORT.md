# v0.9 Dev 历史阶段报告

> **最新状态：v0.9 隔离候选已完成助手代验。** 下文记录 Dev 交接当时的结果和待办。后续补验结果见 [Lead 复核报告](LEAD-REPORT.md)，操作见 [本机验收步骤](LOCAL-ACCEPTANCE.md)。真实 CV 实测一次，修订后的分数说明使用已存 Evidence 回放，升级兼容使用合成快照。实际旧业务库、真机、键盘专项和实际打印仍未测。

2026-11-17。候选 `本机隔离工作区`，detached HEAD `c242355`；工作区变更未提交。该候选与主工作区的生产部署改动、远程 `main` 隔离。此报告是进度交接，不是版本通过或用户验收结论。

## 当前实现

- 普通入口 `medical_vision_api.ordinary:create_ordinary_app` 拒绝测试环境开关，并仅允许固定登记的获准样例走 CV；上传可建立记录，尚未获准的上传不能进行真实推理。
- 非合成 Evidence 走无外部服务的本地规则说明，保持五项分数原值、区分零值与缺项。知识条目由本地 JSON 读取，按登录用户和 Run 归属校验；抽屉展示通用知识及来源，与本图 Evidence 分离。
- 候选还包含对应的 API/前端测试和隔离 Vite 配置；未改动生产部署包。`docs/versions/v0.9/` 为任务资料副本。

## 实测与未完成矩阵

| 项 | 现有证据及限制 |
| --- | --- |
| A01 | 独立 PostgreSQL 15494、API 18194、Vite 15194；唯一一次真实获准样例运行 （本机记录） 五阶段成功，Evidence `is_synthetic=false`，解释 `local_rules`。保留本机私有证据 `storage/v09/real-attempted.json` 和 `storage/v09/evidence/real-run.json`（不提交）。未配置外部解释服务，代码路径不调用该服务；没有网络级外发计数仪，不能声称实测网络调用计数。浏览器已打开结果，但完整从样例选择到启动的浏览器链尚未完成。 |
| A02 | 合成 PNG/JPEG 经隔离真实 API 建立输入、读取预览、确认均为 200；不可解码文件 400；前后 Run 数均为 1。见 `storage/v09/evidence/a02-api.json`。浏览器验收由 Lead 进行中。 |
| A03 | 单元测试覆盖零、缺项、非零、四位展示及原值；真实 Run 结果可读。刷新一致性与旧快照未完成端到端核查。初始真实 Run 保存的旧原稿导致五项 `numeric_text_review` 提醒，保持不变。新说明不复述具体数值；对保存的 Evidence 单独回放，新 Check 无告警且五值不变，未重跑 CV，见 `storage/v09/evidence/replay-rules.json`。 |
| A04 | Lead 在 Ego Lite 分别以 1440×900 和 390×844 点验五个抽屉、无横向溢出及 5/5 原文定位；见 `storage/v09/evidence/lead-a04.json`。 |
| A05 | 单元测试覆盖加载、未配置、条目缺失、读取失败后重试及切换迟到响应；独立 API 进程与临时目录验证未配置 503、缺项 404、读取错误 503、修复后重试 200，期间 Evidence 可读（`storage/v09/evidence/a05-api.json`）；真实浏览器异常状态尚未验收。演示脚本复跑两次均因 18195 已有监听者失败；18195/18196 的监听进程未触碰，已通知 Lead，停止重复尝试。 |
| A06 | Lead 用真实隔离 API 测试匿名、账号 B、账号 A 对 Run、知识、草稿、版本 head 分别为四路 401、404、200。浏览器中 A 的知识请求等待时跨标签退出，页面回到登录；B 访问 A 的 Run 未显示 A 的内容。组件测试模拟忽略中止的迟到结果，在切换身份后不展示旧内容；浏览器未完整模拟迟到成功响应。 |
| A07 | 现存真实 Run 上 API 验证草稿同步与读回、正式保存 201、历史及固定报告 JSON 200；知识五次读取前后 Run、草稿、版本数不变，见 `storage/v09/evidence/a07-api.json`。在独立 PG 15498 用升级前 c242355 代码生成合成 Run、保存报告并记录 JSON，再用 v0.9 候选读回，完整快照相等，包括原稿、内容和排队状态 Check；见 storage/v09/evidence/legacy-replay-result.json。此为合成升级回放，不等于真实旧业务报告验证。浏览器保存操作尚待完成；计数不能证明网络级模型调用。 |

## 来源台账

均为通用知识，不可据此推断本图的发现、侧别或诊断。所列摘录和字段为候选内容，记录核对日 2026-11-17。

| 标签 | 来源与摘录定位 | 许可状态 |
| --- | --- | --- |
| 肺不张 | [NCI 词典 atelectasis](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/atelectasis)，词条首句 | [NCI 内容复用政策](https://www.cancer.gov/policies/copyright-reuse)；浏览器已打开并定位。 |
| 心影增大 | [Belde 等，Medicine 2025;104:40(e45062)](https://pmc.ncbi.nlm.nih.gov/articles/PMC12499798/)，第 1 节 Introduction 第六段 | 论文标明 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，抽屉标注作者、许可和中文改写。 |
| 积液 | [NHLBI 胸膜疾病](https://www.nhlbi.nih.gov/health/pleural-disorders/types)，2022-03-24，What is pleural effusion 首句 | [NHLBI 内容使用说明](https://www.nhlbi.nih.gov/about/contact/trademark-branding-and-logo)；仅引文字，不复用页面另有版权标记的插图。 |
| 气胸 | [NCI 词典 pneumothorax](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/pneumothorax)，词条首句 | 参照 NCI 内容复用政策；Lead 浏览器已定位。 |
| 肿块 | [NCI 词典 mass](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/mass)，词条末句 | 参照 NCI 内容复用政策；Lead 浏览器已定位。 |

## 自动检查

- API：`PYTHONPATH=apps/api/src …/python -m pytest apps/api/tests -q`：106 passed、89 skipped（数据库等需配置的测试未算通过），1 项依赖弃用警告。
- 前端：`npm test -- --run`：17 files、205 tests passed；`npm run lint` 通过；`npm run build` 通过，Vite 大包警告。测试中发现新增按钮次序导致原依据测试失败，恢复依据按钮顺序后通过。
- 后端新增知识测试使用模拟身份和数据库，不能等同真实隔离环境授权验收。

## 下一步

完成 A02、A05–A07 剩余浏览器验证，补全截图和重现步骤，再交 Lead 独立复核。不得重新运行真实 CV，除非另有授权。生产部署是另一并行包，不在本候选或本报告范围内。

## Dev 交接时的知识抽屉关闭修复

Lead 指出滑入期间的鼠标命中问题；Dev 观察到加载完成而按钮仍在视口外时，可信鼠标事件落到页面根元素，并未触达按钮。仅在 `KnowledgeDrawer.tsx` 为面板关闭出现、进入、退出动画；未修改 mask、焦点、关闭回调或其他抽屉。

Vite 服务最初返回缓存的旧组件，重启 15194 后确认服务内容包含 motion 配置，再进行 Ego 可信鼠标复测：1440×900 与 390×844、心影增大及积液各在内容出现后立即关闭和稳定后关闭，8/8 次点击事件 `isTrusted=true`、命中关闭按钮并实际隐藏；每种宽度下随后打开肺不张成功。机器可读记录 `storage/v09/evidence/drawer-close-fix.json`。知识组件测试 5 项通过，前端 build 通过（保留既有大包提示）。仅用已存 Run，未调用真实 CV。此结果等待 Lead 独立复核。
