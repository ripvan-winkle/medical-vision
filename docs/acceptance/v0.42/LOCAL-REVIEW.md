# v0.42 本机独立复验

普通开发、启动和 Owner 回访从主目录 `/Users/winkle/project/medical_ai/medical-vision` 的 `dev` 进入，沿用 [README 本机入口](../../../README.md#integrated-acceptance)。本包的独立复验证据在同一目录下生成。普通库未运行 025/026 迁移。

## 在普通追问页操作

1. 在后端启动前使用 `VISION_E3_PILOT_CONFIG` 指向本机受控文件。保持 `VISION_LOCAL_HTTP=1`，用显式获准的测试账号登录。保持样例清单设置。关闭增强只需在重启该测试后端前取消这个变量。
2. 在「影像工作台」选择获准样例 2，确认并启动一个独立 Run。查看分析结果，切到「追问」，展开「E3 本机知识追问」。
3. 点击「胸腔积液中的液体积在哪里？」，再点「上轮定义出自哪一段？」。用「本图 E3」回到本次 Evidence，打开「本轮引用」与「首轮原始引用」，核对各自轮次、PDF、页段、章节及完整原文。刷新后回到追问栏，重新打开同一轮及其原文。
4. 对等待确切回执的回合点「按原操作查回」。错作用域或无确切结果应保留等待或错误说明。关闭增强后再访问同一 Run，核对普通追问、草稿和固定报告。

后端私有配置采用受控的 JSON 文件，由后端用户持有且权限为 `0600`。字段为 `query`、`actor_signing`、`scope_secret`、`owners`、可选数值 `port`。查询和签名值从上游交接的本机命令领取，伪名密钥独立生成，`owners` 列入获准的本机用户 UUID。单一配置只连接 `127.0.0.1` 的查询入口，默认上游端口 52764。A3 副本使用自己的配置和 52765。开启样例入口以及受邀启用增强是两个独立控制。

## 本轮独立环境

只用在 [Dev 证据](DEV-REPORT.md) 上复验。本机账号从主目录下 `storage/v42-acceptance/private/accounts.json` 领取。两个入口同主机，按顺序切账号或使用彼此隔离的浏览器会话。

| 目的 | 普通页地址 / 账号 |
| --- | --- |
| 默认上游的已留证双轮 | `http://127.0.0.1:15174/runs/4dcdaf3e-b3cd-4275-a2ff-01d51584c6a5`，账号 `a` |
| A3 撤权副本 | `http://127.0.0.1:15175/runs/d3460b93-8b45-44f8-b70b-be3d59218410`，账号 `b` |
| 关闭增强 | `http://127.0.0.1:15176/runs/4dcdaf3e-b3cd-4275-a2ff-01d51584c6a5`，账号 `a` |

默认上游的两次精确 GET 可以独立只读复算。

```bash
source storage/v42-acceptance/api-env.sh
storage/envs/api/bin/python storage/v42-acceptance/prove-rounds.py
```

A3 前值、撤权、恢复和双摘录回执已冻结。上游维护方控制可见性及双摘录窗口。默认上游和 A3 副本保持独立。当前可在副本页重开历史，检查旧修订提示失效、新修订 6 可回点及已保存双来源。复验可读既有回证，双摘录无需重新拨动。

```bash
bash docs/acceptance/v0.41/run-isolated-tests.sh -q apps/api/tests docs/acceptance/v0.41/test_e3_audit.py
npm --prefix apps/web run lint
npm --prefix apps/web test
npm --prefix apps/web run typecheck
```
