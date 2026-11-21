# Medical Vision

面向医学学习与非临床研究的单张胸部 X 光研究工作台。支持影像确认、五项 Evidence、知识解释、追问与摘要、人工复核、版本历史及固定报告。仅用于研究与学习。

[需求 PRD](docs/PRD.md) · [v0.24 本机验收](docs/acceptance/v0.24/USER-REVIEW.md) · [研究样例 1 点击手册](docs/acceptance/v0.9-v0.17/SAMPLE-WALKTHROUGH.md) · [整体验收](docs/acceptance/v0.9-v0.17/USER-REVIEW.md) · [81 张原型](docs/acceptance/v0.9-v0.17/PROTOTYPE-MATRIX.md)

`dev` 与 `origin/dev` 用于日常开发和本地验收。`main` 与 `origin/main` 用于生产发布。验收通过的开发变更归档到 `dev`，快进推送到 `origin/dev`。生产合并和上线按单独授权执行。

<a id="integrated-acceptance"></a>

## 本机统一启动入口

本机从 **`/Users/winkle/project/medical_ai/medical-vision` 的 `dev` 分支**运行前端和后端。浏览器打开 [http://127.0.0.1:15173/](http://127.0.0.1:15173/)，使用原来的 `review_a` 测试密码登录。首页提供五张已批准的真实例图。

| 服务 | 地址 | 启动方式 |
| --- | --- | --- |
| 前端 | `127.0.0.1:15173` | Vite，启动一个前端 |
| 后端 | `127.0.0.1:18181` | Uvicorn，普通样例应用 |
| 样例数据库 | `127.0.0.1:15643` | Docker 容器 `medicalvision-v17-samples-pg`，已到迁移 026 |

历史验收报告里的临时工作区和端口用于保存当时的验证记录。启动时以本节的目录、分支和端口为准。先核对当前源码。

```bash
cd /Users/winkle/project/medical_ai/medical-vision
git branch --show-current
git status --short --branch
git log -1 --oneline
```

### 数据库

打开 Docker Desktop，使用已准备好的样例数据库。

```bash
docker start medicalvision-v17-samples-pg
docker exec medicalvision-v17-samples-pg pg_isready -U vision_app -d vision_app
```

使用更早的本地库升级时，先停止向该库写入、备份并在隔离副本核对迁移。确认后，在项目根目录使用该库的环境配置执行：

```bash
cd /Users/winkle/project/medical_ai/medical-vision
source storage/v17-samples/api-env.sh
storage/envs/api/bin/python -m medical_vision_api.manage migrate
```

### 终端 A 启动 API

本机 `storage/v17-samples/api-env.sh` 设置配套数据库、图片目录、本地 CV 和样例清单。私有运行数据和凭据存放在 `storage/`，与源码分别维护。

```bash
cd /Users/winkle/project/medical_ai/medical-vision
source storage/v17-samples/api-env.sh
storage/envs/api/bin/python -m uvicorn medical_vision_api.ordinary:create_ordinary_app --factory --host 127.0.0.1 --port 18181 --no-access-log
```

### 终端 B 启动 Web

```bash
cd /Users/winkle/project/medical_ai/medical-vision/apps/web
./node_modules/.bin/vite --host 127.0.0.1 --port 15173 --strictPort
```

两条就绪检查都应返回 `{"status":"ready"}`。

```bash
curl -fsS http://127.0.0.1:18181/api/ready
curl -fsS http://127.0.0.1:15173/api/ready
```

前后端已运行时可直接打开网页。需要停止时，在两个终端分别按 `Ctrl+C`，再执行 `docker stop medicalvision-v17-samples-pg`。容器与 `storage/v17-samples/images/` 配对保留。

样例 2 的收尾验收以及本次 E3 知识增强的启动配置见[样例 2 本机验收](docs/acceptance/v0.43/MVP-RESEARCH-OWNER.md)。验收库 025、026 为 E3 知识回合的新增表和索引。

### 首次安装和数据库范围

洁净环境需要 Docker Desktop、Python 3.12、Node.js 22.22.0 至 22.x 和 npm。本机已有 `storage/envs/api` 和 `apps/web/node_modules`。其他空检出可按锁文件安装依赖。

```bash
cd /Users/winkle/project/medical_ai/medical-vision
python3.12 -m venv storage/envs/api
storage/envs/api/bin/python -m pip install -r apps/api/requirements.lock
cd apps/web
npm ci
```

全新机器需要另备专用数据库、受邀账号、获准样例清单和本地 CV 权重。普通应用可运行获准的内置样例和已确认的本机研究 PNG／JPEG。知识解释和追问默认在本机执行。

- [v0.33 从样例选择到固定报告及导出](docs/acceptance/v0.33/USER-REVIEW.md)
- [模型来源、评价和指南返回](docs/acceptance/v0.32/LEAD-REPORT.md#本机验收)
- [本人上传与报告步骤](docs/acceptance/v0.26/LEAD-REPORT.md#本机复现) · [知识追问及历史](docs/acceptance/v0.28/LEAD-REPORT.md#本机验收步骤) · [句级核对与个人版本](docs/acceptance/v0.29/LEAD-REPORT.md#本机验收步骤) · [记录搜索与最近正式版](docs/acceptance/v0.30/LEAD-REPORT.md#本机验收步骤) · [普通应用环境说明](docs/acceptance/v0.9/LOCAL-ACCEPTANCE.md)

原 v0.8.1 数据库保存在 15490。默认入口使用 15643 的样例库，保留已有的样例 Run，并提供知识库和历史草稿会话。若要升级原库，先停写、备份并在隔离副本验证。[迁移和回退边界](docs/acceptance/v0.21/LEAD-REPORT.md)

## 代码和验收资料

- `apps/api/` 为 FastAPI 与 PostgreSQL 迁移，`apps/web/` 为 React 与 Vite。
- [v0.17 复盘](docs/versions/v0.17-retrospective.md) · [18 组验收](docs/acceptance/v0.17/LEAD-REPORT.md) · [文档索引](docs/README.md)。
- [原型目录](docs/product/screens/)辅助核对业务场景。现行界面使用项目锁定的 `medical-ui-contract@0.1.0`，判定标准以 [PRD](docs/PRD.md) 为准。

```bash
cd /Users/winkle/project/medical_ai/medical-vision
PYTHONPATH="$PWD/apps/api/src" storage/envs/api/bin/python -m pytest apps/api/tests -q
cd apps/web
npm run typecheck
npm run lint
npm test
npm run build
```
