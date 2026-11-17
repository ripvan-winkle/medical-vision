# v0.12 本地复现

2026-11-18。已由 Lead 助手完成验收。以下供本地复现，最终结果见 [验收报告](../../acceptance/v0.12/LEAD-REPORT.md)。

现有合成站为 `http://127.0.0.1:15264`。账号来自候选的 `storage/v12-station/accounts.json`，该文件不入库。账号 A 第一张合成图有机器稿、正式 v1/v2 与冻结旧问答，第二张合成图用于切换，账号 B 用于权限验证。

1. 登录 A，打开第一张研究结果。先在解释区选正式 v1，输入「E1 的分数及肺不张的概念是什么？」。
2. 切到待核对，再切回复核区，输入和正文选择应保留。发送后进入追问，看到 E1/K1。
3. 打开 K1 原文，核对片段、出处、版次及许可，关闭后返回问题。E1 可定位同 Run 的 Evidence。
4. 在人工复核填写未保存备注，再从常驻入口发问。当前依据仍为已选正式版本，旧报告备注不会变。
5. 选择机器稿，问「E3 的分数及胸腔积液的概念是什么？」。分数显示缺失，原文引用为 K3。刷新会话恢复，正式 v1 不包含这条问题。
6. 在 390px 重复三个入口及原文阅读，输入区和操作不横向溢出。

前后端分开启动。已有容器时启动专属库，保留现有记录。

```bash
docker start medicalvision-v12-station-pg
cd /private/tmp/medical-vision-v12-candidate
bash scripts/acceptance/v12/start_station.sh
```

另开终端。

```bash
cd /private/tmp/medical-vision-v12-candidate/apps/web
npm exec -- vite --config vite.v12-station.config.ts
```

全新合成环境先运行 `scripts/acceptance/v12/prepare_station.sh` 一次。该脚本会拒绝覆盖已存在目录或容器。专属库 15592、API 18264。站点使用本地规则并阻止外部 HTTP 和真实 CV。故障复现只在该站按 Dev 交接的配置执行，结束后恢复 normal。 [故障配置与完整命令](dev-handoff.md)

本版没有新增数据库迁移，沿用 v0.11 的 011 追问表，在答案 JSON 中保存可选知识引用快照。升级时运行既有迁移工具使数据库具备 001–011 即可，原 E 答案和正式报告结构继续可读。普通应用沿用根 README 中分别启动 API、前端的命令，知识和混合问题在本地处理。

若回退到 v0.11，保留问答和正式版本数据，停止 v0.12 进程后启动上一版应用。v0.12 已保存的知识快照应保留待恢复，不回写或删除旧报告。生产环境与生产迁移未在本版验收。
