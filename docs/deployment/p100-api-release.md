# P100 受限 Vision API 发布入口

这个入口用于现有 P100 Vision 项目的镜像升级。公网 Web、relay、数据库和影像卷继续由各自的配置管理。生产 Qwen 或知识增强涉及新增私有挂载和受控网络，由运维先验收并封存对应配置，再纳入镜像发布。首次安装本入口只读取生产实例并保存其 API 配置。

## 管理员一次性安装

从 Vision 仓库的已审阅提交取 `deployment/production/vision-api-release`。在 P100 控制台把程序及已授权的 Ed25519 签名公钥复制进 root 控制的目录，核验两份 SHA-256 后，用 `sudo /usr/bin/python3 -I <root目录>/vision-api-release install <root目录>/release.pub` 安装。

安装只信任目标 Docker 容器的实际元数据。它验证已知的生产 API、内部网络、只读挂载和持久资源，再生成 root 所有的 Compose 模板。程序和 sudo 规则分别落在 `/usr/local/sbin/vision-api-release` 和 `/etc/sudoers.d/vision-api-release`。规则按三个精确参数和程序散列放行。远程 `cp` 仍用原 SSH，权限无需增加到 Docker 组。

| 命令 | 生效范围 |
| --- | --- |
| `sudo -n /usr/local/sbin/vision-api-release check` | 核对实际 API、网关、数据库 schema、影像卷、当前版本和排队计数。 |
| `sudo -n /usr/local/sbin/vision-api-release switch` | 验证当前版本、签名、有效期、归档长度和散列。加载该候选，短暂停 Vision 网关，只替换 API。容器内检查通过后恢复入口。 |
| `sudo -n /usr/local/sbin/vision-api-release rollback` | 恢复上一份已记录的镜像并复验。如果尚未通过受限入口切换过，上一份记录为空。 |

安装后从远程 `cp` 验证 `check`，再确认额外参数和 `sudo -n /usr/bin/docker ps` 仍未被授权。实际切换仍按当次发布批准执行。新版候选验证失败时，入口优先恢复旧镜像，保留原数据库和影像卷。若进程中断留下 `/var/lib/vision-api-release/transaction.json`，由管理员对照该文件和实际容器核对当前镜像并处理；先恢复并通过健康检查，再处理该事务记录。

## 签名候选

- 从授权的 Git 提交构建 `linux/amd64`，显式标注完整 `org.opencontainers.image.revision`。只给归档内的镜像打 `medical-vision-api:release-<提交前12位>` 标签。
- 用 `docker image save` 导出并用 gzip 压缩为 `image.tar.gz`。创建 UTF-8 的 `release.json`，字段为 `revision`、`previous_revision`、`sha256`、`bytes` 和 `expires`。两条 revision 使用完整提交，`previous_revision` 取自远程 `check`；`expires` 是未来 24 小时内的 Unix 秒整数。
- 由已授权签名方执行 `ssh-keygen -Y sign -n medical-vision-api-release -f <本机签名密钥路径> release.json`。通过已有 SSH 把归档、JSON 和签名 `release.json.sig` 放到 P100 的 `/home/cp/vision-api-release-inbox`。私钥保留在签名方。
- 一次发布只执行一次 `switch`，随后用 `check` 核对目标身份，从公网 HTTPS 用普通账号的内置样例核对新行为，记录实际回答和来源。当前入口冻结的是 v0.52 的内部网络和挂载；开启 Qwen 或 RAG 前按[生产追问配置](production-package-b.md#公网通用教学追问)建立并审核对应配置。
