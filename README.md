# Medical Vision

面向医学学习与非临床研究的单张胸部 X 光研究工作台。支持影像确认、五项 Evidence、知识解释、追问与摘要、人工复核、版本历史及固定报告。仅用于研究与学习。

当前发布范围为 v0.9–v0.17 的 A/B/C 阶段。需求以 [PRD](docs/PRD.md) 为准。[整体验收手册](docs/acceptance/v0.9-v0.17/USER-REVIEW.md) · [81 张原型逐图矩阵](docs/acceptance/v0.9-v0.17/PROTOTYPE-MATRIX.md) · [v0.17 复盘](docs/versions/v0.17-retrospective.md)

<a id="integrated-acceptance"></a>

## 推荐本次使用的 v0.9–v0.17 合成验收站

使用一套累计合成站，浏览器打开 [http://127.0.0.1:15314/](http://127.0.0.1:15314/)。这台 Mac 已有准备好的发布工作区 `/private/tmp/medical-vision-v17-candidate`。其中的 `storage/v17-station/` 与专用容器配对。若已启动，可先做就绪检查，然后直接登录。旧 v0.8.1 环境使用其他端口与数据库，请分别保留。

| 服务 | 本机地址 | 启动位置 |
| --- | --- | --- |
| PostgreSQL | `127.0.0.1:15642` | Docker 容器 `medicalvision-v17-station-pg` |
| FastAPI | `127.0.0.1:18314` | 单独终端，Uvicorn 前台 |
| React / Vite | `127.0.0.1:15314` | 单独终端，只启动这一个前端 |

### 首次准备

如果使用已备好的发布工作区与合成库，跳到下方「启动数据库」。从零准备时，先在**另一个干净目录**检出 `origin/dev`。主目录若有在途改动，继续保留其工作区。

需要 Docker Desktop、Python 3.12、Node.js 22.22.0 至 22.x 和 npm。可用 Conda 创建 Python 环境。以下命令从发布源码的仓库根目录执行。

```bash
conda create -n medical-vision-v17 python=3.12 pip
conda activate medical-vision-v17
python --version
node --version
python -m pip install -r apps/api/requirements.lock
```

```bash
cd apps/web
npm ci
cd ../..
```

首次初始化数据库须使用新的合成目录和容器。若下列任一检查失败，先使用已配对的发布工作区及容器，或核对端口和目录。保留已有库和数据目录。

```bash
test ! -e storage/v17-station && ! docker inspect medicalvision-v17-station-pg >/dev/null 2>&1
lsof -nP -iTCP:15642 -sTCP:LISTEN
```

第一条应成功，第二条在没有进程监听时通常无输出。两项符合后，继续在仓库根目录执行。

```bash
umask 077
mkdir -p storage/v17-station/images
printf 'POSTGRES_PASSWORD=%s\n' "$(python -c 'import secrets; print(secrets.token_urlsafe(24))')" > storage/v17-station/db.env

docker run -d --name medicalvision-v17-station-pg \
  -p 127.0.0.1:15642:5432 \
  --env-file storage/v17-station/db.env \
  -e POSTGRES_USER=vision_app -e POSTGRES_DB=vision_app \
  postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d
```

按下节检查数据库就绪后，创建一次合成数据。该脚本在新库应用迁移至 015，再创建测试账号、运行、旧版、Check 和分页数据。已有合成库直接复用，初始化脚本会拒绝覆盖非空库。

```bash
unset VISION_DATABASE_PASSWORD_FILE VISION_V17_FIXTURE_DIR VISION_V17_LEGACY_FIXTURE
unset VISION_V03_INTEGRATION_URL VISION_V03_TEST_FAIL_STAGE VISION_REVIEW_REAL
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- storage/v17-station/db.env)@127.0.0.1:15642/vision_app"
export PYTHONPATH="$PWD/apps/api/src"
python scripts/acceptance/v17/seed_station.py
```

### 启动数据库

打开 Docker Desktop。在仓库根目录执行，`pg_isready` 显示 `accepting connections` 后启动 API。

```bash
docker start medicalvision-v17-station-pg
docker exec medicalvision-v17-station-pg pg_isready -U vision_app -d vision_app
```

### 终端 A 启动后端

进入发布源码仓库根目录并激活前面安装依赖的 Python 环境。本机已有发布工作区也可直接把最后一行的 `python` 换成 `/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python`。

```bash
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_INTEGRATION_URL VISION_V03_TEST_FAIL_STAGE VISION_REVIEW_REAL
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- storage/v17-station/db.env)@127.0.0.1:15642/vision_app"
export VISION_LOCAL_HTTP=1
export VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_IMAGE_ROOT="$PWD/storage/v17-station/images"
export VISION_SAMPLE_MANIFEST=""
export VISION_V03_TEST_IMAGE_HASHES="$(cat storage/v17-station/image-hashes)"
export PYTHONPATH="$PWD/apps/api/src:$PWD"
python -m uvicorn scripts.acceptance.v17.serve_station:create_station --factory --host 127.0.0.1 --port 18314 --no-access-log
```

### 终端 B 启动前端

从同一发布源码仓库根目录执行。使用专用 Vite 配置，`/api` 代理到 18314，并将本机合成站 Origin 归一为后端预期值。浏览器地址使用 15314。

```bash
cd apps/web
./node_modules/.bin/vite --config vite.v17-station.config.ts
```

### 就绪检查、登录与停止

```bash
curl -fsS http://127.0.0.1:18314/api/ready
curl -fsS http://127.0.0.1:15314/api/ready
```

两条应各返回 `{"status":"ready"}`。技术证据与本地环境核验见 [启动实核](docs/acceptance/v0.9-v0.17/STARTUP-VERIFICATION.md)。

在本地编辑器打开 `storage/v17-station/accounts.json`，读取 `a`、`b` 或 `admin` 对应的用户名和随机密码。A 有主链和分页数据，B 用于账号隔离，admin 用于账号管理和无归属访问测试。凭据、数据库连接密码及运行数据保存在本机 `storage/`，不粘贴到验收报告或 Git。新库的 Run 和版本 ID 取自同一文件，历史报告中的 UUID 只适用于制作证据的原站。

停止时在 API 和 Vite 终端分别按 `Ctrl+C`，再执行 `docker stop medicalvision-v17-station-pg`。下次启动仍使用同一容器及其配对的 `storage/v17-station/`，以保留账号和成果。

### 合成数据和请求范围

整体验收站运行本地替身和 Vision 的本地知识功能。预置影像和模型分数均为合成。合成站封堵外部 HTTP，并仅允许专用合成图片哈希走推理替身。真实样例卡在该站可能显示为不可用。当前操作无需填写 API Key，也不触发真实模型请求。历史真实百炼结果按各版记录复核。

## 现有日常环境与普通应用

2026-11-18 在这台 Mac 只读核查确认另有一套原本用于日常操作和 v0.8.1 发审的环境。它和本次合成站分别监听，可以按各自端口访问。

| 项目 | 现有日常环境 | 本次累计合成站 |
| --- | --- | --- |
| 源码目录 | `/Users/winkle/project/medical_ai/medical-vision`，本地 HEAD `c242355`，有未提交改动 | 发布工作区 `/private/tmp/medical-vision-v17-candidate`，应用提交 `c08014a` |
| Web / API | 15173 / 18181，实测就绪，API 工厂 `v081_app:create_fixture` | 15314 / 18314，API 工厂 `scripts.acceptance.v17.serve_station:create_station` |
| PostgreSQL | `medicalvision-v081-user-review-pg`，15490，已应用 001–006 | `medicalvision-v17-station-pg`，15642，已应用 001–006、008–015 |
| 运行数据与配置 | `storage/local/acceptance-review/runtime/`，旧账号、媒体和已有许可配置 | `storage/v17-station/`，合成账号、影像与独立数据库 |

旧日常站的就绪状态对应目前运行的旧工厂。源目录有未提交改动，无法仅用其 HEAD 代表进程已装载的代码。旧库缺发布源码的 008–015，当前不具备接入 v0.17 的前提。**这次只读核查没有停写、备份或升级旧库。请继续用累计合成站验收 v0.17。**

如果后续要升级日常环境，先确认停写，备份数据库及配套影像目录，在**隔离副本**从干净发布源码设定副本连接，再执行 `PYTHONPATH="$PWD/apps/api/src" python -m medical_vision_api.manage migrate`。在副本核对既有账号、原 Run、版本和固定报告后再安排切换。保留原数据，已有多 Run 或续编数据时优先前向修复。[v0.17 迁移与回退说明](docs/acceptance/v0.17/LOCAL-ACCEPTANCE.md)

普通应用入口为 `medical_vision_api.ordinary:create_ordinary_app`。它拒绝验收故障配置，使用获准样例、本地 CV 和确定性解释。按 [v0.9 普通应用说明](docs/acceptance/v0.9/LOCAL-ACCEPTANCE.md) 配置；真实百炼与其他输入依已有许可执行。旧站的原始配置与操作背景见 [v0.8.1 历史手册](docs/acceptance/v0.8.1-user-review/USER-REVIEW.md)。两套账号及库各自保存。

## 代码和验收资料

- `apps/api/` 为 FastAPI 与 PostgreSQL 迁移，`apps/web/` 为 React 与 Vite。
- `scripts/acceptance/v17/` 为合成站装配和验证脚本，`deployment/` 为基础设施配置。
- [81 张原型](docs/product/screens/)辅助核对业务场景。现行界面使用项目锁定的 `medical-ui-contract@0.1.0` 外壳，判定标准以 [PRD](docs/PRD.md) 为准。
- [文档索引](docs/README.md) · [版本状态](docs/TASKS.md) · [A/B/C 交付计划](docs/versions/v0.9-v0.17-delivery-plan.md)。

在相应依赖环境下运行常规检查。

```bash
PYTHONPATH="$PWD/apps/api/src" python -m pytest apps/api/tests -q
```

```bash
cd apps/web
npm run typecheck
npm run lint
npm test
npm run build
```

隔离 PostgreSQL 验收与迁移的专用验证见 [v0.17 本地验收说明](docs/acceptance/v0.17/LOCAL-ACCEPTANCE.md)。
