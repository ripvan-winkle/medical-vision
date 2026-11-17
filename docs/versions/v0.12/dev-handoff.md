# v0.12 Dev 离线交付与待复核记录

候选 `/private/tmp/medical-vision-v12-candidate`，分支 `codex/v0.12-knowledge-followups`，基线 `d7229c6c2048874ea56184769fc6e73cb6eadb62`。本次只使用合成站和本地确定性规则；自由问题、历史及正文没有发送到外部模型，未运行真实 CV。没有改主目录生产包、旧版本或 Check 报告，没有提交或推送。候选 `apps/web/node_modules` 为本地依赖符号链接，不应提交。

## 实现

- 知识及混合追问使用 Vision 已核实的五项资料，本地图像证据 E 和通用知识 K 分开引用；诊断、治疗、侧别等问题保留明确边界。K2/K4 使用 v0.10 已核实的较完整独立语料版次；K2 只说明该材料支持的测量影响并明确它不能单独定义心影增大，K5 只表述良恶性可能。K 来源摘录、出处、定位、版次、许可及语料散列与回答一并存入原有答案 JSON；打开原文从当前轮次的授权快照读取，不依赖当前语料是否变化。
- 解释、待核对、人工复核使用同一个常驻追问组件与正文选择；提交后切换到追问会话。输入在页签切换保留，换账号/Run/正文身份不复用旧输入。保留 v0.11 请求幂等、等待、失败重试、删除和过期处理。
- 原文抽屉使用单独 `followups-source-drawer` 范围禁止容器位移动画，避免内容刚出现时关闭按钮仍在移动；旧请求在关闭或切换身份/引用时取消。DOM 回归验证立即关闭、切换与迟到响应，以及正文身份切换时迟到提交不会污染新输入；真实可信点击由 Lead 独立复验。
- 无新数据库迁移；旧 v0.11 格式的 `answer` JSON 继续可读。合成站 A 账号第一张图的机器稿预置 `legacy-v11-frozen` 结构回答；离线测试也插入无 `knowledge_refs` 的冻结旧结构后用新代码读取及承接，不把新回答冒充旧版兼容证据。

## 验证及范围

- `scripts/acceptance/v12/run_offline.sh`：临时隔离 PostgreSQL 15591、专用库和随机运行标记、禁外部 HTTP / 合成 CV 替身，**15 项通过**。覆盖五项 K、五项 E（E3 缺值）、混合和缺知识、三类资料失败、本地边界、K 精确片段与冻结快照、读取故障恢复、两号两图及版本范围、去重/失败/重试/删除、会话撤销、冻结旧结构兼容和追问前后同一固定报告 JSON 不变。
- 普通后端全量 `PYTHONPATH=apps/api/src .../python -m pytest apps/api/tests -q`：**144 通过、137 跳过**；跳过项主要需各自隔离数据库或条件配置，不能视为通过。独立 15591 测试结果单独如上。均有 Starlette/httpx 弃用提示。
- `apps/web`：`npm run lint`、`npm run typecheck`、`npm test`（20 文件、225 测试）、`npm run build` 均通过；构建提示现有大于 500 kB chunk。报告权限测试曾在图片仍加载时提前点击禁用按钮而超时，现等待按钮可用后再点击；定向和全量回归通过，权限断言未放宽。定向 DOM 测试包含三处共享组件的输入保留、切页签发送、引用重查、立即关闭和切换引用后旧响应迟到。
- Dev 在旧后台版本上实际浏览：解释入口选正式 v1，发送 E1/K1 并打开 K1 原文；待核对入口输入 E3/K3，切解释再返回保留输入，发送后缺分数及 E3/K3 均可见。原合成站同源由 Lead 接手后，Dev 停止其账号、浏览器和故障操作。**这些浏览器结果发生在最终后端内容更新和原文抽屉 CSS 修改之前，只作历史观察，不作为最终页面验收。**
- 最终后台按 Lead 指示重启为 18264 进程 90811，保留 15592 原合成库、账号和会话；`/api/ready` 返回 `ready`。Lead 发现热更新曾提供旧模块后，Dev 已重启 15264 Vite，并确认 `/src/Followups.tsx` 实际包含 `followups-source-drawer`；之前的关闭结果不代表最终版本。Lead 负责最终后台版本的三入口、可信关闭、窄屏及语义独立验收；Dev 未再操作其浏览器。材料逐句支持、全部 12 格、账号/Run/正文切换时定向迟到提交、真实设备/辅助技术、真实临床数据均未由本次 Dev 全部验收，不应以离线测试替代。

## 运行与故障复现

现有站点：前端 `http://127.0.0.1:15264`，API `http://127.0.0.1:18264`，仅合成 PostgreSQL 容器 `medicalvision-v12-station-pg` / `127.0.0.1:15592/vision_app`；两张不同合成图、两个账号、三个 Run，账号 A 首图有正式 v1/v2 和冻结旧版问答。私有测试账号在 `storage/v12-station/accounts.json`（0600），勿放入报告。站点用 `--no-access-log`，并禁止外部同步 HTTP 与真实 CV。准备脚本只创建空环境，遇已有目录或容器直接拒绝覆盖：

```sh
scripts/acceptance/v12/prepare_station.sh  # 仅新环境执行，现有站点不要重跑
scripts/acceptance/v12/start_station.sh
cd apps/web && ./node_modules/.bin/vite --config vite.v12-station.config.ts
```

站点 `storage/v12-station/fault.json` 可用 `mode` 取 `normal`、`delay`、`failure`、`no_match`、`read_failed`、`content_missing`、`snapshot_failure`；故障注入仅合成站。Lead 现负责该站，不并发修改故障文件。无需用户提供真实凭据。

## 代码 SHA-256

```text
28d39f2662ed9022970df4050e37b53ad8e1e0bd86746a9a81b7679a3531cf17  apps/api/src/medical_vision_api/followup_knowledge.py
677086d51dae705757ed6302485cd14f2f7ab9a2695f8c7b06a2d8d2fda80920  apps/api/src/medical_vision_api/followups.py
7fc248724a671ad0dc98ade1e5e9e24053b9b745fe90df7f20fdc9d74274d025  apps/api/tests/test_followups_v12.py
b751599c1cc43206ea7dcafe1e914938da9b705eddd9a02582ce94a2da888584  apps/web/src/Followups.tsx
11190b07db647bf9a8a8eb03a8cc5ab0d2f616f7c41033ddf97ab8fb64e2509c  apps/web/src/Followups.test.tsx
388e1072c1c94b097029fcb3c2ad52ff7a54b087c3e4db0df35df7c2ebf79dc6  apps/web/src/Report.test.tsx
5dabad768753e9d918e2f5f6fecc6c6d7d99ee5f7b23a22e68bd85a2c6b0cbef  apps/web/src/followups.css
545636c255ce067495733b76c6ec54dda435c9d27682ab8a27958a52ba861178  apps/web/src/Research.tsx
7247ba27cfaeebf973fee06de0e8e1465bb10d7b1177b72521f5728c47605692  scripts/acceptance/v12/serve_station.py
```
