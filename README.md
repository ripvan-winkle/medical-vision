# Medical Vision

面向医学学习和非临床研究的影像复核工作台。围绕一张正位胸部 X 光图片完成输入确认、模型研究、Evidence 核对、人工复核、版本保存和报告导出。仅用于研究与学习，不构成临床诊断。

本仓库包含 FastAPI 后端、React 前端、数据库迁移、隔离基础设施、测试和项目文档。真实密钥、模型文件、私有样例和运行数据不进入 Git。当前v0.14已通过本地技术验收并获Owner授权交付；范围以 [PRD](docs/PRD.md) 为准。

## v0.14 本地验收

打开 [本地候选](http://127.0.0.1:15284/)。候选路径、专用账号位置、数据库/后端/前端分开启动的原生命令和7步手工验收见 [本地验收说明](docs/acceptance/v0.14/LOCAL-ACCEPTANCE.md)；结论见 [Lead报告](docs/acceptance/v0.14/LEAD-REPORT.md)。普通启动配置仍见下文。

v0.14已推送origin/dev的`611507e`；[验收复盘](docs/versions/v0.14-retrospective.md)。v0.15 已签收并发布到 origin/dev 的 `e3d7f69`。[复盘](docs/versions/v0.15-retrospective.md) · [v0.16 开发计划](docs/versions/v0.16-plan.md)

## 核心能力

- 独立登录、可撤销会话、admin/user 角色、受邀开通与用户列表。
- 五张已批准胸片样例、PNG/JPEG 单图上传、来源预览与输入确认。
- 本地 CV 推理、五项 Evidence、百炼解释与工程字段核对。
- 五项人工复核、备注、显式同步草稿、冲突处理与正式版本保存。
- 本人影像记录、研究与版本历史、固定版本及 Check 的报告、打印与 JSON 导出。
- 逐对象权限隔离、运行阶段持久化、失败与重试状态展示。

## 技术栈

- 后端：Python 3.12、FastAPI、SQLAlchemy、psycopg、PostgreSQL。
- 前端：React、TypeScript、Vite、Ant Design、React Router。
- 模型：本地 PyTorch CV 模型、阿里云百炼 `qwen3.8-flash` 解释。
- 本地运行：Conda 隔离环境、Docker PostgreSQL；API 与前端分别在终端前台运行。

## 目录结构

- `apps/api/src/medical_vision_api/`：后端 API、身份、研究、复核和报告逻辑。
- `apps/api/migrations/`：PostgreSQL 迁移。
- `apps/web/`：React 前端。
- `deployment/`：隔离基础设施配置。
- `scripts/`：已有探针、测试与验收配置模块。
- `docs/`：需求、版本计划、审查手册及验证证据。
- `docs/product/screens/`：本项目内的 81 张原型图副本。
- `data/samples/approved/`：本机五张已批准真实样例，不随 Git 分发。
- `storage/`：本机环境、凭据、私有图片及运行产物，不随 Git 分发。

## 文档入口

- [PRD](docs/PRD.md)：唯一需求标准。
- [功能审查手册](docs/acceptance/v0.8.1-user-review/USER-REVIEW.md)：72 个功能行为点与 10 个后台核对点，按编号逐项审查。
- [81 张原型图](docs/product/screens/) · [逐图适用范围](docs/versions/v0.8.1/prototype-checklist.md)：本期对照 50 张图中的 P0 部分，其余 31 张排除。
- [关键页原型](docs/prototype/key-pages.html)：认可的业务内容与流程方向。
- [任务状态](docs/TASKS.md) · [文档索引](docs/README.md)。

## 本地恢复

需要 Docker Desktop、Conda、Node.js 22.22.0 至 22.x 和 npm。以下命令以本机项目路径为准。

**当前这台 Mac 已准备好依赖、数据库、迁移 001–006、验收账号、样例和模型配置，可直接从「启动服务」开始。** 不需要重新初始化或创建账号。

启动 FastAPI 和运行后端测试只需激活 Conda 环境 `medical-vision`。本机通过 Conda 默认环境目录中的同名链接复用已有的 `storage/envs/api`。

完整的本地模型验收还依赖第二个 Conda 环境，用于运行 PyTorch CV 推理。FastAPI 通过 `VISION_V03_CV_PYTHON` 指定的 Python 解释器启动推理子进程，无需手动激活 CV 环境。前端依赖已在 `apps/web/node_modules`。

若终端出现 `Remove existing environment?`，输入 `n` 回车拒绝，然后回到下方「启动服务」。这是对已有环境重复执行创建命令时的覆盖提示，不是正常启动步骤。

本机验收使用现有容器 `medicalvision-v081-user-review-pg` 和数据卷 `medicalvision-v081-user-review-data`。账号、影像、草稿和历史结果依赖这套数据库与 `storage/local/acceptance-review/runtime/` 配套目录；保留它们即可继续验收。

全新机器还需恢复私有样例、本地 CV 环境与权重、百炼配置及数据库。这些内容不随 Git 下载，单独安装依赖不能恢复已有验收环境。基础设施模板见 [deployment/local/compose.yaml](deployment/local/compose.yaml)，旧 v0.2 开发环境说明见 [本地开发手册](docs/operations/local-development.md)，均不是本次已有验收数据的启动入口。

## 启动服务

由你分别启动数据库、后端和前端。以下命令不启动后台编排器，不依赖一键启动脚本。

| 服务 | 地址 | 运行方式 |
| --- | --- | --- |
| PostgreSQL | `127.0.0.1:15490` | 现有 Docker 容器 |
| FastAPI | `127.0.0.1:18181` | 终端 A 前台运行 |
| React / Vite | `127.0.0.1:15173` | 终端 B 前台运行 |

### 启动数据库

打开 Docker Desktop，然后执行：

```bash
docker start medicalvision-v081-user-review-pg
docker inspect --format '{{.State.Health.Status}}' medicalvision-v081-user-review-pg
```

等状态为 `healthy` 后启动后端。本机已完成迁移与账号初始化；日常启动无需再执行迁移或 `bootstrap-admin`。

### 终端 A：启动后端

先在终端 A 单独执行下面这行。看到提示符显示 `(medical-vision)` 后，再继续执行启动命令。

```bash
conda activate medical-vision
```

```bash
cd /Users/winkle/project/medical_ai/medical-vision &&
test "${CONDA_DEFAULT_ENV:-}" = medical-vision && {

unset VISION_DATABASE_PASSWORD_FILE
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cat storage/local/acceptance-review/runtime/db-password)@127.0.0.1:15490/vision_app"
export VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_LOCAL_HTTP=1
export VISION_REVIEW_ROOT="/Users/winkle/project/medical_ai/medical-vision/storage/local/acceptance-review/runtime"
export VISION_IMAGE_ROOT="/Users/winkle/project/medical_ai/medical-vision/storage/local/acceptance-review/runtime/images"
export VISION_SAMPLE_MANIFEST="/Users/winkle/project/medical_ai/medical-vision/storage/local/acceptance-review/runtime/real-samples/manifest.json"
export VISION_REVIEW_REAL=1
export VISION_V03_CV_PYTHON="/Users/winkle/project/medical_ai/medical-vision/storage/probes/v00/baseline/env/bin/python"
export VISION_V03_CV_MANIFEST="/Users/winkle/project/medical_ai/medical-imaging-data/runs/v015-final-20261012-001-output/final.manifest.json"
export VISION_V03_CV_WEIGHTS="/Users/winkle/project/medical_ai/medical-imaging-data/runs/v015-final-20261012-001-output/final.weights.pt"
export PYTHONPATH="/Users/winkle/project/medical_ai/medical-vision/apps/api/src:/Users/winkle/project/medical_ai/medical-vision/scripts/acceptance"

python -m uvicorn v081_app:create_fixture --factory --host 127.0.0.1 --port 18181
}
```

`v081_app:create_fixture` 是已经准备好的本机验收应用配置入口：调用项目 FastAPI 应用，并接入五张样例的真实模型许可和已有合成异常数据。它不会代你启动数据库或前端。当前通用入口 `medical_vision_api.main:create_app` 不会自动注入百炼解释服务，所以本次完整验收使用上面的入口。

百炼地址、模型和密钥已保存在本机 `storage/local/acceptance-review/runtime/real-config.json`，无需在终端重新填写。请保留该目录中的配置与调用记录。

### 终端 B：启动前端

```bash
cd /Users/winkle/project/medical_ai/medical-vision/apps/web
npm run dev
```

Vite 已配置将 `/api` 转发到 `http://127.0.0.1:18181`，并固定使用 15173 端口。浏览器访问：

```text
http://127.0.0.1:15173/
```

使用 `127.0.0.1`，与后端允许的登录来源一致。

### 健康检查

在另一个终端执行：

```bash
curl -fsS http://127.0.0.1:18181/api/ready
curl -fsS http://127.0.0.1:15173/api/ready
```

两条均应返回 `{"status":"ready"}`。这证明 API 与前端代理可以访问数据库；模型流程仍以你在页面上的实际运行为准。

### 停止服务

在后端、前端终端分别按 `Ctrl+C`，再停止数据库：

```bash
docker stop medicalvision-v081-user-review-pg
```

停止不会删除数据库、账号或验收记录。下次仍按「数据库 → 后端 → 前端」启动。

## 本地验收

- 普通账号 `review_a` 用于正常流程与已有记录；`review_admin` 用于用户管理、受邀开通；`review_b` 用于空记录和账号隔离。
- 密码沿用 Owner 已交付的值，也可查看本机 `storage/local/acceptance-review/runtime/accounts.json`。密码不写入 Git 或页面。
- 登录后，从工作台选用五张真实样例，完成确认、显式启动、结果核对、人工复核、同步草稿、保存、历史与报告流程。
- 五张样例的真实 CV 与百炼调用已获授权。只外发五项结构化 Evidence，不发送原图；主动运行或重试可能产生费用。启动服务本身不调用模型。
- 合成上传材料与异常记录保留在验收数据中，带合成标识。任意其他上传图片不属于本次真实模型授权范围。
- 在编辑器打开 [功能审查手册](docs/acceptance/v0.8.1-user-review/USER-REVIEW.md)，对照 [81 张原型图](docs/product/screens/) 操作并按编号记录结果。后端保障按手册的证据核对，不以页面能操作代替证明。

此前 `15190–15192` 的专用门户、代理和三配置站已经停止，本次直接启动方式不使用这些站。历史材料中的这些站点链接与代理故障命令属于先前验收环境，不能直接当作当前入口；当前应用统一使用 `http://127.0.0.1:15173/`。预置记录可从「影像记录／历史」查找，需额外故障注入的专项按手册单独记录，不冒充普通启动已覆盖。

81 张原图的原始目录仍为 `/Users/winkle/project/medical_ai/medical-imaging/docs/product/screens/`；当前项目 `docs/product/screens/` 已有相同的 81 张副本，并已逐张校验 SHA-256。

## 验证命令

后端测试：

```bash
cd /Users/winkle/project/medical_ai/medical-vision &&
conda activate medical-vision &&
PYTHONPATH=apps/api/src python -m pytest apps/api/tests -q
```

前端验证：

```bash
cd /Users/winkle/project/medical_ai/medical-vision/apps/web
npm run typecheck
npm run lint
npm test
npm run build
```

## API 概览

- `GET /api/ready`：数据库就绪检查。
- `POST /api/auth/login`、`GET /api/auth/me`、`POST /api/auth/logout`：登录、当前身份与退出。
- `GET /api/users`、`POST /api/users/invite`、`POST /api/auth/setup`：用户列表、受邀开通与首次设置。
- `GET /api/samples`、`POST /api/image-inputs`：样例与输入准备。
- `POST /api/image-inputs/{input_id}/confirm`：确认并保存本人影像记录。
- `GET /api/image-records`：本人影像记录。
- `POST /api/image-records/{record_id}/run`：显式启动研究。
- `GET /api/research-runs/{run_id}`：研究阶段、Evidence 与解释结果。
- `POST /api/research-runs/{run_id}/revisions`：正式保存人工复核版本。

## 开发说明

影像与业务数据按用户隔离；管理员管理账号不自动获得读取其他用户研究内容的权限。Evidence 原始分数、解释、人工复核和工程 Check 分别保留，工程一致性不等于医学正确性。

UI 外壳及基础组件采用锁定的 `medical-ui-contract@0.1.0`，原型用于理解业务内容、位置与流程。协作约定见 [AGENTS.md](AGENTS.md)，版本交付和验收证据见 [docs/TASKS.md](docs/TASKS.md)。

### v0.9 本机普通应用

v0.9 可使用普通应用工厂执行获准样例并生成本地确定性说明。沿用独立 PostgreSQL、受邀账号、已核准样例及匹配的 CV 配置。在仓库根目录设置 `PYTHONPATH="$PWD/apps/api/src"`，用 `python -m uvicorn medical_vision_api.ordinary:create_ordinary_app --factory --host 127.0.0.1 --port 18181` 启动 API。另开终端在 `apps/web` 执行 `npm run dev`。

[验收及启动配置](docs/acceptance/v0.9/LOCAL-ACCEPTANCE.md) · [Lead 复核](docs/acceptance/v0.9/LEAD-REPORT.md) · [复盘](docs/versions/v0.9-retrospective.md)
