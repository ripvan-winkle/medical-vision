# v0.10 百炼首笔适配：Dev 离线交付

2026-11-18。候选 `/private/tmp/medical-vision-v10-candidate`，基线 `710c67f`，保留 V10-01～04 未提交改动。**本次没有访问真实百炼、运行真实 CV 或读取真实凭据；真实请求由 Lead 在离线独立验收后执行。**

## 实现范围

- `v10_bailian_contract.py`：独立 E/K 合约。只接受持久化的完整合成 V10-A01 五项 Evidence，并实际投影唯一焦点 `E1/肺不张/0.124857` 和固定 catalog 的 `K1` 原文首句；SHA-256、语料版次、条目标识及原文须精确匹配。发送前重新检查真实编码 HTTP body 的完整字段与数据白名单；不发送其余 E/K、URL、Run/用户、图片、文件或摘要、自由文本、草稿、历史和其他 Run。
- HTTP 固定 `qwen3.8-flash`、固定版本提示词、JSON 模式、`enable_thinking=false`、`stream=false`、最多 512 tokens、30 秒超时；复用北京兼容 endpoint 的 HTTPS 主机/路径白名单，不跟随重定向，不使用环境代理。key 仅来自当前用户拥有且不向组/其他人开放的绝对路径文件，不写入 body 或日志；启动脚本保留外部传入的 `VISION_V10_BAILIAN_BASE_URL`，不会覆盖 workspace 地址。
- `v10_bailian_once.py`：先对所登录 owner 和 Run 做数据库归属查询、校验后持久插入唯一全局首笔 `inflight`，提交后才发送。请求身份绑定 Run、Evidence 摘要、catalog 摘要、模型、提示词版本。并发、不同 Run 及进程重启不能重复领取；超时/连接异常为 `unknown`，进程中断遗留 `inflight`，均不自动重试。HTTP 非 200 记录安全的数字状态，不保存 provider 原始错误文本。
- `v10_bailian_operator.py`：独立显式本地操作工厂，普通 `create_app`/`ordinary` 不挂载外发入口。必须显式启用、回环源、专用 `127.0.0.1:15567/vision_app` 且禁止验收开关；POST 需同源登录和 Run 归属，拒绝任何自定义请求体。GET 只读状态，不调用 provider。用户使用固定生成的本地合成 A01 Run，不能通过客户端指定其他 E/K。
- 新迁移 `008_v10_bailian_once.sql` 创建持久化台账 `vision_v10_bailian_attempts`；与并行生产包潜在 007 不同号。本包没有对普通站或生产数据库执行该迁移。

返回内容仅接受 JSON `text` 与 E1/K1 引用；拒绝额外字段、引用数组中的未发送引用、缺项和异常结构。正文内扫描可拒绝 NFKC 规范化后的大写未发送引用，但目前不覆盖小写 `e99`/`k2` 等变体；已告知 Lead，需人工检查并单独决定是否加固。结构/引用通过仅标记 `pending_review`，必须由 Lead 核查正文实质及临床边界，不等同真实联调通过或医学正确。台账只存本机 Run/owner 关联、状态、安全错误码、可选 HTTP 数字状态、版本/摘要，不存 API key、请求正文、原始 provider body 或模型文字。输出只在首次响应中返回给显式调用者；若在返回前崩溃，文本可能不可恢复，但记录仍阻止重发，需人工调查。

## 离线验证

```bash
cd /private/tmp/medical-vision-v10-candidate
scripts/acceptance/v10/run_bailian_offline.sh
```

脚本自动创建并清理本轮专属临时 PostgreSQL：`127.0.0.1:15566/vision_bailian_mock`，每次随机数据库标记须匹配才允许测试清理。数据库名、端口、标记均与真实首笔库及普通站不同；`Settings.from_env` 默认也不接受此测试库名，只有测试内注入连接。凭据随机、仅临时文件，不使用真实配置。

最终 14 项离线测试通过（均为 MockTransport 或纯本地测试）：完整实际序列化 body 和 endpoint、HTTP 授权头隔离、未发送字段、模型/URL/原文/语料/原值/归属拒绝、普通工厂零外发与 GET 无副作用、并发及独立 Python 进程重启去重、不同 Run 不能绕过全局首笔、模拟进程中断保留 inflight、超时 unknown 不重发、307 不跟随和 429 状态保留、未知引用/格式拒绝、密钥权限/符号链接拒绝、操作工厂拒绝共享库及验收开关。脱敏 Mock 台账见 [离线台账](bailian-offline-ledger.json)。

后端完整 `pytest apps/api/tests -q`：122 passed、98 skipped（含未配置专用库的离线数据库用例；这些已由上面的专用脚本单独执行），1 条 Starlette/httpx 弃用警告。相关 Python 文件 ruff、mypy 通过，shell 脚本 `bash -n` 通过。

## 留给 Lead：专用首笔环境与配置

已使用 `scripts/acceptance/v10/prepare_bailian_trial.sh` 建立独立持久本机容器 `medicalvision-v10-bailian-trial-pg`，`127.0.0.1:15567/vision_app`。其合成 A01 Run 由**本地合成 CV 替身**生成并持久化，未跑真实 CV；独立测试库和 V10-04 数据库不复用此库。若环境尚未创建，运行该脚本一次；已有目录或容器时它会拒绝覆盖。

本地私有文件位于 `storage/v10-bailian-trial/`（目录 0700，账号和 DB 文件 0600）；`accounts.json` 含合成 owner 和 Run ID，`db.env` 仅 DB secret。只读验证命令：

```bash
PYTHONPATH=apps/api/src /Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python scripts/acceptance/v10/verify_bailian_trial_readonly.py
```

只读验证拦截所有非 TestClient HTTP；[准备时的记录](bailian-trial-readonly.json) 是 `not_started`、尝试行 0，Dev 未访问 provider。随后观察到首笔容器已停止且目录出现 Lead 的响应记录；Dev 未读取或覆盖，当前实际状态以 Lead 的记录为准。该脚本只适合首笔开始前使用，不应在已有真实尝试后重置数据。

Lead 独立验收并按当次授权确认后，可在本机受限 shell 设置以下**路径和已核实 endpoint**，无需修改源码；文件内容不写进命令行、日志或 Git。key 文件须为绝对路径、当前用户持有、0600 或更严格，且不是符号链接：

```bash
export VISION_V10_BAILIAN_BASE_URL='<已核实的北京 workspace compatible-mode/v1 地址>'
export VISION_V10_BAILIAN_KEY_FILE='<已有受限 API key 文件的绝对路径>'
scripts/acceptance/v10/start_bailian_operator.sh
```

上条只启动回环 `127.0.0.1:18224` 操作服务，**不会调用 provider**；后端会再次验证域名和路径。Lead 确认首笔时在另一本机终端显式执行一次：

```bash
VISION_BAILIAN_EXECUTE_ONCE=YES /Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python scripts/acceptance/v10/lead_bailian_once.py
```

辅助脚本先用私有合成账号登录，仅向回环操作服务 POST 空对象；结果独占写入 `storage/v10-bailian-trial/first-response.json`（0600）。文件可能含未经审核的模型文字，应留在受限本机；若已存在，脚本拒绝覆盖。脱敏状态和 HTTP 码持久在首笔库的 `vision_v10_bailian_attempts`，只有 owner 可通过显式操作服务的 GET 查看；`unknown`/`inflight` 的 HTTP 码为 null。任何失败、未知、中断或已存在记录都不自动重试；是否进一步处理需另行核实和授权，不应删除去重记录。

## 未覆盖

真实 API key 有效性、workspace 可达性、实际 provider 请求和输出、费用、账号数据留存期限、真实样例、生产部署及正式报告接入均未测。现有 v0.9 快照/报告和 V10-01～04 工作未覆盖；未开始 v0.11。
