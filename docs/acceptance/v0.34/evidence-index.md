# v0.34 隔离复验证据

工作目录为项目根目录。证据路径相对于 `storage/v34-acceptance/dev/`。

| 文件 | 证据 |
| --- | --- |
| `samples-final.json` | 五张批准样例，在最终构建通过工作台发起。记录模型、Run、五个完整原始分数、API 与界面入选项、三个 Tab。 |
| `sample1-result-{1440,820,390}.png` | 样例 1 结果及默认项的三个视口。 |
| `receipt-browser.json`、`receipt-*.png` | 为隔离 Run 临时注入有明确位置的冲突，证明三种宽度下句旁差异、展开来源原分、关闭后焦点恢复。 |
| `review-partial.png` | 样例 2 部分复核与只读初始解释。 |
| `draft-switch-browser.json`、`keep-draft-prompt.png`、`save-before-history.png` | 取消历史切换后保留输入，再保存并切入正式版本历史。 |
| `old-report-browser.json`、`old-report.png` | 显式选择旧版 Check 的预览及两版快照绑定。 |
| `frontend-tests.log`、`frontend-build.log`、`backend-tests.log`、`evidence-sha256.txt` | 自动化记录与证据散列。 |

确认、进度、结果和复核使用产品普通入口。专用数据库使用 15663，开发联调用 API 18376、Web 15376，冻结构建用 API 18377、Web 15377，均仅绑定回环地址。Chromium 使用专用 Ego Lite 空间 296。外部 HTTP 在测试 API 进程中被禁用。冲突夹具通过专用数据库替换其中一个样例 Run 的解释与运行级核对，取证后恢复原状态。边界选项使用自动化输入，不改样例图及模型分数。
