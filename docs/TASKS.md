# Medical Vision 当前任务

> v0.0 记录为历史；其中哈希和路径代表当时工件。目录迁移后脚本哈希会变化，以本轮候选为准。

**当前状态（2026-11-13）**：v0.0 本地技术验证已独立验收并推送，基线 `c831d73`。v0.1-A 的前后端检查、镜像构建、独立 PostgreSQL 连通与恢复及浏览器首页/404 冒烟已完成，v0.1-A 本地应用架构已独立验收通过。窄屏、键盘和完整视觉检查未做。v0.1-B/C 尚未启动；精确提交及远端状态以 Git 为准。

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
