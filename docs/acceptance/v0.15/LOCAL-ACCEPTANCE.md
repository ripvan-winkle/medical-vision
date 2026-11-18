# v0.15 本地验收

本版合成站位于 [127.0.0.1:15294](http://127.0.0.1:15294/)。候选目录是 `/private/tmp/medical-vision-v15-candidate`。账号 A、B 和 admin 的凭据保存在本机候选目录 `storage/v15-station/accounts.json`，该文件用于本地登录。A 两种模式各 60 条，B 共 7 条，admin 无研究记录。

站点运行中可直接登录。[Lead 独立验收](LEAD-REPORT.md)记录 16 组结果。重启可分别启动容器、后端和前端。

```bash
cd /private/tmp/medical-vision-v15-candidate
docker start medicalvision-v15-station-pg
```

后端终端

```bash
cd /private/tmp/medical-vision-v15-candidate
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_TEST_IMAGE_HASHES VISION_V03_INTEGRATION_URL VISION_V03_TEST_FAIL_STAGE VISION_REVIEW_REAL
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- storage/v15-station/db.env)@127.0.0.1:15622/vision_app"
export VISION_LOCAL_HTTP=1 VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_IMAGE_ROOT="$PWD/storage/v15-station/images" VISION_SAMPLE_MANIFEST=""
export PYTHONPATH="$PWD/apps/api/src:$PWD"
/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python -m uvicorn scripts.acceptance.v15.serve_station:create_station --factory --host 127.0.0.1 --port 18294 --no-access-log
```

```bash
cd /private/tmp/medical-vision-v15-candidate/apps/web
./node_modules/.bin/vite --config vite.v15-station.config.ts --host 127.0.0.1 --port 15294 --strictPort
```

仅在新站尚未初始化时运行 `bash scripts/acceptance/v15/prepare_station.sh`。已存在站点时脚本拒绝覆盖。Vite 只为本地 15294 来源向独立 API 转发受信任来源。合成站使用本地执行器、禁止外部 HTTP 和真实 CV，静态排队及运行状态不触发执行。离线回归命令 `bash scripts/acceptance/v15/run_offline.sh` 使用另一个一次性 PostgreSQL 15621 并清理。

1. 登录 A，打开记录页。查看未归档 60 条和已归档 60 条，分别验证三页。
2. 选择未运行、未保存版本、上传和起日 2026-01-26。应用前列表保持，应用后未归档匹配 24 条。排序为更新时间最早，第二页 4 条。详情返回后同样的条件、排序、模式仍在，当前页为第一页。
3. 刷新，检查日期及所用时区仍与 URL 已应用条件相同。清空筛选后当前模式和排序保留。应用未运行与全部已复核会出现无匹配提示，清空恢复。
4. 在带筛选的列表取消及确认归档，切已归档并恢复，再检查两模式计数。测试账号间隔离可从独立登录开始。
5. 在 390px 下应用同一组筛选并翻页。左右滑动表格可依次查看完整名称和操作列，整个页面保持在视口内。
6. A 的双版本记录可由 `accounts.json` 中的首个 Run 定位，分别检查历史、Check 和报告快照。

本版没有数据库迁移。新旧分页游标版本不同，旧游标需从第一页恢复。回退应用前停止新写入，保留数据库和快照，从旧版列表第一页进入。Lead 已在一次性合成库启动 v0.14 后端，与 v0.15 对照两种各 60 条记录的顺序，以及两版历史、Check 和报告的读取结果。游标有效性由同一数据库快照内的匹配记录顺序确定。实际耗时随单个账号下匹配量增长，120 条合成规模之外未做性能测量。
