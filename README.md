# Medical Vision

Medical Vision 是面向医学学习和非临床研究的影像复核工作台。前端位于 `apps/web/`，API 位于 `apps/serve/`。 [产品需求](docs/PRD.md) · [任务与验收记录](docs/TASKS.md) · [v0.0 探针运行说明](docs/v00-history.md)

## 安装

前端 Node 22.23.0 / npm 10.9.8：

```sh
cd apps/web
npm ci --cache ../../.v01/npm-cache
```

后端 Python 3.12.14 专属环境（macOS arm64，仓库根目录）：

```sh
mkdir -p .v01/conda-pkgs
printf 'channels:\n  - https://repo.anaconda.com/pkgs/main\n' > .v01/condarc
CONDARC="$PWD/.v01/condarc" CONDA_PKGS_DIRS="$PWD/.v01/conda-pkgs" CONDA_REGISTER_ENVS=false conda create -y -p "$PWD/.v01/serve-env" --file apps/serve/conda-osx-arm64.lock
PIP_CACHE_DIR="$PWD/.v01/pip-cache" .v01/serve-env/bin/python -m pip install -r apps/serve/requirements.lock
```

使用尚不存在的专属环境路径。凭据保存在本地受保护的文件或环境变量中。

## 本机启动与验证

后端需要显式提供 `VISION_DATABASE_URL`，并在手工启动环境中设置 `VISION_TRUSTED_ORIGIN`（本地回环时还需 `VISION_LOCAL_HTTP=1`）。使用专属 `vision_app` 数据库及凭据，地址为 `db` 或 `127.0.0.1`，连接 URL 不接受查询参数。配置格式见 [环境示例](apps/serve/.env.example)。配置后在 `apps/serve/` 运行以下命令。

```sh
../../.v01/serve-env/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port 18181
```

另一终端在 `apps/web/` 运行 `npm run dev`，打开 [本地前端](http://127.0.0.1:15173/)。Vite 将 `/api` 转发到本机 18181 端口。两端各用 Ctrl-C 停止。`/api/health` 检查进程存活，`/api/ready` 查询数据库并在数据库不可用时返回 503。

## 本地 Compose 方案

以下从仓库根目录执行。Compose 使用固定的 Python 3.12.14 ARM64 基础镜像和 PostgreSQL 镜像。构建阶段可以使用计划中的密码文件路径。

```sh
mkdir -p .v01/buildx
export BUILDX_CONFIG="$PWD/.v01/buildx"
# 此路径仅用于通过配置解析；构建不会读取它。
export VISION_APP_PASSWORD_FILE="$PWD/.v01/app-db-password"
docker compose -f infra/app/compose.yaml config --quiet
docker compose -f infra/app/compose.yaml build api
```

创建获准的独立测试环境时，将随机密码保存在 `.v01/app-db-password`。仅当前用户可读，文件应独占创建并检查属主和权限。随后启动服务并检查。

```sh
export BUILDX_CONFIG="$PWD/.v01/buildx"
export VISION_APP_PASSWORD_FILE="$PWD/.v01/app-db-password"
docker compose -f infra/app/compose.yaml up -d
curl -i http://127.0.0.1:18181/api/health
curl -i http://127.0.0.1:18181/api/ready
(cd apps/web && npm run dev)
# 另一终端：
curl -i http://127.0.0.1:15173/api/health
curl -i http://127.0.0.1:15173/api/ready
```

数据库可用时 `/api/ready` 应返回 200。启动初期若返回 503，检查 `docker compose -f infra/app/compose.yaml ps` 后重试。按 Ctrl-C 停止前端，运行 `docker compose -f infra/app/compose.yaml down` 停止容器并保留专属卷。确认无需保留本项目测试数据后，可用 `down --volumes` 删除专属卷，并另行删除专属密码文件。数据库仅在容器网络内访问，API 绑定 `127.0.0.1:18181`。此配置用于本地开发。

## 检查

```sh
cd apps/web
npm run lint && npm run typecheck && npm test && npm run build
cd ../serve
../../.v01/serve-env/bin/ruff check app tests
../../.v01/serve-env/bin/mypy app
../../.v01/serve-env/bin/python -m pytest -q
```

## 账号初始化

身份功能需明确配置可信浏览器 Origin。仅回环本地开发可设置 `VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173` 和 `VISION_LOCAL_HTTP=1`；其他环境使用 HTTPS Origin、关闭本地模式，并在上线前单独完成安全部署审查。缺失或错误配置拒绝启动。v0.1 独立数据库结构需显式执行版本化迁移，不能自动在旧数据库运行。

```sh
# 仅在已确认是本项目获准的隔离数据库后运行；从仓库根目录执行。
export VISION_APP_PASSWORD_FILE="$PWD/.v01/app-db-password"
docker compose -f infra/app/compose.yaml exec api python -m app.manage migrate
# 首次引导必须在本地开发模式、显式交互执行；用户名和密码由操作人输入，密码不回显。
docker compose -f infra/app/compose.yaml exec api python -m app.manage bootstrap-admin
```

管理员创建待设置用户后，仅在当次显示 24 小时一次性设置码；请在线下核实受邀人并经受信渠道单独交付，不通过 URL 传递。未激活用户可重新签发，旧码失效；已激活密码找回和账号停用不属于本版。浏览器验证及独立验收状态见 [任务记录](docs/TASKS.md)。
