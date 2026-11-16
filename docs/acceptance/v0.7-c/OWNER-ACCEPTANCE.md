# v0.7 C 本地验收

## 用合成长文复验

本机隔离站使用 C 的前端构建、合成身份和只读模拟 API。直接打开 [长文报告](http://127.0.0.1:18339/runs/run-a/history/revision-1/report) 即可。若连接被拒绝，在独立终端启动隔离站，终端保持运行。

```bash
cd /Users/winkle/project/medical_ai/medical-vision
python3 storage/local/v07-c-accept/synthetic_server.py
```

1. 页面初始没有默认 Check。选择「尝试 2 · 已完成」，点击「打开报告预览」。报告头应为「固定报告 · 人工 v1」，绑定 `check-1-2`。
2. 在下拉框选「尝试 1 · 失败」，暂时别点「切换报告预览」。点击「打印 / 另存 PDF」，在 Chrome 原生打印面板点击「取消」。回到页面后，选择框仍是尝试 1，已打开的报告仍是尝试 2，页面没有已保存文件的提示。
3. 保持同一预览。点击「下载 JSON」，再点「打印 / 另存 PDF」。在 Chrome 选择「另存为 PDF」、A4、默认缩放，保存到本地。可关闭浏览器页眉和页脚以省去日期和页面地址。
4. 打开实际保存的 PDF。核对首页的人工 v1、`check-1-2`，末页的「已完成」和工程核对说明。抽看跨页的段落是否连续，末尾备注应到 `【备注-第080段】`。与 JSON 的 `revision`、`binding`、`check`、`items` 和 `note` 对照。E1 是 `0`，E2 是 `0.123456789012345`，E3 是「缺失」，JSON 对应 `state: "missing"` 和 `value: null`。
5. 点击「切换报告预览」。报告变为 `check-1-1`、尝试 1「失败」，再导出应使用此次选择。将 DevTools 设备宽度改为 390px，确认选择和按钮可见、没有横向溢出，Tab 可到达打印按钮。

验收结束后，在隔离站的终端按 Ctrl+C 即可。入口直接打开报告，验收用的模拟 API 不提供完整历史列表。

## 用本机登录入口走完整路径

按 [README 本机启动](../../../README.md#本机启动) 分开启动前后端后，使用 [127.0.0.1 登录](http://127.0.0.1:15173/)；地址须与后端配置的 `VISION_TRUSTED_ORIGIN` 一致。本机已有正式版本时，从「影像记录」进入本人记录和研究运行，在只读版本历史中点击「选择检查并预览报告」，再执行上面的取消、保存及字段核对。合成长文只在隔离入口提供。

## Lead 独立文件核对

已读取 Chrome 实际另存的两份文件并与同一最终构建下载的 JSON 对照。

| 绑定 | PDF | JSON |
| --- | --- | --- |
| 人工 v1，尝试 2，已完成 | [30 页 A4](../../../storage/local/v07-c-accept/artifacts/frozen-v1-check2.pdf) | [同次选择的下载](../../../storage/local/v07-c-accept/artifacts/frozen-v1-check2-final.json) |
| 人工 v1，尝试 1，失败 | [30 页 A4](../../../storage/local/v07-c-accept/artifacts/frozen-v1-check1-final.pdf) | [切换后下载](../../../storage/local/v07-c-accept/artifacts/frozen-v1-check1-final.json) |

两份 PDF 逐页版面核对未发现空白页、裁切或重叠。两份各有 1,280 段完整且顺序一致的机器原稿、人工正文与备注。版本、绑定、分数、来源、人工意见、原因、Check 及研究限制与对应 JSON 相符。Lead 独立复跑前端测试 158 项通过。

真实后端补验的尾页缺陷已修复。同一合成 v2、尝试 1 的实际 PDF 为 2 页 A4，每页都有正文。长中文样例修后实际 PDF 仍为 30 页 A4，逐页有正文，1,280 段完整有序。两份 PDF 与各自真实下载的 JSON 字段一致。真实会话过期与物理打印仍待验证。 [修后 v2 PDF](../../../storage/local/v07-c-accept/real-backend/c-fixed-v2-check1.pdf) · [v2 JSON](../../../storage/local/v07-c-accept/real-backend/c-fixed-v2-check1.json) · [修后长文 PDF](../../../storage/local/v07-c-accept/artifacts/c-fixed-long-check2.pdf) · [长文 JSON](../../../storage/local/v07-c-accept/artifacts/c-fixed-long-check2.json) · [Lead 复验](LEAD-REVIEW.md#回修复验2026-11-16)
