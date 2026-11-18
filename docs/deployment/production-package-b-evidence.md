# 生产包 B：Dev 自测记录

基线应用 `c242355`；本包未提交。其他会话的 PRD、TASKS、README 和版本计划已有并行改动，本包没有覆盖。此记录为 Dev 自测，不是独立验收或上线许可。

## 合同与实现

- 生产工厂 `medical_vision_api.production:create_production_app`；独立密钥文件、固定 HTTPS origin、Secure host-only Cookie、默认关闭解释、拒绝本地测试开关、固定素材校验。
- CV worker 使用镜像内路径，Python 3.12 API 与 `/opt/vision-cpu` 独立环境；前端 Node 22 构建为 nginx 静态镜像。P100 Compose 的 API/DB 在 internal 网络，通过独立 nginx gateway 将 18181 发布到指定 Tailscale IP；默认无 API 外网。
- 事务锁有界准入和 PG 会话锁串行执行；007 migration 的单次授权与当前 Attempt/Evidence 绑定，先持久消费再发请求。外发默认关闭，次数授权不是供应商金额预算。
- 完整变量、命令、权重校验边界、备份静止窗口和恢复演练步骤见 [运行说明](production-package-b.md)。

## 证据

- 本机 Python 测试：`pytest -q apps/api/tests`：105 通过、93 跳过；跳过的 PG 测试不计通过。前端 `npm test`：16 文件、200 项通过；前端 lint/typecheck 通过。API ruff/mypy 通过。
- 新建专用隔离 PostgreSQL（仅 127.0.0.1:15520，非已有库），运行实际迁移 001–007，并从最终 amd64 API 镜像对该隔离库重复执行迁移成功；`VISION_PRODUCTION_TEST_URL=… pytest -q apps/api/tests/test_production_package.py`：7 通过。覆盖合成清单和样例校验、重量文件未被启动读取、固定配置拒绝、跨连接并发准入与执行串行、429 不留下半完成 Run/重试键、按 Evidence/Attempt 单次持久授权和并发消费。该测试没有真实模型或外部请求。
- `docker buildx build --platform linux/amd64` 成功构建 API 与 Web。最终 API 镜像 `sha256:83fc80f8d462d39dcb0c1fa25376547ab028779eb5e93cb8a270066be85859d0`；Web 镜像 `sha256:79c2d6346700bae208f1522c0c1970d6839a711068f7b395f7a374ac62d28098`。这是本机 Apple Silicon Docker 模拟 amd64，不是 P100 原生运行。容器内确认 `x86_64`、Torch `2.6.0+cpu`、Pillow `11.3.0`、CUDA 不可用，worker 与 007 migration 在镜像中；Torch 导入提示未安装 NumPy，本轮未使用真实模型验证其影响。
- 构建检查先发现 API 缺仓库层级导致导入失败，修正镜像目录结构后导入和 worker 路径检查通过。静态容器 `/` 和 `/runs/example` 返回 200，`/api/health` 返回 404，符合须由上游代理 API 的合同。
- 以**仅测试**入口覆盖固定哈希为合成清单，使用单独容器、隔离 PG、哨兵权重和默认关闭的解释服务启动真实生产工厂；API 内 `/api/ready` 200。Docker Desktop 的 internal-only 网络无法发布到主机，改为独立双网络 nginx gateway（Docker DNS 动态解析）后主机经网关 `/api/health` 和 `/api/ready` 200、`/` 404；合成用户登录 200，Cookie 含 Secure/HttpOnly 且无 Domain，非可信 Origin 403。仅测模拟环境，不证明 P100 或腾讯云网络。
- 尝试将合成权重权限改为 000 后重启，Docker Desktop 挂载层连 stat 都返回 PermissionError，应用按失败关闭；恢复合成文件权限后就绪 200。故该尝试不作为“不读取权重”的证明；不读取由上述受控单元测试验证。
- Compose 基础配置及显式解释覆盖文件 `docker compose config --quiet` 通过；未实际挂载生产模型、样例或密钥，未导入验收或旧业务数据库。

## 尚未验收与风险

- 尚未原生在 P100 Ubuntu 构建或运行；未校验 Tailscale/Caddy/TLS、主机防火墙、secret 文件的目标机 UID 权限、Compose internal 网络在目标环境中的行为、并发压力与故障恢复。
- 未读取真实权重、执行真实模型、访问真实样例、调用百炼、创建云端授权或上线。真实资产合法性、去标识范围和生产许可需单独确认。
- 默认关闭解释时，真实运行在解释阶段失败；外发需要明确授权、运营预算与受控 egress，单次数据库票据不构成金额/token 配额管理。
- 一致性备份和隔离恢复仅提供操作方案，尚未演练；静止写入及新空卷是前提。CPU wheel 版本已锁但未使用 wheel hash lock。
- 运行策略当前限定单 API 副本/单 worker；多副本启动和滚动升级恢复尚未证明。NumPy 警告及真实模型 CPU 性能仍待对应阶段。
