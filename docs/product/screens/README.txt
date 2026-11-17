逐屏截图（1440×900，Chromium 实际渲染，由 ui/prototype-react/scripts/shoot.mjs 生成）
按 docs/product/mvp-ui-doc-alignment-actions-v3.md 的 A01–A12 逐条对齐（只改状态/文案/信息层级，不新增功能与菜单）。
编号 N/G 的说明保留自上一轮，仅作文件用途索引。

一、登录与账户（G01）
01-login.png                登录：共用 Medical-LLM 账户，标注「登录后返回 影像工作台」
01b-login-loading.png       登录中：正在登录 Medical-Imaging / 校验 Medical-LLM 会话
01c-login-error.png         登录失败：认证服务不可用，原研究位置保留，可重试
01d-login-expired.png       会话已过期：失效期间不能保存、草稿留在本机、同账户重新认证后回到原位置再处理
01e-account-menu.png        账户菜单：账户信息 / 用户设置 / 切换应用 / 退出
01f-account-settings.png    统一设置：标注「原型未接入」，说明跳转→返回当前页面与联合退出，不作为功能验收

二、工作台与确认（G02/G03）
02-workspace.png            影像工作台：上传区、五张合成体模、最近研究
02b-sample-source.png       样例来源：内置示例 · 程序合成体模，非真实病例、无患者数据、SHA-256
02c-sample-zoom.png         样例放大：只读预览，不进入分析
03-confirm.png              确认研究影像：来源、范围、模型、校准声明、演示开关
03b-confirm-checked.png     确认页：勾选「用于研究的正位胸片」后可开始
03c-confirm-payload.png     展开「解释服务会接收哪些内容」：五项输出与状态、区域、影像身份、模型版本；默认不发送原图像

三、分析过程（G03）
04-analyzing.png            分析中：视觉阶段页头为「等待解释」（解释请求未开始），导出/重新分析已禁用
04b-partial-vision-ready.png 视觉就绪、解释生成中：正文「解释生成中」，检查未完成故无问题徽标，保存禁用

四、结果与依据（G04）
05-result.png               结果页：分析已结束 · 5/5 项可用；默认只显示选中项区域
05b-overlay-all.png         叠加「全部区域」：图例 + 非当前发现标注
05c-overlay-selected.png    叠加「仅当前发现」：选中项无区域时不画框
05d-evaluation.png          「来源正确 / 解释忠实 / 医学评价」三项分开显示，不合并为「总体通过」
05e-tooltip.png             工具提示：全屏/复位/适应与滚动末端按钮的含义
06-evidence.png             依据抽屉：原始输出、区域类型、侧别、模型版本（坐标在来源详情）
06b-knowledge-drawer.png    知识抽屉：通用知识 + 「本张影像的模型依据」分区，默认只讲区域类型
06c-evidence-source.png     展开来源详情：影像身份、完整 SHA-256、来源、处理、原始坐标、运行、快照时间
06d-knowledge-empty.png     知识无结果：不给出带来源的结论，可重试，「加入研究摘要」禁用并说明原因
06e-knowledge-failed.png    知识服务失败：说明问题已保留、可重试，「加入研究摘要」禁用，错误信息不会进入摘要

五、待核对与定位联动（N07/N08/G04）
07-checks.png               待核对：检查状态 + 两类事项（证据缺口 + 核对动作），低值不得读作阴性
07b-checks-located.png      定位联动：切到解释并高亮该句，句下就地展示依据（原始输出/区域类型/侧别/快照），坐标收进来源详情

六、人工复核（N01/N03/N08/G05）
08-review.png               人工复核：复核对象说明 + 表头 + 五项逐条意见
08g-review-reason-error.png 选「存疑」未填原因：红字提示不能保存该版本
08b-review-doubt.png        已填原因：说明输出与侧别缺失，需人工阅片确认
08d-interp-editing.png      逐句编辑：首次改动即全站转「草稿 · 基于机器原稿」，旧问题徽标清除，不等结束编辑
08e-interp-edited.png       草稿态：页头/解释区/提问框统一为「草稿 · 基于机器原稿」，状态条「有未保存修改」
08f-checks-stale.png        正文修改后旧检查结果不再适用，限制说明同步改为「检查未完成不能视为已核对」
08c-compare.png             解释对照：机器原稿 / 当前修改两栏，改动句逐句高亮
08h-leave-unsaved.png       未保存离开：正文草稿/复核修改三选一（留在这里 / 不保存离开 / 保存并离开）

七、追问与会话身份（N02/G09）
09-chat-empty.png           追问空态：按当前正文身份说明，建议问题不含固定数值
09b-chat-round1.png         第一轮追问：只引用本次运行证据，无侧别即说明无法确定
09c-chat-knowledge.png      第二轮追问：概念型问题走知识库，附引用标签
09d-chat-summary.png        选入摘要后：该回答就地变「已加入研究摘要 · 撤销」，计数同步增加
09h-summary-list.png        摘要清单：类型/标题/摘要/来源，可逐条移除，不重复加入
09e-persistent-ask.png      常驻提问框：在人工复核标签下同样可以提问
09f-persistent-answer.png   发送后自动切到追问并给出回答
09g-chat-others.png         切回机器原稿：会话空态，其他正文身份的消息分区提示
09i-chat-others-expanded.png 展开「其他版本的对话」：只作回看，不计入当前上下文
09j-chat-pending.png        等待回答：已发送、回答未到，显示「正在根据本次证据生成回答…」
09k-chat-send-failed.png    发送失败：问题保留、不计入上下文，可重试或删除
09l-chat-retry-ok.png       重试成功：失败提示消失，成为一轮正常对话

八、保存与检查状态（N03）
10-save-checking.png        保存后：版本 2 已保存 · 检查中，页头转人工版本 2，会话分区提示
10b-save-saved.png          检查完成：版本 2 已保存 · 检查完成（有 N 项待核对），保存时间可查

九、导出（G10）
11-export.png               导出：影像预览 + 锁定追溯信息 + 内容预览 + 打印/另存 PDF + 下载 JSON
11d-export-scrolled.png     导出末端：每条选中回答带自己的引用；「本次不导出」只改本次选择
11e-export-draft.png        草稿态导出：提示导出的是已保存版本，草稿内容不会进入导出
11j-export-print.png        打印页视图：一页纸的影像预览/追溯/五项表/解释/复核/所选问答引用/限制
11k-export-json.png         JSON 预览：完整 SHA-256（非省略）、精确原值、Evidence 快照、运行与版本关联
11l-export-failed.png       导出失败：说明成果未受影响，可重试或改用打印

十、历史、重新分析与运行 B（G08/G09）
11b-history-menu.png        历史菜单：按「运行」「版本」分组
11c-history-banner.png      历史回看：正文取该版本快照、只读，不重新调用模型
11f-rerun-modal.png         重新分析：有草稿时主按钮为「放弃修改并新增运行」，取消即返回保存
11g-run-b-analyzing.png     运行 B 分析中：提示只写「已新增运行 B，原运行与成果保留」，页头为「等待解释」
11h-run-b-result.png        运行 B 结果：独立解释、独立证据快照
11i-history-two-runs.png    历史含运行 A / 运行 B 与各自版本

十一、影像记录（N04/G11）
12-records.png              影像记录：同一故事保存后显示 v2/复核状态；无正文的失败记录版本与复核显示「—」
12c-records-filter.png      筛选：分析状态 / 复核状态 / 来源 / 排序 / 时间
12d-records-empty.png       无匹配：说明筛选条件与清空方式
12e-rename.png              重命名：只改显示名称，不影响身份与已有运行
12f-rename-error.png        重命名为空：红字「名称不能为空」
12a-records-after-archive.png 归档一条记录后
12b-records-archived.png    查看已归档：编号不重复，可恢复
12g-records-restored.png    恢复成功：提示已恢复到未归档记录（共 N 条）
12h-records-unarchived.png  返回未归档记录：计数与列表一致
12i-records-load-failed.png 加载失败：不冒充「没有记录」，筛选条保留，可重试

十二、知识库与指南（G12）
13-knowledge.png            知识库：概念、回答、引用，与影像结论分开
13b-knowledge-history.png   知识历史与引用详情：出版方/年份/定位为占位说明
14-guide.png                使用指南：一次研究的完整路径与能力边界
14b-guide-lower.png         指南下半部：五项评价表（全部未独立评价）+ 常见问题 + 数据处理与范围

十三、上传异常与异常场景（G02）
15-upload-error.png         上传异常：格式不支持，说明原因与替代做法
15b-upload-confirm.png      上传确认：个人上传（仅本人可见）、范围与模型、演示开关
16-missing.png              单项缺失：4/5 项可用；缺项原因写「视觉服务未返回该项输出」，医学评价单独一行
17-interp-failed.png        解释未生成：不假设存在机器原稿，视觉结果与依据保留，可重试
18-check-failed.png         检查失败：解释已保留，检查失败不影响复核与保存
19-vision-failed.png        视觉分析失败：无解释、无机器原稿，阶段停在视觉分析
19b-vision-failed-detail.png 同一页面展开技术详情：阶段与错误码
