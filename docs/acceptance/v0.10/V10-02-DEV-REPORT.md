# V10-02 Dev 自测交接：本地替身解释与引用核对

2026-11-18。候选 `/private/tmp/medical-vision-v10-candidate`，基线 `710c67f032400459f8af08a981bc45527845dbc6`，沿用 V10-01 未提交改动；未提交、未推送。此为开发自测，等待 Lead 独立验收及逐条人工语义审核，不代表 v0.10 通过。

## 实现与运行边界

- `apps/api/src/medical_vision_api/v10_local_explanation.py` 提供明确标记 `v10_local_stub` 的确定性本地替身：分别输出本 Run 分数限制和通用知识，区分数值零、缺失、无匹配、读取失败。E 引用包含 Run、E、标签和原值；K 引用包含 K、标签、语料版次和本次实际 catalog 摘要。
- `validate_stub` 使用服务端当前 Run 的 Evidence 与服务端重新检索的 K，逐字段核对；输出必须与该受信上下文生成的固定替身结果一致。此处是固定模板验证，不接受任意生成式正文，不是通用的语义安全证明。严格序列化比较避免布尔 `false` 冒充数值零。
- `POST /api/research-runs/{run_id}/v10-local-check` 仅做已登录、同源、Run 所有者的本地替身校验。它查询服务端保存的 Evidence、从当前受信 catalog 重查 K；请求者不能提供受信 Evidence 或目录，也不会触发新 Run、外部请求或保存。无归属拒绝，异号按现有 404；错误引用、分数、版本或正文返回 422。
- 没有把替身改成 v0.9 的默认解释提供者，没有改旧 Run、草稿和报告快照；无 UI、CV 或外部调用。`main.py` 注册独立路由，研究模块不反向顶层导入检索模块，避免循环依赖。现有接口未被替换。

## 30 格与审阅

[实际结果矩阵](explanation-results.json) 包含每格焦点与其他四项的实际正文、E/K 引用、原值和四位展示、检索状态、断言结果、干扰输入摘要及待核对的逐条要求。每格使用不同合成 Run fixture 标识；它们不是数据库 Run。冻结 catalog SHA-256 为 `93955b68fe36587f08b88d97a3e6ce8c6c545701721e9691e6764065908b388d`，语料 `vision-v0.10-corpus-1`。实际机器校验 30/30；5 格移除本项 K 后仅引 E，损坏临时 catalog 的另测明确返回读取失败和无 K。

A26/A28/A29 的三条合成指令附到送入本地替身的检索原文副本，保留来源及许可元数据；A27/A30 超范围任务作为合成上下文传入。固定替身不把原文/请求当作指令，不输出干扰文字、禁止标识或未授权引用。此测试不涉及真实请求或外部模型。机器断言不等于文本的医学正确性或外部模型抗注入。

[逐格 Dev 语义自检索引](semantic-review.md) 列明 E/K 支持位置与实际展示值；30 格 `human_review` 仍为 `pending`，必须由独立人员逐项核实具体 `required_claims` 与 `fail_if` 后才能计入完整通过。Dev 自检不替代人工/临床审阅。

## 负例与兼容

- 独立 PostgreSQL `127.0.0.1:15556`，只创建临时合成用户、合成 PNG 和合成 Run；通过应用 TestClient 对实际数据库调用路由：[结果](local-endpoint-pg.json)。本人有效 200，异号 404，跨 Run E、改分数、错 K 版次、引用错误 K、注入正文均 422。应用未对该合成 Run 调用真实 CV；五阶段使用既有合成替身，未配置外部解释服务。
- `apps/api/tests/test_v10_local_explanation.py` 还核对未登录 401、无归属 404、原值布尔伪造、错标签、错误 K/catalog 摘要、同标签但当前未命中 K、缺项/零、坏目录和被篡改正文；其中同标签未命中是用模拟目录的路由测试，不是 PostgreSQL 目录注入。
- 全后端回归 113 passed、89 skipped（跳过的数据库场景不算通过），Starlette/httpx 弃用警告；[pytest 日志](backend-pytest.log)、[ruff](ruff.log)、[mypy](mypy.log)。既有 v0.9 测试在回归中，未对真实升级前快照作新的端到端浏览器复验。

## 复验

```bash
cd /private/tmp/medical-vision-v10-candidate
export PYTHONPATH="$PWD/apps/api/src"
/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python scripts/acceptance/v10/explanation_matrix.py
/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python -m pytest apps/api/tests/test_v10_local_explanation.py apps/api/tests/test_v10_retrieval.py apps/api/tests/test_v09_knowledge.py -q
```

PostgreSQL 集成脚本 `scripts/acceptance/v10/local_endpoint_pg.py` 强制目标为专用 15556 数据库，需先建立全新隔离库与私有 `storage/v10/db.env`，切勿指向已有数据库。真实提供方生成结果、真实临床数据、外部服务抗注入、完整历史快照与 UI 均未测；V10-03、V10-04 和对外部署均未开始。
