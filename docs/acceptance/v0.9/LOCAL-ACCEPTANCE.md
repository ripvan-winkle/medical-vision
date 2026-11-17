# Medical Vision v0.9 本机验收

本版已由助手在隔离环境代验。以下步骤用于本地复现。测试账号、数据库和数据由运行者本机配置。 [Lead 复核](LEAD-REPORT.md)

## 分终端启动

1. 启动本机已准备的独立 PostgreSQL 容器，确认已执行现行迁移并初始化专用账号。
2. 启动 API。激活项目现有 Python 环境并设置独立的 `VISION_DATABASE_URL`、图像目录、样例清单及对应权重和 CV 运行器。普通入口使用现有运行配置，拒绝验收故障配置。
3. 启动 Vite。在普通开发端口打开 [影像工作台](http://127.0.0.1:15173/)；[就绪检查](http://127.0.0.1:15173/api/ready)返回 ready 后登录。

**后端终端，从仓库根目录执行**

```bash
export VISION_LOCAL_HTTP=1
export VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export PYTHONPATH="$PWD/apps/api/src"
python -m uvicorn medical_vision_api.ordinary:create_ordinary_app --factory --host 127.0.0.1 --port 18181
```

**前端终端**

```bash
cd apps/web
npm run dev
```

如已部署本版专用验收站，使用对应的账号、数据库和绑定端口。隔离 Vite 配置使用 `15194` 转发到 `18194`。本机私有凭据和样例数据随验收环境保留。

## 用户操作

- 打开本人已分析的获准样例。核对五项分数及未校准说明，逐项打开知识抽屉和原文。关闭后打开下一项；桌面和 390px 均可操作。
- 用合成 PNG 和 JPEG 检查预览、来源与确认。勾选前「开始分析」禁用，勾选本身不启动分析。坏文件提示后可重选。
- 回看已保存版本，选择对应 Check 后打开固定报告，对照备注和 JSON。用另一测试账号打开该 Run 时应拒绝访问。
- 在独立故障配置核对未配置、缺项、读取失败及显式重试。普通入口用于正常主链，已存样例直接回看即可。
