# v0.13 本地验收步骤

2026-11-18。专用合成站 `http://127.0.0.1:15274`，两版摘要已准备。当前 16/16 组本地技术验收通过，[实际结果](../../acceptance/v0.13/LEAD-REPORT.md)优先于本步骤。用户无需重复助手矩阵，以下供本地复现。

## 分开启动

已有站点目录和数据库时只启动，不重新初始化。使用三个终端。专用站阻止真实 CV 与外部 HTTP，不占用普通应用的开发库。

终端一启动已有数据库。

```bash
docker start medicalvision-v13-station-pg
```

终端二启动 API。

```bash
cd /private/tmp/medical-vision-v13-candidate
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- storage/v13-station/db.env)@127.0.0.1:15602/vision_app"
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_TEST_IMAGE_HASHES VISION_V03_INTEGRATION_URL VISION_V03_TEST_FAIL_STAGE VISION_REVIEW_REAL
export VISION_LOCAL_HTTP=1
export VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_IMAGE_ROOT=/private/tmp/medical-vision-v13-candidate/storage/v13-station/images
export VISION_SAMPLE_MANIFEST=""
export PYTHONPATH=/private/tmp/medical-vision-v13-candidate/apps/api/src:/private/tmp/medical-vision-v13-candidate
/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python -m uvicorn scripts.acceptance.v13.serve_station:create_station --factory --host 127.0.0.1 --port 18274 --no-access-log
```

终端三启动唯一前端。

```bash
cd /private/tmp/medical-vision-v13-candidate/apps/web
npm exec -- vite --config vite.v13-station.config.ts
```

已运行的服务不要重复启动。前后端均用 Ctrl+C 分别停止，数据库可用 `docker stop medicalvision-v13-station-pg` 停止，保留数据。需要恢复时重复以上命令。不要删除容器或重新运行建站脚本覆盖验收数据。

## 页面复现

1. 本机查看候选目录的 `storage/v13-station/accounts.json`，使用 A 的用户名及密码登录。凭据不进入 Git。
2. 影像记录有两张合成图。较早的一张有旧无摘要版本；较新的一张有 Lead 创建的摘要 v1/v2，E3 缺值。
3. 在较新记录进入研究运行，打开“追问”，选“机器原稿”。从已有 E2/K2 或 E4/K4 问答“加入摘要”，看到按钮变为“撤销加入摘要”；再次操作应撤销。打开 K 原文也能加入知识。
4. 到人工复核查看清单，移除一项并“同步草稿”，刷新后仍应移除。未同步的输入不承诺刷新恢复。可看到来源正文、准确片段和出处／版次／许可。
5. 点击页头“历史”，选人工 v1／v2。若提示处理草稿，选择取消保留当前输入，或按提示明确处理。草稿基准较旧时先取消并选择基于最新正式版本继续，不能静默覆盖。
6. v1 有 E3/K3 回答及 K2、K4 知识；v2 有 E3/K3 回答、K4 知识及 E4/K4 回答。两者各三项，内容不同。原正式版本不因后续草稿而改变。
7. 在历史版本“选择检查并预览报告”，选第 1 次 Check 再打开预览。下载 JSON 应对应当前版本、Check、摘要与引用，E3 是 null。
8. 在 390px 重复加入、同步、历史和报告；主操作可完成，页面不横向溢出。真机与键盘专项未在本版新增签收。
9. 从固定预览打印。取消后应保留所选版本和 Check；再次选择 Save as PDF。用长中文样例检查分页及末页，将实际另存的文件交助手对照同次 JSON。本次 Owner 已完成原生取消和另存，Lead 实物核验通过；此步骤供再次复现。

## 数据与回退

本版增加 `012_summary_sources.sql`，只在专用合成库演练。正式版本中保存摘要及引用快照，旧无摘要版本仍按旧结构读出。当前未迁移普通应用或生产库。

回退应用时保留摘要来源表、草稿和正式 JSON，不删除快照。停止本版服务后启动上一版候选；上一版不提供摘要编辑入口。生产部署迁移与回退不在本次专用站验收范围。
