#!/usr/bin/env bash
# Run from the checkout against a disposable loopback-only PostgreSQL.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
station=$(mktemp -d "${TMPDIR:-/tmp}/vision-v41-test.XXXXXX")
container="vision-v41-test-$$"
started=0
cleanup() {
    if [[ "$started" == 1 ]]; then
        docker rm -fv "$container" >/dev/null
    fi
    rm -rf "$station"
}
trap cleanup EXIT
password=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
printf 'POSTGRES_PASSWORD=%s\n' "$password" > "$station/database.env"
docker run --pull=never -d --name "$container" -p 127.0.0.1:15581:5432 \
    --env-file "$station/database.env" -e POSTGRES_USER=vision_app -e POSTGRES_DB=vision_v11_mock \
    postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d >/dev/null
started=1
for attempt in {1..30}; do
    if docker exec "$container" pg_isready -h 127.0.0.1 -U vision_app -d vision_v11_mock >/dev/null 2>&1; then
        break
    fi
    sleep 1
done
docker exec "$container" psql -q -v ON_ERROR_STOP=1 -U vision_app -d vision_v11_mock \
    -c "CREATE TABLE vision_v11_mock_marker(marker text); INSERT INTO vision_v11_mock_marker VALUES ('isolated-v41');"
export VISION_V11_TEST_URL="postgresql+psycopg://vision_app:$password@127.0.0.1:15581/vision_v11_mock"
export VISION_V11_TEST_MARKER=isolated-v41
export PYTHONPATH=apps/api/src
if [[ $# == 0 ]]; then
    set -- -q apps/api/tests/test_e3_pilot.py docs/acceptance/v0.41/test_e3_audit.py
fi
storage/envs/api/bin/python -m pytest "$@"
