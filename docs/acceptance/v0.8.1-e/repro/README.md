# E 补证复跑

在仓库根目录对 `819cc87` 候选使用已安装的项目 Python、Node、Docker 和 Ego Lite。前端构建须为报告登记的 JS 与 CSS；缺少构建时先在 `apps/web` 执行 `npm run build`。脚本只使用本机回环端口 15480、18280、15180 和专用合成容器。启动时原图、样例和模型配置均不读取。

```sh
repro=docs/acceptance/v0.8.1-e/repro/run.sh
bash "$repro" init
```

在两个独立终端分别从仓库根目录运行以下命令，并保持进程运行。

```sh
bash docs/acceptance/v0.8.1-e/repro/run.sh api
```

```sh
bash docs/acceptance/v0.8.1-e/repro/run.sh proxy
```

等待 API 就绪后，在原终端执行以下命令。生成的账号、标志文件和输出位于只允许当前用户读写的临时目录。

```sh
curl -fsS http://vision-v081-e-supp.localhost:15180/api/ready
bash "$repro" seed
bash "$repro" replay
bash "$repro" browser review-desktop
bash "$repro" browser review-mobile
bash "$repro" browser reports
bash "$repro" hold
bash "$repro" browser missing
bash "$repro" restore
bash "$repro" browser recover
bash "$repro" browser finish
bash "$repro" before
bash "$repro" restart-db
```

`restart-db` 会停止绑定在 18280 且与本轮 PID 一致的 API，重启专用 PostgreSQL。回到 API 终端运行相同的 `api` 命令，再在原终端执行 `bash "$repro" after`。该命令直接比较两份读回散列。浏览器步骤按 Ego Lite 在运行环境中的提示获取桌面访问权限。

从 `/tmp/vision-e-supp-current` 读取临时目录位置，只归档 `P*.png`、`operations.jsonl`、`replay-result.json`、`before-restart.json`、`after-restart.json`。其中操作追踪只记录散列化的原操作键、事件和状态码。完成后运行 `bash "$repro" stop` 清理临时账号、库、私有合成影像与服务。
