# v0.14 本地验收步骤

2026-11-18。本地技术验收14/14组通过，Owner已授权收口，以下保留可复现手工步骤。**现在可以直接打开 [v0.14 工作台](http://127.0.0.1:15284/)**，不必重启。候选在 `/private/tmp/medical-vision-v14-candidate`，只启动一个Web和一个API；PostgreSQL单独在Docker中运行。这是独立合成验收站，未运行真实CV或外部模型。

## 登录

账号文件：[候选私有账号](/private/tmp/medical-vision-v14-candidate/storage/v14-station/accounts.json)。用本机编辑器打开，取 `a.username` 和 `a.password`，在 [登录页](http://127.0.0.1:15284/login) 输入。`b`用于切号隔离，`admin`仅有用户管理权限，没有本人的研究记录。凭据不在报告和Git内。

结束时A有22条未归档、22条已归档和5条最近研究。计数会随你的操作变化。[两版摘要样例记录](http://127.0.0.1:15284/records/3e4dad9e-3d96-4ee6-882e-7aba62791b3b) · [该研究历史](http://127.0.0.1:15284/runs/3f3dfa1c-d8c9-4ed8-a754-1fab552c5e72/history)。这些直达链接属于当前合成站。

## 只有服务停掉时才启动

先打开Docker Desktop。以下终端分别保持运行，已有服务占用端口时不要再开第二份。

终端1，只启动数据库容器：

```bash
cd /private/tmp/medical-vision-v14-candidate
docker start medicalvision-v14-station-pg
```

终端2，直接启动后端（普通环境变量及uvicorn命令，不用启动包装脚本）：

```bash
cd /private/tmp/medical-vision-v14-candidate
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_TEST_IMAGE_HASHES VISION_V03_INTEGRATION_URL VISION_V03_TEST_FAIL_STAGE VISION_REVIEW_REAL
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- storage/v14-station/db.env)@127.0.0.1:15612/vision_app"
export VISION_LOCAL_HTTP=1
export VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_IMAGE_ROOT="$PWD/storage/v14-station/images"
export VISION_SAMPLE_MANIFEST=""
export PYTHONPATH="$PWD/apps/api/src:$PWD"
/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python -m uvicorn scripts.acceptance.v14.serve_station:create_station --factory --host 127.0.0.1 --port 18284 --no-access-log
```

终端3，直接启动前端：

```bash
cd /private/tmp/medical-vision-v14-candidate/apps/web
./node_modules/.bin/vite --config vite.v14-station.config.ts --host 127.0.0.1 --port 15284 --strictPort
```

数据库15612、API18284、Web15284相互独立。代理配置仅在本地将15284的Origin映射为后端可信的15173，保留该配套配置；浏览器打开15284。不要使用本仓库普通 `npm run dev` 来启动这个候选，它附带旧端口15173。此站有专用合成执行器，不能替换为生产配置。

当前本机已具备Python环境和候选的node_modules链接。`prepare_station.sh`只用于全新隔离站，现有目录存在时拒绝覆盖；本轮不需重建、迁移旧站或安装新的模型。Web/API重启看各自终端，旧启动日志在 `storage/v14-station/`。

## 约10分钟手工验收

1. **最近研究**：A登录后在工作台看到最多5条，点“继续研究”打开原Run，再返回。应能看到原Evidence，不重新分析或新增运行。
2. **改名**：打开上方两版摘要样例记录，点“重命名”。先输入空白并确认，应报1–80字符错误且保留输入。再填“我的v0.14验收记录”保存，刷新仍为新名称，原“来源”不变；返回列表和工作台核对同名。
3. **归档取消与确认**：在该记录点归档，先取消，记录应仍未归档；再确认，未归档数减1、已归档数加1，最近区不再显示这条研究。
4. **归档列表与恢复**：切“已归档”，刷新后仍保持该模式，必要时点下一页找记录。点查看、再点“查看研究运行”，原成果仍可读且不会自动恢复。返回记录详情点恢复，恢复后列表及计数回到原值。
5. **两版与报告**：打开上方历史链接，v1有2项摘要、v2有1项。分别打开版本→“选择检查并预览报告”→明确选“尝试1”→打开预览。应显示该版本和该Check，来源、五项及摘要保持；E3分数是缺失/null。用“返回历史版本”→“返回版本列表”→“返回最新继续复核”逐级返回，不应串版。Check为中断状态也可阅读带状态的原报告。
6. **分页与窄屏**：两种列表初始均为20＋2条。翻到下一页，再回第一页；将浏览器宽度调至390px，完成一次改名、归档和恢复。整页不应横向溢出；表格本身可横向滑动查看名称、来源和状态。
7. **切号隔离**：通过登录页换成B，只看到B的1条研究；用A的样例直达链接应提示不可访问，不显示A详情。管理员没有研究记录。最后换回A，应重新看到A的数据。

异常丢回执、并发、迟到响应、过期会话和旧版兼容由自动化及Lead独立故障验收覆盖，不需要你改库或打开测试钩子。遇到问题记录所在步骤、当前URL和实际表现即可。

## 结果、回归与回退

[Lead完整14组结果](LEAD-REPORT.md) · [浏览器指标](lead-verification.json) · [QA补充](QA-SUPPLEMENT.md)。真实模型、真机、触摸与键盘专项未在本轮新增验证；未改的原生PDF沿用v0.13。

需要重跑技术检查时：候选根目录 `bash scripts/acceptance/v14/run_offline.sh`（12＋7项）或 `bash scripts/acceptance/v14/run_qa_supplement.sh`（3项），两者使用同一个临时端口15611，应顺序运行；均自动清理临时容器。前端在apps/web执行 `npm run build`、`npm run lint`、`npm test -- --run`，最终238项通过。

回退前停止新编辑，保留数据库、013元数据和版本快照，不删列、不重建库。已在独立合成库实际加载v0.13应用验证升级后的两版/Check/报告读取相等；未验证旧应用继续写入或生产回退。Owner已授权从候选提交推送origin/dev；v0.15使用新的独立候选。
