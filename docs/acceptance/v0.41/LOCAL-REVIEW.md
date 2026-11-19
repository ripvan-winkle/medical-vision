# v0.41 本机复验

在主目录 `/Users/winkle/project/medical_ai/medical-vision` 的 `dev` 执行。普通站的启动、端口和回访入口见 [README](../../../README.md#integrated-acceptance)。普通应用工厂未注入知识替身时，E3 试点路由不注册。

## 患者级准入

```bash
python3 docs/acceptance/v0.41/e3_audit.py ../medical-imaging-data
```

本地 NIH 元数据、训练／选模和留出清单均校验散列。程序按患者复原 1,500 人冻结探索并排除，输出余下候选及开发／最终测试计数。真实专家清单缺失时，人数、判读类别及阳阴缺口显示为 `null`。

拿到清单后，两份 CSV 留在受控目录。开发输出默认只统计开发标签。最终测试逐例标签由保管方在其环境用 `--audience custodian` 复算，只交聚合结果。

| CSV | 精确列名与取值 |
| --- | --- |
| `--roster` | `source,patient_id,image,split`。可核对的来源为 `NIH`，影像用官方文件名，分组用 `development` 或 `test`。未知映射只进入排除流。 |
| `--readings` | `source,patient_id,image,reader,role,finding`。读者使用稳定匿名键，角色用 `primary` 或 `adjudicator`，结果用 `positive`、`negative`、`indeterminate` 或 `missing`。 |
| `--protocol` | `two_independent_adjudication` 或 `designated_three_majority`，须有资料支持。未声明或未提供逐读者清单时，参考计数保留未知。 |

## 隔离 API

本机保留的 PostgreSQL 镜像、Docker 及已安装 API 依赖就绪后运行。脚本只启动并清理自己的一次性库。已占用隔离端口时 Docker 会拒绝启动。

```bash
bash docs/acceptance/v0.41/run-isolated-tests.sh
```

定向复验只跑 Lead 回修和原回执

```bash
bash docs/acceptance/v0.41/run-isolated-tests.sh -q apps/api/tests/test_e3_pilot.py \
  -k 'continuation or native_receipt'
```

夹具经样例 2 的批准本机图像入口创建 Run，通过替身写入冻结的 E3 原分。两份文献、知识会话和账号为合成夹具。首问缺省 `conversation_id`。续问「上轮定义出自哪一段？」沿用首轮会话并使用新 `operation_id`。检查两个首引分别重新验真，续问的故意干扰候选不会改变对应片段。新检索回 `NO_MATCH` 或 `used_knowledge_base=false` 也复验首引。撤权和页位改变时停止展示历史正文与可打开引用，已冻结的文献标识仍可审计。

超时后按原操作查状态。检查 `running`、`complete`、身份、操作编号、课题及会话归属。原生回执无法绑定最终正文，即使标为 `complete`，本地仍等待精确结果。同键重放不会再次发起聊天。普通的草稿、报告和本地追问继续通过原入口。
