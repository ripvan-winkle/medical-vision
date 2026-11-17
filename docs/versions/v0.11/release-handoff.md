# v0.11 启动、迁移与回退

2026-11-18。本地合成验收通过。 [最终验收](../../acceptance/v0.11/LEAD-REPORT.md) · [复盘](../v0.11-retrospective.md)

## 应用启动

使用根 README 中已配置的 Vision 专属环境和数据库。先在配置了该数据库环境变量的终端显式运行迁移，再分别启动 API 与前端。

```bash
cd /Users/winkle/project/medical_ai/medical-vision
export PYTHONPATH="$PWD/apps/api/src"
storage/envs/api/bin/python -m medical_vision_api.manage migrate
storage/envs/api/bin/python -m uvicorn medical_vision_api.ordinary:create_ordinary_app --factory --host 127.0.0.1 --port 18181
```

另开终端。

```bash
cd /Users/winkle/project/medical_ai/medical-vision/apps/web
npm run dev -- --host 127.0.0.1 --port 15173
```

上面的目录按本项目主目录示例编写，检出本版时在实际检出目录执行。数据库地址、密码文件和可信来源继续使用原 README 的本地配置，凭据不写入命令或文档。普通启动使用本地追问规则。

## 迁移与兼容

`011_evidence_followups.sql` 依赖已有身份、Run 和正式版本能力，新增 `vision_followup_turns` 及作用域索引。正常迁移工具按文件顺序执行 001–011，已有迁移保持幂等。011 不依赖主目录并行生产包的 007。旧 Run 在 Evidence 和机器原稿已就绪时可追问。新正式版本对应新正文身份，已有会话不会自动进入新版本。

本地专用数据库在验收中实际完成全量迁移与旧快照回归。生产数据库未迁移，本交接不包含生产部署。

## 独立合成复现

```bash
cd /private/tmp/medical-vision-v11-candidate
bash scripts/acceptance/v11/prepare_station.sh
bash scripts/acceptance/v11/start_station.sh
```

已有验收目录或同名容器时，准备脚本会拒绝覆盖。已存在时启动其专用容器，保留原状态。

```bash
docker start medicalvision-v11-station-pg
```

另开终端，在候选中启动前端。

```bash
cd /private/tmp/medical-vision-v11-candidate/apps/web
npm exec -- vite --config vite.v11-station.config.ts
```

地址为 `http://127.0.0.1:15254`，API 18254，专用 PostgreSQL 15582。账号保存在候选忽略目录 `storage/v11-station/accounts.json`，权限 0600。本地站阻止外部 HTTP 和真实 CV。故障文件仅用于合成站，验收结束时为 `normal`。

## 恢复与回退

回执未知先读取原正文会话，用原操作标识确认已受理问题。已确认失败再显式重试或删除。应用重启后，超过等待期限的旧 pending 会标为中断，不能当成新问题自动生成。

停用本版可停止前后端并运行上一版代码，保留 011 的独立表和会话记录。既有 Evidence、正式版本和报告不需回写。不要删除待确认的操作记录。专用验收环境可停止上述进程和 `medicalvision-v11-station-pg`，保留数据以便复核。
