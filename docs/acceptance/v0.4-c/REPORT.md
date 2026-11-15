# v0.4 C：异常恢复与防串 Dev 自检

2026-11-15。仅 C 包；待 Lead 独立验收。使用新建隔离 PG `127.0.0.1:15435`、合成图、合成 CV 和本地解释替身；不读取 Qwen 配置，不发外部请求、不触碰 15432 业务库。沿用 B 包工作区及 Lead 的未提交材料，不改 PRD、Lead 计划，不新增迁移或安全配置。

## 复现与修复

修改前新增前端测试，复现三项失败：启动 POST 响应丢失后按钮因 `error` 永久禁用；记录的首次 Run 查询失败无重查入口；结果页 GET/轮询失败无恢复入口。新增测试当时 3 项失败、原有 2 项通过。

`apps/web/src/Research.tsx` 现提供明确的“重新查询运行状态”：启动回执未知时禁止盲目重发，先查询原记录；若查到 Run 则提供原 Run，确认无 Run 后才允许用户再次显式启动。首次查询、结果页获取或轮询错误均可手动重查。重试回执未知时继续沿用同一 UUID 幂等键；在当前浏览器标签页内将待确认键保存在 sessionStorage，跨组件重新挂载仍可复用，服务确认返回后清除。浏览器禁用 sessionStorage 时仍有本组件内内存复用，跨刷新无法保证该键，属于剩余限制。用同步引用阻止同一页面的并发点击，轮询响应使用代次过滤；记录和 Run 组件按标识隔离，切换后的迟到响应不更新新对象。未更改服务端幂等或身份规则。

前端测试覆盖丢失回执后查到原 Run、查无后手动重启、初始查询及结果页错误重查、双击只发一次、切记录迟到结果、同一未决重试的键复用及组件重新挂载后的键复用。身份已有测试覆盖同号重验、旧身份回执、同号状态保持与切号清理；本包没有改变 SessionGate。新失败场景与全部前端测试均通过。自动测试不等于对所有跨标签、断网时序的穷举。

## 隔离 API 与进程证据

`scripts/probes/v04/recovery_process.py` 和 `apps/api/tests/test_v04_recovery_integration.py` 仅允许显式指定 `127.0.0.1:15435/vision_app`；测试用户及文件均为合成夹具。MockTransport 的异常是注入的，不是实际网络调用。

| 场景 | 方法与结果 |
| --- | --- |
| 私有文件写入失败 | 对 API 暂存中的原子替换注入 `OSError`；返回 503，无残留私有文件及输入行。 |
| 数据库输入写入失败 | 在隔离 PG 连接的输入 INSERT 注入 `SQLAlchemyError`；返回 503，文件及事务均清理，无可用假记录。 |
| Run 写入失败 | 对 Run INSERT 注入数据库异常；返回 503，原记录查询到无 Run；恢复后并发两次启动均返回同一 Run，五阶段各 1 Attempt。 |
| Evidence 写入失败 | 对 Evidence INSERT 注入数据库异常；运行 failed、Evidence 为空，prepare/CV 成功保留；恢复后显式重试成功，prepare/CV 各 1 Attempt，Evidence 2 次。 |
| 解释超时与格式错 | MockTransport 分别模拟 ReadTimeout 和不合法 JSON；对应 `explanation_timeout`/`explanation_content_json`，Evidence 保留，显式重试后成功，prepare/CV/Evidence 各 1、解释 2、check 1 Attempt；重复同键不新增 Attempt。 |
| 同键、异键并发重试 | 同一失败 Run 两线程分别以相同或不同键并发重试；均返回 200，成功上游各一次、解释共两次（原失败 + 成功），无重复计算。 |
| 账号隔离 | 用户 B 与无归属 admin 对用户 A 的输入、记录、Run 和重试均返回 404；无 admin 跨对象读取例外。 |
| 实际中断和重启 | 启动独立 uvicorn，在合成解释阶段写入标记后人为阻塞；确认 Run 和阶段为 running 且 Evidence 已持久化，然后对该 uvicorn 发 SIGKILL。启动新 uvicorn 后原 Run 和阶段显示 interrupted，Evidence 与终止前一致；显式重试同一 Run 后 succeeded。数据库账本：prepare/CV/Evidence 成功各 1，解释 interrupted 1、succeeded 1，check succeeded 1。 |

进程测试中的阻塞通过测试专用装配插入，不代表真实模型耗时或真实解释服务超时。未实测宿主机断电、PG 容器断电/磁盘满、事务提交响应丢失、真实 120 秒 CV 超时；当前 CV 超时仍并入 `cv_unavailable`，未改资源阈值或声称可区分。本轮用户未要求新增真实外发许可。

## Ego Lite 页面验证

独立 API `18185`、Vite `15176`（测试代理将 Origin 固定改写为本地已配置的 `127.0.0.1:15173`），使用随机测试账号。与现有 15173 用户服务分离。Ego Lite 打开合成失败 Run，页面显示失败阶段及已完成的五项 Evidence；点击“重试未完成阶段”后，五阶段完成、相同证据可见，来源显示“本地测试替身”。

另外在同一隔离浏览器页让实际启动 POST 先完成、再用页面内测试钩子模拟响应丢失；页面显示“启动结果未知，请先查询运行状态”，点击重新查询后出现“查看研究运行”，指向原记录已有 Run。浏览器测试为桌面视口，未把它当作 D 的窄屏、视觉或所有系统切换验收。

## 验证与复现

- 隔离库上 `PYTHONPATH=apps/api/src storage/envs/api/bin/python -m pytest -q apps/api/tests`：**73 passed**（随后增加 Evidence 落库故障用例）；针对更新后的 C 集成文件另跑 **7 passed**。均有 TestClient/httpx 弃用警告。
- 前端 `npm run lint`、`npm run typecheck`、`npm test`（**42 passed**）和 `npm run build` 通过；Vite 仍提示既有大包。
- 后端 Ruff、mypy、CPU worker 合成测试和 `git diff --check` 通过；CPU 环境保留缺少 NumPy 的警告。
- 复现 API 集成测试：先创建新隔离 PostgreSQL 及随机凭据、执行项目迁移；仅在本地设置 `VISION_V03_INTEGRATION_URL` 为 `127.0.0.1:15435/vision_app`，再运行：

```sh
export PYTHONPATH="$PWD/apps/api/src"
storage/envs/api/bin/python -m pytest -q apps/api/tests/test_v04_recovery_integration.py
mkdir -m 700 /private/tmp/vision-v04-c-process
storage/envs/api/bin/python scripts/probes/v04/recovery_process.py --work /private/tmp/vision-v04-c-process
```

进程脚本会使用 18185、执行实际 SIGKILL/重启、创建随机用户和合成记录，并为浏览器复验留一个专属 API；结束后按其私有 `browser.json` 的 pid 仅停止该测试 API，删除专属目录、容器、卷和凭据。不要将随机凭据、原图或其他项目数据写入报告。本轮专属浏览器空间、服务、数据库、卷和临时凭据在交付前清理。

待 Lead 独立复验；D 仍需解释内容局限及证据定位、390px Enter 间歇和真实隐藏后恢复可见，不能把本次 C 合成验证算作这些项目完成。

## Lead 独立复验

另一套隔离 PostgreSQL 复跑后端全套 74 项通过。Ego Lite 在真实本机 API 的测试页面丢弃一次实际成功的启动响应、一次重试响应，并注入结果 GET 503。重查打开同一 Run，启动只发一次，读取恢复原 Evidence；认领同一重试意图仅增加一个键。首次跨刷新观察发现隔离 Vite 仍服务旧模块，重启并核对模块包含待确认键的存储逻辑后通过。刷新前存在待确认键，刷新后复用，收到服务回执后清理；该次只增一个重试键，上游各一次。测试装配默认禁外发。

C 通过，实测故障范围按上文保留。D 独立处理证据定位、真实正文局限及键盘与窄屏回归。采用 EXP-003、EXP-004、EXP-009、EXP-010。
