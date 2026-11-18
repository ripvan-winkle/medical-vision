#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PYTHON="/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python"
TASK="$(mktemp -d /private/tmp/vision-v17-abc.XXXXXX)"
CONTAINER=""
cleanup() {
  if [[ -n "$CONTAINER" ]]; then docker rm -f "$CONTAINER" >/dev/null; fi
  rm -rf "$TASK"
}
trap cleanup EXIT
export VISION_REPO_TEST_ROOT="$ROOT" VISION_V17_ABC_FOLDER="$TASK"
umask 077
PASSWORD="$("$PYTHON" -c 'import secrets;print(secrets.token_urlsafe(24))')"
MARKER="$("$PYTHON" -c 'import secrets;print(secrets.token_hex(24))')"
printf 'POSTGRES_PASSWORD=%s\n' "$PASSWORD" > "$TASK/db.env"
CONTAINER="$(docker run -d --name "vision-v17-abc-$$" -p 127.0.0.1:15641:5432 --env-file "$TASK/db.env" -e POSTGRES_USER=vision_app -e POSTGRES_DB=vision_v17_abc_mock postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d)"
for _ in {1..20}; do
  if docker exec "$CONTAINER" pg_isready -U vision_app -d vision_v17_abc_mock >/dev/null 2>&1; then break; fi
  sleep 1
done
docker exec "$CONTAINER" pg_isready -U vision_app -d vision_v17_abc_mock >/dev/null
docker exec "$CONTAINER" psql -U vision_app -d vision_v17_abc_mock -v ON_ERROR_STOP=1 -c "CREATE TABLE vision_v17_abc_mock_marker(marker text NOT NULL); INSERT INTO vision_v17_abc_mock_marker VALUES ('$MARKER');" >/dev/null
export VISION_V17_ABC_TEST_URL="postgresql+psycopg://vision_app:${PASSWORD}@127.0.0.1:15641/vision_v17_abc_mock"
export VISION_V17_ABC_TEST_MARKER="$MARKER"
export PYTHONPATH="$ROOT/apps/api/src" VISION_LOCAL_HTTP=1 VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
unset VISION_V03_INTEGRATION_URL VISION_REVIEW_REAL VISION_DATABASE_PASSWORD_FILE
"$PYTHON" - <<'PY'
import os
from pathlib import Path
root=Path(os.environ["VISION_REPO_TEST_ROOT"])
folder=Path(os.environ["VISION_V17_ABC_FOLDER"])
for entry, version, port in [("test_followups.py",11,15581),("test_followups_v12.py",12,15591),("test_summary_v13.py",13,15601)]:
    test=(root/"apps/api/tests"/entry).read_text()
    test=test.replace(f"VISION_V{version}_TEST_", "VISION_V17_ABC_TEST_")
    test=test.replace(f"vision_v{version}_mock", "vision_v17_abc_mock").replace(str(port),"15641")
    test=test.replace("ROOT = Path(__file__).resolve().parents[3]",'ROOT = Path(os.environ["VISION_REPO_TEST_ROOT"])')
    (folder/entry).write_text(test)
PY
cd "$ROOT"
"$PYTHON" -m pytest -q apps/api/tests/test_v09_knowledge.py apps/api/tests/test_v10_retrieval.py apps/api/tests/test_v10_local_explanation.py
"$PYTHON" -m pytest -q --rootdir "$TASK" --confcutdir "$TASK" "$TASK/test_followups.py" "$TASK/test_followups_v12.py" "$TASK/test_summary_v13.py"
