# v0.17 离线 QA 补充

2026-11-18，同一冻结候选，工作目录 /private/tmp/medical-vision-v17-candidate。

运行命令为 `bash /private/tmp/v17-qa-supplement/run.sh > /private/tmp/v17-qa-supplement/verification.log 2>&1`。退出 0，结果 `2 passed, 1 warning in 0.59s`。警告来自 Starlette TestClient 依赖弃用。脚本启动独占 127.0.0.1:15641，使用候选种子和真实 FastAPI 路由，经 TestClient 连本地 PostgreSQL。容器退出时清理，端口已释放。

| 项 | 实测 |
| --- | --- |
| A05 | 拿最新 v2 作续编来源返回 409，没有草稿或成功回执。先查询从未发送的标识为 missing，再以该标识提交 v1。服务返回 200，来源 v1、基准 v2，仅一条成功回执。同键同内容返回相同回执，异内容返回 409。 |
| A10 | 存疑缺理由返回 422，查询为 unknown；以旧 v1 作正式保存基准返回 409，查询能读回已记录的 409。另一个未发送的标识查询为 unknown，原草稿和 v2 保持。显式同键提交返回 201，只追加 v3 和一个初始 Check，重放同回执，异意图 409。 |
| A11 | v3 经真实 Check 领取和带隔离令牌的完成处理，从 queued 到 running，再进入注入的 check_failed。报告保留同一绑定且无检查结果。API 重试另建排队的 Check，同键重放返回同一个尝试。v3 旧失败报告及 v1/v2 的四份 Check 与报告响应逐项完全一致。 |

预发送失败通过查询前刻意不发 POST 建模。失败码直接传给运行中的真实 Check 完成处理，未模拟浏览器或运行完整后台调度。真实浏览器的成功回执丢失证据沿用候选的 docs/acceptance/v0.17/DEV-REPORT.md 和 browser-evidence.json。本补充未发现服务端业务缺陷。同账号浏览器会话重验、预发送网络报错画面和 Check 页面显示不在本轮离线范围。
