"""Evidence-linked processing metadata for the five locally registered samples.

The input/copy SHA-256 pairs and processing record are documented in
``docs/versions/v0.2-samples.md``. A pair identifies an exact registered
source and its local copy; a label or sample number alone is insufficient.
"""

REGISTERED_SAMPLE_PROCESSING = "解码后重新编码为 RGB PNG，移除文件元数据。"
REGISTERED_SAMPLE_HASHES = {
    "sample-1": ("fd08e6475f2fbf1060c75a68917169259b20e2e49022cdbb7ec5696e5a185be6", "b33dee926ed7fddce24ff8c215cf12c33da9e771687b0186d0fe23de14daf0d3"),
    "sample-2": ("4fce40d3577c0f22b3ac28b5b2353106aab7da77beacae5eac44b339a1c28a17", "40932670ab3d863494fe3d8af4185f84e94da885c879344fcfa60d3addc3a9d8"),
    "sample-3": ("ce026449ca3624a0f2bfda966dd7af2891cb173a2794ebe0781610cfed2b049d", "fee4bb29c177aa9315b0a8cc39a8204d2a1fab10ee62cac8f86dcdb2fa2b4c5d"),
    "sample-4": ("330a84281256b485881cebf25a22fbf64d0a77133c767d369e7b535aa9513fd2", "2592a89ed56fa2e3fc5896eb8ee4fa664426d6933e1e0e9f340213eee8a9abc9"),
    "sample-5": ("67a06f19dac8b6d3258434ec17f8bf1fc044e9d7473445712252704073e7358c", "2781da704e020157ffd590080fce49e695664c08777e84b747fff4adc54ff88d"),
}


def processing_for_sample(item: dict) -> str:
    recorded = item.get("processing")
    if isinstance(recorded, str) and recorded.strip():
        return recorded
    sample_id = item.get("id")
    pair = (item.get("input_sha256"), item.get("sha256"))
    if isinstance(sample_id, str) and REGISTERED_SAMPLE_HASHES.get(sample_id) == pair:
        return REGISTERED_SAMPLE_PROCESSING
    return "未记录"
