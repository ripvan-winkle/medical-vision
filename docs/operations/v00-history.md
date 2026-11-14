# Medical Vision v0.0 隔离验证

本目录只含开发前研究探针，不是业务系统或可发布产品。范围与授权见 [实施计划](../versions/mvp-delivery-plan.md#2-v00独立环境与关键风险开发验证)。专属环境、隔离数据库和本地研究探针已有验证；数据库当前已停止，公网展示与发布未获授权。

## 版本和来源

- 实测主机 macOS 27.2.1 arm64、conda 26.3.2、Docker 29.5.3、Compose 5.1.4、Node 22.23.0 / npm 10.9.8；可用磁盘约 439 GiB。内存未获操作系统查询权限。
- Conda 官方 `pkgs/main` 解析到 `python 3.12.14 h64886fc_0`、`pip 26.2.2 pyhc872135_0`，首次事务回滚；后续专属前缀创建成功，实际锁见下。Python/PyTorch 版本是 Lead 基线；未安装任何前后端业务框架。
- PyPI 官方查询到 macOS arm64/CPython 3.12 的 `torch 2.14.1` wheel SHA-256 `420dbf314c180ee4b86e9bc00aee5746a7d6e5bacdd7df925af671ed393f0b2e`，`Pillow 11.3.0` wheel SHA-256 `921bd305b10e82b4d1f5e802b6850677f965d8394203d182f078873851dada69`。已按锁重建独立环境，并用该环境完成 v0.15 本地 CPU 探针。 [PyTorch 官方版本说明](https://pytorch.org/get-started/previous-versions/)
- 官方镜像 `postgres:17.12-bookworm` 的 registry manifest 包含 linux/arm64/v8，子清单 digest `sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d`；使用该 digest 固定平台镜像。实际 `docker pull --platform linux/arm64` 成功；`docker image inspect` 返回 linux/arm64 和同一 digest。已完成隔离容器测试并停止；不绑定宿主端口。

## 环境安装与重建（macOS arm64）

首次创建 `.v00/env` 因登记文件不可写回滚，原日志 `.v00/conda-create.log` 保留。以下脚本从仓库根目录执行，只接受 `storage/probes/v00/` 下尚不存在的新目录；它创建项目内 condarc 和空缓存、按官方 conda explicit URL 建环境，从官方 PyPI 无缓存下载 `scripts/probes/v00/locks/pip-versions.lock` 指定的全部 wheel，逐一按 `scripts/probes/v00/locks/wheel-sha256.lock` 校验后离线安装，再执行 `pip check` 与合成探针。`CONDA_REGISTER_ENVS=false` 仅关闭本命令的全局环境登记；不更改 HOME、全局设置或权限。需要 macOS arm64、conda 及网络；不可覆盖已有目录。

```sh
cd /Users/winkle/project/medical_ai/medical-vision
mkdir -p storage/probes/v00
bash scripts/probes/v00/rebuild.sh storage/probes/v00/my-new-rebuild
```

该目录中的 `rebuild.log` 记录 PyPI 下载 URL、校验及结果。conda explicit 锁记录工件 URL 和版本，未包含 conda 工件哈希。wheel 锁包含每项 SHA-256，其中已由 conda 安装且版本一致的依赖在离线安装时保留。首次脚本尝试 `.v00/clean-rebuild-20261113` 因 shell 进程替换受限而在安装前失败，未修改现有环境。完整重建使用 `.v00/clean-rebuild-20261113-b`，日志位于该目录。torch 提示缺少 NumPy，纯 tensor 合成探针不依赖它，NumPy 功能未验证。

## PostgreSQL 探针（仅本地隔离验证）

`deployment/v00/compose.yaml` 是单独的 Compose 项目 `medicalvision-v00-probe`、专属卷、容器内私有网络，没有宿主端口；仅探针库和探针表，不使用业务库。本轮已获专属探针凭据与卷授权，测试完成后容器已停止、专属卷保留。密码保存在仅此探针使用的受保护文件中；不要记录密码到仓库、命令历史或日志。建议获授权后，在忽略目录 `storage/local/probes/v00/pg-probe-password` 创建仅当前用户可读的专用随机密码文件，绝不打印或写入命令历史；预先确认该路径不存在，使用安全创建方式并验证文件属主和权限。此操作会创建新凭据，卷 `medicalvision-v00-probe_probe_data` 将承载仅本包的测试数据；删除该文件及仅此卷可回退，删除卷会丢失探针数据。当前专用文件已生成且被 Git 忽略；不得复制或输出凭据。以下变量中的密码文件路径必须为绝对路径：

```sh
export V00_PG_IMAGE='postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d'
export V00_PG_PASSWORD_FILE="$PWD/storage/local/probes/v00/pg-probe-password"
docker compose -f deployment/v00/compose.yaml config --quiet
docker compose -f deployment/v00/compose.yaml up -d
docker compose -f deployment/v00/compose.yaml ps
```

等待容器 healthy 后执行以下探针。连接通过容器内 TCP 和密码认证；不使用 trust 或默认密码。验证专属标记写入和读回后，重启容器，再次运行**只读**查询；随后停止并再次启动、再读一次：

```sh
docker compose -f deployment/v00/compose.yaml exec -T db sh -c 'PGPASSWORD="$(cat /run/secrets/probe_password)" psql -h 127.0.0.1 -U vision_probe -d vision_probe -v ON_ERROR_STOP=1' < deployment/v00/probe.sql
docker compose -f deployment/v00/compose.yaml restart db
# 等待 docker compose ps 显示 healthy 后再执行下一条。
docker compose -f deployment/v00/compose.yaml exec -T db sh -c 'PGPASSWORD="$(cat /run/secrets/probe_password)" psql -h 127.0.0.1 -U vision_probe -d vision_probe -v ON_ERROR_STOP=1 -c "SELECT marker FROM v00_probe WHERE marker = '\''vision-v00-isolation-probe'\'';"'
docker compose -f deployment/v00/compose.yaml stop
docker compose -f deployment/v00/compose.yaml start
# 等待 healthy，再重复上面的只读 SELECT。
```

停止并保留卷：`docker compose -f deployment/v00/compose.yaml down`。仅在确认不再需要本包探针数据后，`docker compose -f deployment/v00/compose.yaml down --volumes` 删除本项目专属卷；不使用全局 prune，不触碰其他项目。密码文件由其创建者按获批方式单独删除。已执行健康、TCP 错密拒绝、正确认证、写读、重启及停启读回；重启后仍需等待 healthy 才查询。首次默认初始化的回环连接为 trust，已发现并删除该次新建测试卷，现行配置以 SCRAM 重新初始化并验证错密拒绝。

## 本地种子（独立探针专用）

仅供 `medicalvision-v00-probe` / `desktop-linux` 的本地探针，不是业务登录或线上账户；默认不运行。包含 admin（admin 角色）和 testuser（user 角色），使用 Python 标准库 scrypt 随机盐哈希。数据库健康后，显式启用本地开关，分别在无回显提示中输入本地授权口令：

```sh
VISION_V00_LOCAL_SEED=1 storage/probes/v00/baseline/env/bin/python scripts/probes/v00/local_seed.py seed
VISION_V00_LOCAL_SEED=1 storage/probes/v00/baseline/env/bin/python scripts/probes/v00/local_seed.py check
```

重复种子不覆盖现有哈希或角色，角色冲突整批失败。短口令例外只限本地种子，正式密码至少六字符的产品要求不变。该脚本不提供业务登录或上线模式。

## 模型探针与三个独立准入门

许可及来源的当前核查由 Lead 维护于 [准备说明](../architecture/current-preparation.md)。三门分别确认：

1. **候选权重 + 合成体模**：确认该权重本地研究冒烟的权属与用途许可、manifest 和权重哈希后，才能运行下方固定合成输入探针。
2. **候选权重 + 一张真实图**：另需明确单图来源、非敏感/去标识状态、使用许可、用途与本地处理授权、文件格式/尺寸及散列；获准后制定限定该文件的只读校验、EXIF/灰度/双线性缩放与推理方案。本轮仅对已授权且固定哈希的 NIH 单图完成本地验证，不开放通用输入路径。
3. **五张公网展示**：分别核实每张的来源、展示与再分发许可、去标识及相应发布授权；前两门通过不能代替此门。

先确认并记录 v0.15 权重用于本地合成冒烟的许可。以下命令使用已验证的重建环境和获准只读权重路径。若重建目录不同，将命令中的前缀替换为该目录下的 `env`。

```sh
storage/probes/v00/baseline/env/bin/python scripts/probes/v00/model_probe.py --manifest /获准路径/final.manifest.json --weights /获准路径/final.weights.pt --license-confirmed
```

程序核验固定 manifest/权重/合成图 SHA-256 和模型合同，以 `weights_only=True, map_location=cpu` 加载并严格检查张量键、形状、类型与有限性。该命令使用本项目合成体模，经 EXIF 方向修正、灰度和双线性缩放至 224×224，再除以 255，CPU 重复两次，容差 1e-6。合成封套的格式、元数据、缺键、形状、dtype、非有限值及损坏图测试通过。分数未经校准，仅用于研究。

只清理本包：在确认无需保留排障日志与缓存后删除本次生成的 `storage/probes/v00/` 下的重建目录；它不包含其他项目。不得删除其他 conda 环境、镜像或卷。

本轮固定候选权重与合成体模及指定 NIH 单图各完成本地 CPU 双次推理，结果见 TASKS。单图依据 NIH 来源记录及哈希核验、PNG 元数据和人工全帧检查；人工检查不保证识别所有潜在标识。受控入口 `scripts/probes/v00/real_single_probe.py` 只接受固定路径及哈希，不提供通用图像接口。
