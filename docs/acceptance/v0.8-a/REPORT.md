# v0.8 A · 候选基线与隔离启动自测

2026-11-16。Dev 自测交付 Lead 独立验收，不代表 v0.8 或真实模型完整验收。采用 EXP-004、EXP-006 和 EXP-010：绑定源码、构建、配置及专属数据库，记录失败、安全边界和可执行复现。

## 候选与配置

- HEAD `b5d7719848264bb68b3e07b5e83346669d7903a1`；`git diff ccbf5bd -- apps/api apps/web` 为空，即业务源码等同 `ccbf5bd`。仓库已有其他文档改动，保留不覆盖。本包新增的代理和探针仅属本地隔离辅助，不改变业务代码。
- macOS arm64，Docker 29.5.3；Node 22.23.0、npm 10.9.8；独立 Conda Python 3.12.14。后端 `requirements.lock` SHA-256 `15c424b49e4e228e86c30f3202cf5fd37c4bb7474a7b2b7d79f645d60b735baa`；Conda 锁 `d35a3e0d4dbced44837f001f5a5851cf8353d85e990fae4a90980bb99a6c33dd`；前端锁 `ca4f1a4a07933385fd4ce9a182c2da2bb40633b253b3abe30f6f97a131bf1d9b`。
- 从前端锁离线 `npm ci` 全新装配 239 个包并构建，JS `index-JKkmENBM.js` SHA-256 `e6508eec3c2bb936f84f2c4d11a9e0e85ffd9041b9a9b74ab9e5a15cab1aaf90`，CSS `index-PcdJ9UuN.css` `e7902256ccb3a7484b0b136007ea56752b6a577650e9e5cd345ec143a393791c`；运行时从 15148 HTTP 获取字节的散列一致。
- Conda 离线创建专属环境成功（无法写用户 `.conda/environments.txt` 的警告不影响该路径运行）。`pip install --no-index` 因 `annotated-doc==0.0.6` 无可用离线分发包失败；首次直接复制 site-packages 时，Conda 共用硬链接导致 `cp` 报 identical 并返回非零。之后运行 `copy-local-deps.py` 只复制缺项，实际 35 条锁定版本匹配、`pip check` 通过。**这是基于现有本地环境的装配，不是从零独立离线安装成功；原 pip 缓存和来源工件完备性待复验。**
- PostgreSQL 镜像 `postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d`，实例 PostgreSQL 17.12；容器 `medicalvision-v08-a-pg`，独立卷 `medicalvision-v08-a-pg-data`，只绑 `127.0.0.1:15448`。新空库经项目 `manage migrate` 输出 `Migrations applied`，`vision_schema_version` 为 1–6，public 共 20 表。历史开发库 15432、证据库 15437 未迁移。
- API 实际使用本包独立 Python 和当前 `apps/api/src`，端口 18248；仅本包 images 和合成图散列生效，外部解释服务未配置。Web 是本包拷贝和锁文件编译的静态产物，端口 15148。API 为安全设计要求本地来源严格等于 `http://127.0.0.1:15173`；本包 `proxy.mjs` 仅绑定 127.0.0.1、校验 Host 与隔离 Origin 后映射请求来源，转发本包 API。此映射是**测试专用模拟**，不等同验证生产跨源/CSRF 配置，也不适合生产或公网。最终 `VISION_SAMPLE_MANIFEST` 明确置空，避免自动加载真实样例；`GET /api/samples` 返回五个不可用占位。

## 实际执行

[README](README.md) 列出分终端命令、首次初始化、健康检查及停止方法；脚本只操作本包目标。空库完成迁移后，使用项目 `bootstrap-admin` 创建新的随机专用 admin；凭据仅保留本包权限受限文件。启动 API 和代理，两个 `/api/ready` 均返回 `{"status":"ready"}`；无数据库配置调用 `create_app()` 退出码 1，报 `VISION_DATABASE_URL is required`；隔离代理对错误 Origin 返回 403。

实际通过本包 Web 代理及真实 API 执行：专用账号登录 200、`auth/me` 200、样例占位 200、生成的 64×48 合成 PNG 上传和确认 200、显式启动 Run 200、查询完成 `succeeded`、Evidence `is_synthetic=true`、五个阶段完成；退出 200，之后 `auth/me` 为 401。合成图 SHA-256 `7315105276330f5a94922210376e9afbf45fc9aaf28770e62671425c65db9663`。CPU 模型和解释阶段均为代码内替身，未请求 Qwen 或加载真实模型。最终配置下重新完整运行上述链路通过。

Ego Lite 新空间使用本包专用凭据在 15148 登录，打开 `/records` 后看到通过 API 建立的合成记录为「已完成」；未借用 Chrome 会话。浏览器检查时首次环境把清单设为不存在文件，导致样例接口 503；定位后改为空配置，最终配置经实际 API 复验返回 200 / 五个不可用占位，浏览器未在这一配置下重新手动检查样例。没有声称浏览器里完成整个上传或推理链。

`apps/api` 的 `pytest -q`：66 passed、85 skipped、1 个 Starlette/httpx 弃用警告；跳过项未作为通过项。前端 `npm run typecheck`、`npm run lint` 通过。首次/最终环境服务退出后，专用容器状态 `exited`，`lsof` 未发现 15448、18248、15148 监听；独立卷及目录保留，未删除用户数据。服务在最终状态均已停止。

## 资源盘点（仅只读，未用于本包推理）

- 真实样例由项目 [样例登记](../../versions/v0.2-samples.md) 记为 NIH Clinical Center 研究样例。`data/samples/approved/manifest.json` 在本机存在，SHA-256 `33e85dc9f56827a6aa373c44330d413ce1c642eca2971cb31d2b095fa6ba0e25`；五个文件存在、散列分别与该清单一致（按 1–5：`b33dee926ed7fddce24ff8c215cf12c33da9e771687b0186d0fe23de14daf0d3`、`40932670ab3d863494fe3d8af4185f84e94da885c879344fcfa60d3addc3a9d8`、`fee4bb29c177aa9315b0a8cc39a8204d2a1fab10ee62cac8f86dcdb2fa2b4c5d`、`2592a89ed56fa2e3fc5896eb8ee4fa664426d6933e1e0e9f340213eee8a9abc9`、`2781da704e020157ffd590080fce49e695664c08777e84b747fff4adc54ff88d`）。仅检查文件散列，没有读取像素或将真实样例提供给 A 站。
- CV 研究候选为 v0.15 `five_label_cnn_v2`，来源及使用限制见 [项目准备记录](../../architecture/current-preparation.md#训练资产候选素材与准入2026-11-13只读核查)。已只读验证本机 manifest `977fd45c190a68b62e5d8cdb3c8772096df2cca87910f8e83916327cba551ebd`、权重 `5784895c0c5f4bb15e73929e6b45d75ba0a48ceca5c106624c7babdcff1acfe4` 与登记一致；未反序列化或推理，当前运行条件和用途授权未由 A 重新验证。
- 解释服务历史配置文件存在，但未读取内容或加载；外部模型 ID、服务可用性未在本包重新核对。生产适配器 `explainer.py` SHA-256 `604bdf68347d5a9660164b9231a14e86003b14ac4a8a3b614326da805e5cefd5`；A 实际使用 `research.py` 内的 `synthetic-explainer-v1` / `synthetic-v1` 替身，源文件 SHA-256 `7dfc1fc66550e706a3763b5d0fde21dc972dfa9dbaf87257207a135b71e863f2`。不以替身结果推断外部服务或医学效果。

## Dev 自测剩余边界

干净机器从零 pip 安装、无代理真实本地来源路径、最终清单配置下浏览器完整主链、独立 QA 及 B 包全矩阵均未验证；真实模型、真实样例推理、Qwen、发布和权限扩展不在本包。未暂存、提交、推送或进入 B。

## Lead 独立复核（2026-11-16）

**A 技术验收通过，覆盖 macOS arm64 本机隔离装配和合成启动主链。** 应用、部署和项目脚本与 `b5d7719` 无差异。锁文件及构建散列与 Dev 记录一致。采用 EXP-004/006/010 核对实际运行候选、干净前缀装配、失败恢复和隔离 PostgreSQL。

- **首装缺口已补验。** 从显式 Conda 锁在独立新前缀安装 Python 3.12.14，通过官方 PyPI 取得 `requirements.lock` 对应 35 项 wheel，再用 `--no-index --find-links` 在该前缀安装。从新路径导入关键包，35 项版本逐条与锁一致，`pip check` 通过。安装过程未复制现有 Python 环境。Conda/npm 使用缓存工件，未模拟另一台彻底无缓存的机器。 [更新后的启动命令](README.md#首次装配仅空环境执行一次)
- 从 `b5d7719` 拷出前端源码，在另一空目录用锁文件执行离线 `npm ci` 和构建。产出的 JS/CSS 与 Dev 服务产物逐字节一致。业务源码无改动。构建有既有分块大小提示。
- 重启 Dev 留存的专用合成 PostgreSQL 17.12，核对结构版本 1–6。本轮未重做空库迁移。从新 Python 前缀独立启动 API 18248，再启动 Web 15148。两个 `/api/ready` 都返回 200，隔离代理拒绝错误 Origin（403），不配数据库时启动失败并明确报缺配置。
- 用实际 Web 代理及 API 重新登录 A 专用合成账号。空样例配置返回五个不可用占位，实际上传合成 PNG、确认、启动 Run、退出均通过。数据库只读验证 `prepare`、`cv`、`evidence`、`explanation`、`check` 五阶段均为 `succeeded`，退出后身份接口返回 401。后端自动化复跑为 66 通过、85 跳过，跳过项不计验收覆盖。
- API、Web 和专用 PostgreSQL 已停止，三个端口已释放。独立环境和专用卷保留。未操作开发库 15432、证据库 15437 或现有浏览器会话。未调用真实模型、读取真实影像或访问 Qwen。

该证据覆盖隔离配置和实际 API 合成主链。浏览器登录与记录查看沿用 Dev 的 Ego Lite 证据，最终空样例配置下的完整浏览器主链留在 G2。此处测试代理的来源映射及本机端口适用范围不延伸到生产安全。wheel 散列、状态输出与只读表证据留在 `storage/local/v08-a-lead/`。A 自测与独立复核均已记录，B 尚未开工，未提交或推送。
