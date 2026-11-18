# v0.16 本地手工验收

打开 [v0.16 工作台](http://127.0.0.1:15304/) 或 [记录页](http://127.0.0.1:15304/records)。使用 [合成站私有账号文件](/private/tmp/medical-vision-v16-candidate/storage/v16-station/accounts.json) 中的 `a.username` 和 `a.password`。B 用于跨账号比对。数据仅供本机合成验收。

## 服务已停时启动

候选目录是 `/private/tmp/medical-vision-v16-candidate`。打开 Docker Desktop。已初始化的数据库在独立终端启动。

```bash
cd /private/tmp/medical-vision-v16-candidate
docker start medicalvision-v16-station-pg
```

后端终端使用现有 Python 环境、合成输入标识和该站专属数据库。

```bash
cd /private/tmp/medical-vision-v16-candidate
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_INTEGRATION_URL VISION_V03_TEST_FAIL_STAGE VISION_REVIEW_REAL
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- storage/v16-station/db.env)@127.0.0.1:15632/vision_app"
export VISION_LOCAL_HTTP=1 VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_IMAGE_ROOT="$PWD/storage/v16-station/images" VISION_SAMPLE_MANIFEST=""
export VISION_V03_TEST_IMAGE_HASHES="$(cat storage/v16-station/image-hashes)"
export PYTHONPATH="$PWD/apps/api/src:$PWD"
/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python -m uvicorn scripts.acceptance.v16.serve_station:create_station --factory --host 127.0.0.1 --port 18304 --no-access-log
```

前端另开一个终端，只需一个 Vite 进程。

```bash
cd /private/tmp/medical-vision-v16-candidate/apps/web
./node_modules/.bin/vite --config vite.v16-station.config.ts --host 127.0.0.1 --port 15304 --strictPort
```

全新空站可从候选根目录运行 `bash scripts/acceptance/v16/prepare_station.sh` 构造数据和专用账号，然后按上方命令启动。浏览器始终访问 15304。15173 是本地代理的后端可信来源，旧站无需启动。

## 约 12 分钟验收

1. 登录 A，到记录页点击「查看」。选择一个目前只有一次运行的记录，点「前往重新分析」，在运行页点「重新分析」，连续点击两次「确认发起」。应出现第 2 次 Run，运行历史只有两条，仍是同一条影像记录。刷新、切回第 1 次再回来，数量保持两条。
2. 另选一条单 Run 记录，打开「人工复核」，在总体备注输入「保留草稿」。点「重新分析」，选「取消」。应留在原页，备注保留，运行与正式版本数量不增加。
3. 在同一条记录再次点「重新分析」并选「保存后继续」。应能确认原 Run 已保存，接着确认发起。回原 Run 的正式历史查看新增版本和备注。新 Run 自己的历史起初为空。
4. 再选一条单 Run 记录，填写备注并点「同步草稿」，再发起重新分析并选「放弃草稿并继续」。确认后，原草稿应不再出现，原 Run 的正式成果仍可查看，新 Run 出现在独立分组。
5. 打开种子自带的双 Run 记录。可用账号文件中 `a.multi_record` 拼在 `http://127.0.0.1:15304/records/` 后直达。分别打开两个分组的 v1/v2。进报告时明确选择一次 Check。核对预览和下载 JSON 的 Run ID、版本 ID、Check ID、Evidence 和摘要。逐级返回应仍在原 Run 的历史。
6. 390px 模拟下完成一次组间查看、改动草稿、重新分析或取消，并查看固定报告。表格可在容器内横滚。切到 B 以后用 A 的 Run 链接应看不到 A 的资料。

[18 组独立验收及证据](LEAD-REPORT.md) · [迁移与回退的 Dev 交接](DEV-REPORT.md)。已有多 Run 的数据需要前向修复，v0.15 无法读取该记录的当前 Run。
