# v0.5 B：本地人工复核 Dev 自检

2026-11-15 · 仅本地内存交互，待 Lead 独立复验和 Owner 视觉确认；不构成 C 的持久化或版本验收。本轮使用合成图、合成 CV/解释、专属隔离 PostgreSQL；没有读取真实材料、Qwen 配置或发出外部请求。没有新增迁移、后端写入口、权限或安全配置，也没有修改 PRD、Lead 计划或在途文档。

## 本包行为

- 本人已完成的 Run，且五项机器原稿均与同 Run 的 Evidence 唯一对应、标签/原值一致时显示“开始人工复核”；失败、未完成、缺项或引用异常时不开放入口。沿用服务端原有逐对象身份授权，不新增跨账号能力。
- 结果页和复核入口均说明模型分数未经校准：0.8 不是 80% 患病概率或判断把握，不表示严重程度，低分不能排除疾病。复核卡片显示原始分数而非只显示四位小数，缺失仍为“缺失”；原 Evidence、模型与预处理来源、机器原稿及原 Check 保持只读。未修改 API、机器稿、原始值或 Check。
- 五项各有“未复核、认可、存疑、不同意”，逐项人工解释、理由及总体备注；存疑/不同意缺理由显示未完成并可按按钮聚焦第一个缺失理由。切换意见时已输入理由保留，理由非必填时不清空。原机器稿的工程检查明确不适用于人工稿。
- 复核组件内 `useState` 为可替换的本地状态，属于当前用户的当前 Run 页面生命周期；现有 SessionGate 按账号重建 Shell，Run 页面按 Run ID 重建。明确提示**仅在本页面内存、尚未同步；刷新、离开页面或切换账号会丢失**。没有将正文写入 localStorage/sessionStorage，也没有发送草稿写请求。当前没有保存、刷新恢复、双标签冲突或过期重登恢复能力；这些是 C 的待授权范围。

## 自动检查

- 前端 `npm run lint`、`npm run typecheck`、`npm test`、`npm run build`：**52 tests passed**，构建保留既有大包提示。
- [Review.test.tsx](../../../apps/web/src/Review.test.tsx) 覆盖五项四态/未完成、空理由错误焦点、理由切换保留、人工解释编辑、备注、原稿/Evidence 不变、原始缺失、错误原稿和失败 Run 不开放、切换 Run 清除本地输入、不发送草稿请求/写浏览器存储。长文本另由下述浏览器操作验证。身份切换沿用现有 Shell 和 SessionGate 边界；本包没有单独做双真实账号浏览器切换，不能代替 C 的同号恢复与异号隔离验收。
- 全部后端隔离 PG 测试 **74 passed**；Ruff、mypy 和 CPU worker 合成测试通过。TestClient/httpx 弃用、PyTorch 无 NumPy、Vite 大包警告仍存在。

## Ego Lite 合成验证

独立 PG `127.0.0.1:15435`、API `18185`、Vite `15176`；仅本次测试代理改写 Origin 为本地可信值。复核入口通过 Enter 打开；桌面 1440×900、窄屏 390×900 均用键盘选择“存疑”、Enter 定位缺失理由，焦点落到 E1 理由字段，无整页横向溢出。窄屏经 Tab、Shift+Tab、Enter 定位到当前 Run 的 E1 Evidence；切换“认可”再切回“存疑”后理由仍在。输入 345 字符合成人工解释可编辑；机器原稿与原 Evidence 保持只读，缺失项保留。失败合成 Run 不显示复核入口；离开后返回及刷新后，本地理由/意见/人工改动恢复初始状态，符合页面未同步提示。

- [桌面未完成理由](review-error-1440.png) · [桌面合成长文](review-long-1440.png) · [桌面未同步提示](review-summary-1440.png)
- [390px 未完成理由](review-error-390.png) · [390px 合成长文](review-long-390.png) · [390px 未同步提示](review-summary-390.png)

截图均为合成内容和随机测试账号。首次调整错误文案后发现开发服务仍提供旧模块，已重启专属 Vite、核对其实际提供新文案，再对最终代码重做上述截图。浏览器视口模拟不等于真机或读屏器验收。页面文案已走查；**没有进行真实试用者理解测试**，不能称用户已理解 0.8 的含义，也不能由此声称临床校准。

## 复验入口

[local_review_fixture.py](../../../scripts/probes/v05/local_review_fixture.py) 只接受 `127.0.0.1:15435/vision_app`，在指定空临时目录产生随机测试账号、合成图片和成功/失败 Run；不接真实模型或外部服务。先由操作者新建专属隔离 PostgreSQL/卷、设置随机凭据并对**该空隔离库**执行已有迁移，再运行（连接变量仅在本地设置，不打印或提交凭据）：

```sh
export PYTHONPATH="$PWD/apps/api/src"
# VISION_V03_INTEGRATION_URL 指向新建的隔离 15435/vision_app。
mkdir -m 700 /private/tmp/vision-v05-b-fixture
storage/envs/api/bin/python scripts/probes/v05/local_review_fixture.py --work /private/tmp/vision-v05-b-fixture
```

脚本把本次随机账号和 Run ID 写入该私有目录的 `browser.json`（0600），私有图片在其 `images/`。启动独立 API 时把 `VISION_DATABASE_URL` 指向同一隔离库，设置 `VISION_LOCAL_HTTP=1`、`VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173`、`VISION_SAMPLE_MANIFEST=''`、`VISION_IMAGE_ROOT` 为该目录的绝对 `images/` 路径，并把 `browser.json` 的 `digest` 设置给 `VISION_V03_TEST_IMAGE_HASHES`；使用另一未占用的 API 端口。启动前端时使用隔离代理，测试 Origin 须与本地可信值一致。登录 `browser.json` 中的临时账号并打开 `/runs/<run>`；失败用 `/runs/<failure>`。不得提交或共享临时账号密码；验证结束删除专属服务、数据库容器/卷和临时目录。

保留 v0.4 的真实运行、重试、刷新及 Evidence 定位回归；截图之外的完整键盘路径、真实用户理解、实际持久、冲突及会话恢复仍待后续独立验证。B 交 Lead，不自动进入 C。

## Lead 独立复验

另建 PostgreSQL 15440 和两个完成的合成 Run，使用 localhost 专属前端以避开并行测试的同主机 Cookie。Ego Lite 在 1440px/390px 验证五项四态、存疑缺理由错误及键盘定位，填理由后错误消除，人工解释与总体备注保留，原稿未被改动。两种视口从复核卡按 Enter 定位 E1 Evidence，无水平溢出。页面说明分数语义、尚未同步及旧工程检查不适用于人工稿；切换 Run 或完整重载后本地编辑清空，浏览器存储未出现测试正文。先前几次输入发生在会话遮罩期间，待遮罩消失和可信焦点后复验通过。

独立前端 52 项及 lint、类型检查、构建通过。最终仅补充原始分数显示，Dev 重新跑同套并更新截图。B 本地交互通过，C 的持久化与用户理解试验尚待完成。Lead 测试环境已清理。
