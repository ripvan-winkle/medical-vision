# v0.7 C 开发交付与自测记录

2026-11-16 · Dev 自测；待独立验收。以下「同包回修」为当前候选，后续原始交付记录保留为修前历史。基线 `c6925ee`，候选包含本工作树未提交改动；未提交、推送或进入下一包。适用 EXP-003（固定选择与实际产物）、EXP-004（同一候选真实路径）、EXP-005（一处交接）和 EXP-006（隔离装配）。

## 同包回修：末页空白（当前候选）

Lead 真实 API 报告复验发现修前 PDF 末页只有 Chrome 页眉、页脚。`verify-artifacts.py` 在排除页面上下各 45 pt 的页眉页脚区域后，复现修前正文块计数 `25 / 22 / 0`；原先以整页有文字判断非空会漏报。

最小变更：将 `page: vision-report` 从报告内层 `.report-print-content` 移至仅在包含该报告时匹配的 `html:has(.report-print-content)`；命名 `@page` A4 和 14 mm 边距保留。报告外层到内层均保持同一命名页型，避免末尾从命名页转回默认页型形成空页；这是根据结构和修前、修后实际输出支持的定位，并非对所有 Chrome 版本根因的证明。权限检查及固定快照逻辑未改。没有隐藏 Chrome 页眉页脚，也没有按具体报告页数做分页规则。

以同一修复构建分别通过页面按钮下载 JSON、打开 Chrome 原生打印并 Save as PDF；两次均为 Chrome 页眉页脚开启、默认边距。所有文件为隔离合成数据：

- **真实 API / 专属隔离 PostgreSQL**：`storage/local/v07-c-accept/real-backend/c-fixed-v2-check1.json` 和 `c-fixed-v2-check1.pdf`。沿用普通 Chrome 原有合成登录，在 15183 新标签读取本人 v2 / Check 1 等待，不取凭据或复制会话。JSON 与修前 `c-real-v2-check1.json` 逐字节一致；绑定、五项值（含 E3 缺失）、机器／人工正文、来源、备注与限制在 PDF 对照通过。修后为两张 A4，正文块 `25 / 22`，无只有页眉页脚的页。修前两份文件保持不覆盖。
- **长中文合成站**：`storage/local/v07-c-accept/artifacts/c-fixed-long-check2.json` 和 `c-fixed-long-check2.pdf`。30 张 A4，每页正文块 20–45；1,280 段 JSON 与 PDF 正文完整、顺序一致，绑定、来源、分数和限制核对通过。三张 `c-fixed-long-contact-{01,11,21}.png` 为每页接触表，逐页目视无空白及明显裁切；第 15 页单页渲染检查中文可读。原 30 页修前文件保留。

```text
c-fixed-v2-check1.json    80c807df229fcf51d93e09ce1d30939848d013a6d192b60dcea5881df90af2a0
c-fixed-v2-check1.pdf     2b2fc6e1f86541c5f85f1dd584cd445f6bba4585aa51edbbe6c37a9bffe11f40
c-fixed-long-check2.json 902d3cfc40ffa0b04828322158a7830ebebe31bb0fae576839173ac1bfd76732
c-fixed-long-check2.pdf  8702dd5d9ddeaad8f20d275a485ff9d289cd79e07cfa7e283ca22a1269853f1d
```

修复候选 `print.css` SHA-256 `20496488effa8343979a948f3e3a8a84c3560acfab4cc22b379e94dbc50bd089`；`site-fixed/assets/index-JKkmENBM.js` 为 `e6508eec3c2bb936f84f2c4d11a9e0e85ffd9041b9a9b74ab9e5a15cab1aaf90`，`index-PcdJ9UuN.css` 为 `e7902256ccb3a7484b0b136007ea56752b6a577650e9e5cd345ec143a393791c`；15183 实际 HTTP 响应散列一致。结束已恢复 B 静态入口，修前修后 HTTP 字节比较一致，SHA-256 `4e73c517c21e0ea50e5051d00160b7de70866f93d88d7aa3399c9a6fc414cb26`。两套资源和原标签保留。合成站入口目前指向修复构建，原入口保留为 `site/index-before-fix.html`；`site-fixed/` 为完整候选。

`python3 docs/acceptance/v0.7-c/verify-artifacts.py` 通过：先确认修前空白可复现，再分别检查修后每页正文、A4、绑定、文本、数值和 1,280 段；45 pt 内缩是针对本次 Chrome A4 有页眉页脚证据的检测方法，不能泛化为所有打印配置。`npm run typecheck`、`npm run lint`、`npm run test -- src/Report.test.tsx src/Help.test.tsx` 通过（16 项）。物理打印、其他浏览器和 Owner 最终视觉仍未覆盖。未访问用户 15173/15432、Qwen、真实数据或影像，未做数据库持久化修改；无暂存、提交、推送。

## 实现

- 报告对已打开的固定快照复用 B 的只读授权检查，再调用浏览器原生打印；未应用的选择不会改变当前输出。取消不宣称保存成功。授权失效时清除快照；网络错误可重试。
- 报告专用命名 `@page vision-report` 设置 A4 与边距，仅在报告内容上生效；打印隐藏外壳、操作控件，允许中文长内容跨页。正文保留绑定、来源、摘要、数值、机器与人工文本、备注、检查结果和限制信息。
- 同账号焦点重验保留有效的待应用选择；账号变化或该选择不再存在时清除。帮助页说明固定预览、JSON、打印和取消。
- 候选文件：`apps/web/src/Report.tsx`、`apps/web/src/report/print.css`、`apps/web/src/Report.test.tsx`、`apps/web/src/Help.tsx`。其余现有工作树改动未作为 C 内容清理。未改数据库、迁移或真实用户服务。

## 同一候选的实际浏览器结果

隔离 Chrome 无痕窗口访问仅监听本机的合成站，站点模拟身份与只读授权；不证明真实后端授权或跨账号隔离。使用最终构建 `index-BOZMrma8.js` 和 `index-g8Hl17i1.css`；真实 Chrome 打印对话框，Save as PDF，全部页面、默认边距、每张一页，页眉页脚开启。各文件保留于 `storage/local/v07-c-accept/artifacts/`，均为合成数据。

| 打开的固定检查 | 同候选下载 JSON | 实际保存 PDF | 结果 |
| --- | --- | --- | --- |
| `check-1-2`，完成 | `frozen-v1-check2-final.json` | `frozen-v1-check2.pdf` | 30 页 A4；JSON/PDF 的 1,280 段落标记顺序一致，绑定与抽查字段一致 |
| `check-1-1`，失败 | `frozen-v1-check1-final.json` | `frozen-v1-check1-final.pdf` | 30 页 A4；1,280 段落标记顺序一致，绑定、失败状态及 `synthetic-failure` 一致 |

先打开检查 2，再在选择框选检查 1 而不切换预览：打印预览及保存 PDF 仍为检查 2；在原生打印对话框取消后，选择框仍为检查 1，页面仍显示检查 2。随后点击切换，页面和第二组 PDF/JSON 为检查 1。Lead 已独立反馈检查 2 的 PDF 30 页、1,280 段顺序及页面边界，并对照原 JSON；该反馈不替代完整版本验收。

`verify-artifacts.py` 对两组文件检查 A4 页数、非空页、所有段落标记顺序及绑定、来源、规则、特定精度值、检查状态；这是字段抽查而非通用逐字符或图像像素比较。校验摘要如下：

```text
frozen-v1-check2-final.json  902d3cfc40ffa0b04828322158a7830ebebe31bb0fae576839173ac1bfd76732
frozen-v1-check2.pdf         6f0d1b6137b5c6b87cee2303c0ed6c39ebc4b9eace71bab10db4ebb31d6ad99b
frozen-v1-check1-final.json  f2f8b677931317a1d968a39d45fb68a2b6a10abf219d16802b15a55b80389939
frozen-v1-check1-final.pdf   4ff9f74fa4d09515e703b07f1f29b7b2c1114c8f1bf2f95d44597812957292e4
```

Chrome 响应式工具栏下 1440 × 812，Tab 顺序实际经过检查选择、切换预览、下载 JSON、打印；390 × 812 下实际 Tab 到达下载 JSON 与打印，辅助树可见选择和切换控件。该检查是基础键盘可达性，非完整无障碍或跨设备验收。Ego Lite 的原生打印页无响应，实际打印通过独立 Chrome 无痕窗口完成；保留的 PDF 接触表在同一 artifacts 目录。

## 命令与复验

在项目根目录：

```bash
(cd apps/web && npm run typecheck && npm run lint && npm run test -- src/Report.test.tsx src/Help.test.tsx)
python3 docs/acceptance/v0.7-c/verify-artifacts.py
# 站点未运行时（使用保留的合成夹具和构建）：
python3 storage/local/v07-c-accept/synthetic_server.py
```

检查结果：类型检查、ESLint 均通过，两个测试文件 16 个测试通过；校验脚本通过（需本机 Python 的 PyMuPDF）。合成服务使用 `storage/local/v07-c-prep/long-zh-report.json` 和 `storage/local/v07-c-accept/site/`，只监听 `127.0.0.1:18339`，GET 模拟身份、检查、快照与授权，不接数据库。访问 `http://vision-c-synthetic.localhost:18339/runs/run-a/history/revision-1/report`，选择检查 2 并打开预览，可按上述步骤复验。不要与真实服务、浏览器会话或用户数据混用。服务、夹具、构建及导出位于本地忽略目录，当前保留但不随 Git 提交。

候选内容 SHA-256：`Report.tsx` `9662919ffbdb50d984ef5df0d0f90ca829f4b4feec059a51e99bf7ad677f236c`；`Report.test.tsx` `98302041cc7d582a26d3261cb0d797b8b977f56c4d344290c6421f3488e391de`；`Help.tsx` `ffc9e8109694a1fbeb83f81810021ad347a981d2604b002b9be0baf75ab1a5e2`；`print.css` `f54ec66e157c75c157f9e87167da74a0a7f0286ff78fd25e3a7fdf53238c4cf8`。构建 JS `e6508eec3c2bb936f84f2c4d11a9e0e85ffd9041b9a9b74ab9e5a15cab1aaf90`，CSS `70317355a9fe69a4f2126022e118330320730593f525d0773e606fcebfbf6a63`；夹具 `81a69a20b977ccfd06ea682f205563667903fa216799e61b73770948f0f0ea94`。
