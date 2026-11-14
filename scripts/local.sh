#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
root="$PWD"
env_dir="$root/storage/envs/api"
local_dir="$root/storage/local"
container=medicalvision-v02-local-pg
volume=medicalvision-v02-local-pg-data
image=postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d

database() {
  if ! docker info >/dev/null 2>&1; then
    echo "请先启动 Docker Desktop。" >&2
    exit 1
  fi
  if ! docker container inspect "$container" >/dev/null 2>&1; then
    echo "数据库尚未初始化，请运行 bash scripts/local.sh init。" >&2
    exit 1
  fi
  docker start "$container" >/dev/null
  for attempt in {1..30}; do
    status=$(docker inspect --format '{{.State.Health.Status}}' "$container")
    if [ "$status" = healthy ]; then return; fi
    if [ "$status" = unhealthy ]; then break; fi
    sleep 2
  done
  echo "数据库未就绪，请检查 docker logs $container。" >&2
  exit 1
}

configure() {
  if [ ! -x "$env_dir/bin/python" ] || [ ! -f "$local_dir/database.env" ]; then
    echo "本地环境尚未初始化，请运行 bash scripts/local.sh init。" >&2
    exit 1
  fi
  password=$(cut -d= -f2- "$local_dir/database.env")
  export VISION_DATABASE_URL="postgresql+psycopg://vision_app:${password}@127.0.0.1:15432/vision_app"
  unset VISION_DATABASE_PASSWORD_FILE
  export VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
  export VISION_LOCAL_HTTP=1
  export VISION_IMAGE_ROOT="$local_dir/private-images"
  export PYTHONPATH="$root/apps/api/src"
  mkdir -p "$VISION_IMAGE_ROOT"
}

case "${1:-}" in
  init)
    command -v conda >/dev/null || { echo "请先安装 Conda。" >&2; exit 1; }
    command -v npm >/dev/null || { echo "请先安装 Node.js 22 和 npm。" >&2; exit 1; }
    docker info >/dev/null 2>&1 || { echo "请先启动 Docker Desktop。" >&2; exit 1; }
    mkdir -p "$root/storage/cache/conda-pkgs" "$local_dir"
    chmod 700 "$local_dir"
    if [ ! -d "$env_dir/conda-meta" ]; then
      if [ -e "$env_dir" ]; then
        echo "环境目录不完整，请检查 $env_dir。" >&2; exit 1
      fi
      printf 'channels:\n  - https://repo.anaconda.com/pkgs/main\n' > "$local_dir/condarc"
      CONDARC="$local_dir/condarc" CONDA_PKGS_DIRS="$root/storage/cache/conda-pkgs" CONDA_REGISTER_ENVS=false conda create -y -p "$env_dir" --file apps/api/conda-osx-arm64.lock
    fi
    PIP_CACHE_DIR="$root/storage/cache/pip" "$env_dir/bin/python" -m pip install -r apps/api/requirements.lock
    "$env_dir/bin/python" -m pip check
    (cd apps/web && npm ci --cache "$root/storage/cache/npm")
    if [ ! -f "$local_dir/database.env" ]; then
      if docker container inspect "$container" >/dev/null 2>&1 || docker volume inspect "$volume" >/dev/null 2>&1; then
        echo "已有数据库但密码文件缺失，请恢复 $local_dir/database.env。" >&2; exit 1
      fi
      (umask 077; set -C; printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 32)" > "$local_dir/database.env")
    fi
    if ! docker container inspect "$container" >/dev/null 2>&1; then
      docker volume create "$volume" >/dev/null
      docker run -d --name "$container" --platform linux/arm64 --publish 127.0.0.1:15432:5432 --env-file "$local_dir/database.env" --env POSTGRES_DB=vision_app --env POSTGRES_USER=vision_app --env 'POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256 --auth-local=scram-sha-256' --mount "type=volume,source=$volume,target=/var/lib/postgresql/data" --health-cmd 'pg_isready -h 127.0.0.1 -U vision_app -d vision_app' --health-interval 2s --health-timeout 3s --health-retries 30 "$image" >/dev/null
    fi
    database
    configure
    "$env_dir/bin/python" -m medical_vision_api.manage migrate
    echo "初始化完成。首次使用请运行 bash scripts/local.sh bootstrap-admin。"
    ;;
  bootstrap-admin)
    database
    configure
    exec "$env_dir/bin/python" -m medical_vision_api.manage bootstrap-admin
    ;;
  api)
    database
    configure
    exec "$env_dir/bin/python" -m uvicorn medical_vision_api.main:create_app --factory --host 127.0.0.1 --port 18181
    ;;
  web)
    cd apps/web
    exec npm run dev
    ;;
  stop)
    if docker container inspect "$container" >/dev/null 2>&1; then docker stop "$container"; fi
    ;;
  *)
    echo "用法: bash scripts/local.sh {init|bootstrap-admin|api|web|stop}" >&2
    exit 2
    ;;
esac
