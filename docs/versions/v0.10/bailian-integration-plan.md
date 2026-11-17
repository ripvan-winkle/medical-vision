# v0.10 百炼接入与验收方案

2026-11-18。下文记录首笔联调方案和原有入口。独立操作入口随后通过 8 项离线验证及一次真实请求，验证通过范围与剩余事项已单列。 [首笔验收](../../acceptance/v0.10/BAILIAN-E1-K1-LEAD-REPORT.md)

## 现有入口

| 代码 | 实际行为 |
| --- | --- |
| `apps/api/src/medical_vision_api/ordinary.py` | 普通装配调用 `create_app()`，未注入外部解释服务。 |
| `apps/api/src/medical_vision_api/v10_local_routes.py` | 归属校验后的 `GET /api/research-runs/{run_id}/v10-local-explanation` 使用本地替身。同 Run 的知识入口用目录 SHA-256 校验 K 的版本。 |
| `apps/api/src/medical_vision_api/research.py`、`explainer.py`、`run_contract.py` | 旧链路显式注入服务并核验单次 Run 许可后才会调用百炼 Chat Completions。旧合约固定读取五项 Evidence，并严格校验逐项固定句，无 K 输入。 |

增加独立的 v0.10 请求与输出合约，使用已生成的 Evidence 和当次检索结果。保留普通装配、现有快照和本地读入口的行为。采用显式调用入口，复用现有 HTTPS 主机与路径限制、禁止重定向及超时处理。集成先在隔离候选实现。

## 首笔请求

本地配置识别为阿里云百炼北京兼容服务和 `qwen3.8-flash`。用户已允许在项目开发、测试和验收中使用配置好的 Qwen 做必要调用，费用无需逐次确认。发送前逐次核验字段及来源，遵守平台审批。首笔选固定合成用例 V10-A01 的焦点 E1，无真实样例或身份数据。 [冻结用例](acceptance-cases.json)

模型消息中的数据白名单如下。

```json
{
  "evidence": [{"reference": "E1", "label": "肺不张", "score": 0.124857}],
  "knowledge": [{"reference": "K1", "excerpt": "Failure of the lung to expand (inflate) completely."}]
}
```

K1 为美国国家癌症研究所（NCI）癌症术语词典 atelectasis 词条定义首句，已与候选语料逐字核对。NCI 允许复用其网站未特别标明限制的文字。已核对该句，Vision 在本地知识卡保留出处与原文链接。其他 K 条目本次仅用于本地验收。 [NCI 原文](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/atelectasis) · [NCI 复用说明](https://www.cancer.gov/policies/copyright-reuse)

HTTP 封装使用已配置模型、固定版次的系统提示及上述数据，关闭思考与流式输出，要求 JSON。首笔用 512 tokens 输出上限和现有 30 秒超时。凭据仅入 HTTPS 授权头。影像、文件名和散列、用户和记录标识、自由文本、历史答案、草稿、复核、其他 Run 资料、完整原文与来源 URL 均留在 Vision 内。 [百炼 Chat Completions](https://docs.modelstudio.console.alibabacloud.com/en/model-studio/qwen-api-via-openai-chat-completions)

阿里云百炼 FAQ 说明会存储模型和应用调用产生的数据，并说明这些数据不会用于模型训练。当前未核实实际账号 API 留存期限。本方案首笔限上述合成字段和已核对的公开原文。 [百炼 FAQ](https://help.aliyun.com/zh/model-studio/faq-about-alibaba-cloud-model-studio)

## 接入与验收顺序

1. **离线核对请求。** 从授权 Run 按白名单显式投影 E 字段，从固定语料读取经核对的 K1。用 MockTransport 对实际序列化请求做精确字段比对。覆盖未授权、错 Run、语料版本变更、缺项、无结果、格式错误、未发送的引用和资料指令干扰。确认普通应用和未显式调用的路径不会访问百炼。
2. **核对调用与失败状态。** 用本地 Run、实际数据、语料版次、模型和提示版次绑定请求身份。并发重复触发只登记并发送一次。超时等结果未知的情况保留尝试记录，先排查再决定后续显式尝试，禁止自动重试。失败时保留 Evidence 和既有快照，重试不触发 CV。保留脱敏的状态、白名单和版次用于验收。
3. **跑首笔真实请求。** 离线断言通过且核对出站数据后执行一次 V10-A01。保留提供方成功或失败状态、结构校验、引用结果与 Lead 的正文核对。输出只接受本次发送过的 E/K 引用。E1 的数值仍由本地原始数据展示，K1 仅支持通用概念。正文不得从分数或定义推导本图诊断、概率、区域或侧别。HTTP 成功且响应通过结构校验、人工材料支持核对后，才登记为真实联调通过。
4. **记录后续覆盖。** 按已核对的数据范围选必要的补充验证，避免重复在途请求。每个新片段及真实数据另核对适用许可与用户授权。保留本地 30 格报告的原始证据和范围，真实联调单独记载。
