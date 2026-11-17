#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONPATH="$PWD/apps/api/src:$PWD/scripts/acceptance"
exec "$PWD/storage/envs/api/bin/python" scripts/acceptance/v081_runtime.py "${@:-status}"
