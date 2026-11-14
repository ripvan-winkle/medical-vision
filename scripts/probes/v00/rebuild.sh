#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root="$PWD"
if [ "$#" -ne 1 ]; then echo 'Usage: bash scripts/probes/v00/rebuild.sh storage/probes/v00/new-directory' >&2; exit 2; fi
case "$1" in storage/probes/v00/*) ;; *) echo 'Choose a new directory inside storage/probes/v00' >&2; exit 2;; esac
case "$1" in *..*|*//*|*/) echo 'Invalid directory' >&2; exit 2;; esac
mkdir -p storage/probes/v00
mkdir "$1"
base="$root/$1"
exec > "$base/rebuild.log" 2>&1
mkdir "$base/conda-pkgs" "$base/wheels"
printf 'channels:\n  - https://repo.anaconda.com/pkgs/main\n' > "$base/condarc"
CONDARC="$base/condarc" CONDA_PKGS_DIRS="$base/conda-pkgs" CONDA_REGISTER_ENVS=false conda create -y -p "$base/env" --file "$root/scripts/probes/v00/locks/conda-osx-arm64.lock"
PIP_CONFIG_FILE=/dev/null "$base/env/bin/python" -m pip download --no-cache-dir --only-binary=:all: --index-url https://pypi.org/simple -v -r "$root/scripts/probes/v00/locks/pip-versions.lock" -d "$base/wheels"
(cd "$base/wheels" && shasum -a 256 -c "$root/scripts/probes/v00/locks/wheel-sha256.lock")
PIP_CONFIG_FILE=/dev/null "$base/env/bin/python" -m pip install --no-cache-dir --no-index --find-links "$base/wheels" -r "$root/scripts/probes/v00/locks/pip-versions.lock"
PIP_CONFIG_FILE=/dev/null "$base/env/bin/python" -m pip check
"$base/env/bin/python" "$root/scripts/tests/v00/test_synthetic.py"
