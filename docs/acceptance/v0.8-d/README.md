# v0.8 D 本地隔离复现

以下步骤在 Apple Silicon Mac 的项目根目录执行，需要 Docker Desktop、Conda、Node.js 22 和 npm。D 使用 `15453`、`18253`、`15153`，专用容器 `medicalvision-v08-d-source` 和专用卷 `medicalvision-v08-d-source-data`。首次装配前确认目录、容器、卷不存在且端口未监听。已装配时直接按各终端的启动步骤操作。

本入口仅使用合成图和本地替身。测试代理把本机隔离站的 Origin 映射为后端本机开发来源，只监听环回地址。本流程用于隔离技术验收，正式部署仍按部署规范。

## 首次装配

```bash
mkdir -m 700 storage/local/v08-d
mkdir -p storage/local/v08-d/{wheels,web,images,fixtures}
CONDA_PKGS_DIRS="$PWD/storage/cache/conda-pkgs" CONDA_REGISTER_ENVS=false \
  conda create -y -p "$PWD/storage/local/v08-d/api-env" --file apps/api/conda-osx-arm64.lock
storage/local/v08-d/api-env/bin/python -m pip --isolated download --only-binary=:all: \
  --index-url https://pypi.org/simple --dest storage/local/v08-d/wheels -r apps/api/requirements.lock
storage/local/v08-d/api-env/bin/python -m pip --isolated install \
  --no-index --find-links storage/local/v08-d/wheels -r apps/api/requirements.lock
storage/local/v08-d/api-env/bin/python -m pip --isolated check
cp apps/web/{package.json,package-lock.json,index.html,tsconfig.json,vite.config.ts} storage/local/v08-d/web/
cp -R apps/web/src storage/local/v08-d/web/
npm ci --prefix storage/local/v08-d/web --cache "$PWD/storage/cache/npm" --prefer-offline
npm --prefix storage/local/v08-d/web run build
```

在 D 私有目录生成从 A 改写的本机验收辅助文件。数据库、API、Web 仍在不同终端分别启动。

```bash
python3 - <<'PY'
from pathlib import Path

source = Path("docs/acceptance/v0.8-a")
target = Path("storage/local/v08-d")
substitutions = {
    "medicalvision-v08-a-pg": "medicalvision-v08-d-source",
    "storage/local/v08-a": "storage/local/v08-d",
    "15448": "15453",
    "18248": "18253",
    "15148": "15153",
    "v0.8 A": "v0.8 D",
    "A-only": "D-only",
    "isolated A": "isolated D",
}
for name in ("env.sh", "proxy.mjs", "bootstrap.py", "smoke.py"):
    content = (source / name).read_text()
    for previous, current in substitutions.items():
        content = content.replace(previous, current)
    (target / name).write_text(content)
PY
storage/local/v08-d/api-env/bin/python - <<'PY'
from PIL import Image

Image.new("RGB", (64, 48), (21, 73, 112)).save("storage/local/v08-d/fixtures/synthetic.png")
PY
(umask 077; set -C; printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 32)" > storage/local/v08-d/database.env)
docker volume create medicalvision-v08-d-source-data
docker run -d --name medicalvision-v08-d-source --platform linux/arm64 \
  --publish 127.0.0.1:15453:5432 --env-file storage/local/v08-d/database.env \
  --env POSTGRES_DB=vision_app --env POSTGRES_USER=vision_app \
  --env 'POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256 --auth-local=scram-sha-256' \
  --mount type=volume,source=medicalvision-v08-d-source-data,target=/var/lib/postgresql/data \
  --health-cmd 'pg_isready -h 127.0.0.1 -U vision_app -d vision_app' \
  --health-interval 2s --health-timeout 3s --health-retries 30 \
  postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d
docker inspect --format '{{.State.Health.Status}}' medicalvision-v08-d-source
```

确认状态为 `healthy` 后，在新库执行一次迁移及管理员引导。专用管理员凭据保存在 D 私有目录。

```bash
source storage/local/v08-d/env.sh
storage/local/v08-d/api-env/bin/python -m medical_vision_api.manage migrate
storage/local/v08-d/api-env/bin/python storage/local/v08-d/bootstrap.py
```

## 分开启动与验证

数据库终端，重启时使用以下命令，等待 `healthy`。

```bash
docker start medicalvision-v08-d-source
docker inspect --format '{{.State.Health.Status}}' medicalvision-v08-d-source
```

API 终端。

```bash
source storage/local/v08-d/env.sh
storage/local/v08-d/api-env/bin/python -m uvicorn medical_vision_api.main:create_app \
  --factory --host 127.0.0.1 --port 18253
```

Web 终端。

```bash
node storage/local/v08-d/proxy.mjs
```

验证终端。

```bash
curl -fsS http://127.0.0.1:18253/api/ready
curl -fsS http://127.0.0.1:15153/api/ready
storage/local/v08-d/api-env/bin/python storage/local/v08-d/smoke.py
```

两项 readiness 均应为 `{"status":"ready"}`。冒烟创建一条专用合成记录，检查登录、确认、五阶段和退出。常规点按打开 [D 专用站](http://127.0.0.1:15153/)，使用 D 专用账号验收。完整手动验收继续按 [v0.8 计划](../../versions/v0.8-plan.md#d-复现交接准备) 核对报告和证据。

## Owner 点按验收

1. 分别启动数据库、API 和 Web，核对两个 readiness 后打开 D 专用站。登录专用账号，检查桌面工作台和 390px 菜单。
2. 在工作台上传并确认一张合成 PNG 或 JPEG，进入记录后显式启动。看见五阶段完成、固定的五项 Evidence 和研究限制；选图与确认之间应没有 Run。
3. 打开人工复核，修改一项内容并同步。刷新后核对已同步内容，保存 v1。改动后保存 v2，从历史返回时确认旧版只读。
4. 各选一次 Check 打开固定报告，核对版本、检查状态、五项原值及缺失。下载 JSON、打印或另存 PDF，核对相同绑定与分页。取消打印后应留在同一预览。
5. 从报告逐层返回记录列表，按认可原型核对登录、输入、结果与复核保存四页。用获定手机重复关键点按后记录设备和浏览器，反馈签收结论。

## 停止

分别对 API、Web 终端按 Ctrl+C，再执行以下命令。专用卷和私有证据可用于复验。

```bash
docker stop medicalvision-v08-d-source
lsof -nP -iTCP:15453 -iTCP:18253 -iTCP:15153 -sTCP:LISTEN
```

## 实测记录

2026-11-16，`9d4a433` 在本机从新的 D 前缀安装依赖并构建。Conda/npm 可复用缓存，35 份锁定 wheel 从 PyPI 下载后离线安装。前端构建和 HTTP 服务的 JS/CSS 与 C 回修候选字节一致，159 项前端测试通过。独立 `npm audit` 报告 11 条中危、无高危或严重，其中直接依赖为 lint 工具，本轮依赖未改。

新库实际迁移版本 1–6；两个 readiness 返回 200。合成 PNG 通过登录、暂存、确认、显式启动、五阶段完成和退出；会话退出后返回 401。Ego Lite 空间 48 常规点按登录并打开记录列表，1440px 和 390px 都读到同一已完成合成记录且无页面横向溢出。专用服务已停止，卷及本机证据保留。此记录覆盖隔离首装与冒烟，G2/G3 完整范围见主计划。

在最终业务候选 `f4c5a8d` 重新构建并启动 D 的 API 和 Web，确认 HTTP 实际交付的 JS SHA-256 为 `86fa534762326f14bca55a43c93bf6faa59397be3bb95389ab51c03177372404`。真实 API 创建新受邀普通账号、合成 Run 和 v1/v2 两次正式保存，两个 Check 均完成。从独立 Chromium 149 在 1440px 查看 v1、390px 查看 v2，验证记录、运行、历史、固定报告、Check 绑定及五级返回。Check 用浏览器选单操作，其他导航用页面点按，两种宽度各页无根级横向溢出。

两份 JSON 由应用的下载按钮实际生成，分别与同次 API 快照匹配。Chromium 打印媒体输出两份 A4 PDF，各 2 页，每页均有正文。逐页渲染查看，并核对版本、Check、原值/缺失和备注。此次打印媒体复验沿用 [B 的原生另存和取消证据](../v0.8-b/REPORT.md#lead-原生打印复核2026-11-16)。测试资料位于本机私有 `storage/local/v08-d/evidence/`。Owner 视觉与获定真机点按尚待签收。
