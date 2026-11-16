#!/usr/bin/env bash
set -euo pipefail

repro=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$repro/../../../.." && pwd)
python="$repo/storage/envs/api/bin/python"
pointer=/tmp/vision-e-supp-current
container=medicalvision-v081-e-supp-pg
image=postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d
umask 077

wait_pg() {
  for _ in {1..40}; do
    if docker exec "$container" pg_isready -h 127.0.0.1 -U vision_app >/dev/null 2>&1; then return; fi
    sleep 0.4
  done
  return 1
}

stop_listener() {
  local port="$1" slot="$2" pid listener
  pid=$(cat "$work/$slot.pid")
  listener=$(lsof -tiTCP:"$port" -sTCP:LISTEN || true)
  if [[ -z "$listener" ]]; then return; fi
  [[ "$listener" = "$pid" ]]
  kill -TERM "$pid"
  for _ in {1..25}; do
    if ! lsof -tiTCP:"$port" -sTCP:LISTEN >/dev/null; then return; fi
    sleep 0.2
  done
  return 1
}

if [[ "${1:-}" = init ]]; then
  [[ ! -e "$pointer" && -x "$python" && -f "$repo/apps/web/dist/index.html" ]]
  for port in 15480 18280 15180; do
    if lsof -tiTCP:"$port" -sTCP:LISTEN >/dev/null; then exit 1; fi
  done
  work=$(mktemp -d /tmp/vision-e-supp.XXXXXX)
  printf '%s\n' "$work" > "$pointer"
  mkdir "$work/images"
  pwd_env=$(openssl rand -hex 24)
  printf 'POSTGRES_PASSWORD=%s\nPOSTGRES_USER=vision_app\nPOSTGRES_DB=vision_app\n' "$pwd_env" > "$work/postgres.env"
  printf 'export VISION_DATABASE_URL=%q\nexport VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173\nexport VISION_LOCAL_HTTP=1\nexport VISION_IMAGE_ROOT=%q\nexport VISION_SAMPLE_MANIFEST=""\nexport PYTHONPATH=%q\n' "postgresql+psycopg://vision_app:$pwd_env@127.0.0.1:15480/vision_app" "$work/images" "$repo/apps/api/src" > "$work/api.env"
  docker run --rm -d --name "$container" --env-file "$work/postgres.env" -p 127.0.0.1:15480:5432 "$image" >/dev/null
  wait_pg
  source "$work/api.env"
  "$python" -m medical_vision_api.manage migrate
  printf '%s\n' 'Isolated PostgreSQL ready. Start the foreground API and proxy in separate terminals.'
  exit
fi

work=$(cat "$pointer")
[[ "$work" == /tmp/vision-e-supp.* && -d "$work" ]]
source "$work/api.env"
case "${1:-}" in
  api)
    ! lsof -tiTCP:18280 -sTCP:LISTEN >/dev/null
    printf '%s\n' "$$" > "$work/api.pid"
    cd "$repo"
    exec env -i PATH="$PATH" SUPPLEMENT_ENV="$work/api.env" SUPPLEMENT_PYTHON="$python" /bin/bash -c '
      source "$SUPPLEMENT_ENV"
      exec "$SUPPLEMENT_PYTHON" -m uvicorn medical_vision_api.main:create_app --factory --host 127.0.0.1 --port 18280
    '
    ;;
  proxy)
    ! lsof -tiTCP:15180 -sTCP:LISTEN >/dev/null
    printf '%s\n' "$$" > "$work/proxy.pid"
    exec node "$repro/proxy.mjs" "$work" "$repo/apps/web/dist"
    ;;
  seed|replay|before|after|hold|restore)
    "$python" "$repro/fixtures.py" "$work" "$1"
    ;;
  browser)
    case "${2:-}" in review-desktop|review-mobile|reports|settled-calibration|missing|recover|finish) ;; *) exit 2 ;; esac
    printf '%s\n' "$2" > "$work/browser-mode"
    exec ego-browser nodejs < "$repro/screens.mjs"
    ;;
  restart-db)
    stop_listener 18280 api
    docker restart "$container" >/dev/null
    wait_pg
    ;;
  stop)
    if [[ -f "$work/api.pid" ]]; then stop_listener 18280 api; fi
    if [[ -f "$work/proxy.pid" ]]; then stop_listener 15180 proxy; fi
    if docker inspect "$container" >/dev/null 2>&1; then docker stop "$container" >/dev/null; fi
    rm -rf -- "$work"
    rm -f -- "$pointer"
    ;;
  *)
    printf '%s\n' 'Usage: bash run.sh init|api|proxy|browser|seed|replay|before|restart-db|after|hold|restore|stop' >&2
    exit 2
    ;;
esac
