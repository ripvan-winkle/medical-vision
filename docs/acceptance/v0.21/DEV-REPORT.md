# v0.21 Dev 交付 · 知识与会话可复用

2026-11-19，主目录 `dev` 和 `origin/dev` 基线均为 `19e878f8ef7b1c2c5516388b7232090493979fea`。按 [v0.21 执行单](../../versions/v0.21/development-handoff.md) 完成实现、自测及冻结。[候选散列](candidate.sha256) · [Lead 独立复验](LEAD-REPORT.md)

## 功能与数据身份

- V21-01 新增独立知识库。检索优先命中标签与同义词，再匹配资料正文或标题。每个来源版本按条目内容计算 SHA-256，打开时保存与账号绑定的阅读历史。进入研究时保留原 Run 和 Evidence 编号。独立入口需要先选择本人有权访问且分析完成的研究，再到复核页明确添加。摘要由服务器按条目、版本和目标正文核对并冻结。
- V21-02 正文选择包括机器原稿、当前已同步草稿、正式版和历史草稿。首次本地追问固定该草稿代次的正文与 Run Evidence，后续改稿不会覆盖旧答复或新旧消息身份。较早草稿可只读查看并引用到同 Run 当前摘要。未同步修改留在本地，继续追问前要明确选择新的同步代次。旧版只有 Evidence 时仍可按项查证。
- 摘要继续按账号、Run、冻结来源和现有 ID 去重。原正式记录和报告读取其既存快照，知识检索最新版本不会刷新旧快照。草稿正文没有外发入口，其他真实模型操作维持原门禁和默认关闭。

## A01–A08 验证

| 组 | Dev 证据 |
| --- | --- |
| A01 | 390px 实际检索有/无匹配、先后打开肺不张和气胸两条资料及原文出处。空白查询由 API 回归覆盖。知识原文读取失败后重试由组件测试覆盖。 |
| A02 | 390px 从气胸 E4 进入知识库，选择版本并返回同一 Run/E4。浏览器按两步确认加入 K4、草稿同步并刷新，仍为一条同版本摘要。独立入口另提供明确选择目标研究及按名称查找。 |
| A03 | PostgreSQL 隔离测试用 A/B 两账号分别查看历史，A 保存两版本而 B 只保存自己打开的版本。组件回归验证历史失败后搜索和资料重试仍可用，账号切换时晚到响应不显示。 |
| A04 | PostgreSQL 实际应用路由分别在机器、v1、v2 和两代同步草稿发送同一正文问题。旧草稿答复和其 K 原文可重开，继续向该代次提交返回 409。 |
| A05 | 同一隔离测试验证跨 Run、跨账号和错误草稿代次拒绝。前端账号切换和既有 Run/正文切换用例验证响应隔离。 |
| A06 | 同一历史回答两次解析获得同一来源 ID。把历史回答和知识来源分别带入新旧正式报告后，保留原正文身份和冻结原文。 |
| A07 | 同一合成条目注册两个版本，同一检索返回新版本，个人历史能打开两版。读取原报告与升级前完全一致。Lead 在独立复原库两次运行 020，19 个已有正式版指纹一致。 |
| A08 | 390px 浏览器走过知识检索、详情、研究回跳与摘要刷新，并切换同步草稿、读取旧答复 K4 原文。历史页无发送框，旧答复逐字段相同，视口无水平溢出。Lead 另覆盖历史回答 Evidence、局部读失败和重试。 |

最初真实 HTTP 草稿首次提问因 PostgreSQL 返回的 `input_id` 是 UUID，在快照落库时触发 500。已复用 `serialize_snapshot`，当前投影没有 datetime 字段。修复后上述实际 SQLAlchemy/HTTP 回归通过。另外重跑了只含 Evidence 的旧快照，并给检索按钮固定的无障碍名称。

## 注册、迁移和回退

迁移 020 新增注册资料、个人阅读记录和草稿会话依据三张表，保留原表与旧内容结构。下列命令只用于已确认的隔离库或获准的目标环境。注册文件的字段和示例由 [合成测试](../../../apps/api/tests/test_records_v21.py) 中的 `library_entry` 给出。每版分别填写已核的标题、组织、文档位置、许可、语料版本及原文。注册输出的是条目摘要，可用实际搜索和历史入口核对。

```sh
export PYTHONPATH="$PWD/apps/api/src"
storage/envs/api/bin/python -m medical_vision_api.manage migrate
storage/envs/api/bin/python -m medical_vision_api.knowledge_library register /absolute/path/to/reviewed-entry.json
```

代码回退到 v0.20 时保留 020 的表。旧版仅使用原接口和已存快照，冻结报告保持可读。新版本的阅读历史和草稿会话留待恢复 v0.21 后读取。隔离回归证明再注册同一版本为幂等，新增版本不会改变原报告。此次未迁移主目录的日常数据库和生产库。

## 测试结果

- `npm run build`、`npm run lint`、`npm test` 通过，前端 276 项。构建提示大型分块。
- `PYTHONPATH=apps/api/src storage/envs/api/bin/python -m pytest apps/api/tests -q` 为 547 通过、179 项按环境跳过。另运行 `bash scripts/acceptance/v17/run_offline.sh v21`，v0.21 真实隔离 PostgreSQL 集成组通过。
- Ruff、`git diff --check` 通过。Dev 浏览器截图、回跳/摘要记录及脱敏测试日志位于 `/private/tmp/vision-v21-dev/`，包括 `browser-library.json`、`browser-conversation.json`、`knowledge-390.png`、`historic-citation-390.png`。本次 390px 为桌面浏览器模拟视口，物理设备未覆盖。
- 候选留在主目录本地，提交和推送交由 Lead。v0.19 普通站真实两轮仍按原记录另验。
