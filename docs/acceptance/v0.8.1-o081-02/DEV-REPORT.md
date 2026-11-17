# O081-02 确认前研究模型信息：Dev 交接

状态：Dev 自测完成，待 Lead 独立复验；未提交或推送。基线应用 `2ca420f`、HEAD `7ecf6e2`。本包未修改 Owner 的 PRD、TASKS、审批或全局审核材料。

## 改动

本人暂存输入详情 `research_settings` 增加 `cv_status`（`missing`、`invalid`、`candidate`）及固定候选的 `cv_model_version`、`cv_preprocessing_version`。已有 `cv_configured` 保留原先“绝对路径对应文件存在”的布尔语义，不能作为权重验证结果。旧接口缺少新字段时确认页显示无法确认，不猜测版本。

服务端和 CV adapter 共用固定标识；测试静态比对独立 worker 的固定输出和 manifest 摘要。检查配置路径文件元数据、解释器可执行性及固定 manifest 的有界摘要；允许可执行解释器符号链接。manifest 与权重同路径或硬链接时先检查 inode 再打开 manifest，打开后再次比对。未打开或读取权重；`candidate` 只表示配置可识别，不表示权重已校验、模型已执行或可以成功执行。页面在确认之前展示计划版本、预处理与权重未验证提示；缺失和无效分别说明。

既有解释模型名称字段保留原有语义；解释配置误填路径、URL 或密钥造成回显属于独立配置风险，交 Owner 判断，不纳入本次 CV 修复。新增的 CV 字段只返回固定白名单标识或空值。

## 验证结果

- [API 九格](api-matrix.json)：候选、无效、缺失三种配置 × 合成样例、PNG、JPEG；分别经过真实隔离 API 的暂存、详情、图片预览及确认建记录。各状态和固定标识符合预期，响应不回显配置路径或哨兵内容；不发启动请求。确认前后隔离库 Run 数均为 0。
- [浏览器十八格](browser-matrix.json)：同三种配置 × 三种预先经 API 暂存的输入 × 1440×900／390×844。确认页读取真实隔离 API；固定候选、权重未验证、缺失和无效文案按状态出现，均在确认前可见；两个视口信息区和全页横向均无溢出，确认按钮未勾选时禁用。逐项截图以 `{candidate|invalid|missing}-{sample|png|jpeg}-{1440|390}.png` 命名；示例：[候选窄屏](candidate-sample-390.png)、[候选桌面](candidate-sample-1440.png)、[无效窄屏](invalid-png-390.png)、[缺失窄屏](missing-jpeg-390.png)。这轮通过 API 构造输入并直接打开确认页，没有声称在浏览器逐项点击上传或最终确认。截图所用后端曾短暂加过解释模型名称过滤，随后按 Lead 指示撤回；截图环境未配置解释服务，故该差异不影响截图中的接口响应，前端构建未变化。
- [最终守卫和权限结果](final-guards.json)：三个服务的 Python 权重打开守卫、子进程守卫、CV 入口守卫和 Run POST 审计均为 0；数据库 Run 数为 0；匿名详情 401、异号 404。守卫适用范围是本次隔离 fixture 中被包装的 Python 打开/子进程/CV 入口，不声称是全系统 syscall 或外网监控。隔离 fixture 使用哨兵可执行文件和哨兵权重，固定 manifest 使用允许读取的已锁定清单；未启动模型，也未读取权重。
- 后端 `pytest -q apps/api/tests`：102 通过、89 跳过；跳过的集成测试不计通过。撤回解释字段过滤后，受影响接口及适配器定向复测 20 项通过；[最终三服务九项状态](final-status.json)与截图环境响应一致。后端 ruff、mypy 通过。前端全量 16 文件、195 项通过，最终格式调整后 Images 定向 13 项、lint、typecheck 通过；build 通过，存在 Vite 常规大 chunk 提示。
- 附加测试涵盖不存在/部分配置、错误摘要、相对路径、不可执行解释器、可执行 venv 符号链接、manifest 与权重同路径/硬链接、响应泄露及旧字段兼容。没有做真实模型全链验证，符合本包授权边界。

## Lead 独立复验入口

站点和数据库保留，三套 API 指向同一个**新建隔离** PostgreSQL `127.0.0.1:15484`：

- 候选：`http://vision-o081-02.localhost:15184`
- 无效：`http://vision-o081-02.localhost:15185`
- 缺失：`http://vision-o081-02.localhost:15186`

合成账号保存在权限受限的 `storage/local/o081-02/users.json`（使用 `a`）；未确认的样例/PNG/JPEG 输入编号在 `storage/local/o081-02/ui-inputs.json`，登录后访问 `/confirm/<编号>`。若暂存已到期，可在该隔离站重新选择合成输入后验证；不要连接 B 站或实际模型。API 端口依次 18284/18285/18286；fixture 和复现脚本均在 `storage/local/o081-02/`。该站仅用于本包合成验证，不代表生产部署或真实模型通过。
