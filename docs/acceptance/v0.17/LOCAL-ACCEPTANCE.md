# v0.17 本地验收

候选目录 `/private/tmp/medical-vision-v17-candidate`。打开 [本地合成站](http://127.0.0.1:15314/)。候选内 `storage/v17-station/accounts.json` 是本机 A、B 和 admin 合成凭据文件，同目录 `db.env` 是专用数据库的口令。它们均不属于交付。

合成站重启时分别在三个终端执行：

```bash
docker start medicalvision-v17-station-pg
```

```bash
cd /private/tmp/medical-vision-v17-candidate
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_INTEGRATION_URL VISION_V03_TEST_FAIL_STAGE VISION_REVIEW_REAL
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- storage/v17-station/db.env)@127.0.0.1:15642/vision_app"
export VISION_LOCAL_HTTP=1 VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_IMAGE_ROOT="$PWD/storage/v17-station/images" VISION_SAMPLE_MANIFEST=""
export VISION_V03_TEST_IMAGE_HASHES="$(cat storage/v17-station/image-hashes)"
export PYTHONPATH="$PWD/apps/api/src:$PWD"
/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python -m uvicorn scripts.acceptance.v17.serve_station:create_station --factory --host 127.0.0.1 --port 18314 --no-access-log
```

```bash
cd /private/tmp/medical-vision-v17-candidate/apps/web
./node_modules/.bin/vite --config vite.v17-station.config.ts
```

新建环境可以运行 `bash scripts/acceptance/v17/prepare_station.sh`。已有站点会拒绝覆盖。测试用 CV 仅识别合成输入，服务端封堵外部 HTTP。

1. 从 A 的 `multi_record` 打开当前运行 `second_run` 的正式历史。已有的桌面 v3 可通过同目录 `desktop-case.json` 的 Run 与版本定位。它的来源是 v1，父版是 v2。
2. 需要重新编辑做会话重验时，优先使用 `narrow-case.json` 对应的合成 Run。该 Run 用于两轮正式回执恢复，当前头已到 v5。v3 仍可独立查看。打开 v1，确认替换或取消已有草稿。在复核区核对显示的来源和保存基准，然后修改总体备注。需要重新做 v1/v2/v3 的严格编号测试时，在新合成库使用尚未改动的夹具。
3. 打开 v3 的报告入口，明确选择检查尝试，点击打开预览。核对报告的 Run、版本、Check、续编来源和父版。下载 JSON，浏览器 PDF 对应同一快照。
4. 在第二个同账号会话推进正式头，第一窗口的保存需要显式核对并采用最新基准。换 B 或无归属 admin 可检查取稿权限。

一次性检查依次使用同一独占端口 15641：

```bash
bash scripts/acceptance/v17/run_offline.sh
bash scripts/acceptance/v17/run_offline.sh v15
bash scripts/acceptance/v17/run_offline.sh v16
bash scripts/acceptance/v17/run_abc_regression.sh
```

015 为草稿和正式版本增加可空续编来源及同 Run 外键，并新增续编发起回执。升级前暂停写入、备份并在隔离库执行迁移，再启用应用。迁移后旧报告结构不变。产生续编数据后，旧版应用无法维护续编来源及新回执，也不能用旧版迁移去覆盖数据库；保留数据库与正式成果并以前向修复处理。如必须切回，应先停写，在未产生续编操作的隔离备份验证旧应用。正式保存未知时先查原标识，确认缺失后再用同键重试。若当前 Run 已换，保留原草稿供核对。

## 建议验收顺序

1. 在 [合成验收站](http://127.0.0.1:15314/) 使用本机文件里的 A 账号。打开「影像记录」，进入 A 的 `multi_record`，从当前 Run 查看「正式版本」。依次打开 v1、v2 和 v3。已有的 v3 应显示续编来源 v1、保存父版本 v2；v1 和 v2 原有内容仍可看。
2. 要实操一次严格的 v1 → v2 → v3，使用全新合成库的同名夹具。打开当前 Run 的 v1，选择「从此版本续编」。先取消一次，确认仍在旧版且草稿状态未变。再确认续编，检查来源 v1、保存基准 v2，修改总体备注并同步。刷新回到复核，确认备注仍在，再保存成正式版。
3. 进入 v3「选择检查并预览报告」，明确选择已完成的一次检查。确认 v3、所选 Check、来源 v1、父版本 v2 及 E3 缺失。下载 JSON 后点「打印 / 另存 PDF」，选 Cancel，确认仍显示 v3 和第 1 次 Check。再次打开打印预览，可通过「Print using system dialog…」打开 macOS 打印面板并取消。最后用 Save as PDF 另存，核对三页、五项结果、备注及摘要引用。
4. 改成 390px，重复打开旧版、开始或取消续编、打开 v3 预览，下载同次 JSON 并从报告逐级返回。在窄屏合成材料里已有续编稿时，先用「取消」确认原稿保留，再按需要验证替换。当前头以页面显示为准。

5. 要补验原生切标签，在 A 账号的复核页修改总体备注，暂不同步。打开同一浏览器窗口的另一个标签，切回复核页。确认备注、续编来源和保存基准都保留。开发者工具可核对返回时的 `GET /api/auth/me → 200`。完成后按需同步或取消离开，避免误改合成夹具。

[同次下载的桌面 JSON](dev-v3-report.json) · [实际保存的桌面 PDF](lead-evidence/supplement/medical-vision-v17-native.pdf) · [390px 样例 JSON](lead-evidence/supplement/narrow-report.json) · [390px 浏览器 PDF](lead-evidence/supplement/narrow-report.pdf)
