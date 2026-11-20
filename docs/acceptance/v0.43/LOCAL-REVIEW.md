# v0.43 本机复验

从主目录 `/Users/winkle/project/medical_ai/medical-vision` 的 `dev` 执行，普通启动和 Owner 回访沿用 [README](../../../README.md#integrated-acceptance)。候选以 `a4a8812` 加本目录材料交付。

## 患者级准入

```sh
python3 docs/acceptance/v0.43/recount_admission.py ../medical-imaging-data storage \
  | diff - docs/acceptance/v0.43/admission-evidence.json
```

程序复用 v0.41 的冻结抽样、排除规则和盲参考工具。新增历史评测的来源链 在聚合文件的 `additional_legacy_evaluations` 中。按 `input_paths_relative_to_data_root` 可定位九份新核材料，逐项 SHA 及队列患者交集同处可见。参考查找范围为数据根和 Vision 存储，按命名定位已知 CSV、常见数据工件和 VinDr-CXR 名称，略过图片目录及依赖树。它不解包未知档案或读取专家标签；发现候选文件时应转人工复核授权和来源。

后续获得授权材料后，由保管方确认患者和索引片、成人 PA、历史及跨来源相交，在受控本机映射至 [v0.41 输入列规范](../v0.41/LOCAL-REVIEW.md)。开发侧只接收获准的开发判读和最终测试的聚合缺口。

## 普通入口与同一报告只读对照

运行前需要 v0.42 专用 PostgreSQL 及其本机私有配置。脚本会校验目标端口和固定 Run／版本／Check，只跑进程内 GET，复用已签收快照的 SHA-256。

```sh
source storage/v42-acceptance/api-env.sh
storage/envs/api/bin/python docs/acceptance/v0.43/read_only_regression.py \
  | diff - docs/acceptance/v0.43/ordinary-regression-evidence.json
```

样例 2 的联合验收继续用 [v0.42 本机站和账号入口](../v0.42/LOCAL-REVIEW.md#本轮独立环境)。Vision Run 的已核两轮保留在 v0.42 原站和接受报告中，由 medical-llm Lead 对照其最终候选。无需从 Vision 增发或重试模型问答。

```sh
PYTHONPATH=apps/api/src storage/envs/api/bin/python -m pytest -q \
  docs/acceptance/v0.41/test_e3_audit.py apps/api/tests/test_e3_signed.py \
  apps/api/tests/test_research_generation.py apps/api/tests/test_v09_knowledge.py
npm --prefix apps/web test -- Research.numeric.test.tsx Research.test.tsx \
  Report.test.tsx RevisionHistory.test.tsx Followups.test.tsx TrialExplanations.test.tsx
storage/envs/api/bin/ruff check docs/acceptance/v0.43/*.py
shasum -a 256 -c docs/acceptance/v0.43/candidate-sha256.txt
```
