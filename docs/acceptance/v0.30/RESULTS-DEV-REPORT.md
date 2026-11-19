# v0.30 结果页四条批注回修 · Dev 自测

候选基线为 `fd824d74ee487025563246bab7d6062870f857f8`。本包改动结果页的前端呈现和定向回归。沿用现有 Evidence、原稿、知识读取接口和数据库版本 022。

| 批注 | 交付及验证 |
| --- | --- |
| F30-01 · 分数说明 | 「固定五项结果」标题旁的 Ant 问号包含原完整分数说明及四位显示规则。桌面实测悬停、聚焦及 Esc。390px 使用 Chromium 模拟触点发送原生触摸事件，验证点开、再次点关闭及点外关闭。 |
| F30-02 · 五项概念 | E1–E5 各有对应概念。切换问号时只保留当前提示。隔离回归区分数值零、缺失和样例原标注，核对原依据、知识、追问入口。390px 实测页面无横向溢出。 |
| F30-03 · 总体解读 | 默认从本地 Evidence 说明有分数的项目数、缺失情况、同标签分数的读法和查证路径。原稿、共同说明和来源默认收起。原稿可手动打开，待核对可自动展开并滚到目标句。浏览器长文夹具仅标记含小数的第 35 句，目标在视窗内；用例覆盖两句重复短语时精确命中第二句、旧格式仅定位本项及失效全文的回退。 |
| F30-04 · 逐项说明 | 按结构化分数显示口语说明，分别说明缺失与数值零。共用读数限制显示在总体解读，逐项保留相应的通用知识说明及原文入口。回归覆盖知识无匹配、读取失败、切账号和切 Run 后的迟到回执。 |

总体解读只说明已有模型输出、可读性与使用限制。既有机器原稿、历史版本、引用、Check 和报告使用原存值。本包沿用已有的正式版和回证路径。

## Qwen 现有边界

- `explainer.py` 的主解释适配器可使用 `qwen3.8-flash`。在显式授权和运行绑定许可成立时，它构建仅含五项引用、标签和分数的请求，并校验返回的五项结构与字段。当前总体解读没有接入这条调用路径。
- 现有试验的读取接口按账号与 Run 返回回执，只有批准的文字可以作为历史资料阅读。批注指定 Run 无对应的批准示例。本地解读继续直接来自该 Run 的 Evidence。
- 本轮真实外部调用 0 次。隔离 API 验证关闭外部 HTTP 传输，浏览器请求记录中跨源 Fetch/XHR 为 0。新功能不需要处理原图、身份、文件信息或模型密钥。

## 复验

```bash
shasum -a 256 -c docs/acceptance/v0.30/results-candidate.sha256
(cd apps/web && npm run typecheck && npm run lint && npm test && npm run build)
PYTHONPATH=apps/api/src storage/envs/api/bin/python -m pytest \
  apps/api/tests/test_explainer_adapter.py apps/api/tests/test_v10_bailian_offline.py \
  apps/api/tests/test_v10_local_explanation.py apps/api/tests/test_research_explainer_service.py -q
```

前端 285 项通过，适配器与本地说明离线回归 46 项通过、9 项按环境跳过。构建保留既有大包提示。桌面和 390px 截图、触点记录、定位测量和测试日志位于本机 `storage/v30-acceptance/results-dev/`。触点使用浏览器原生模拟，真机和屏幕阅读器专项未测。

回退可使用 `fd824d7` 的前端资产，继续读取现有数据。候选保留在主目录本地 `dev`，供 Lead 独立复验。
