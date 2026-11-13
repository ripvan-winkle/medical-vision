# Medical Vision 当前任务

> v0.0 记录为历史；其中哈希和路径代表当时工件。目录迁移后脚本哈希会变化，以本轮候选为准。

**当前状态（2026-11-13）**：Owner 已签收 v0.1，本地交付基线为 `0bb5842`。保留复验中未稳定确认的 Enter 激活等事项。v0.2 处于规划评审，尚未开工。 [第二次验收](acceptance/v0.1-recheck/REPORT.md) · [v0.1 复盘](versions/v0.1-retrospective.md) · [v0.2 规划](versions/v0.2-plan.md)

## v0.0 独立开发验证

历史范围和边界见 [交付计划第 2 节](mvp-delivery-plan.md#2-v00独立环境与关键风险开发验证)。需求基线为 [PRD v0.7](PRD.md)，复现入口见 [v0.0 探针运行说明](v00-history.md)。

| 任务 | 负责人 | 状态与证据 |
|---|---|---|
| V00-A 环境与版本矩阵 | Lead 定案，Dev 核验 | 专属环境安装、依赖锁定与独立前缀重建已通过，详见下方复验。 |
| V00-B 独立环境与 PostgreSQL | Dev | **本地验证通过**。隔离卷下 TCP 密码认证、读写、重启与停启读回通过；本地两种子角色、密码校验及幂等通过。容器已停。 |
| V00-C 安全加载与单图推理 | Dev，Lead 复核 | **本地验证通过**。固定 v0.15 权重分别对合成体模和指定 NIH 单图完成重复 CPU 推理。公开展示和医学性能未验证。 |
| V00-D 契约与开工判断 | Lead，Dev 核对可测试性 | 已记录[契约和分版本准入](current-preparation.md#v00-d-技术契约与分版本准入)。 |

### 历史过程记录（以下早期结论已被末尾独立验收更新）

Lead 当时复核：**v0.0 本地开发验证完成，待独立验收**。核对了 Dev 交付的运行记录、关键文件散列、本地 Git 状态、忽略规则与已停止的探针容器。GitHub 目标仓库的认证只读查询返回空分支列表。本地 `dev` 尚无提交，未推送。v0.1 尚未启动。

### v0.0 Dev 验证记录（2026-11-13）

- 候选：尚无 Git 提交。`infra/v00/compose.yaml` SHA-256 `5a88a117bdf159238dae545baed5da2d3d4524b46cc14baa15457d9120ded3f8`；`infra/v00/probe.sql` `676d7a6358632f3c19f7cefe3aa3def7511a65dc7ced4a828b2268e11f1dc987`；`scripts/v00/model_probe.py` `bc6c7c9277ec441fc044ce41eb396f0b9aa6112006ade882c8cc06bca7b249d3`。输入 `docs/prototype/assets/phantom-2.png` `55428546044ab6642c71127e5d5a5cbbbc6735109e0b5d16cd3b5ee34566a79b`，仅合成体模。
- `shasum -a 256` 只读核对 v0.15 manifest `977fd45c190a68b62e5d8cdb3c8772096df2cca87910f8e83916327cba551ebd`、权重 `5784895c0c5f4bb15e73929e6b45d75ba0a48ceca5c106624c7babdcff1acfe4` 均匹配现有登记。历史修订 `f41154428dfe7a9298b7c87e6c1c512c01bd3bd6` 的模型结构、预处理与运行时 sigmoid 只读追溯；并未导入旧代码或加载权重。当前旧模型文件散列已与历史修订不同，因此以 manifest 绑定历史修订的结构为准；独立实现仍待严格等价和实际 state_dict 验证。
- `conda create ... python=3.12.14 pip`（完整命令见 [v0.0 探针运行说明](v00-history.md)）解析/下载后执行事务因 `Operation not permitted: /Users/winkle/.conda/environments.txt` 退出 1、回滚；一次真实尝试，已停止，日志在忽略的 `.v00/conda-create.log`。不存在可用 `.v00/env/bin/python`。无实际安装锁、运行版本或兼容性结果。
- `docker manifest inspect postgres:17.12-bookworm` 查询到 linux/arm64/v8；`docker pull --platform linux/arm64 postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d` 成功，`docker image inspect` 返回 linux/arm64、同 digest。未创建容器或卷。`docker compose -f infra/v00/compose.yaml config --quiet` 用非真实文件路径和该 digest 解析通过；不是运行或认证验证。
- `PYTHONPYCACHEPREFIX=/private/tmp/vision-pycache python3 -m py_compile scripts/v00/model_probe.py` 通过。系统 Python 只用于语法及两个无依赖拒绝分支：无 `--license-confirmed` 拒绝；以 `/dev/null` 为 manifest/weights 且标记许可时哈希不符拒绝，均非权重加载测试。无已确认许可时绝不加载真实权重；未运行损坏图片、结构/张量形状不兼容、实际输出形状/值域/稳定性、耗时内存和真实图片。
- 下一步需 Owner 对创建一次性隔离数据库测试凭据与必要环境权限给出明确授权，并确定 v0.15 权重本地合成研究冒烟的权属/许可；解决后依 [v0.0 探针运行说明](v00-history.md) 先固定完整依赖与凭据，再运行各自探针。两项阻塞互不替代，v0.1 是否启动由 Lead 判断。


### Lead 退回复验结果（2026-11-13，覆盖上方旧状态）

- V00-A：`CONDA_REGISTER_ENVS=false`、官方源、工作区缓存及新 `.v00/env-v2` 创建 Python 3.12.14 成功；安装 torch 2.14.1/Pillow 11.3.0。导出 `infra/v00/conda-osx-arm64.lock`、`infra/v00/pip-versions.lock`、`infra/v00/wheel-sha256.lock`；用新 `.v00/rebuild-check` 按锁重建、校验 wheel 和 `pip check`、合成测试均通过。完整命令见 [v0.0 探针运行说明](v00-history.md)。首次失败日志保留；torch 警告未安装 NumPy，纯 tensor 测试可运行，NumPy 功能未验证。
- V00-C：修正为仅安全加载 format_version=1/state_dict/metadata 封套；校验 metadata 的 architecture_id/input_shape/labels，严格检查键、shape、dtype 和有限性。`tests/v00/test_synthetic.py` 固定种子生成临时合成封套：正常加载、错误版本/标签/缺键/形状/dtype/非有限值及损坏图片均通过。CPU 两次形状 [1,5]，数值范围 0.486064–0.512188、最大差 0（容差 1e-6），耗时约 0.0047/0.0039 秒，峰值 RSS 288227328 字节；重建环境亦通过。纯随机权重只验证工程路径，无研究/医学含义；没有打开真实权重或图像，实际候选结构兼容及性能仍未测。
- V00-B 保持暂停：配置无宿主端口、专属卷，[v0.0 探针运行说明](v00-history.md) 要求 healthy 后走 TCP 密码认证写入，重启和停止/再启动后只读核对；没有实际启动或新凭据。Owner 授权测试凭据及权重许可仍待确认。

### Lead 独立复核（2026-11-13）

- 锁定的 13 个 wheel 散列匹配；在按锁重建的 `.v00/rebuild-check` 中运行 `pip check` 与 `tests/v00/test_synthetic.py` 均通过。输出为 CPU `[1, 5]`，两次最大差为 0；错误封套、元数据、张量与损坏图片被拒绝。PyTorch 提示未安装 NumPy，当前纯张量探针可运行，NumPy 路径未验证。
- 修正后的探针散列 `db53ee6a69d2b2d463aaf4766004e32cd2a882495beafb369a38216fe7b5b373`，合成测试脚本 `aa2d3534eef586299468dbe6daec5d20ed221392dba6c4bad46729305148d5dd`，与 Dev 交接一致。未加载 v0.15 权重、未读取真实影像。
- v0.0 完成仍依赖隔离 PostgreSQL 验证与获准的候选权重运行。v0.1 登录包还须确认受邀首次设置的安全交付、首版找回范围、目标部署边界及开工授权。

### 无缓存重建与 PostgreSQL 静态诊断（2026-11-13）

- 从不存在的 `.v00/clean-rebuild-20261113-b` 执行 `bash scripts/v00/rebuild.sh .v00/clean-rebuild-20261113-b`，创建专属 condarc、空 conda 缓存及 wheel 目录；conda explicit 安装，官方 PyPI `--no-cache-dir` 下载锁定版本，13 个 wheel SHA-256 全部匹配后离线安装，`pip check` 通过，作为重建末端验收合成探针通过。日志 `.v00/clean-rebuild-20261113-b/rebuild.log` 含 PyPI 文件 URL；conda 工件 URL 在 `infra/v00/conda-osx-arm64.lock`，此锁没有 conda 工件哈希。pip 提示系统默认缓存不可写但无缓存下载及安装成功；torch 提示 NumPy 未装。首次脚本尝试 `.v00/clean-rebuild-20261113` 因 `/dev/fd/62` Operation not permitted 在安装前退出；移除 shell 进程替换后使用新目录成功，未改权限。
- `docker context show` 为 `desktop-linux`；客户端/服务端均 29.5.3；固定 digest 镜像 inspect 为 linux/arm64、`sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d`。无凭据 Compose 静态 config 显示项目 `medicalvision-v00-probe`、专属卷 `medicalvision-v00-probe_probe_data`，服务无宿主端口。未创建密码、容器、卷，未验证健康、认证或持久化。
- [v0.0 探针运行说明](v00-history.md) 具体列出待授权密码文件 `.v00/pg-probe-password`（仅当前用户可读）、专属卷、TCP 测试和仅本包回退；重启和再启动后须等待 healthy 再查询。权重+体模、权重+获准真实图、五图公网展示分别为三个门，以 Lead 的准备说明核查为准；本轮未打开权重或读取真实图。
- 候选：`scripts/v00/rebuild.sh` SHA-256 `3ae636e997c9ac5bad8d41b817a6d770d8b05b4cffba65ac022b6c709fa86d22`；`infra/v00/wheel-sha256.lock` `d13d583d94f37989420fe0539de4dfb04d75f5b654cf59bfcb11e56318995914`。wheel 锁仅将路径改为文件名，工件散列不变；上方旧版锁哈希和旧目录检验命令不再适用。

Lead 复核脚本语法、脚本与锁散列、从空目录重建日志及末端测试输出。环境重建通过。Docker daemon 和镜像可读，PG 仍待实际启动。已核对 v0.15 训练数据及划分摘要，并记录 NIH 图像条款和历史单图候选，详见[许可和单图证据复核](current-preparation.md#v00-许可和单图证据复核)。v0.0 整包仍部分完成，v0.1 未启动。

### 原包本地验证（2026-11-13）

- V00-B：固定 postgres 17.12 arm64 镜像，隔离卷 `medicalvision-v00-probe_probe_data`；首次初始化发现容器回环 TCP 错密仍可连接（默认 trust），未将其计通过。删除仅该次新建探针卷，Compose 增加 SCRAM 初始化后重建；healthy、错误密码拒绝、正确 TCP 认证、标记写读、容器重启同卷读回、停止/再启动读回均通过。服务版本 `17.12 (Debian 17.12-1.pgdg12+1)`；最终容器已停止，专属卷与 `.v00/pg-probe-password` 保留。无宿主端口或业务迁移。
- 本地种子：隔离表使用标准库 scrypt、随机盐；admin/admin 角色与 testuser/user 角色的正确与错误输入检查、重复执行哈希及角色不变、非本地开关拒绝、角色冲突全批拒绝及恢复、重启后认证均通过；未保存明文。仅作本地探针，短密码例外不改变正式要求。环境要求项目专属 Python；系统 Python 3.9 的 hashlib 不提供 scrypt，首次尝试失败且无种子写入，改用已锁定 Python 3.12 成功。
- V00-C：候选 manifest/权重及合成体模固定哈希核验后 CPU 安全加载；输出 [1,5]、有限、范围 0.281929–0.833949、两次差 0（容差 1e-6）、约 0.00480/0.00310 秒，峰值 RSS 262946816 字节。标签顺序：肺不张、心影增大、积液、气胸、肿块。候选由 Owner 授权本地研究验证，不推导公网/再分发权限。
- 唯一 NIH 单图按旧 v2.14 来源记载为 PA，常规路径无符号链接、SHA-256 `fd08e6475f2fbf1060c75a68917169259b20e2e49022cdbb7ec5696e5a185be6` 匹配，PNG 1024×1024 8 位灰度、元数据键和 EXIF 均空；人工查看全帧未见明显身份文字，但不等于对所有潜在标识的保证。固定入口 CPU 输出 [1,5]、有限、范围 0.003168–0.657603、重复差 0、约 0.00398/0.00317 秒，峰值 RSS 261537792 字节。未复制影像或权重，未外传；不构成模型性能或医学评价。
- Git：本地 dev 尚无提交；全部候选文件未跟踪，`.v00/` 已忽略，包括密码、环境和日志；数据库仅在 Docker 专属卷。未暂存、提交、推送。公网五图、解释服务和 v0.1 未执行。具体脚本及锁与文档由 Lead 独立审查。

### 协调方独立验收（2026-11-13）

结论：**v0.0 本地开发验证通过**，不代表业务登录、医学性能、公网展示或 v0.1 已实现。

- 独立复跑已锁定 Python 环境的 `pip check`、合成检查点与错误输入测试，全部通过。
- 独立复跑真实 v0.15 权重的合成体模及固定获准 NIH 单图探针：均输出 `[1,5]`、有限值、两次差 0；数值范围与 Dev 记录一致。NumPy 路径未验证，不能据此宣称全部科学计算依赖齐备。
- 使用已授权 Docker 执行权限复核专属容器，未修改 socket 或系统权限。无宿主端口；错误密码被拒绝；正确认证读取探针标记和两种子角色；两账号正确/错误密码哈希验证通过。
- 重启后重新确认 healthy，探针标记及两个种子仍可读。验收结束再次停止专属容器，保留卷与忽略目录内凭据。
- [v0.0 探针运行说明](v00-history.md) 重建脚本、现有干净目录重建记录、独立依赖锁与 Git 忽略范围已核对。仓库为用户指定的私有 `ripvan-winkle/medical-vision`，远端分支列表为空；首次提交仅包含文档、合成原型素材及探针源码，不包含 `.v00`、凭据、真实影像、权重或环境。
- 后续门：业务包启动前按版本关闭账号交付/恢复与部署边界；五图公开许可、模型效果、解释服务、草稿和导出均按各自版本验收，不随本次验证自动通过。正式应用不得启用本地默认种子口令。

## v0.1-A 应用架构候选（2026-11-13）

以下历史记录中的根目录 web/、serve/ 路径为当时路径；当前入口见根 README 的 apps/ 路径。

以下先保留候选首次检查的记录，随后列出初审修复与实际数据库验证。v0.0 文档与工具已迁至 [探针运行说明](v00-history.md)、`infra/v00/`、`scripts/v00/`、`tests/v00/`。历史哈希对应迁移前工件，旧环境与卷保留。

- 前端：Node 22.23.0/npm 10.9.8；React 19.3.1、React Router 8.5.1、Vite 8.3.8、TypeScript 5.9.3，具体版本及传递依赖见 `web/package-lock.json`（SHA-256 `36b852c3561b12acf713b65691d9fb1cd9eca5aaba55e66be59527d4788830d0`）。Vite 包声明 Node `^20.19.0 || >=22.12.0`。`npm run lint && npm run typecheck && npm test && npm run build` 通过（4 tests）；仅基础布局、404 和服务状态，无登录或占位业务。npm 默认用户缓存写入 EPERM，改用项目缓存，未更改用户目录权限。
- 后端：独立 Python 3.12.14 环境，FastAPI 0.162.5、Pydantic 2.14.3、SQLAlchemy 2.1.8、Psycopg 3.3.9、Uvicorn 0.54.0；全部实际解析版本 `serve/requirements.lock` SHA-256 `5083c428f6600a9de9a90dab425944c5a061eeb43fce529c355218d39977f3eb`，conda explicit 锁在 `serve/conda-osx-arm64.lock`。`ruff check app tests`、`mypy app`、`python -m pytest -q`（3 例）及 compileall 通过；其中就绪 200 为模拟，真实 PG 不可用测试为 503。直接调用 `pytest` 初次导入失败，使用项目根上下文的 `python -m pytest` 修正；Starlette 提示 httpx TestClient 弃用警告。依赖锁未做全新环境重建，Python 锁无工件哈希。
- 实际本机启动前后端并经 Vite 同源代理访问：`GET /api/health` 200 `{"status":"ok"}`，配置无服务的本地测试端口后 `/api/ready` 503 `{"status":"unavailable"}`，未泄漏数据库错误；两进程已停止。未获得真实 PG 正向 200、PG 停止后动态切换及浏览器视觉验收证据。浏览器尝试启动失败（Ego Lite `Connection invalid`），未请求额外权限。
- 独立 Compose 项目 `medicalvision-v01-app`，数据库 `vision_app`、卷 `medicalvision-v01-app_app_data`，与 v0.0 探针分离、不暴露数据库宿主端口；API 仅本机 18181。配置静态解析通过；未生成专属凭据、未创建卷或启动数据库。运行需获准创建独立 `.v01/` 受保护密码文件和仅本项目数据库卷，回退可停止容器并删除该专属卷及密码，不使用旧库/旧密码。官方 Python 3.12.14 linux/arm64 镜像清单摘要 `sha256:eb5be8e5b4d0a159c237946bbdd06356dda5d19c30fc4f7843e8046d3a590333`；一次 `docker build` 因 `/Users/winkle/.docker/buildx/activity/...` Operation not permitted 失败，未提权或修改目录权限。镜像构建、容器内密钥权限与整个容器方案尚未验证；当前 Dockerfile 为本地验证草案，其运行用户不应直接视为生产配置。
- 迁移后 `tests/v00/test_synthetic.py` 合成回归通过，`bash -n scripts/v00/rebuild.sh` 通过；未重新运行 v0.0 真实权重或真实图，未从空目录重复 v0.0 完整重建。`git diff --check` 通过；`.v00/`、`.v01/`、node_modules、缓存、凭据均忽略。基线 `c831d73`；保留了原先五份未提交的用户文档变更，迁移项在 Git 未暂存时显示删除与新增，实际文件候选见 `git status --short --untracked-files=all`。未暂存、提交或推送。

### v0.1-A Lead 初审修复

- 连接配置拒绝所有 URL 查询参数，防止 `host`、`hostaddr`、`port`、`dbname`、`service`、`options` 等覆盖已校验目标；使用解析后 URL 构造连接。纯配置负例不发网络请求，以上六项均被拒绝。后端 `ruff`、`mypy` 与 `python -m pytest -q` 通过（9 例）；仍有 TestClient 的 httpx 弃用警告。
- `.env` / `.env.*` 忽略，但保留可跟踪的 `.env.example`；`.v01/` 密码与缓存仍忽略。
- `BUILDX_CONFIG="$PWD/.v01/buildx" VISION_APP_PASSWORD_FILE="$PWD/.v01/not-created" docker compose -f infra/app/compose.yaml build api` 成功，日志 `.v01/v01-compose-build.log`；利用已有构建缓存，未更改权限或 Docker context，未创建数据库容器/凭据/卷。Dockerfile 的 Python 基础镜像参数已有固定有效默认值。`docker compose ps -a` 显示本项目无容器。先前写用户目录失败证据保留。
- 根 README 已补工作区准备、构建、授权后启动、health/ready、停止及仅专属卷清理命令；构建是实测，数据库启动、密钥访问、真实 PG 200 及停库 503 仍未执行，待 Owner 授权独立凭据与卷。未进入 v0.1-B/C。

### v0.1-A 应用专属 PostgreSQL 实测（2026-11-13）

Owner 已授权本项目专属本地随机密码和卷。预检 `desktop-linux`，`medicalvision-v01-app` 原无容器、专属卷原不存在；以独占方式创建 `.v01/app-db-password`，核对属主及 0600，文件被 Git 忽略。固定 PostgreSQL 17.12 ARM64 摘要和已构建 API 镜像启动，数据库无宿主端口，唯一数据卷为 `medicalvision-v01-app_app_data`，标签归属该 Compose 项目；未使用或修改 v0.0 凭据与卷。

- API 及 Vite 同源代理各实测：数据库可用时 health 200 `ok`、ready 200 `ready`；仅停止该数据库后 health 200、ready 503 `unavailable`；恢复后 ready 200。此为实际进程/数据库，非模拟。
- 在 `vision_app` 内创建仅验证用 `v01a_probe_only` 表并写入标记；数据库重启后同卷读回 `v01a-persistence`，随后删除该表，`to_regclass` 验证已不存在。无业务迁移。
- Ego Lite 在本机报 `Connection invalid` 未启动；改用 Codex 内置浏览器实际查看：首页顶部导航、左侧菜单、进程 `ok` / 数据库 `ready` 可见；访问未知路径显示“页面不存在”和返回链接。未做窄屏、键盘或完整视觉验收。
- 测试后停止 API 和数据库容器（均正常退出）、停止 Vite；专属卷及忽略的密码文件保留。需要回退时，使用 `VISION_APP_PASSWORD_FILE="$PWD/.v01/app-db-password" docker compose -f infra/app/compose.yaml down --volumes` 仅删除本项目容器、网络和专属卷，再按授权删除该专属密码文件；删除卷会丢失其中数据。v0.0 卷不得清理。
- 候选仍为未暂存改动，含 Lead 同期文档修改；未提交、推送或开始 v0.1-B/C。容器方案为本地验证用途，不代表生产部署或权限加固验收。

Lead 将安装、配置、启动和验证步骤保留在根 README，状态及实际证据归档于本记录。扫描 11 份 Markdown 的 53 个本地链接，文件路径与锚点全部有效，含 AGENTS 的旧项目教训链接。核对两容器已正常退出、专属卷归属、密码文件权限和 Git 忽略规则。

### v0.1-A 协调方独立验收（2026-11-13）

结论：本地应用架构包通过，不等于 v0.1 全部账号业务或公网部署通过。

- 复跑 web lint、typecheck、4 项测试及 build；serve ruff、mypy、9 项测试全部通过。保留 TestClient/httpx 弃用警告，后续升级时处理。
- 使用已授权 Docker 权限重新启动专属应用容器，实测 ready 200；只停 db 后 health 200、ready 503；恢复 db 后 ready 200。结束停止两个容器，保留专属卷和受保护凭据。未改 socket/系统权限。
- 已核对 Dev 的真实同卷持久性及浏览器首页/404 记录。本轮未独立重复浏览器视觉、窄屏和键盘验收；此包只接受基础架构，完整视觉仍属后续页面验收。
- README 为稳定运行入口；根 AGENTS.md 与迁移后的 docs/TASKS.md 已检查。v00 根目录移除，探针/测试/锁分别保留至 scripts/tests/infra；原 Git 基线可恢复。
- 新后端锁在现有独立环境与容器构建验证；尚未在第二个全空 Conda 前缀重建，不称全平台可复现。
- 后续从 dev 实施 v0.1-B/C；本次不启动账号业务、不发布公网。

### v0.1-A 后端重建与浏览器补充验收（2026-11-13）

候选为 `dev` 的 `82eca71497896a8a3080c406adad6a989ea1e16d`。本次只追加验收记录。

- **后端重建通过。** 在空前缀 `.v01/accept-82eca71-seuhFQ/env`，使用独立 Conda 与 pip 缓存、`serve/conda-osx-arm64.lock` 和 `serve/requirements.lock`，从官方源重建 macOS arm64 Python 3.12.14 环境。未修改全局登记或权限。 `pip check` 无依赖冲突，`python -m pytest -q` 9 项通过，仍有 TestClient/httpx 弃用警告。记录见同目录 `rebuild.log`。
- **新环境启动通过。** 以新前缀的 Python 启动 Uvicorn，绑定 `127.0.0.1:18182`。进程健康检查返回 200 `ok`，故意使用不可达本机数据库端口时就绪检查返回 503 `unavailable`。数据库就绪正例由下方 Compose 浏览器链路覆盖。临时进程已停止。
- **浏览器冒烟通过。** 使用该候选的本地 Vite、专属 Compose API 和 PostgreSQL。首页与浏览器刷新后均显示进程 `ok`、数据库 `ready`。直接访问未知路径和在该路径刷新均显示“页面不存在”；点击“返回工作台”恢复首页并重新取得就绪状态。API 启动前已打开的前端曾显示代理 502，API 就绪后刷新恢复。测试后关闭浏览器任务，停止 Vite 和两个专属容器，保留卷和凭据。
- 本次覆盖 macOS arm64 重建和浏览器基础路由。窄屏、键盘、完整视觉及 v0.1-B/C 业务不在本次补验范围。

协调方已复核上述重建日志和浏览器调用结果，并在新前缀独立复跑 `pip check` 与 9 项后端测试，通过。该补充关闭 macOS arm64 全新前缀重建及基础浏览器路由验证缺口；不扩大账号业务或完整视觉结论。

### v0.1-A 应用目录迁移与基础壳验证（2026-11-13）

基线 `1d078c77acaeebf2bdc6c9a8b93d5fdf16d8b7e7`，开发时工作区干净。`web/` 与 `serve/` 已移动至 `apps/web/`、`apps/serve/`，旧根目录无副本；README、AGENTS、版本计划、Git ignore 与 Compose build context 已同步。旧历史命令与散列保留为当时记录。无 `.github/workflows` CI 配置，本轮未新建。

- 新路径 `apps/web` 使用 `npm ci --cache ../../.v01/npm-cache` 成功；lint、typecheck、test（4 例）、build 均通过。
- 使用 `apps/serve/conda-osx-arm64.lock` 和新前缀 `.v01/serve-migration`、项目缓存重建 Python 环境并安装 `apps/serve/requirements.lock`；在 `apps/serve` 以该前缀执行 ruff、mypy、pytest（9 例）及 pip check 均通过。存在既有 Starlette TestClient/httpx 弃用警告；pip check 时系统默认缓存不可写但检查成功。日志 `.v01/migration-install.log`。
- 以项目内 Buildx 与迁移后 Compose context 重新构建 API 成功；使用原 v0.1 专属密码与卷启动。API `/api/health` 和 `/api/ready` 均 200，同源 Vite `/api/ready` 200，真实数据库连接；未使用 v0.0 卷或密码。结束时 API、DB 和 Vite 已停止，专属卷及凭据保留。
- Codex 内置浏览器模拟视口 375×812、768×1024、1440×900 查看首页与 404，文档宽度分别 375、768、1440，主内容宽度分别 375、560、1232 CSS px；导航、主要内容及 404 返回可见，无整页横向溢出。375px 下以实际 Tab 聚焦菜单和返回链接，浏览器默认焦点轮廓可见；Enter 分别返回首页。未知路径刷新仍显示 404；返回首页刷新后显示 `ok` / `ready`。这是桌面浏览器视口模拟，未做真机、读屏器或完整视觉验收。
- 候选包括目录迁移、`.gitignore`、AGENTS、README、版本计划、协作说明、Compose context 和本记录。`git diff --check` 通过；依赖、构建物、`.v01` 密码及缓存被忽略。Git 未暂存时显示旧路径删除、新 `apps/` 未跟踪；未提交或推送，等待 Lead/协调方独立验收，不进入 v0.1-B/C。

Lead 复核：21 个应用跟踪文件在新路径内容逐字节一致，旧目录无副本。新路径复跑前端 lint、类型检查、4 项测试及构建，后端依赖检查、lint、类型检查及 9 项测试均通过。Compose 配置可解析，直连 API 和 Vite 代理的真实 PostgreSQL 就绪均返回 200。内置浏览器独立复查未知路径刷新仍为 404、Tab 可聚焦返回链接、Enter 恢复首页及就绪状态。三种模拟宽度和 375px 焦点样式以 Dev 的实测记录为证。测试进程与容器已停止，候选交协调方验收。

## v0.1-B/C 登录与受邀开通候选（2026-11-13）

**状态：开发候选，真实 API 已局部验证；浏览器真实完整链路及独立安全/视觉验收未完成，不应宣称 v0.1 验收通过。** 承接基线 `1d078c7` 及原先未暂存的 apps/ 迁移，未覆盖 Lead 文档改动；未进入 v0.2。

- B：新增 `apps/serve/migrations/001_identity.sql`、显式迁移/本地引导命令，稳定 UUID 用户、加盐 PBKDF2-HMAC-SHA256 密码、仅保存 SHA-256 摘要的随机会话、7 天绝对有效期、不透明 HttpOnly SameSite Cookie、服务端退出撤销、登录同事务撤销旧 Cookie 会话；非回环部署默认 Secure。可信 Origin 在启动时显式校验，写操作要求完全匹配；错误响应不输出输入，身份响应 `Cache-Control: no-store`。登录失败按账号摘要持久计数，5 次锁 15 分钟，锁期重试不延长，过期后可恢复；无默认账号。仅本地显式配置可关闭 Secure。
- C：仅 admin 可列全量用户、受邀开通或重新签发待激活账号；一次性高熵设置码摘要保存、绝对 24 小时、原子消费；重签与消费按用户名同一事务锁串行，保持 UUID。已激活重置、账号停用、邮件、公开注册不实现。前端拆分会话入口和页面，提供登录、设置、用户列表/开通、退出、加载和错误状态；焦点/前台/过期时间重验，跨标签只发无身份信息的失效信号；校验中及服务不可用遮罩旧身份，迟到结果通过代次/取消丢弃。登录视觉依据可读取的 LLM 1440 截图方向重画；用户最新精确附件仍未取得，未做逐像素验收。
- 后端 `ruff check app tests`、`mypy app`、`python -m pytest -q` 共 11 项通过；前端 `npm run lint && npm run typecheck && npm test && npm run build` 通过（9 项），包含旧身份迟到结果、跨标签失效、服务失败恢复和过期遮罩的组件测试。TestClient 仍有既有 httpx 弃用警告。组件测试是模拟，不代替真实浏览器。
- 独立 Compose 项目 `medicalvision-v01bc-test`、专属一次性测试卷与随机凭据，未触及 `medicalvision-v01-app` 卷或密码。实际迁移/临时管理员、登录/刷新会话、切号撤销、Origin 拒绝、两角色 API、退出及旧 Cookie 拒绝、双消费一次成功、5 次限制/锁期不延长/过期恢复、重签与消费并发、邀请码到期、会话到期、重复退出、无缓存响应与校验不回显均已执行通过。测试脚本为 `.v01/integration-v01bc.py` 与 `.v01/integration-v01bc-advanced.py`（仅本地忽略文件，生成随机临时凭据）；一次数据库刚启动未就绪导致迁移连接拒绝，确认 `pg_isready` 后重试通过。最终重建后启动瞬间代理 502，等待就绪后 health/ready 均 200。未执行生产迁移。
- Ego Lite 启动时报系统连接无效；Codex 内置浏览器提示 Work 设置禁用本地浏览器，因此未完成真实浏览器 admin→首次设置→user 全链、窄屏与键盘验证。按 Lead 请求暂留此测试项目及 Vite：Compose 文件 `.v01/v01bc-test-compose.yaml`，密码 `.v01/v01bc-test-password` 均忽略；前端 `127.0.0.1:15173`，API `127.0.0.1:18181`，DB 无宿主端口。独立验收需清空**仅此一次性测试卷**后重新执行迁移和交互式 admin 引导，不能重用本测试账号。停止和清理仅此项目：`BUILDX_CONFIG="$PWD/.v01/buildx" VISION_APP_PASSWORD_FILE="$PWD/.v01/v01bc-test-password" docker compose -f .v01/v01bc-test-compose.yaml down --volumes`，另终止本轮 Vite；完成后删除仅此测试密码。保留 v0.1-A 数据和密码。
- 尚未推送、合并或开始 v0.2；未验证生产部署、可访问性、真实用户身份安全交付及完整 UI。最终状态由 Lead/协调方独立评估。
- 最后核验：当前同源代理 health/ready 均 200；仅停止临时测试数据库时带 Cookie 调用 `/api/auth/me` 返回 503、通用错误，恢复测试库后 ready 200。最终后端代码 SHA-256 `apps/serve/app/identity.py` `5c4158d5b4ce42e4109bfce7068e32d9f87d46f813ed1dedbed4c2c58467a00f`，迁移 `40f4e69a7f6d0e78d574dc32284c5f4c99223eeeabf0033c8a670abf0ad3f920`；前端锁 `95f20fc013d2b370a9de5be274597b481d3b52320281b82d5513f8ee0bf8dfff`。`git diff --check` 通过，apps 迁移及 Lead 同期文档改动仍未暂存。

### v0.1-B/C Lead 最终审阅修复（2026-11-13）

- `bootstrap-admin` 密码约束与登录 API 一致为 6–256 字符；测试先复现 257 字符错误进入数据库，再验证 257 拒绝、256 到达数据库步骤。后端 ruff、mypy、pytest 13 例通过，仍有既有 TestClient 弃用警告。
- `App.changed()` 原有 localStorage 异常捕获已存在；新增回归证明广播写入抛错时，已成功退出仍重验并清除旧身份。用户列表和开通请求在 401/503 时立即清空设置码/用户列表并关闭身份；列表成功回调检查取消，邀请和列表请求绑定组件生命周期，卸载后迟到结果丢弃。前端新增 401/503、旧码/列表清除、迟到列表与邀请以及广播失败测试；lint、typecheck、15 例测试和 build 通过，`git diff --check` 通过。
- README 账号初始化与手工启动 Origin 说明同步。测试 API 以修复后代码重新构建，临时 v01bc-test 栈与 Vite 保留给 Lead 接续，ready 200；未重复尝试已被 Work 设置禁用的浏览器。未进入 v0.2、未暂存/提交/推送。

### v0.1 Lead 独立复核（2026-11-13）

- 在最终候选复跑前端 lint、类型检查、15 项测试及构建，后端 Ruff、mypy 和 13 项测试，全部通过。保留 TestClient/httpx 弃用警告。
- 使用仅本机隔离项目 `medicalvision-v01bc-test`，从前端同源代理独立验证管理员开通、首次设置及重放拒绝、普通用户登录与稳定身份、管理员接口拒绝、退出及旧 Cookie 拒绝。另复跑真实 PostgreSQL 限流、锁期不延长、恢复、重签与消费并发、邀请码及会话到期、重复退出。未执行正式库迁移或使用真实账号。
- 管理页面增加长账号标识换行，构建通过。浏览器独立尝试确认 Work 设置禁用本地浏览器，真实账号页面操作、窄屏与键盘仍待复核。v0.1-A 既有壳测试证据不覆盖账号页面，用户最初提供的精确登录附件仍未取得。
- 临时 Vite、API、DB 已停止，测试项目和专属一次性卷与密码已清理。既有 `medicalvision-v01-app` 卷保留。候选留在 `dev` 工作区，未暂存、提交或推送。


### v0.1 Owner 独立验收（2026-11-13）

本轮用户授权一次性隔离卷、测试凭据、临时账号及迁移，并要求验后清理。已完成前端15项、后端13项测试、真实PG正反例与浏览器管理员→设置→普通用户主链；补390px三账号页面及局部键盘检查。发现F01重验证清空设置码/输入、F02导航当前项无视觉区分；F03登录视觉差异待收口。结论为核心主链通过、整包暂不签收，退回当前包，不自动进入v0.2。详细范围、复现与未验项见[报告](acceptance/v0.1/REPORT.md)。测试项目`medicalvision-owner-accept`的容器/网络/卷及临时凭据已删除，Vite和原型服务停止，浏览器任务关闭；未改业务代码或既有数据库。候选以报告目录的文件SHA-256清单绑定。

### v0.1 Owner 验收 F01/F02/F03 修复候选（2026-11-13）

按 `docs/acceptance/v0.1/REPORT.md` 退回意见修复，原报告和截图未覆盖；结果待 Lead/Owner 独立复核，未提交或推送，未启动 v0.2。

- **F01：** 普通 focus/visibility 重验保留已挂载的同 ID/同角色页面和内存输入；受保护页面等待期间用 `inert` 与可见性遮罩阻止操作，只有有效且相同身份恢复。身份变化、角色变化、401、503、显式切号/跨标签失效及到期仍清理旧状态；继续使用取消和代次防迟到响应。匿名登录与首次设置的普通重验不卸载表单。组件测试先复现旧设置码/匿名输入丢失，再验证同号保留设置码和输入、匿名两表单保留焦点、不同身份/同 ID 角色变化、后台 503、旧响应及过期失败关闭；设置码不持久化。
- **F02：** 仅 `aria-current=page` 的菜单使用蓝底选中，普通、hover 与焦点轮廓样式分别表达；浏览器在工作台/管理页 1440×900、390×844 检查 `aria-current` 与实际背景：每页仅当前项有蓝底，未选中透明，hover 显示浅灰蓝。页面无整页横溢出（文档宽分别为 1440、390）。桌面和窄屏截图存 `docs/acceptance/v0.1-fix/`；键盘导航在本次自动化未取得有效焦点证据，不能称通过。
- **F03：** 对照旧报告 `prototype-login.png`、`docs/prototype/key-pages.html#login`，登录页改为连续浅蓝至白渐变、右侧较窄卡、品牌图标与副标题、参考标题/按钮和间距，保留首次设置入口与研究用途说明。桌面及 390px 截图分别为 `docs/acceptance/v0.1-fix/login-desktop.png` 与 `login-mobile.png`；与认可原型仍有简化图标、未绘装饰线和底部能力区、登录卡辅助说明与窄屏纵向堆叠的差异，未宣称 Owner 签收。
- **实际真实链路：** 独立 `medicalvision-v01fix-test` PG/卷、随机本地账号，迁移后以浏览器完成 admin 登录、受邀开通、退出、首次设置、user 登录/刷新、无管理菜单及退出；受控连续 focus+visibility 后原设置码及用户名仍在，匿名首次设置及登录表单输入/焦点经 focus 保留。触发事件是受控模拟，不等于实际跨应用切窗已验。中途首次设置成功后 `text=返回登录` 匹配到提示和链接两项，改用明确链接继续，不是业务失败。
- **未完成：** 两次纯键盘登录尝试未进入工作台，第一次观察到焦点次序使用户名未填、密码框误填；第二次未达到目标，未确定原因，按同目标两次失败停止，不宣称纯键盘登录通过；其余鼠标/表单驱动链路成功。管理页键盘 Tab 在当前自动化未观测到目标链接焦点，焦点 CSS 已定义但本次不能宣称真实键盘验收。未验证真机、软键盘、读屏器、真实跨窗口切换或完整视觉。
- 前端 `npm run lint && npm run typecheck && npm test && npm run build` 通过（21 tests）；`git diff --check` 通过。Ego Lite 默认启动受限，按用户授权申请应用启动权限后使用。任务结束关闭浏览器、停止 Vite、删除仅本轮测试容器/网络/卷和临时随机凭据；既有 v0.0/v0.1-A 卷与密码未改。新截图为测试临时 admin，未包含密码或设置码。现有工作区改动、原始验收报告和截图保留。

#### Lead 独立复验

- 独立 Compose 项目 `medicalvision-v01fix-lead` 使用专属测试卷和临时随机账号。真实 PostgreSQL 下等待表单可见后，用 Tab 聚焦用户名、密码及提交按钮，以键盘输入并按 Enter，工作台出现用户管理入口。每步确认焦点或输入长度，未记录凭据值。管理页生成设置码并输入新用户名后，连续触发 focus 与 visibilitychange，码与输入均保持。真实跨应用切窗未实测。
- 管理页 1440×900 与 390×844 均只有当前项蓝底，未选中透明，无整页横向溢出；返回首页后工作台项选中。以程序聚焦确认 Enter 可激活侧栏链接。当前测试环境 Tab 未聚焦侧栏链接，侧栏 Tab 验收未确认。
- 对照 [认可原型](acceptance/v0.1/prototype-login.png)、[修复后桌面](acceptance/v0.1-fix/login-desktop.png) 和 [390px 截图](acceptance/v0.1-fix/login-mobile.png)。渐变、卡片位置和标题按钮已收口，简化图标、说明与窄屏堆叠保留，待 Owner 复看。真机、软键盘与读屏器未验。
- 独立复跑前端 lint、类型检查、21 项测试及构建，后端 Ruff、mypy 与 13 项测试均通过。关闭浏览器、停止本轮 Vite，清理专属容器、网络、卷及临时凭据，保留既有开发卷。原 Owner 报告不变，未提交或推送。


### Owner 第二次独立验收（2026-11-13）

F01/F02关闭，F03按认可方向通过，接受图标/装饰/辅助文案的已列差异。实际Tab可到达退出和两侧栏链接，键盘输入+Space登录通过；Enter激活未稳定确认，保留定位。受控focus/visibility重验保留码和输入；原生切窗后状态仍在，但未捕获可信焦点事件，不宣称已验证真实切窗触发重验。停库遮蔽和恢复重试通过。完整证据、限定范围与截图见[第二次报告](acceptance/v0.1-recheck/REPORT.md)。本轮隔离资源已清理，无业务代码修改。

### v0.1 Owner 签收（2026-11-13）

Owner 确认验收通过并授权推送。代码基线 `0bb5842`，签收时核对了第二次验收清单中的 35 个文件。历史报告的结论保留为当时记录。Enter 激活与跨应用事件等保留项见[复盘](versions/v0.1-retrospective.md)。[v0.2 规划](versions/v0.2-plan.md)已准备，未派工。
