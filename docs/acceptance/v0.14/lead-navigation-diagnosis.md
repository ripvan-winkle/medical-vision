# v0.14 Lead 导航阻断诊断

2026-11-18，候选 codex/v0.14-record-organization；仅本地合成站点 15284／18284，Ego Lite space 186。

Dev 两次点击“查看全部记录”未进入记录页后停止并交 Lead。Lead 只读检查：链接 href 为 /records，中心点命中链接内容；最近研究和记录列表接口均为 200。一次诊断点击时观察到会话重验证遮罩及 inert，未产生点击事件；等待遮罩结束后的高层点击仍未产生事件。因此遮罩只能解释部分现场，不能断言它是全部根因，也没有证据证明路由故障。

按 Ego Lite 文档使用底层 CDP Input.dispatchMouseEvent 做一次受控输入后，页面捕获 trusted=true、button=0 的链接点击，history.pushState 为 /records，地址进入 http://127.0.0.1:15284/records，表格显示 20 行；前端 error／unhandledrejection 探针均为空。当前两种列表计数均为 22。原始脱敏指标存于 storage/v14-station/lead/navigation-diagnosis.json（不入库）。

结论：此次导航阻断尚未构成应用路由缺陷；高层 Ego 点击未送达页面，应记录工具路径差异。不得删除或弱化会话遮罩、inert 或账号重验证来绕过。恢复 Dev 自测，先前两个失败保留，使用截图确认落点、焦点与遮罩状态；高层路径失效时允许文档支持的 CDP 输入路径，并明确标记证据来源。不能据此宣称物理鼠标、键盘专项或全部 14 组已通过。

下一阶段：完成本版四组功能和 14 组自测、异常恢复、权限、390px、迁移及回归后冻结候选，交 Lead 独立验收；不提交、不推送、不进入 v0.15。
