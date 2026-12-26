# Medical Vision 界面规范

本页是 Vision 开发和验收的独立入口。仅需本仓库即可查阅组件、尺寸、流程和对照图。

## 依据与适用范围

- 外壳、配色和组件以 `medical-ui-contract@0.1.0` 接入版本为基线，使用仓内的 [设计变量](../apps/web/src/ui-contract/tokens.css) 和 [组件入口](../apps/web/src/ui-contract/components/index.ts)。[接入报告](acceptance/ui-contract-0.1.0/REPORT.md) 与 [来源散列](acceptance/ui-contract-0.1.0/source-sha256.txt) 用于追溯 2026-11-14 的版本。
- 新增及改动页面按 [2026-11-19 交互约定](product/interaction-style-notes.md) 落实字号、间距和控件尺寸。与早期值有差异时，以该约定为准。旧页面随业务迭代核验。
- 业务对象、权限、状态流转和证据要求见 [产品需求](PRD.md)。[关键页原型](prototype/key-pages.html) 用于理解业务流程。升级契约时，记录版本、变更点与受影响页面，更新实现和对照图，保留旧版本证据。

## 布局和阅读顺序

使用 `UIProvider` 与 [AppShell](../apps/web/src/ui-contract/components/AppShell.tsx) 提供主题、导航和用户操作。路由、选中菜单、权限及离开保护由宿主处理。使用 [PageFrame 与 PageHeader](../apps/web/src/ui-contract/components/PageHeader.tsx) 布局标题、状态和页面操作，外层只加一次页内边距。

| 场景 | 结构与行为 |
| --- | --- |
| 总览 `overview` | 先给出标题、关键状态和下一步入口。可选卡片用蓝色边框、浅蓝底及焦点提示表达交互。 |
| 工作台 `workspace` | 影像、原文和复核动作按任务并列或分区展示。证据可定位到来源，缺失或待复核要明确标注。 |
| 管理列表 `management` | 标题及主操作、筛选、工具栏、表格、分页依次排列。筛选自动换行，返回时保留已应用条件。 |
| 详情和编辑 | 先放返回按钮、对象标题、状态和操作，再列信息、证据和记录。`BackIconButton` 传入明确的站内上级路径，离开前保护草稿。只读标签左对齐、等宽，值独立换行。 |

## 视觉与控件

背景用 `--color-bg`（白）和 `--color-bg-subtle`（`#f8f9fa`），主色用 `--color-primary`（`#005ce6`），正文用 `--color-text`。文字继承 `--font-sans` 及中文系统回退。状态同时给出文字与语义色。

| 元素 | 目标值，单位为 CSS px |
| --- | --- |
| 字号 / 行高 | 总览标题 24/32，列表和详情标题 20/28，区块标题 16/24，正文及交互控件 14/22，表格 13/20，辅助信息 12/18 |
| 间距 | 使用 4、8、12、16、24、32。桌面、平板、手机页内距依次为 24、16、12。卡片内距 16，区块间距 24，工具栏间距 8 |
| 控件 | 标准高度 32（`--page-control-height`），表内紧凑控件 24。输入和选择框圆角 8，普通按钮 6，图标按钮圆形，卡片 12 |
| 表单 | 标签居上，字段间距 16，一到两列，长文本和证据占整行。保留校验提示、草稿、重置和提交状态 |
| 表格 | 浅底半粗表头，单行表头目标高 40、数据行 44。数量右对齐，多行自然增高，长名称、异常说明和证据可读全文 |

[基础主题](../apps/web/src/ui-contract/components/theme.ts) 仍有字号 12、控件高 34 的初始值。[影像记录页](../apps/web/src/Images.tsx) 已在局部主题设置 14/22 和 32/24。检查实际渲染值，避免把局部覆盖当作全站现状。

## 状态与可访问性

1. 上传复用 [UploadZone](../apps/web/src/ui-contract/components/UploadZone.tsx)。区分待选择、处理中、成功和失败。处理中阻止重复提交，失败说明原因与可执行的下一步。无数据用 `EmptyState`，与请求失败分开。
2. 复核和排除状态用 `StatusTag` 配文字。区分待复核、证据缺失与已排除。不可操作时说明限制，保持原文和来源可查。
3. 所有图标操作提供可读名称。键盘可定位和触发操作，焦点清晰。抽屉和对话框开启后检查焦点顺序，关闭后回到触发处。确认操作用 `DialogActions`，明确作用对象和后果。

## 响应式验收

外壳在视口宽度 ≤768 时切换到抽屉导航。影像记录列表在 ≤960 时进入紧凑列布局，将编号合入记录识别列。两个断点独立，表格横向滚动限制在表格内。

| 视口宽度 | 复核内容 | 历史对照 |
| --- | --- | --- |
| 1440 | 侧栏展开和收起、标题和主操作对齐、证据全文可读 | [展开](acceptance/ui-contract-0.1.0/workspace-1440.png) · [收起](acceptance/ui-contract-0.1.0/workspace-1440-collapsed.png) |
| 820 | 侧栏可用，工具栏换行，记录编号仍可见，操作不被挤出 | [平板工作台](acceptance/ui-contract-0.1.0/workspace-820.png) |
| 390 | 抽屉开关、返回保护、表格滚动、底部操作和错误提示可见 | [工作台](acceptance/ui-contract-0.1.0/workspace-390.png) · [抽屉](acceptance/ui-contract-0.1.0/drawer-390.png) · [上传失败](acceptance/ui-contract-0.1.0/upload-error-390.png) |

交付页面改动时，记录路由、视口、实际字体与尺寸、间距、默认、聚焦、只读、禁用、加载和出错状态。用演示数据留图，注明差异和未测项。上表截图仅用于历史对照。
