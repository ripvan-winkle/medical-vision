# Medical Vision

面向医学学习和非临床研究的影像复核工作台。当前版本支持独立账号、影像输入、确认和个人记录回看，版本范围与验收状态见[任务记录](docs/TASKS.md)。

## 核心能力

- 受邀账号开通、独立登录与会话，管理员管理用户。
- 选择本地已审核样例或上传 PNG/JPEG 图片，预览并确认输入。
- 保存个人影像记录并回看，按账号隔离访问。

## 技术栈

- 后端使用 Python 3.12、FastAPI、SQLAlchemy 和 PostgreSQL。
- 前端使用 React、TypeScript、Vite 和 React Router。
- 本地 Python 运行在项目私有 Conda 环境，PostgreSQL 运行在 Docker 容器。

## 目录结构

- `apps/api/` 包含后端、数据库迁移和测试。
- `apps/web/` 包含前端工作台和测试。
- `deployment/` 包含本地应用与探针的 Compose 配置。
- `scripts/` 包含本地启动和验证工具。
- `docs/` 保存需求、原型、版本计划与验收记录。

## 文档入口

- [产品需求](docs/PRD.md) 是项目需求标准。
- [认可原型](docs/prototype/key-pages.html) 展示四页视觉方向。
- [任务记录](docs/TASKS.md) 保存状态和验收证据。
- [文档索引](docs/README.md) 提供其余项目文档入口。

## 本地恢复

以下步骤适用于 Apple Silicon Mac，需要 Docker Desktop、Conda、Node.js 22 和 npm。先启动 Docker Desktop，所有命令从项目根目录执行。

首次安装依赖并初始化独立 PostgreSQL：

```bash
bash scripts/local.sh init
```

脚本按 `apps/api/conda-osx-arm64.lock` 创建项目私有 Conda 环境 `storage/envs/api`，使用 Python 3.12.14，并安装后端锁定依赖和前端依赖。已有环境会被复用。该环境、数据库密码和私有影像均位于 Git 忽略目录。

首次使用数据库时创建管理员：

```bash
bash scripts/local.sh bootstrap-admin
```

输入用户名和两次相同的密码。密码长度为 6～256 个字符，输入时终端不会显示字符。看到 `Administrator initialized` 后即可使用该账号登录。

## 本机启动

启动数据库：

```bash
docker start medicalvision-v02-local-pg
```

在后端终端激活项目 Conda 环境，设置本地配置并启动 API：

```bash
conda activate "$PWD/storage/envs/api"
unset VISION_DATABASE_PASSWORD_FILE
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- storage/local/database.env)@127.0.0.1:15432/vision_app"
export VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_LOCAL_HTTP=1
export VISION_IMAGE_ROOT="$PWD/storage/local/private-images"
export PYTHONPATH="$PWD/apps/api/src"
python -m uvicorn medical_vision_api.main:create_app --factory --host 127.0.0.1 --port 18181
```

另开终端，在项目根目录启动前端：

```bash
cd apps/web
npm run dev
```

打开 [http://127.0.0.1:15173/](http://127.0.0.1:15173/)。可在另一个终端检查前端代理和数据库是否就绪：

```bash
curl -fsS http://127.0.0.1:15173/api/ready
```

本机启动时，工作台会直接读取 `data/samples/approved/` 中的五张已审核样例。若后端终端之前设置过其他清单，先执行 `unset VISION_SAMPLE_MANIFEST`，再启动 API。

停止时，在前后端终端分别按 Ctrl+C，再运行 `docker stop medicalvision-v02-local-pg`。数据库卷和私有影像会保留。

## 验证命令

在项目根目录激活私有环境后检查后端：

```bash
conda activate "$PWD/storage/envs/api"
cd apps/api
PYTHONPATH=src ruff check src tests
mypy --cache-dir ../../storage/cache/mypy src
PYTHONPATH=src python -m pytest -q
```

在前端目录运行：

```bash
cd apps/web
npm run lint
npm run typecheck
npm test
npm run build
```

已审核样例配置、手工初始化、Compose 和排障步骤见[本地运行手册](docs/operations/local-development.md)。
