# Medical Vision

面向医学学习与非临床研究的单张胸部 X 光研究工作台。支持影像确认、五项 Evidence、知识解释、追问与摘要、人工复核、版本历史及固定报告。仅用于研究与学习。

[第一次看片并导出报告](docs/acceptance/v0.50/FIRST-RECORD.md) · [文档索引](docs/README.md) · [需求 PRD](docs/PRD.md) · [本机运行配置](docs/operations/local-development.md) · [部署说明](docs/deployment/production-package-b.md)

`dev` 与 `origin/dev` 用于日常开发和本地验收。`main` 与 `origin/main` 用于生产发布。验收通过的开发变更归档到 `dev`，快进推送到 `origin/dev`。生产合并和上线按单独授权执行。

<a id="integrated-acceptance"></a>

## 本机统一启动入口

开发、联调和 Owner 验收共用主目录的 `dev`、一套已安装依赖和同一个 Vision 业务库。打开 Docker Desktop 后，在终端执行：

```bash
cd /Users/winkle/project/medical_ai/medical-vision
bash scripts/local.sh up
```

打开[影像工作台](http://127.0.0.1:15173/)，使用管理员提供的账号和密码。首次 `up` 从环境专属私有配置核对两个初始账号并实测登录。重复执行会检查并复用运行中的服务。用 `bash scripts/local.sh status` 核对当前入口、API 的数据库连接及 RAG 签名和向量。此检查无需发送模型请求。[准备初始账号凭据](docs/operations/local-development.md#initial-accounts)

| 组件 | 统一配置 |
| --- | --- |
| Web / API | 主目录 `apps/web`、`apps/api/src`，分别监听 15173、18181。admin 和 user 均可使用本人研究流程。 |
| Vision 业务数据 | PostgreSQL `medicalvision-v17-samples-pg`，回环 15643，库名 `vision_app`。账号、影像记录、对话、复核和报告共用此库。影像文件配对保存在 `storage/v17-samples/images/`。 |
| 追问 | 关闭知识增强使用已配置的 Qwen，开启后访问 Medical LLM 固定入口 56503。知识服务内部的 MySQL、Milvus 和 Redis 由该服务统一管理。 |

本机维护、备份及历史实例处置见[运行手册](docs/operations/local-development.md)。普通受邀账号两种模式的验收见[追问运行记录](docs/operations/invited-followup-trial.md)。

## 代码和验收资料

- `apps/api/` 为 FastAPI 与 PostgreSQL 迁移，`apps/web/` 为 React 与 Vite。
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
