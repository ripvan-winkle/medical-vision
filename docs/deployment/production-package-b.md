# Medical Vision 生产运行包 B（待独立验收）

这是构建和运行合同，不代表已部署或可对真实用户开放。目标：腾讯云静态前端同源 `https://vision.winklelabs.com`，云端 Caddy 对 `/api/*` 保持前缀并经 Tailscale 代理到 P100 VM 的 `100.112.38.99:18181`。本包不安装或配置云端 Caddy/Tailscale。Vision 使用自己的账号、会话和 PostgreSQL，Medical LLM 独立运行。

## 构建与服务合同

在仓库根目录、可用 Docker Buildx 的 Linux amd64 构建机执行：

```sh
docker buildx build --platform linux/amd64 -f deployment/production/Dockerfile.api -t vision-api:review --load .
docker buildx build --platform linux/amd64 -f deployment/production/Dockerfile.web -t vision-web:review --load .
```

API 为 Python 3.12，入口 `medical_vision_api.production:create_production_app`，容器端口 18181、单 Uvicorn worker；镜像内 `/opt/vision-cpu/bin/python` 为独立 CPU Python，`/app/scripts/probes/v03/cv_worker.py` 为固定 worker。前端为 Node 22 构建、nginx 静态服务端口 8080；`/api/` 在静态容器返回 404，必须由上游 Caddy 优先代理到 API。Dockerfile 默认固定基础镜像摘要；CPU 依赖按版本固定但尚未用包哈希锁，不能宣称供应链完全可复现。构建需要访问镜像和依赖源。

`deployment/production/compose.yaml` 是 P100 侧合同，隔离 PostgreSQL 服务 `db`、用户/库 `vision_app`、独立数据库卷 `vision_db` 和影像卷 `vision_images`。不暴露数据库端口；API 留在 internal 网络；一个独立 nginx 入口代理将 18181 只发布到显式给定的 VM Tailscale 地址，不能配置公网或 `0.0.0.0`。入口代理同时连接入口网络与 internal 网络；API 默认没有外网出口。Docker 默认网络为 internal；独立运维应在主机防火墙和 Tailscale ACL 再限制可访问的云端 Caddy。Compose 的 image-init 仅调整新建影像卷属主；迁入已有卷前须人工核对。

```sh
export VISION_API_BIND_ADDRESS=100.112.38.99
export VISION_MODEL_DIR=/absolute/path/to/approved-model
export VISION_SAMPLE_DIR=/absolute/path/to/approved-samples
export VISION_DB_SECRET_FILE=/absolute/path/to/private-db-password
export VISION_INITIAL_ACCOUNTS_SECRET_FILE=/absolute/path/to/private-production-accounts.json
# 审阅配置；不将 secret 内容放入命令行、环境值、Git 或日志。
docker compose -f deployment/production/compose.yaml config --quiet
docker compose -f deployment/production/compose.yaml build api image-init
docker compose -f deployment/production/compose.yaml up -d --wait gateway
```

数据库密码文件挂载为 `/run/secrets/db_password`，`Settings` 使用生产专属数据库连接。另准备仅含 `superadmin` 和 `adminuser` 两个键的生产私有 JSON，值为各自获准的 6–256 字符密码。初始账号文件设为 `0600`，挂载到 `/run/secrets/initial_accounts`，仅初始化和登录验证任务读取。文件权限须允许容器 UID 10001 读取。请在目标 Docker 上确认映射和权限，Compose 文件型 secret 的 `uid/gid` 参数不负责主机权限。

部署顺序为 PostgreSQL 就绪、`account-init` 迁移并核对两号、API 就绪、`account-verify` 通过内部 API 验证两次登录和身份，再开放 gateway。已有环境升级先按维护流程停写并完成成套备份。缺文件、配置错误或既有账号冲突时，查看 `docker compose -f deployment/production/compose.yaml logs account-init account-verify`。修正私有配置或由运维确认账号归属后显式处理该号，再执行同一部署命令。重跑保留既有密码、ID、状态和业务数据。需要重建已退出的校验任务容器时，可在维护窗口执行 `docker compose -f deployment/production/compose.yaml rm -f account-init account-verify`，再重新部署。

`/api/health` 检查存活，`/api/ready` 检查数据库连接。内部登录通过后，仍需要在实际 HTTPS 入口用两个独立会话核对登录、身份与账号管理权限，再签收生产环境。固定 origin `https://vision.winklelabs.com`、`VISION_LOCAL_HTTP=0`，登录 Cookie 为 host-only、HttpOnly、Secure。

`VISION_MODEL_DIR` 只读挂载到 `/model`，需 `manifest.json` 和 `weights.pt`；`VISION_SAMPLE_DIR` 只读挂载到 `/approved-samples`，需 `manifest.json` 与五个清单引用的普通文件。生产工厂检查模型 manifest 固定 SHA-256、五个样例 ID/来源和文件哈希；不在启动时读取权重，worker 实际运行时才按固定哈希验证权重、清单和图片。注册的五例在代码中有固定哈希；生产使用权、来源、去标识及适用范围必须另行核验，此处不把既有本地授权扩展为生产许可。不要将模型、样例、真实影像或密钥打进镜像。

`VISION_RUN_CAPACITY=3` 表示最多一个执行中的研究运行加两个待执行；每次开始/重试在 PostgreSQL 事务锁内准入，达到上限返回 HTTP 429 与 Retry-After；数据库会话锁将整个运行串行化。队列仍由有限准入配合现有 BackgroundTasks 实施，不是持久任务队列；进程重启时按原规则标记遗留运行中断。当前部署限定一个 API 副本、一个 worker，禁止并行滚动升级/双实例启动；尚未验证故障时的多副本恢复与生产压力。

## 解释服务：默认关闭

基础 Compose 固定 `VISION_EXPLANATION_ENABLED=0`，没有密钥、许可或未建立受控网络时不外发。未启用时真实 CV 成功后解释阶段会明确失败，不伪造解释。只有单独授权后，才可合并 `deployment/production/compose.explainer.yaml`，设置已允许的百炼 HTTPS 端点、模型及只读文件 secret；其 `vision_approved_egress` 是**外部预先存在**的网络，需云端基础设施单独配置出站目标限制，本包不创建或打开公网。

每次拟调用需在对应 Run 的 Evidence 已保存后，由受信运维逐次授权：

```sh
docker compose -f deployment/production/compose.yaml run --rm --no-deps api python -m medical_vision_api.production_permits fingerprint RUN_ID
# 核对 Run、授权范围及输出的 evidence hash 后，单独执行：
docker compose -f deployment/production/compose.yaml run --rm --no-deps api python -m medical_vision_api.production_permits grant RUN_ID EVIDENCE_SHA256
```

一次 grant 只允许匹配 Evidence 的一个当前 explanation Attempt，先在 PostgreSQL 原子持久消费再请求；失败、超时、回执未知都消耗这次额度，系统不自动重试，后续尝试必须重新审核授权。这里限制调用**次数**，不提供金额或 token 的全局计费上限；供应商侧额度及网络白名单需要单独配置。发送内容仅固定提示词与五项 `reference`、`label`、`score`，不发原图、路径、账号或记录 ID。未在本包发起真实百炼调用。

## 公网通用教学追问

使用 `deployment/production/compose.followups.yaml` 显式启用。将 `VISION_FOLLOWUPS_CONFIG_DIR` 指到生产 API 的私有配置目录。只有 API 挂载该目录，容器内路径是 `/run/vision-followups`。目录内的配置和私有文件由容器 UID 10001 所有，文件权限为 `0600`。该增补配置使用预先批准的 `vision_approved_egress` 网络。启用前从生产 API 命名空间检查获准目标的 DNS 和 TLS。

直连 Qwen 的 `config.json` 写入 `{"qwen_env_file":"/run/vision-followups/qwen.env"}`。私有 `qwen.env` 采用既有的 `VISION_EXPLAINER_BASE_URL`、`VISION_EXPLAINER_MODEL`、`VISION_EXPLAINER_API_KEY` 三项。配置和调用路径独立于整图解释。可选的 `revoked_owners_file` 指向包含 `owners` UUID 数组的私有 JSON。本人获准内置样例只发通用教学内容。当前影像和适用范围之外的问题由本机规则处理。

配置知识增强时，在同一个 `config.json` 增加以下字段。域名由运维替换为从 Vision API 容器可达的 Medical LLM 专用 TLS 入口。需要私有 CA 时，保留 `knowledge_ca_file` 并挂载 PEM，其他情况下省略该字段并使用系统信任链。v0.55 生产 API 的 `VISION_KNOWLEDGE_SUBMISSION_ENABLED` 默认是 `1`。发布前核对 Medical LLM RAG 的实际入站及用户许可。维护时可设为 `0` 暂停新知识请求，保留已配置身份对原回执和原文的读取能力。

```json
{
  "qwen_env_file": "/run/vision-followups/qwen.env",
  "knowledge_base_url": "https://vision-knowledge.internal.example:8443",
  "knowledge_client_file": "/run/vision-followups/knowledge-client.json",
  "scope_secret_file": "/run/vision-followups/knowledge-scope.hex",
  "knowledge_ca_file": "/run/vision-followups/knowledge-ca.pem"
}
```

`knowledge_client_file` 使用 Medical LLM 服务端签发的低权限 `query`、`actor_signing` 和既有 `api_loopback` 交接格式。生产的 `query` Bearer 至少 32 字符。生产实际连接 `knowledge_base_url`，仍校验证书与主机名。`scope_secret_file` 保存 Vision 独立的 32 字节十六进制密钥，保留原密钥才能用同一签名作用域读取旧引用。Qwen 与知识增强分别配置。只关闭知识增强时，移除全部 `knowledge_*` 和 `scope_secret_file` 字段，重建 API，保留仍需使用的 Qwen 配置。

```sh
docker compose -f deployment/production/compose.yaml -f deployment/production/compose.followups.yaml config --quiet
```

合并配置后，Vision 运维从目标 API 容器验证 TLS 和新操作 ID 的签名只读查询，预期收到 JSON `404 OPERATION_NOT_FOUND`，且服务端确认零生成准入。由 Medical LLM 运维核对低权限身份、E3 NHLBI 资料修订和目标 Milvus 索引。本版 Vision 无数据库迁移。最新只读盘点中，腾讯云 Medical LLM 业务库已是 `20261124_0035`，该版本的独立知识启动器仍要求共享库 `20261123_0032`。使用共享库前先在恢复副本确认启动契约和旧引用；使用独立库则核对所选实例自身的版本、资料和索引。随后用普通账号从公网样例验证真实 Qwen、知识增强首问与沿轮出处，并逐轮对账。部署后的正式证据应来自实际 API 容器和公网入口。

恢复到本机模式时，用基础 Compose 和仍需保留的其他增补配置重建 API。应以新的普通账号样例轮次验证来源和结果，健康端点只证明服务存活与数据库连通。

## 一致性备份与隔离恢复

必须先停止所有应用写入（包括 API、后台检查与运维写入），确认无执行中的请求，并保持数据库单实例；仅在这一静止窗口中同时备份 DB 与对应影像卷。单独备份数据库或在线分别拷贝不保证一致。以下为运维执行示意，`BACKUP_DIR` 必须是权限受限、足量的独立目录：

```sh
# 维护窗口：用户已获通知、云端入口已停止转发；此命令会停止 API。
docker compose -f deployment/production/compose.yaml stop api
umask 077
docker compose -f deployment/production/compose.yaml exec -T db pg_dump -U vision_app -d vision_app -Fc > "$BACKUP_DIR/vision-db.dump"
docker compose -f deployment/production/compose.yaml run --rm --no-deps --entrypoint tar api -C /private-images -cf - . > "$BACKUP_DIR/vision-images.tar"
```

对两件工件、数据库迁移版本和备份完成时间建立校验清单，安全加密并异地保存；另行保存 secret 的安全恢复流程，不将 secret 放进 DB dump、镜像包或公开报告。只有确认两件备份及清单成功后再按授权恢复流量。

恢复必须在全新、隔离、空的数据库及影像卷演练，绝不对现有生产卷或其他项目执行清理：先在隔离实例创建空库和空卷，再 `pg_restore --exit-on-error --no-owner --no-privileges` 恢复 dump，并用受限容器将可信归档解到空影像卷；核对迁移版本、记录到文件的完整性及哈希、本人/异号访问、草稿/版本和导出，再由用户授权是否切换。归档解压前应核验路径和摘要，防止目录穿越；迁移、保留期或业务数据不在恢复时擅改。本包尚未完成恢复演练，以上为待实际验证的流程，不是恢复成功证据。

## 测试边界

见 [实施计划与验收合同](production-package-b-plan.md) 及交付记录。Linux amd64 镜像运行在本机 ARM Docker 的模拟层，不等于 P100 原生 Ubuntu 部署成功。无真实模型、真实样例、外部调用、云端访问或上线证据；网络连通、TLS、密钥交付、模型合法使用、负载和备份恢复均需后续分别验收。
