# Medical Vision 当前任务

## v0.0 独立开发验证

用户已授权启动。范围和边界见 [交付计划第 2 节](docs/mvp-delivery-plan.md#2-v00独立环境与关键风险开发验证)。需求基线为 [PRD v0.7](docs/PRD.md)。

| 任务 | 负责人 | 状态与证据 |
|---|---|---|
| V00-A 环境与版本矩阵 | Lead 定案，Dev 核验 | 专属环境安装、依赖锁定与独立前缀重建已通过，详见下方复验。 |
| V00-B 独立环境与 PostgreSQL | Dev | **本地验证通过**。隔离卷下 TCP 密码认证、读写、重启与停启读回通过；本地两种子角色、密码校验及幂等通过。容器已停。 |
| V00-C 安全加载与单图推理 | Dev，Lead 复核 | **本地验证通过**。固定 v0.15 权重分别对合成体模和指定 NIH 单图完成重复 CPU 推理。公开展示和医学性能未验证。 |
| V00-D 契约与开工判断 | Lead，Dev 核对可测试性 | 已记录[契约和分版本准入](docs/current-preparation.md#v00-d-技术契约与分版本准入)。v0.1 尚未就绪。 |

Lead 复核：**v0.0 本地开发验证完成，待独立验收**。核对了 Dev 交付的运行记录、关键文件散列、本地 Git 状态、忽略规则与已停止的探针容器。GitHub 目标仓库的认证只读查询返回空分支列表。本地 `dev` 尚无提交，未推送。v0.1 尚未启动。

### v0.0 Dev 验证记录（2026-11-13）

- 候选：尚无 Git 提交。`v00/compose.yaml` SHA-256 `5a88a117bdf159238dae545baed5da2d3d4524b46cc14baa15457d9120ded3f8`；`v00/probe.sql` `676d7a6358632f3c19f7cefe3aa3def7511a65dc7ced4a828b2268e11f1dc987`；`v00/model_probe.py` `bc6c7c9277ec441fc044ce41eb396f0b9aa6112006ade882c8cc06bca7b249d3`。输入 `docs/prototype/assets/phantom-2.png` `55428546044ab6642c71127e5d5a5cbbbc6735109e0b5d16cd3b5ee34566a79b`，仅合成体模。
- `shasum -a 256` 只读核对 v0.15 manifest `977fd45c190a68b62e5d8cdb3c8772096df2cca87910f8e83916327cba551ebd`、权重 `5784895c0c5f4bb15e73929e6b45d75ba0a48ceca5c106624c7babdcff1acfe4` 均匹配现有登记。历史修订 `f41154428dfe7a9298b7c87e6c1c512c01bd3bd6` 的模型结构、预处理与运行时 sigmoid 只读追溯；并未导入旧代码或加载权重。当前旧模型文件散列已与历史修订不同，因此以 manifest 绑定历史修订的结构为准；独立实现仍待严格等价和实际 state_dict 验证。
- `conda create ... python=3.12.14 pip`（完整命令见 README）解析/下载后执行事务因 `Operation not permitted: /Users/winkle/.conda/environments.txt` 退出 1、回滚；一次真实尝试，已停止，日志在忽略的 `.v00/conda-create.log`。不存在可用 `.v00/env/bin/python`。无实际安装锁、运行版本或兼容性结果。
- `docker manifest inspect postgres:17.12-bookworm` 查询到 linux/arm64/v8；`docker pull --platform linux/arm64 postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d` 成功，`docker image inspect` 返回 linux/arm64、同 digest。未创建容器或卷。`docker compose -f v00/compose.yaml config --quiet` 用非真实文件路径和该 digest 解析通过；不是运行或认证验证。
- `PYTHONPYCACHEPREFIX=/private/tmp/vision-pycache python3 -m py_compile v00/model_probe.py` 通过。系统 Python 只用于语法及两个无依赖拒绝分支：无 `--license-confirmed` 拒绝；以 `/dev/null` 为 manifest/weights 且标记许可时哈希不符拒绝，均非权重加载测试。无已确认许可时绝不加载真实权重；未运行损坏图片、结构/张量形状不兼容、实际输出形状/值域/稳定性、耗时内存和真实图片。
- 下一步需 Owner 对创建一次性隔离数据库测试凭据与必要环境权限给出明确授权，并确定 v0.15 权重本地合成研究冒烟的权属/许可；解决后依 README 先固定完整依赖与凭据，再运行各自探针。两项阻塞互不替代，v0.1 是否启动由 Lead 判断。


### Lead 退回复验结果（2026-11-13，覆盖上方旧状态）

- V00-A：`CONDA_REGISTER_ENVS=false`、官方源、工作区缓存及新 `.v00/env-v2` 创建 Python 3.12.14 成功；安装 torch 2.14.1/Pillow 11.3.0。导出 `v00/conda-osx-arm64.lock`、`v00/pip-versions.lock`、`v00/wheel-sha256.lock`；用新 `.v00/rebuild-check` 按锁重建、校验 wheel 和 `pip check`、合成测试均通过。完整命令见 README。首次失败日志保留；torch 警告未安装 NumPy，纯 tensor 测试可运行，NumPy 功能未验证。
- V00-C：修正为仅安全加载 format_version=1/state_dict/metadata 封套；校验 metadata 的 architecture_id/input_shape/labels，严格检查键、shape、dtype 和有限性。`v00/test_synthetic.py` 固定种子生成临时合成封套：正常加载、错误版本/标签/缺键/形状/dtype/非有限值及损坏图片均通过。CPU 两次形状 [1,5]，数值范围 0.486064–0.512188、最大差 0（容差 1e-6），耗时约 0.0047/0.0039 秒，峰值 RSS 288227328 字节；重建环境亦通过。纯随机权重只验证工程路径，无研究/医学含义；没有打开真实权重或图像，实际候选结构兼容及性能仍未测。
- V00-B 保持暂停：配置无宿主端口、专属卷，README 要求 healthy 后走 TCP 密码认证写入，重启和停止/再启动后只读核对；没有实际启动或新凭据。Owner 授权测试凭据及权重许可仍待确认。

### Lead 独立复核（2026-11-13）

- 锁定的 13 个 wheel 散列匹配；在按锁重建的 `.v00/rebuild-check` 中运行 `pip check` 与 `v00/test_synthetic.py` 均通过。输出为 CPU `[1, 5]`，两次最大差为 0；错误封套、元数据、张量与损坏图片被拒绝。PyTorch 提示未安装 NumPy，当前纯张量探针可运行，NumPy 路径未验证。
- 修正后的探针散列 `db53ee6a69d2b2d463aaf4766004e32cd2a882495beafb369a38216fe7b5b373`，合成测试脚本 `aa2d3534eef586299468dbe6daec5d20ed221392dba6c4bad46729305148d5dd`，与 Dev 交接一致。未加载 v0.15 权重、未读取真实影像。
- v0.0 完成仍依赖隔离 PostgreSQL 验证与获准的候选权重运行。v0.1 登录包还须确认受邀首次设置的安全交付、首版找回范围、目标部署边界及开工授权。

### 无缓存重建与 PostgreSQL 静态诊断（2026-11-13）

- 从不存在的 `.v00/clean-rebuild-20261113-b` 执行 `bash v00/rebuild.sh .v00/clean-rebuild-20261113-b`，创建专属 condarc、空 conda 缓存及 wheel 目录；conda explicit 安装，官方 PyPI `--no-cache-dir` 下载锁定版本，13 个 wheel SHA-256 全部匹配后离线安装，`pip check` 通过，作为重建末端验收合成探针通过。日志 `.v00/clean-rebuild-20261113-b/rebuild.log` 含 PyPI 文件 URL；conda 工件 URL 在 `v00/conda-osx-arm64.lock`，此锁没有 conda 工件哈希。pip 提示系统默认缓存不可写但无缓存下载及安装成功；torch 提示 NumPy 未装。首次脚本尝试 `.v00/clean-rebuild-20261113` 因 `/dev/fd/62` Operation not permitted 在安装前退出；移除 shell 进程替换后使用新目录成功，未改权限。
- `docker context show` 为 `desktop-linux`；客户端/服务端均 29.5.3；固定 digest 镜像 inspect 为 linux/arm64、`sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d`。无凭据 Compose 静态 config 显示项目 `medicalvision-v00-probe`、专属卷 `medicalvision-v00-probe_probe_data`，服务无宿主端口。未创建密码、容器、卷，未验证健康、认证或持久化。
- README 具体列出待授权密码文件 `.v00/pg-probe-password`（仅当前用户可读）、专属卷、TCP 测试和仅本包回退；重启和再启动后须等待 healthy 再查询。权重+体模、权重+获准真实图、五图公网展示分别为三个门，以 Lead 的准备说明核查为准；本轮未打开权重或读取真实图。
- 候选：`v00/rebuild.sh` SHA-256 `3ae636e997c9ac5bad8d41b817a6d770d8b05b4cffba65ac022b6c709fa86d22`；`v00/wheel-sha256.lock` `d13d583d94f37989420fe0539de4dfb04d75f5b654cf59bfcb11e56318995914`。wheel 锁仅将路径改为文件名，工件散列不变；上方旧版锁哈希和旧目录检验命令不再适用。

Lead 复核脚本语法、脚本与锁散列、从空目录重建日志及末端测试输出。环境重建通过。Docker daemon 和镜像可读，PG 仍待实际启动。已核对 v0.15 训练数据及划分摘要，并记录 NIH 图像条款和历史单图候选，详见[许可和单图证据复核](docs/current-preparation.md#v00-许可和单图证据复核)。v0.0 整包仍部分完成，v0.1 未启动。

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
- README 重建脚本、现有干净目录重建记录、独立依赖锁与 Git 忽略范围已核对。仓库为用户指定的私有 `ripvan-winkle/medical-vision`，远端分支列表为空；首次提交仅包含文档、合成原型素材及探针源码，不包含 `.v00`、凭据、真实影像、权重或环境。
- 后续门：业务包启动前按版本关闭账号交付/恢复与部署边界；五图公开许可、模型效果、解释服务、草稿和导出均按各自版本验收，不随本次验证自动通过。正式应用不得启用本地默认种子口令。
