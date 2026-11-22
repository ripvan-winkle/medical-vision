# 本机开发和验收环境

所有本机开发、联调、演示和验收均从同一个 [Vision 工作台](http://127.0.0.1:15173/) 进入。启动与检查使用主目录 `dev`。

```bash
cd /Users/winkle/project/medical_ai/medical-vision
bash scripts/local.sh up
bash scripts/local.sh status
```

`up` 复用已有容器与配置，缺少服务时在后台启动。由脚本新启动的进程写入 `storage/local/workstation/{web,api,rag}.log`。端口占用或配置异常时，脚本报告失败原因。收到两号登录结果和完整就绪提示后即可登录。Qwen 状态核对的是私有接线。真实生成用 admin 和 user 各自的样例追问验收。

<a id="initial-accounts"></a>

## 准备两个初始账号

通过私有编辑器在仓库外创建 `~/.config/medical-vision/development-accounts.json`，权限设为 `0600`，JSON 仅含 `superadmin` 和 `adminuser` 两个键，值为各自获准的密码字符串，长度 6–256 字符。自定义文件位置可在本机私有 `storage/v17-samples/api-env.sh` 内设置 `VISION_INITIAL_ACCOUNTS_FILE`，值为绝对路径。随后执行 `bash scripts/local.sh up`。已有库在首次升级前，先停止写入并备份成套的数据库和影像。

初始化先迁移，再在同一事务核对两号角色、状态和凭据，补齐缺少的账号。部署前已有的有效账号保留密码、ID 和历史。每次从统一入口启动会使用私有配置经本机入口分别实际登录、读身份并退出验证会话。缺少凭据或账号冲突时，按报错补齐文件、等待限流到期或请管理员在「账号管理」中重设该号、启用，再运行 `bash scripts/local.sh up`。已有账号的密码也可按原交付值修正私有配置。角色冲突须由运维核对账户归属后按受控变更流程修正。旧待激活账号在原记录上重设密码并启用即可。

| 操作 | 命令或位置 |
| --- | --- |
| 停止 Vision Web、API 和业务库 | `bash scripts/local.sh stop`。数据库卷和影像文件保留。56503 属于 Medical LLM，单独停机见其运行手册。 |
| 后端变动后的重启 | 完成当前写入后执行 `stop`、`up`。前端开发期由 Vite 读取主目录改动。 |
| 安装或更新锁定依赖 | `bash scripts/local.sh init`，Apple Silicon Mac，Conda、Node 22.22 至 22.x 和 npm。 |
| 有迁移的版本升级 | 停写、完成配套备份并停止 Vision 服务，确认目标版本后执行 `bash scripts/local.sh up`。只做迁移时可在 API 停止时执行 `bash scripts/local.sh migrate`。 |
| 前台调试 | `bash scripts/local.sh api` 或 `web`，使用同一套配置和固定端口。 |

## 数据与代码归属

Vision 使用现有 PostgreSQL 容器 `medicalvision-v17-samples-pg`，端口 `127.0.0.1:15643`，数据库 `vision_app`。名称中的 v17 是创建时沿用的标识。库与 `storage/v17-samples/images/` 成对备份、还原。新机器须恢复现有数据、账号、样例、模型和私有配置，之后再启动。库和文件的恢复步骤见[恢复验收](../acceptance/v0.50/RESTART-ROLLBACK.md)。

`storage/v17-samples/api-env.sh` 提供本机连接、影像、样例和 CV 权重路径；`storage/local/invited-learning/config.json` 提供受邀问答接线。仅本机保管密钥。知识服务沿用 56503 的 MySQL、Milvus 和 Redis，知识引用与其中的授权和版本绑定。需要恢复检索时使用[知识服务原位恢复手册](../../../medical-llm/docs/local-notes/vision-invited-learning/RUNBOOK.md)。

常规开发、业务验收、登录和导出都在这套工作站完成。会清表、造故障或演练还原的自动化测试使用临时测试数据，结束即停。历史版本文档与旧运行材料用于追溯。当前源码在 `dev`，应用交付推送至 `origin/dev`。

56503 的服务源码、启动器及文件校验清单统一维护在 medical-llm 的 `dev`。本次安装对应 `ef6cb093`。在该提交的源码目录，用 `python3 scripts/vision-invited-learning/install.py verify --runtime-root /Users/winkle/project/medical_ai/medical-llm/docs/local-notes/vision-invited-learning` 可对照当前安装的 482 个应用文件和 2 个启动器文件。日常启动沿用已验证的安装目录、原库与原签名。[固定版源码与安装说明](https://github.com/ripvan-winkle/medical-llm/tree/ef6cb093914416c0f1ca11579fbb47f2cc346aa2/scripts/vision-invited-learning)

[本机环境清点](vision-environment-inventory.md) · [统一验收卡](../acceptance/v0.50/TEST-CARD.md)
