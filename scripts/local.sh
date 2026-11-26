#!/bin/bash
# Host entry point for the installed Medical Vision workstation.
set -euo pipefail
root=/Users/winkle/project/medical_ai/medical-vision
cd "$(dirname "$0")/.."
if [[ "$(pwd -P)" != "$root" || "$(git branch --show-current)" != dev ]]; then
  echo "请在 $root 的 dev 分支运行统一入口。" >&2
  exit 1
fi
python="$root/storage/envs/api/bin/python"
followup_streaming=0
if [[ "${1:-up}" == up && "${2:-}" == --followup-streaming && "$#" == 2 ]]; then
  followup_streaming=1
elif [[ "$#" -gt 1 ]]; then
  echo '用法：bash scripts/local.sh up [--followup-streaming]' >&2
  exit 2
fi
case "${1:-up}" in
  init)
    if [[ ! -x "$python" ]]; then
      mkdir -p storage/local storage/cache/conda-pkgs
      printf 'channels:\n  - https://repo.anaconda.com/pkgs/main\n' > storage/local/condarc
      CONDARC="$root/storage/local/condarc" CONDA_PKGS_DIRS="$root/storage/cache/conda-pkgs" CONDA_REGISTER_ENVS=false \
        conda create -y -p "$root/storage/envs/api" --file apps/api/conda-osx-arm64.lock
    fi
    "$python" -m pip install -r apps/api/requirements.lock
    "$python" -m pip check
    (cd apps/web && npm ci)
    echo "依赖已安装。恢复配套的本机数据和私有配置后运行 bash scripts/local.sh up。"
    exit 0 ;;
  up|status|stop|api|web|migrate) ;;
  *) echo '用法：bash scripts/local.sh {up|status|stop|init|api|web|migrate}' >&2; exit 2 ;;
esac
[[ -x "$python" ]] || { echo '缺少本机 API Python，请先运行 bash scripts/local.sh init。' >&2; exit 1; }
# Do not inherit a fixture, mock provider, test failpoint or alternate store from a developer shell.
for key in $(compgen -e); do
  if [[ "$key" == VISION_* ]]; then unset "$key"; fi
done
unset PYTHONPATH
export PYTHONPATH="$root/apps/api/src"
if [[ "${1:-up}" != stop ]]; then
  config="$root/storage/v17-samples/api-env.sh"
  [[ -r "$config" ]] || { echo "请恢复统一库配套配置 $config。" >&2; exit 1; }
  source "$config"
  export VISION_INVITED_LEARNING_FILE="$root/storage/local/invited-learning/config.json"
  export VISION_FOLLOWUP_STREAMING="$followup_streaming"
  export VISION_INITIAL_ACCOUNTS_FILE="${VISION_INITIAL_ACCOUNTS_FILE:-$HOME/.config/medical-vision/development-accounts.json}"
fi
exec "$python" scripts/local_runtime.py "${1:-up}"
