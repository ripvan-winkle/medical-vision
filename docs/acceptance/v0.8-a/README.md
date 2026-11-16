# v0.8 A 隔离复现命令

从项目根目录执行。本说明只用于本包专用合成环境；端口 `15448/18248/15148`、容器 `medicalvision-v08-a-pg`、卷 `medicalvision-v08-a-pg-data` 均不得指向已有环境。该代理仅供本机测试：它检查本机 Host 和 Origin，再把隔离站的 Origin 映射为后端硬编码的开发来源，**不是产品的安全部署方案**。凭据和影像只存 Git 忽略的 `storage/local/v08-a/`；不打印或提交它们。

## 首次装配（仅空环境执行一次）

需要 macOS arm64、Docker Desktop、Conda、Node 22 和锁定的 Conda/npm 缓存。Python 依赖先从 PyPI 下载 wheel，再安装到新环境。离线机器可以使用预先下载的完整 wheel 目录。若本包目录、同名容器、卷或端口已存在，先检查归属。下述首次命令针对空环境，已装配的本机直接跳至重启一节。

```bash
mkdir -p storage/local/v08-a/web storage/local/v08-a/images storage/local/v08-a/fixtures storage/local/v08-a/wheels
chmod 700 storage/local/v08-a
CONDA_PKGS_DIRS="$PWD/storage/cache/conda-pkgs" CONDA_REGISTER_ENVS=false \
  conda create --offline -y -p "$PWD/storage/local/v08-a/api-env" --file apps/api/conda-osx-arm64.lock
storage/local/v08-a/api-env/bin/python -m pip --isolated download --no-cache-dir \
  --only-binary=:all: --index-url https://pypi.org/simple \
  --dest storage/local/v08-a/wheels -r apps/api/requirements.lock
storage/local/v08-a/api-env/bin/python -m pip --isolated install \
  --no-index --find-links storage/local/v08-a/wheels -r apps/api/requirements.lock
storage/local/v08-a/api-env/bin/python -m pip --isolated check
cp apps/web/package.json apps/web/package-lock.json apps/web/index.html apps/web/tsconfig.json apps/web/vite.config.ts storage/local/v08-a/web/
cp -R apps/web/src storage/local/v08-a/web/
npm ci --offline --cache "$PWD/storage/cache/npm" --prefix storage/local/v08-a/web
(cd storage/local/v08-a/web && npm run build)
storage/local/v08-a/api-env/bin/python - <<'PY'
from PIL import Image
Image.new('RGB', (64,48), (21,73,112)).save('storage/local/v08-a/fixtures/synthetic.png')
PY
(umask 077; set -C; printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 32)" > storage/local/v08-a/database.env)
docker volume create medicalvision-v08-a-pg-data
docker run -d --name medicalvision-v08-a-pg --platform linux/arm64 \
  --publish 127.0.0.1:15448:5432 --env-file storage/local/v08-a/database.env \
  --env POSTGRES_DB=vision_app --env POSTGRES_USER=vision_app \
  --env 'POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256 --auth-local=scram-sha-256' \
  --mount type=volume,source=medicalvision-v08-a-pg-data,target=/var/lib/postgresql/data \
  --health-cmd 'pg_isready -h 127.0.0.1 -U vision_app -d vision_app' \
  --health-interval 2s --health-timeout 3s --health-retries 30 \
  postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d
# 等 healthy 后，只对上述新数据库执行以下一次性命令：
docker inspect --format '{{.State.Health.Status}}' medicalvision-v08-a-pg
source docs/acceptance/v0.8-a/env.sh
storage/local/v08-a/api-env/bin/python -m medical_vision_api.manage migrate
storage/local/v08-a/api-env/bin/python docs/acceptance/v0.8-a/bootstrap.py
```

`bootstrap.py` 调用项目原有 `bootstrap-admin`，生成本包专用账号并以 0600 存入本包目录，已存在时拒绝覆盖。`copy-local-deps.py` 保留为历史离线兜底。全新 Python 环境的安装验证使用上面的 wheel 流程。完整断网首装需要提前备齐 Conda、npm、Docker 镜像和 wheel 工件。

## 重启与验证

先启动并等待本包数据库健康：

```bash
docker start medicalvision-v08-a-pg
docker inspect --format '{{.State.Health.Status}}' medicalvision-v08-a-pg
```

终端 A（仓库根目录）：

```bash
source docs/acceptance/v0.8-a/env.sh
storage/local/v08-a/api-env/bin/python -m uvicorn medical_vision_api.main:create_app --factory --host 127.0.0.1 --port 18248
```

终端 B（仓库根目录）：

```bash
node docs/acceptance/v0.8-a/proxy.mjs
```

终端 C：

```bash
curl -fsS http://127.0.0.1:18248/api/ready
curl -fsS http://127.0.0.1:15148/api/ready
storage/local/v08-a/api-env/bin/python docs/acceptance/v0.8-a/smoke.py
```

两次就绪应返回 `{"status":"ready"}`；smoke 创建一条新的本包合成记录，使用本包凭据登录并退出，检查五阶段替身成功。该文件不是自动清库脚本。浏览器可打开 `http://127.0.0.1:15148`；仅手动在页面使用本包账号，凭据文件不得复制到报告或聊天。

## 停止

终端 A、B 各按 Ctrl-C，等待 API 正常退出，然后：

```bash
docker stop medicalvision-v08-a-pg
lsof -nP -iTCP:15448 -iTCP:18248 -iTCP:15148 -sTCP:LISTEN
```

没有输出代表本包端口释放；容器、卷、环境、凭据和合成图片保留以备复验。不得执行 `docker volume rm`、清理其他容器或迁移 15432/15437。
