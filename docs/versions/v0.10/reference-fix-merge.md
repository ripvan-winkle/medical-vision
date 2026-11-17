# v0.10 引用校验补丁合入记录

将 `/private/tmp/medical-vision-v10-reference-fix` 中已离线验证的两文件最小补丁合入本候选；隔离补丁副本保留。仅检查输出正文引用，不改变已有首笔记录或请求。

| 文件 | 合入前 SHA-256 | 合入后 SHA-256 |
| --- | --- | --- |
| `apps/api/src/medical_vision_api/v10_bailian_contract.py` | `941fe7f38c8e98c3ee43448d403c37219b38e840e80c2614ab0e247fcc36b075` | `a6574e1fdd2bf9469b80b9dccc545be914b5abd97c8bac760e55e18b6942f8ae` |
| `apps/api/tests/test_v10_bailian_offline.py` | `75fcac54823e4f75210876a5479ca247e035e99dd1c85bf6f68ca674bf820a30` | `0c75a990b5022ed9f94c6762937b0b726cff25d843689649d85bbca28eb9d09f` |

补丁候选专用数据库 MockTransport 离线套件 14 项通过；未发起真实请求。首笔原始材料与报告快照未更改。
