# 原生打印操作记录

2026-11-17，macOS 上 Ego Lite 专用候选空间，固定报告为人工 v2。

1. 打印前，报告正文显示绑定检查尝试 1，Check 下拉选中「尝试 2 · 失败」，未点「切换报告预览」。同次固定预览实际下载 JSON，下载文件字节与页面 JSON 内容一致。
2. 从报告点「打印 / 另存 PDF」。原生打印预览的辅助功能树显示 `PDF document containing 6 pages`、`Destination, Value: Save as PDF`、`button Cancel` 和 `button Save`。
3. 点原生 `Cancel`。返回报告后，辅助功能树仍显示「固定报告 · 人工 v2」「报告绑定检查尝试 1（c9fdb0c7-72c1-4409-a4a5-0b62613dbff9）」和下拉「尝试 2 · 失败」。下载及打印入口恢复可用，未出现保存成功提示。
4. 从同一预览再打开打印。确认目的地为 `Save as PDF` 后点 `Save`，在 macOS 文件面板指定合成验收目录、文件名 `v081-native-long.pdf` 再确认保存。返回后报告绑定与 Check 下拉选择仍一致。
5. 从隔离目录确认 PDF 已落盘，随后原样归档。 [PDF](exports/v081-native-long.pdf) · [JSON](exports/v081-native-long.json) · [逐页字段结果](native-verification.json)

Chrome 无痕尝试时同一站点标签显示应用标题，但网页未渲染至可操作状态。实际取消和保存均在已加载同一候选的 Ego Lite 独立原生窗口完成。
