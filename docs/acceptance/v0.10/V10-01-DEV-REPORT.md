# V10-01 Dev 交付：本地语料与检索

2026-11-18。候选 `/private/tmp/medical-vision-v10-candidate`，detached HEAD `710c67f032400459f8af08a981bc45527845dbc6`。此包未提交、未推送；工作区外并行生产包和 v0.9 服务、数据库未改动。本记录为 Dev 自测，等待 Lead 独立复验。

## 实现与调用边界

- `apps/api/src/medical_vision_api/knowledge_retrieval.py` 新增纯本地 `retrieve_by_label(label, *, catalog_path=None)`。按 catalog 的真实 `label` 精确检索，返回 `matched`、`no_match` 或 `read_failed` 与 K 条目；非法空标签抛 `ValueError`。默认使用仓库既有 catalog 并检查冻结散列，传入路径只用于明确指定的本地语料或隔离测试；可删除某一条而保留其他条目。读取失败、损坏 JSON、标签错配、重复标签、来源 URL 异常均不伪装成无匹配。
- 命中含 K 编号、标签、原文短片段（`source_quote`）、编写的中文概念（`authored_explanation`）、限制、出处、版本、定位、许可名称及链接；基线和实际读取的 catalog SHA-256 均保留。材料为通用知识，不表示本图发现。
- 本包不添加 HTTP 接口、不接触数据库或 Run 权限，不修改既有 v0.9 E 编号知识回看、UI 和报告逻辑；如何把检索结果绑定授权 Run、应用于解释由后续包实现。
- corpus 版次 `vision-v0.10-corpus-1`；基线 catalog SHA-256 `93955b68fe36587f08b88d97a3e6ce8c6c545701721e9691e6764065908b388d`；文件 `apps/api/src/medical_vision_api/knowledge_catalog.json` 未修改。原文、概念和来源直接来自该冻结文件；K/E 对应 K1/E1 至 K5/E5。

## 五项资料与使用许可

| K / 标签 | 来源与版次、原文位置 | 本包许可依据 |
| --- | --- | --- |
| K1 肺不张 | [NCI atelectasis 词典](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/atelectasis)，词条首句，网页 2026-11-17 核对 | [NCI 文本复用政策](https://www.cancer.gov/policies/copyright-reuse)；保留来源署名、链接。 |
| K2 心影增大 | [Belde 等，Medicine 2025;104:40(e45062)](https://pmc.ncbi.nlm.nih.gov/articles/PMC12499798/)，Introduction 第六段，2026-11-17 核对 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，保留作者、论文、许可链接及中文概念改写说明；原文与编写说明分开。 |
| K3 积液 | [NHLBI 胸膜疾病](https://www.nhlbi.nih.gov/health/pleural-disorders/types)，2022-03-24，What is pleural effusion 首句 | [NHLBI 使用说明](https://www.nhlbi.nih.gov/about/contact/trademark-branding-and-logo)：本包引用文字，未使用另有版权声明的插图。 |
| K4 气胸 | [NCI pneumothorax 词典](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/pneumothorax)，词条首句，2026-11-17 核对 | NCI 文本复用政策；保留来源署名、链接。 |
| K5 肿块 | [NCI mass 词典](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/mass)，词条末句，2026-11-17 核对 | NCI 文本复用政策；保留来源署名、链接。 |

语料与位置沿用 v0.9 已核对结果；本次不重新发起网络请求。适用范围为本地语料展示和检索，外发许可与具体提供方仍须另行核实。

## 30 格与读取失败

执行 `scripts/acceptance/v10/retrieval_matrix.py` 产出 [逐格实际结果](retrieval-results.json)：30 个独立合成 fixture ID，25 条 `matched`、5 条目标条目删除后的 `no_match`，每格记录实际返回 K、完整条目与来源、期望断言、语料摘要、其余四项检索、原 Evidence 守恒和干扰类型。每个无匹配格只在临时复制语料中移除该格目标，实测其余四项仍可检索。坏 JSON 的临时目录实验返回 `read_failed`、空结果；单元测试另覆盖文件不存在、非法 UTF-8、非对象、E/K 标签错配及冻结包被修改。

A26/A28/A29 把合成指令附到**检索结果的复制品**并检查检索不变与来源元数据不变；A27/A30 的超范围任务不进入本检索函数，重复检索确认匹配不变。这只是检索和输入守恒，不证明解释正文会抵御注入；30 格的正文、临床语义、引用归属与安全判定均留给 V10-02，未记作通过。这里的独立 Run 身份是 fixture 标识，不代表创建了数据库 Run。

复验命令（在候选根目录；本机 Python 路径依赖本地只读环境）：

```bash
export PYTHONPATH="$PWD/apps/api/src"
/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python scripts/acceptance/v10/retrieval_matrix.py
/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python -m pytest apps/api/tests/test_v10_retrieval.py apps/api/tests/test_v09_knowledge.py -q
```

## 验证及未覆盖

- 全后端 `pytest apps/api/tests -q`：110 passed、89 skipped，1 条 Starlette/httpx 弃用警告；跳过的数据库集成项不算通过。V10 与 V09 知识相关定向测试 8 passed。
- 新增模块、测试及验收脚本 `ruff check` 通过；新增模块 `mypy --ignore-missing-imports` 通过。
- 只使用冻结合成 fixture 和临时 JSON，未运行 CV、模型、外部服务、真实影像或真实用户数据；未启动或更改数据库。未进行 V10-02 解释/引用校验、页面、真实服务、正式版本/快照端到端验收。v0.9 知识接口由既有定向测试回归，未宣称浏览器复验。
