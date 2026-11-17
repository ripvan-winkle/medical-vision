# v0.10 合成联调来源与字段核对

2026-11-18。范围限固定合成用例的单个焦点和对应公开原文。真实请求逐格核对实际序列化数据。首笔 E1/K1 已有记录，禁止重复发起。

| 合成用例 | 材料核对 | 可接受的正文边界 |
| --- | --- | --- |
| V10-A04，E2/K2 | Belde 等，*Medicine* 2025，104(40)，e45062。文章明确使用 CC BY 4.0。采用 Introduction 中讲心胸比测量影响因素的一段连续文字，保留原文、作者、题名、链接和许可。 [论文及许可声明](https://pmc.ncbi.nlm.nih.gov/articles/PMC12499798/) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 可以说明呼吸相位和投照方式影响心胸比测量。不给当前影像判断心脏大小、病因或阈值。 |
| V10-A07，E3/K3 | NHLBI “What is pleural effusion?” 的定义首句。网站说明其文字除特别标注外可复用，原文旁的第三方插图不使用。界面保留要求的出处。 [原文](https://www.nhlbi.nih.gov/health/pleural-disorders/types) · [NHLBI 复用条款](https://www.nhlbi.nih.gov/about/contact/trademark-branding-and-logo) | 可以说明胸膜腔内有液体积聚这一通用定义。不给当前影像推断侧别、原因或疾病。 |
| V10-A10，E4/K4 | NCI 癌症术语词典 pneumothorax 定义首句，未见该句有额外限制。取整句，使原文足以支持位置的通用解剖定义。 [原文](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/pneumothorax) · [NCI 复用条款](https://www.cancer.gov/policies/copyright-reuse) | 可以说明气胸是肺表面组织与胸壁间的异常空气聚集。不给当前影像定位、判断侧别、严重度或诊断。 |
| V10-A13，E5/K5 | NCI 癌症术语词典 mass 词条末句，未见该句有额外限制。 [原文](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/mass) · [NCI 复用条款](https://www.cancer.gov/policies/copyright-reuse) | 可以说明一般术语下肿块可有良恶性。不给当前影像判断有无肿块或良恶性。 |

K2、K4 的联调原文较 v0.10 本地冻结语料中的摘句更完整。作为真实联调的独立资料版次保留，同次页面引用应打开发送的准确片段。以现有 30 格语料和证据继续复核本地回归。

白名单 JSON 逐格列出 E 的引用编号、标签和原分数，以及 K 的引用编号与原文。实际出站消息只取当前用例的这两行，外加固定系统提示和模型封装。用例号、其他 E/K、URL、图像、账号或内部身份、文件、用户文字、草稿、会话与历史均留在 Vision。本地来源区保留资料的作者、链接和许可。NHLBI 出处按其指定用语标注为「National Heart, Lung, and Blood Institute; National Institutes of Health; U.S. Department of Health and Human Services」。 [精确字段白名单](bailian-synthetic-source-scope.json)

按已配置的百炼 Qwen 授权做必要合成验证，费用无需逐次确认。发送前核对代码白名单、权限、语料版次和已登记尝试。超时或状态未知先查记录。v2 合约只发送此 JSON 对应行的 `knowledge`。其中 `evidence` 用于本地校验和显示。每格记录真实 HTTP、结构结果和 Lead 逐句材料支持，保留本地 30 格的独立分母。 [首笔记录](../../acceptance/v0.10/BAILIAN-E1-K1-LEAD-REPORT.md) · [最终验收](../../acceptance/v0.10/BAILIAN-COVERAGE-LEAD-REPORT.md)
