# v0.4 A：入口、契约与隔离验证

2026-11-15 · Dev 自检，供 Lead 审查；不是独立验收或 B 包完成。依据 [v0.4 计划](../../versions/v0.4-plan.md) §3、§5、§6 与 [样例准入记录](../../versions/v0.2-samples.md)。候选基线 `7e801b28a154a254a8b922cc431aeeb9481a2bc3`；工作区已有其他未提交内容，本次未改动代码或既有文档。仅使用新的隔离 PG、合成图、CPU 替身和 HTTP MockTransport；未调用真实模型或外部服务。

## 七格输入矩阵与现状

| 输入 | 准入／现状证据 | A 包本次结果 | 后续真实链 |
| --- | --- | --- | --- |
| 样例 1 | 副本 SHA-256 `b33dee926ed7fddce24ff8c215cf12c33da9e771687b0186d0fe23de14daf0d3`；唯一已有 v0.3 真实 CV 应用证据 | 本次未运行该真实图及真实 CV；核对代码限制 | B 复测同一应用入口及完整链 |
| 样例 2 | 副本 SHA-256 `40932670ab3d863494fe3d8af4185f84e94da885c879344fcfa60d3addc3a9d8` | 本次未运行真实图；当前 CV 拒绝 | B 待实现并实测 |
| 样例 3 | 副本 SHA-256 `fee4bb29c177aa9315b0a8cc39a8204d2a1fab10ee62cac8f86dcdb2fa2b4c5d` | 本次未运行真实图；当前 CV 拒绝 | B 待实现并实测 |
| 样例 4 | 副本 SHA-256 `2592a89ed56fa2e3fc5896eb8ee4fa664426d6933e1e0e9f340213eee8a9abc9` | 本次未运行真实图；当前 CV 拒绝 | B 待实现并实测 |
| 样例 5 | 官方 NIH 归档替代副本 SHA-256 `2781da704e020157ffd590080fce49e695664c08777e84b747fff4adc54ff88d` | 本次未运行真实图；当前 CV 拒绝 | B 待实现并实测 |
| 上传 PNG | 应用按内容解码，规范化保存私有 PNG | 合成 PNG 经上传、确认、启动，替身五阶段成功；模拟错误与重试成功 | B 用已准入副本本地派生 PNG，记录源副本散列、派生方法及结果散列，跑真实链 |
| 上传 JPEG | 解码后转为私有 PNG；JPEG 原本有损，不能声称与源像素一致 | 合成 JPEG 同上，替身五阶段成功；模拟错误与重试成功 | B 从已准入副本本地编码，记录来源、编码参数、派生散列及质量损失，跑真实链 |

五张 1024×1024 副本的来源、元数据和散列依据 Lead 的 §6 既有核对，本次没有重新下载或重新验证原始归档。1–4 的官方来源链以既有本地登记为限，5 有官方归档提取记录；本地研究准入不等于公开传播许可。上传派生只采用已经获准的副本，不引入新患者图片。上述两种上传的合成测试不是 B 的真实输入验收。

## 复用点、限制与交接

- `image_routes.py` 的样例清单、私有暂存、本人确认与记录、`images.py` 的统一解码可复用。单输入最大 10 MiB、16,000,000 像素；PNG/JPEG 单帧，去元数据并处理 EXIF 方向，16 位灰度保值，16 位彩色或带透明信息的 PNG 拒绝。超大、损坏、GIF、多帧及文件落盘失败已有测试；恰好等于上限的边界未单独实测。
- `cv_adapter.py` 同时要求 `source_kind=sample` 和样例 1 原始散列；`scripts/probes/v03/cv_worker.py` 又固定该图散列，因此只改一处仍不能实现 B。后者还校验模型清单、权重、张量及输出，并使用灰度、224×224 双线性缩放和除以 255。B 应在保留输入身份、私有副本散列校验及模型约束的前提下统一处理，不能冒用样例 1 的散列。真实多输入适用性与内容由后续实际验证。
- `research.py` 沿用 prepare → cv → evidence → explanation → check、Attempt 和 owner 绑定；`run_contract.py` 固定五项及原始值；`explainer.py` 最小字段为引用、标签、分数，响应校验和工程核对可复用。Evidence 原值与解释对应关系、图间防串及真实解释内容需 B/C/D 实测。
- 暂存配额现有每用户 5 个待确认、1 GiB，未确认输入 24 小时过期；这些是代码现状，不是此次容量压测结论。

## 阶段、失败和恢复契约

| 阶段／状态 | 当前处理和验证 | 未闭合 |
| --- | --- | --- |
| prepare | 核验私有文件与保存散列；成功后复用 | 文件/数据库故障的端到端账本归 C；本次文件原子替换失败为单元注入 |
| cv | 真实子进程 `timeout=120` 秒；固定输入和配置校验 | `TimeoutExpired` 与其他子进程错误均归并 `cv_unavailable`，不向用户区分超时；120 秒真实等待及真实 CV 性能未测 |
| evidence | 从 CV 结果形成固定五项；上游成功后重试不重复 | 真实多输入及内容复核归 B |
| explanation | HTTPX 配置 30 秒超时参数，超时映射 `explanation_timeout`，其他服务错误为 `explanation_unavailable`；模拟两者失败后恢复 | HTTPX 参数不是整条操作严格墙钟上限；本次使用立即抛出的 MockTransport 超时，未等 30 秒或调用 Qwen |
| check | 检查解释结构和引用；成功后持久化 | 不代表医学正确，真实内容与定位归 B/D |
| queued / running / failed / interrupted / succeeded | 阶段与运行可持久化；仅本人显式 retry，使用同一 Run 和 UUID `Idempotency-Key`；成功阶段不重做 | 测试覆盖隔离最小恢复；真实服务重启、中断、重复点击、迟到回执和并发账本归 C |

外发默认关闭；实际外发需要明确装配并有绑定 Run、证据指纹的一次性许可，许可包含失败在内只消费一次。测试 MockTransport 的重试不等于真实外发获得新许可。代码没有发现统一的显式重试次数上限；由 Lead 决定后续范围和限制，不在 A 包自行新增。选择和确认不应启动模型；B 应对每格实际核验。

## 隔离测试结果与测量

在 `127.0.0.1:15435/vision_app` 新建独立 Docker PostgreSQL 容器和数据卷，对其执行 `python -m medical_vision_api.manage migrate`；未连接或迁移 `15432` 业务库。测试登录用户、PNG/JPEG 均为合成夹具；测试运行 UUID 和密码均为临时值，不纳入报告。`VISION_LOCAL_HTTP=1` 下仅指定的合成图散列启用 CV 替身；解释使用 `httpx.MockTransport`，默认装配另有阻止外发测试。TestClient 会在返回前执行后台任务，与真实浏览器请求时序不同。

- 使用项目环境运行 `python -m pytest -q apps/api/tests/test_research_integration.py apps/api/tests/test_image_processing.py apps/api/tests/test_cv_adapter.py apps/api/tests/test_explainer_adapter.py apps/api/tests/test_research_explainer_service.py apps/api/tests/test_run_recovery.py --durations=8`：**38 passed**，1 条 TestClient 弃用警告；pytest 报 1.06 秒，整命令墙钟 1.32 秒。macOS `/usr/bin/time -l` 在报告系统统计时提示 `sysctl kern.clockrate: Operation not permitted`，因此不将该包装命令退出码当作 pytest 失败或资源测量结果。
- 临时复制现有集成测试，只将夹具编码、文件名和 MIME 从 PNG 换成 JPEG：**4 passed**，1 条同样警告；pytest 1.05 秒，进程测得墙钟 1.151 秒、最大 RSS 98,779,136 字节。隔离 PG 单次 `docker stats` 快照 25.11 MiB、CPU 2.18%；不是峰值，也不是模型负载或容量结论。
- PNG 和 JPEG 的 `none/status/timeout` 三种情形都完成五阶段或由模拟 503/ReadTimeout 显式重试恢复；测试断言原 Evidence 不变，prepare/cv/evidence 各 1 Attempt、失败解释 2 Attempt、check 1 Attempt。MockTransport 核对外发负载只有五项的 reference/label/score，不含原文件名；另一测试验证默认应用不调用外部 adapter。
- 隔离库中 8 个测试运行的 Attempt 数据：prepare 成功 8 次 0.0023–0.0029 秒；CV 成功 8 次 0.0019–0.0031 秒；Evidence 成功 8 次 0.0018–0.0027 秒；解释失败 6 次 0.0019–0.0024 秒、成功 6 次 0.0020–0.0028 秒；check 成功 6 次 0.0018–0.0032 秒。范围是数据库 `finished_at-started_at`，覆盖合成桩/模拟服务和数据库操作，不代表真实模型、网络、用户等待时长；另两个默认外发拒绝运行没有 check。

没有进行浏览器 UI 复测或 v0.4 真实七格；D 继续跟踪 v0.3 的 390px 菜单 Enter 间歇差异，以及真实系统隐藏后恢复可见的未观察项。A 自检不替代独立验收；请 Lead 审查重试上限、资源边界和 B 的实际外发授权后再派下一包。
