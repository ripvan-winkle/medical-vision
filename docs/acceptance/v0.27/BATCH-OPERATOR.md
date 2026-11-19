# v0.27 固定题批次操作与复验

## 独立离线复验

从主目录 `dev` 运行 `bash scripts/acceptance/v17/run_offline.sh v27`。脚本只使用独立 PostgreSQL `127.0.0.1:15641`。普通应用工厂在测试中读取临时许可和测试配置，HTTP 请求只到 `MockTransport`。真实外部调用为零。

定向用例验证未授权、错误账号／Run／正文／批次、错误 SHA、权限过宽文件、冻结问法、并发领取、人工审核、超时、拒绝、重复提交和刷新回读。N02、N03 的冻结澄清在预检和模拟出站请求中逐字节对应。N06 沿用原有响应守卫，真实在线回验待授权。

## 当期明确授权后的普通站操作

1. 确认当期 Owner 授权的固定问法、批准样例许可字段和明确调用上限。N04、N10 的批准范围还需覆盖具名模型的已核训练清单关系。核对沿用的百炼固定目的地和模型配置。默认普通站的本地追问可以直接使用。
2. 在本机运维终端使用 `medical_vision_api.ordinary:create_ordinary_app` 并仅监听 `127.0.0.1`。批次加载同时要求 `VISION_LOCAL_HTTP=1`、`VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173`、环回 PostgreSQL、`VISION_V27_ENABLE_BATCH=1`、`VISION_V27_BATCH_ID`（规范小写 UUID）和 `VISION_V27_BATCH_MANIFEST`（绝对路径）。提供方认证沿用 `VISION_V19_CONFIG_FILE`；新批次独立于 v0.19 历史开关和许可。
3. 在已批准样例的当前 Run 中选「机器原稿」和冻结题，点「预检当前问题」。预检可在批次开启、许可尚未登记时读取本地候选和摘要。签发前由 Lead 核对本地预检响应中 `v27_batch` 的所有绑定及实际负载。许可文件须为本机运行用户所有的普通私有文件，建议权限 `0600`。以原子替换更新文件，保存原 Owner 授权和逐题核对记录。许可顶层仅含 `contract`（`vision-v27-local-followup-batch-v1`）、`batch_id` 和 `requests`。`requests` 每题一条，字段为预检 `v27_batch` 除 `batch_id` 外的全部字段。
4. 再次预检并确认提示放行后，使用「发送已获准的真实请求」。N01 提交后从同一正文读取待审记录，Lead 在本机将该回执与所附材料逐句核对。先在运维环境设置 `VISION_V27_LEAD_REVIEW=YES`，通过 `python -m medical_vision_api.v27_batch show <attempt-id>` 读取拟审正文、请求摘要及答复摘要。选择 `approve` 或 `reject`，提供同一 `<attempt-id>`、`--sha256 <response-digest>` 和 `--note <review-note>`。待审答复在普通网页保持隐藏。
5. N01 经人工批准后，回到同一账号、Run 和机器原稿预检 N02，核对它的上一轮题目、答复和引用。N02 的许可还包含 `first_attempt_id` 和 `first_response_digest`，与当前审核通过的 N01 精确绑定。核验 N02 回执后使用同样方式审核。刷新或「读取真实请求状态」只读取台账。超时、拒绝、提供方失败及已消费题均保留记录。

## 去重与存储

沿用现有 `vision_grounded_followups` 表与人工审核字段。v0.27 在原快照保存完整批次绑定及实际出站请求 SHA，使用批次、题号和请求 SHA 派生本地唯一领取键。领取时事务锁保护同批题号和原始请求 SHA，普通预检和操作器显示实际出站 SHA。历史同一出站 SHA 仍在处理、待审或未知时，新的批次拒绝领取。已经结束的历史尝试保持原样，单独签发的新批次允许自己的精确领取。没有数据库迁移或旧记录改写。
