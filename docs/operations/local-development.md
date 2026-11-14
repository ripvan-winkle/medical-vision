# Medical Vision

Medical Vision 是面向医学学习和非临床研究的影像复核工作台。 [产品需求](../PRD.md) · [任务与验收记录](../TASKS.md) · [v0.2 图文验收](../acceptance/v0.2-fit-owner/index.html)

## v0.2 本地验收

只需启动 **一个前端** `apps/web`。登录、工作台、确认、影像记录和管理员用户列表都在同一个前端里。以下步骤在 Apple Silicon Mac 上运行，Docker 只运行 PostgreSQL，API 和前端分别在两个终端前台运行。

| 组件 | 运行位置 | 本机地址 |
| --- | --- | --- |
| PostgreSQL | Docker 容器 | `127.0.0.1:15432` |
| FastAPI | Python 环境，终端 A | `127.0.0.1:18181` |
| React / Vite | Node.js，终端 B | `127.0.0.1:15173` |

浏览器只打开 [http://127.0.0.1:15173/](http://127.0.0.1:15173/)。Vite 把 `/api` 请求转发给后端。使用 `127.0.0.1`，它与后端允许的登录来源一致。

### 1. 首次安装依赖

先启动 Docker Desktop。需要 `conda`、Node.js 22.22.0 至 22.x 和 npm。本项目使用 Node 22.23.0、npm 10.9.8 和锁定的 Python 3.12.14。从仓库根目录执行：

```sh
node --version
npm --version
conda --version
docker version

mkdir -p storage/cache/conda-pkgs storage/local
printf 'channels:\n  - https://repo.anaconda.com/pkgs/main\n' > storage/local/condarc
CONDARC="$PWD/storage/local/condarc" CONDA_PKGS_DIRS="$PWD/storage/cache/conda-pkgs" CONDA_REGISTER_ENVS=false \
  conda create -y -p "$PWD/storage/envs/api" --file apps/api/conda-osx-arm64.lock

PIP_CACHE_DIR="$PWD/storage/cache/pip" \
  storage/envs/api/bin/python -m pip install -r apps/api/requirements.lock
storage/envs/api/bin/python -m pip check

cd apps/web
npm ci --cache ../../storage/cache/npm
cd ../..
```

后续直接使用 `storage/envs/api/bin/python`。已有该环境时可以跳过创建。Conda 锁文件适用于 macOS arm64。

### 2. 首次创建 PostgreSQL 容器

在仓库根目录执行。此处使用单独的本地容器和数据卷。密码文件与私有影像均放在 Git 忽略的 `storage/local/` 下。

```sh
mkdir -p storage/local
chmod 700 storage/local
# 仅首次创建。文件存在时保留原密码。
if [ ! -f storage/local/database.env ]; then
  (umask 077; set -C; printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 32)" > storage/local/database.env)
fi

# 首次缺少镜像时下载。已有同一镜像时可直接使用本机缓存。
if ! docker image inspect postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d >/dev/null 2>&1; then
  docker pull --platform linux/arm64 \
    postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d
fi

docker volume create medicalvision-v02-local-pg-data
docker run -d \
  --name medicalvision-v02-local-pg \
  --platform linux/arm64 \
  --publish 127.0.0.1:15432:5432 \
  --env-file storage/local/database.env \
  --env POSTGRES_DB=vision_app \
  --env POSTGRES_USER=vision_app \
  --env 'POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256 --auth-local=scram-sha-256' \
  --mount type=volume,source=medicalvision-v02-local-pg-data,target=/var/lib/postgresql/data \
  --health-cmd 'pg_isready -h 127.0.0.1 -U vision_app -d vision_app' \
  --health-interval 2s --health-timeout 3s --health-retries 30 \
  postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d

docker inspect --format '{{.State.Health.Status}}' medicalvision-v02-local-pg
```

等状态为 `healthy` 后再启动后端。下次直接执行 `docker start medicalvision-v02-local-pg`，再检查状态。保留原密码文件，它与已初始化的数据卷配套。

若端口已被占用，先停止占用端口的本项目实例。数据库端口需要改动时，同时调整 `docker run --publish` 的宿主端口和下方的数据库连接地址。

### 3. 终端 A 启动后端

每次打开新终端，都在仓库根目录先设置环境变量。此处由本机 API 连接 Docker 映射出的数据库端口。

```sh
mkdir -p storage/local/private-images
chmod 700 storage/local/private-images

unset VISION_DATABASE_PASSWORD_FILE
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2 storage/local/database.env)@127.0.0.1:15432/vision_app"
export VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_LOCAL_HTTP=1
export VISION_IMAGE_ROOT="$PWD/storage/local/private-images"
export PYTHONPATH="$PWD/apps/api/src"
```

首次使用这个数据库时，在同一终端应用迁移，再创建自己的管理员。密码由你在交互提示中输入。日常启动可跳过这两条命令。

```sh
storage/envs/api/bin/python -m medical_vision_api.manage migrate
storage/envs/api/bin/python -m medical_vision_api.manage bootstrap-admin
```

本机 API 启动后会自动读取 `data/samples/approved/manifest.json`，五张样例可直接在工作台选择。

```sh
storage/envs/api/bin/python -m uvicorn medical_vision_api.main:create_app \
  --factory --host 127.0.0.1 --port 18181
```

### 4. 终端 B 启动唯一的前端

从仓库根目录执行。这里直接调用安装好的 Vite。

```sh
cd apps/web
./node_modules/.bin/vite --host 127.0.0.1 --port 15173 --strictPort
```

可在另一终端确认 API 和前端代理均已就绪。两条命令应返回 `{"status":"ready"}`。

```sh
curl -fsS http://127.0.0.1:18181/api/ready
curl -fsS http://127.0.0.1:15173/api/ready
```

### 本地五张样例

已审核的五张私有副本和清单保存在 `data/samples/approved/`。本机 API 默认读取该清单，按文件名定位同目录图片。若终端之前设置过其他清单，启动 API 前运行 `unset VISION_SAMPLE_MANIFEST` 即可恢复默认。Compose 使用下方的容器内清单路径。

这些私有素材不会随 Git 下载。缺少清单时仍可上传 [仓库中的合成体模](../prototype/assets/phantom-1.png) 验收。 [样例来源与核验记录](../versions/v0.2-samples.md)

### 验收和停止

1. 打开 [本地前端](http://127.0.0.1:15173/)，用刚创建的管理员登录。要验收普通用户权限，可在用户管理生成设置码，退出后从「受邀账号首次设置」开通，再用普通账号登录。
2. 选一张已启用样例，或上传一张 PNG/JPEG。查看来源、尺寸和视位说明，放大、拖动并点「适应 / 复位」，确认四边完整可见。
3. 勾选确认并提交，从「影像记录」重新打开该图，刷新后应仍可回看。v0.2 记录状态为「待分析」，本版流程到私有保存和回看为止。
4. 在终端 A、B 分别按 Ctrl-C。在任一终端执行 `docker stop medicalvision-v02-local-pg`。数据卷和私有图片目录保留，下次按「启动容器 → 终端 A → 终端 B」恢复。

## 备选方案：用 Compose 运行 API 和数据库

此方案同样只启动 `apps/web` 一个前端。先停止手工启动的 API，以释放 18181 端口。Compose 使用自己的数据库卷、私有图片卷与密码文件。从仓库根目录执行：

```sh
mkdir -p storage/cache/buildx
export BUILDX_CONFIG="$PWD/storage/cache/buildx"
export VISION_APP_PASSWORD_FILE="$PWD/storage/local/app-db-password"
if [ ! -f "$VISION_APP_PASSWORD_FILE" ]; then
  (umask 077; set -C; openssl rand -hex 32 > "$VISION_APP_PASSWORD_FILE")
fi

# 本地已有审核清单时，API 容器使用容器内的样例路径。
if [ -f data/samples/approved/manifest.json ]; then
  export VISION_SAMPLE_MANIFEST=/approved-samples/manifest.json
else
  unset VISION_SAMPLE_MANIFEST
fi

docker compose -f deployment/local/compose.yaml config --quiet
docker compose -f deployment/local/compose.yaml build api
docker compose -f deployment/local/compose.yaml up -d --wait db

# 首次使用本方案的数据库时执行这两条。
docker compose -f deployment/local/compose.yaml run --rm --no-deps api python -m medical_vision_api.manage migrate
docker compose -f deployment/local/compose.yaml run --rm --no-deps api python -m medical_vision_api.manage bootstrap-admin

docker compose -f deployment/local/compose.yaml up -d api
curl -fsS --retry 10 --retry-connrefused --retry-delay 1 http://127.0.0.1:18181/api/ready
```

再按终端 B 的命令启动前端。数据库在 Compose 网络内访问，API 在本机 18181。停止时按 Ctrl-C 退出 Vite，再执行 `docker compose -f deployment/local/compose.yaml down`，保留两个数据卷。启动和停止时使用同一个密码文件路径。

## 检查与维护

```sh
cd apps/web
npm run lint && npm run typecheck && npm test && npm run build

cd ../api
PYTHONPATH=src ../../storage/envs/api/bin/ruff check src tests
../../storage/envs/api/bin/mypy --cache-dir ../../storage/cache/mypy src
PYTHONPATH=src ../../storage/envs/api/bin/python -m pytest -q
```

暂存 24 小时后过期，API 启动时清理。手工模式可在已设置后端环境变量的仓库根目录执行 `storage/envs/api/bin/python -m medical_vision_api.manage cleanup-inputs`。Compose 模式可执行 `docker compose -f deployment/local/compose.yaml exec api python -m medical_vision_api.manage cleanup-inputs`。

16 位灰度 PNG 保留灰度精度。当前解码器无法无损保留的 16 位彩色或带透明信息 PNG 会在保存前明确拒绝。 [v0.0 探针运行说明](../operations/v00-history.md)
