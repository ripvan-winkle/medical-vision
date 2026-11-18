# v0.14 390px 验证阻断诊断

2026-11-18，本地合成站 15284/18284/15612，Ego Lite space 186。Dev 窄屏目标两次失败后停下，交 Lead 集中复核。首次重命名未打开；第二次等待 `.ui-page x<10` 超时。原失败保留，不标 A13 通过。

Lead 发现跨 nodejs invocation 的 Emulation 设备指标恢复为 1449px，因此不能在上一调用设宽、下一调用直接沿用坐标。同一调用设置 390×844 后重新加载，等待会话遮罩消失和布局完成：document.scrollWidth=390，主布局 x=0/width=390，ui-page x=16/width=358/right=374，表格容器 width=316/scrollWidth=760。16px 为真实页面边距，x<10 是错误探针假设，不是 PRD 条件。切换视口时还会经历侧栏 margin 的过渡；仅 innerWidth=390 不代表布局稳定。

一次 mobile:true CDP 鼠标点击仍未打开弹窗，保留为未成功路径，不推定应用布局缺陷。后续明确采用桌面响应式 390×844（mobile:false）CDP 输入，先在同一 invocation reload 并等待主布局 x=0、ui-page x=16，再从当前 DOM 取得已在截图中确认的首行重命名中心坐标。CDP mouseMoved→mousePressed/buttons=1→mouseReleased/buttons=0 产生可信点击并打开弹窗。待 ant-zoom-appear 消失、opacity=1 后截图，弹窗 x=8/width=374/right=382，内容、输入、确认和取消均在视口内。实际点击取消后弹窗关闭；未保存、未修改业务数据。

![390px 重命名弹窗](lead-responsive-390-rename.png)

证据指标 storage/v14-station/lead/mobile-diagnosis.json（本地临时、不入库）。早期未等动画的截图不能作为弹窗视觉结果。图中首列缩略图为合成占位，不代表真实影像调用。

结论及下一阶段：允许 Dev 按上述同调用、稳定布局、显式 CDP 路径继续 A13 全部主要操作。几何应验证真实边距、视口内弹窗、页面不溢出以及表格内部可横滚，不改 CSS 迎合错误 x<10 探针。这里只证实响应式 390px 打开/取消重命名；完整改名、归档、恢复、最近研究继续及异常仍须对应证据。mobile:true 触摸路径、真机、物理鼠标及键盘专项未因此通过。保留身份重验证及 inert。

## 后续焦点时序复核

Dev 恢复后，模式切换仍有两次点击未送达，按规则再次停止。Lead 比较同一调用截图前后的 JS visualViewport 与 CDP cssLayoutViewport，均保持390×844，截图没有改变CSS视口；先前“可能截图改变映射”假设未获支持。开始时 document.hasFocus=false。

受控输入捕获到：mouseMoved 让窗口获得焦点，focus 事件发生时 session-mask=true。若不等重验证完成就按下鼠标，事件可能被 inert 保护拦截。Lead 在 mouseMoved 后新增可观察条件 document.hasFocus() && 无 session-mask && 无 vision-session[inert]，完成后才 pressed/released。捕获 trusted mousedown、mouseup、click，点击时mask=false；URL从 /records?mode=archived 切到 /records，列表20行。本轮没有修改应用、没有合成 DOM click，也没有关闭身份保护。详细事件时序在 storage/v14-station/lead/focus-navigation.json（不入库）。这直接支持本次成功路径的时序解释；不能反推此前每次失败都同一原因。

更新最小复验：每次鼠标目标先 mouseMoved，等焦点与重验证完成，再重新取得目标位置、核对命中、pressed/released，等待可见业务结果。视口设置、稳定布局和动画等待仍沿用上节。重新聚焦本身属于身份检查，不应改 SessionGate 来迁就自动化。
