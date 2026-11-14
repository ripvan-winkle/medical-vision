# O02-01 Dev 本地复验

2026-11-14。候选为当前未提交工作区，[文件散列清单](candidate-manifest.json)绑定 Owner 原验收清单的 46 个文件；仅 `Images.tsx`、`Images.test.tsx` 和 `style.css` 与原清单不同。此为 Dev 自测，待 Lead 独立复验及 Owner 签收。

使用项目专属隔离 PostgreSQL、图片卷和临时账号，以三张无真实影像的四角颜色标记 PNG 测量：[横图 800×200](landscape.png)、[方图 1024×1024](square.png)、[纵图 200×800](portrait.png)。1024 方图补验使用独立端口 15174/18184 的专属服务；测试代理将 Origin 改写为后端允许的本机测试 Origin，不用于验证 Origin 安全配置。确认页与记录详情在 1440×900、390×844 各测三种图，首次加载及放大到 125%、拖移 35×25 后复位。以下是首次和复位后相同的图像尺寸，单位 CSS 像素；每组图片四边均在区域内，长宽比与原图一致。可视区域分别为 768×520 和 358×360。

| 两页面共同结果 | 横图 | 方图 | 纵图 |
| --- | --- | --- | --- |
| 1440px 图片尺寸 | 768×192 | 520×520 | 130×520 |
| 390px 图片尺寸 | 358×89.5 | 358×358 | 90×360 |

每组的图像/容器完整坐标、原图尺寸、首次/放大拖移/复位 `transform` 见 [确认桌面](confirm-1440.json)、[确认窄屏](confirm-390.json)、[详情桌面](records-1440.json)、[详情窄屏](records-390.json)。截图以 `页面-宽度-比例-initial.png` 与 `页面-宽度-比例-reset.png` 命名，例如[确认页桌面方图初始](confirm-1440-square-initial.png)、[确认页窄屏纵图复位](confirm-390-portrait-reset.png)、[详情页桌面纵图初始](records-1440-portrait-initial.png)、[详情页窄屏横图复位](records-390-landscape-reset.png)。每一张对应截图均在本目录；只包含合成夹具和临时测试账号。按测量矩形在 24 张截图的四角取样，四种颜色标记均可见；这是合成夹具的显示验证。

- [同身份重验与确认页视口变化](revalidation-resize.json)：受控 focus 触发一次真实会话重验，勾选和 125%/拖移保持；另[等待成功响应结束](same-identity-complete.json)后确认勾选和缩放保持；视口从桌面切到窄屏后重置为完整适应。详情页从窄屏切到桌面也[重新适应](record-resize.json)。这不是操作系统真实切窗事件验收。
- 浏览器实际换图后新图勾选为 false，transform 为单位矩阵；移动临时私有测试图模拟加载失败，勾选后仍禁止确认，[失败提示](image-error.png)可见，恢复文件后重试成功。
- 浏览器键盘输入临时账号、Tab 到密码、Enter 登录；从已勾选复选框按 Tab 聚焦确认按钮后 Enter 创建记录，均通过。未测试真机、读屏器或真实输入法。
- 前端 lint/typecheck、28 项测试及 build 通过；后端 Ruff/mypy、26 项测试通过，保留既有 TestClient 弃用警告。隔离容器、专用卷及随机凭据在交付前清理。没有运行模型、处理额外真实影像或修改 Owner 原报告。
