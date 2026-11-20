# MVP A 包 · 重点项解读 Dev 自验

基线 `e2e80b2`，主目录 `dev`。范围为 PRD R05、R07、R08 及 Owner 审计 P15、P20、P35。候选留本地待 Lead 独立验收。

普通本机解读直接使用同一次 Run 的 Evidence 及服务端给出的重点项顺序。逐项显示四位分数、入选原因及原标注，并从同一区域打开全精度值或同片原标注。没有可对照的资料时明示未提供。共同限制集中在「依据与限制」。完整五项入口、已保存机器原稿和句序散列仍走原路径。新显示文字未注册为机器原句。

## 实测

独立本机普通 API 和 PostgreSQL 中，用五个获准样例实际运行冻结 CV。各次五项全精度原分与 v0.24 记录逐项相同。Ego Lite 在隔离会话读取全部五例的默认解读，共 10 个重点项；每项都核对分数和两类来源入口。

| 样例 | 服务端入选顺序 | 核对 |
| --- | --- | --- |
| 1 | E4、E5 | E4 是最高响应，E5 大于 0.5，原资料未列两项。 |
| 2 | E1、E3、E4、E5 | E3 四位 `0.6880`，原资料标有胸腔积液。点证据后展开来源详情核到全精度 `0.6880325675010681` 与本次视觉模型。E4 四位 `0.9316`，为本次最高响应。打开 E4 原标注抽屉核对原资料未列气胸。 |
| 3 | E1 | 最高响应 `0.1105` 仍入选，原资料标记无发现。 |
| 4 | E5 | 最高响应 `0.2876` 仍入选，原资料未列肿块。 |
| 5 | E1、E3 | E1 是最高响应，E3 大于 0.5，原资料未列两项。 |

样例 2 在桌面 1246px 和 390px 复验。390px 下重点项区域内容与容器宽度均为 366px，各按钮保持在视口。新增前端用例覆盖样例 2 的 E3/E4 文案和历史可引用原文、两种来源抽屉、最高低于和恰为 0.5、非最高且恰为 0.5 的排除及有缺项的上传。既有用例覆盖五项全缺、句旁回证、引用和报告。真实本机旧报告只读快照与 v0.42 冻结 SHA-256 `9524e83849898dc5d823bd3deb88a201e4b5450565132014619b71600c2ce5cc` 一致。旧报告证据来自 API 回读和前端回归，本轮浏览器未重新生成 PDF／JSON 实物。390px 为模拟视口，未测试真机或外部解释。

## 复验入口

- 变更为 `apps/web/src/Research.tsx`、`ResultOverview.tsx`、`SampleLearning.tsx` 与 `Research.location.test.tsx`。Lead 任务板改动保留。
- 独立站为 `http://127.0.0.1:15184`。基础入口、运行号及截图在 `storage/mvp-a-dev/evidence/`，其中 `runs.json` 是五例索引，`ego-browser.json` 是核对记录，另有 `sample2-desktop.png`、`sample2-390.png`。一次性账号留在该站后端私有目录。
- 前端 301 项、后端分数／核对合同 14 项通过。类型检查、lint、构建、diff 检查通过，构建有现有大包提示。本轮 A 包没有对外生成请求。

```sh
npm --prefix apps/web run typecheck
npm --prefix apps/web run lint
npm --prefix apps/web test
PYTHONPATH=apps/api/src storage/envs/api/bin/python -m pytest -q apps/api/tests/test_v03_contract.py
source storage/v42-acceptance/api-env.sh
storage/envs/api/bin/python docs/acceptance/v0.43/read_only_regression.py \
  | diff - docs/acceptance/v0.43/ordinary-regression-evidence.json
```
