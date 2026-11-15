# v0.4 B：本地真实 CV 七格与替身解释

2026-11-15 · 本地七格及真实解释链路通过 Lead 独立复核。真实回包的正文复核发现显示风险，交 D 收口。模型分数未经校准，仅供研究。

## 实现和安全边界

- `apps/api/src/medical_vision_api/cv_adapter.py` 不再把样例 1 固定为唯一输入，接受由现有本人确认记录读出的 sample/upload 私有输入；通过 `private_file` 构造路径，将数据库保存散列传给 worker。客户端无法在运行请求中指定路径或散列。仍需配置绝对路径的专用解释器、manifest、权重，120 秒子进程上限不变。
- `scripts/probes/v03/cv_worker.py` 在读取实际图片时校验传入的服务端保存散列；manifest、权重、架构、五项顺序、预处理、输出值校验不变。未提供新参数的直接 worker 命令仍默认固定样例 1 散列；测试已复验旧探针结果。
- 现有样例清单的 approved、路径与文件散列检查、暂存内容归一化、本人确认及运行归属、prepare 保存散列检查、阶段幂等和 Evidence 单 Run 记录沿用。文件在 prepare 后被替换时，worker 仍会根据记录散列拒绝；用合成图及权重在 worker 测试中验证，替换后 `torch.load` 未被调用。
- 记录的输入字段在现有应用路径中创建后不提供修改入口；现有数据库 schema 没有针对 `vision_image_inputs` 添加不可变数据库规则，本包没有修改数据库策略。Evidence 表现有禁止更新和删除规则保留。具备数据库直接写权限的操作不属于本次应用入口隔离证明。
- 外部解释默认关闭的装配未修改；测试注入的解释来源为 `test_transport`，不是 Qwen 或真实外发。超时显示、并发、重启、窄屏及定位仍归 C/D。

## 七格结果

新建隔离库后通过应用 API/TestClient 实际登录、逐格选择/上传、预览、本人确认、显式启动并读回。确认重复返回同一记录，选择和确认后数据库 Run 数及 MockTransport 调用数未增加；重复启动返回同一 Run。每格五阶段成功，CV/Evidence 均为真实本地模型，`is_synthetic=false`；五项均有数值，解释由本地替身生成并标注 `test_transport`，Check 无 issue。测试逐一核对记录与 Evidence 输入/保存散列、Run/记录关系、每 Run 一条 Evidence 和读取结果。临时记录标识和五项原值保存在本机 Git 忽略目录。 [逐格散列、阶段耗时及结果摘要](matrix.json)

| 输入 | 原始输入 SHA-256 | 保存 SHA-256 | CV 秒 | 五阶段 |
| --- | --- | --- | ---: | --- |
| 样例 1 | `b33dee926ed7fddce24ff8c215cf12c33da9e771687b0186d0fe23de14daf0d3` | 同输入 | 0.691 | 成功 |
| 样例 2 | `40932670ab3d863494fe3d8af4185f84e94da885c879344fcfa60d3addc3a9d8` | 同输入 | 0.622 | 成功 |
| 样例 3 | `fee4bb29c177aa9315b0a8cc39a8204d2a1fab10ee62cac8f86dcdb2fa2b4c5d` | 同输入 | 0.621 | 成功 |
| 样例 4 | `2592a89ed56fa2e3fc5896eb8ee4fa664426d6933e1e0e9f340213eee8a9abc9` | 同输入 | 0.624 | 成功 |
| 样例 5 | `2781da704e020157ffd590080fce49e695664c08777e84b747fff4adc54ff88d` | 同输入 | 0.623 | 成功 |
| 样例 2 派生上传 PNG | `40932670ab3d863494fe3d8af4185f84e94da885c879344fcfa60d3addc3a9d8` | 同输入 | 0.626 | 成功 |
| 样例 3 派生上传 JPEG | `54247e42dbc440d81326eb79f2213948273412ec5c4e3c9406df5bb4ce8d4df1` | `84316afca743fef4643312bea508a22b13cc4e9981c32ec5336664ac24c5cb54` | 0.628 | 成功 |

模型为 `v0.15-five-label-cnn-v2`，预处理 `grayscale-bilinear-224-div255-v1`。派生方法：用 Pillow 对样例 2 副本 `convert("RGB")` 后保存 PNG；本机生成字节与源副本相同，因此样例 2 与派生 PNG 原始分数也相同，但其记录、Run 和 Evidence 行各自独立。样例 3 副本以 RGB、JPEG `quality=95, subsampling=0` 生成，属有损编码，上传后应用规范化为私有 PNG。其余不同样例的五项数值不相同，记录绑定逐格单独核对。未把源图、派生图或私有副本加入仓库。

以上 CV 时长来自 PostgreSQL Attempt `finished_at-started_at`，TestClient 在请求返回前执行后台任务，不是浏览器交互延迟或容量保证；各阶段细项和启动请求墙钟见 JSON。七格串行且仅本次运行一次；未进行压力测试。Lead A 包已有独立选择/确认零 Run 核验，不以本次 Dev 自测替代独立验收。

## 复验方法

使用一个新建、仅本次使用的 PostgreSQL `127.0.0.1:15435/vision_app` 与独立卷及随机凭据，执行本项目 `medical_vision_api.manage migrate`；不要连接 15432。七格脚本会拒绝非上述目标；`--work` 必须是空的临时目录。`VISION_V03_INTEGRATION_URL` 需由操作者仅在本地设置为隔离数据库连接；不要打印或提交凭据。以下为本机对应命令，模型工件来自准入登记的只读来源，并由 worker 固定 SHA-256 校验：

```sh
export PYTHONPATH="$PWD/apps/api/src"
export VISION_V03_CV_PYTHON="$PWD/storage/probes/v00/baseline/env/bin/python"
export VISION_V03_CV_MANIFEST=/Users/winkle/project/medical_ai/medical-imaging-data/runs/v015-final-20261012-001-output/final.manifest.json
export VISION_V03_CV_WEIGHTS=/Users/winkle/project/medical_ai/medical-imaging-data/runs/v015-final-20261012-001-output/final.weights.pt
# VISION_V03_INTEGRATION_URL 指向新建的隔离 15435 数据库。
mkdir -m 700 /private/tmp/vision-v04-b-matrix
storage/envs/api/bin/python scripts/probes/v04/real_inputs.py --work /private/tmp/vision-v04-b-matrix
```

`real_inputs.py` 仅将派生结果放在内存中，私有处理图片和 `results.json` 写入指定目录；它创建随机测试用户、确认记录和 Run，执行前应确保隔离库可丢弃。报告中的 JSON 是本次运行的摘录；重跑的随机 ID、时间和数值可能因环境不同而变化。完成后只删除此次容器、卷、临时目录和凭据。

本轮同一代码复跑：

- 指定隔离库运行 `PYTHONPATH=apps/api/src storage/envs/api/bin/python -m pytest -q apps/api/tests`：**67 passed**，含已有隔离 PG 集成测试和 adapter 七个输入类别测试；有 TestClient/httpx 弃用提示。
- `storage/probes/v00/baseline/env/bin/python scripts/probes/v03/test_cv_worker.py`：**1 passed**，包括图片变更后的散列拒绝；环境有 PyTorch 缺少 NumPy 提示。
- 使用旧式参数调用 `cv_worker.py --manifest <获准 manifest> --weights <获准权重> --image <样例 1>`，无需 `--image-sha256`：成功，五项数值与七格样例 1 一致。
- `ruff check apps/api/src apps/api/tests scripts/probes/v04/real_inputs.py` 和 `mypy --cache-dir storage/cache/mypy apps/api/src`：通过；前端 `npm run lint`、`npm run typecheck`、`npm test`（**35 passed**）及 `npm run build`：通过，构建保留既有大包提示。

本包不包含真实解释内容评审、实际外发授权、真实超时等待或新患者图。真实 Qwen 矩阵由 Lead 另行安排；C/D 的失败恢复、迟到/并发、390px Enter 间歇和系统隐藏后恢复可见仍待核验。

## Lead 独立复核

另建隔离 PostgreSQL 15440，沿正式 API 串行运行五张样例及样例 2 派生 PNG、样例 3 派生 JPEG。确认后为零 Run，显式启动后七格的本地 CV、非合成 Evidence 和测试传输解释均完成。每格检查输入散列、五项原值与替身实际收到的引用、标签和分数逐项一致，并再次读取同一 Evidence。样例 1 五项原值与 v0.3 真实留档一致。CV Attempt 为 0.621–0.838 秒，含后台任务的 TestClient 运行及校验墙钟为 0.670–0.902 秒。两处 CV 代码在独立运行前后散列一致，未复测真实网页或真实百炼，隔离资源已清理。采用 EXP-002、EXP-004、EXP-006、EXP-007 的验证方法。

## 七格百炼真实应用复验

- Owner 在本对话批准七格各一次，正式审批通过。默认装配重建七格 Evidence，与 Dev 留档逐值相同。通过实际重试 API 逐一装配绑定该 Run 和该 Evidence 的一次性许可，发出 7 次请求，每格 1 次。业务数据仅五项引用、标签和原始分数。模型为 `qwen3.8-flash`，JSON 对象，关闭思考、非流式，输出上限 512。未自动重试。
- 七次均 HTTP 200、正常停止、五项解释。上游各一次成功 Attempt，重试前后同一 Run 与 Evidence，七格五阶段完成，工程核对无已定义冲突。百炼报告输入共 2022 tokens、输出共 1976 tokens。响应正文、原值及脱敏回执留在 Git 忽略目录。
- 关闭外发装配，重启隔离 PostgreSQL 和默认 API。Ego Lite 在 1440px 与 390px 对七格共 14 次回看，均显示五阶段、五项 Evidence、外部解释来源及工程核对结果，图像四边位于查看器内，页面无水平溢出。实测等待边距过渡结束。隔离前端使用 Origin 转写代理，该步骤只计网页及回看验证。
- EXP-008 人工检查 35 项正文，发现部分措辞将研究模型分数写成已观察到的影像迹象，还有一次推断了缺少来源支持的部位。工程结构核对没有报告这些语义问题。D 需将证据定位和解释正文局限做清楚，并用留档离线复验。当前真实授权额度均已使用。
