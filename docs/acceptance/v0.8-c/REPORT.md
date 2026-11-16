# v0.8 C 首批 · Dev 实测交付

2026-11-16。本记录交 Lead 独立复核，不代表 C 或 G2 整体验收。范围为当前候选的合成安全、隔离备份恢复、桌面与窄屏基础体验；采用 EXP-004/005/006/009/010。未使用真实样例、CV、Qwen 或外发数据。

## 候选与隔离

- HEAD `34220d0c84b541d9a2abd53bc7ce8c186276b430` 为 B 文档归档；`git diff 3f1b92e -- apps/api apps/web` 为空，业务候选为 `3f1b92e12dbd973f45e59a50b54dfef9950ad0b5`。从当前源码重新 `npm run build -- --outDir ../../storage/local/v08-c/rebuild --emptyOutDir`，与实际服务字节散列一致：JS `index-7yG7FYcj.js` `e6508eec3c2bb936f84f2c4d11a9e0e85ffd9041b9a9b74ab9e5a15cab1aaf90`；CSS `index-4mdcQX-A.css` `26e2ce8969409e39eb0fda9aaaab6de4ba5c43c6f051072e71043be1bc72dcbb`。15152 HTTP 的 CSS 散列也一致；后端实际运行当前 `apps/api/src` 和本地锁定 Python 环境。
- 新建容器／卷 `medicalvision-v08-c-source` / `medicalvision-v08-c-source-data` 和 `medicalvision-v08-c-restore` / `medicalvision-v08-c-restore-data`，源库 15451、恢复库 15452；源 API 18251、恢复 API 18252，独立 Web 15152。仅新源库应用现有迁移，版本 1–6；恢复目标初始 public 表数 0，未执行迁移。源库有 3 个专用用户、1 输入、1 记录、1 Run、2 正式版本和 2 个 Check。
- Web 使用唯一 `vision-v08-c-isolated.localhost` 主机隔离浏览器 Cookie；本地代理只为该主机／Origin 转发到 18251 并映射后端硬编码的本机可信来源，是**隔离测试装配**，不作为生产跨源安全证明。A、B 为新受邀 user，admin 为无任何对象归属的新管理员；凭据只存在权限受限的本包忽略目录。
- 96×80 合成体模 SHA-256 `d9394d9bf2faa0e9fbf0efd34b5565e60a82f509003b37792fa56378874253a3`，白名单运行使用本地合成 CV 和解释替身。首次种子脚本因将 `check` 包装误读为顶层状态而停止；检查数据库仅有 v1 后，用后续脚本从现有对象继续建立 v2，没有重建或重复 Run。最终两版 Check 均完成。

## 会话与对象访问

[security-matrix.json](../../../storage/local/v08-c/evidence/security-matrix.json) 为本地合成测试证据：对同一 A 对象的记录、记录源图、输入源图、Run、v2 历史、固定报告 snapshot、导出前 access 共 7 个真实 HTTP 入口，A 均为 200，B 及无归属 admin 均为 404，匿名均为 401。仅对新建的一个 A 测试会话调用 logout，并在新客户端重放原不透明会话，7 个入口均为 401；仅对另一专用会话在服务端定向设置已过期，7 个入口均为 401。操作未涉及其他用户或会话。access 是导出前的真实授权检查；跨账号并未实际生成导出文件。

Ego Lite 专用空间 42 使用 A：打开固定 v2 后由同一专用浏览器的第二页调用真实 logout，回到原页后固定报告正文与下载按钮消失、登录页出现。再新建 A 专用会话，打开同一固定报告，服务端定向使该会话过期；点击页面下载 JSON 后旧预览／按钮消失，登录页出现。随后登录 B，直达 A 报告地址，页面显示“访问权限已变化，请返回历史重新核对”，未显示旧报告内容。页面导航、表单及导出按钮部分通过 DOM 激活；不是自然鼠标全链。

**证据边界**：本轮没有重新构造受控迟到响应，也没有独立验证自然切号的首帧；v0.7 D 的真切号、到期和两版往返仅作为既有基线，不把它们冒充本次候选时序证据。原生浏览器 B 切号路径、跨设备和真实外部身份未覆盖。

## 数据库与私有文件同一时点恢复

源 API 完全退出、专用夹具停止写入后，在独立源库上执行 `storage/envs/api/bin/python storage/local/v08-c/backup_restore.py`：Docker 内运行 `pg_dump -Fc --no-owner --no-privileges` 到私有 `backup/database.dump`，紧接着复制源私有图片目录；该期间没有可写源 API，且专用库无其他测试写入。脚本确认恢复库初始 0 表，再以 `pg_restore --exit-on-error --no-owner --no-privileges` 导入独立空库，并将备份文件复制到另一私有根；两库从未共享卷或文件根。该脚本为一次性命令，现有备份或非空恢复库时不可直接重跑。此次本机备份 0.122 秒、恢复 0.098 秒，分别为小型合成数据耗时，不代表真实数据规模的 RTO。

- DB dump SHA-256 `cb4056f8f8766d99b0724034e89a16971356b94d9b93bf40a366c16d86f0f3b0`；源私有图、备份图、恢复图及源／恢复 API 实际图像字节 SHA-256 均为 `d9394d9bf2faa0e9fbf0efd34b5565e60a82f509003b37792fa56378874253a3`。
- 恢复 API 用恢复库的新连接和另一文件根启动。A 重新登录后，源／恢复两侧 Run Evidence、v1/v2 历史和各自所选 Check 的报告 snapshot 完全相等；均为已完成 Check，版本与 Check ID 分别绑定。五项原值及 E3 缺失包含在相等的 Evidence/snapshot 内。恢复后 B 与无归属 admin 访问版本、报告 snapshot/access 和源图均为 404。
- 证据 `storage/local/v08-c/evidence/backup-restore.json`、`verify-restore.json`、`fixture-ids.json`，实际 dump、图片与专用凭据均在 Git 忽略目录，未提交。`storage/envs/api/bin/python storage/local/v08-c/verify-restore.py` 可在两个专用 API 均运行时重验；不要将其目标改为开发库。

## 浏览器基础体验

Ego Lite 空间 42，仅访问 C 独立主机；桌面 1440×844、390×844 使用设备仿真。工作台、记录列表、历史列表、报告入口及实际打开的固定 v2 在两个视口的 `documentElement.scrollWidth` 均等于视口宽度。390 下通过 DOM 激活菜单，弹出的导航包含影像记录；从已打开固定报告通过页面返回历史版本，两种视口均成功。工作台无图时提交显示“请先选择一张图片”，只观察到错误提示，没有验证错误自动获得焦点。窄屏报告和桌面报告截图在 `storage/local/v08-c/evidence/report-390.png`、`report-1440.png`；核对 390 图可见报告、选择和换行，不能据此声称完整视觉签收。

原生键盘 Tab（非 DOM 点击）：桌面报告页先经过导航、收起导航、工作台、用户菜单，再到返回历史、Check 选择、切换预览、下载 JSON、打印；390 报告页经过打开菜单、工作台、用户菜单，再到上述报告控件。上述控件均观察到 `:focus-visible` 和非 `none` outline；390 工作台首个 Tab 的菜单按钮实际为 3px 实线焦点，截图 `focus-menu-390.png`。移动菜单打开、报告选择／返回及空输入提示是 DOM 激活；未把它们称为自然指针或键盘全链。

## 复核、限制与资源

- `source storage/local/v08-c/env-source.sh && storage/envs/api/bin/python storage/local/v08-c/security.py` 可重新执行对象矩阵；脚本会创建额外的专用测试会话并只过期其中一条。合成账号、备份、截图和脚本属于本地忽略产物，具体证据与密钥不进 Git。`security.py` SHA-256 `a409bd8a7fc10f6d1a92b7e1a168d2be01b536142ad5b295b8c98377b098d37a`；`verify-restore.py` `3c3f63f70ca502e5e49a2eed1983a262a64ffcd1188ea227ca1a85e9e6cbcf1d`；一次性备份脚本 `abee2983a2f612e12f18f8a29804de3954f278a72032d7407a86086356cb0552`。
- 当前源／恢复 API、代理和两个新数据库均保留运行，Ego 空间 42 保留两页供 Lead 复查。复核后只停止本包 API 18251/18252、代理 15152，再执行 `docker stop medicalvision-v08-c-source medicalvision-v08-c-restore`；保留卷和私有证据。不得停止既有 B 服务或触碰开发库 15432、历史库 15437。恢复库没有经过业务迁移。
- 真实设备软键盘、完整读屏与自然鼠标／键盘全路径、选中错误后的焦点定位、屏幕阅读、真实环境资源规模恢复及 Owner 最终视觉待验。工作台 Enter 专项已移除，断网续做仍暂缓。本轮没有发现需修改业务代码的确定回归；未暂存、提交、推送、发布或进入 D。

## Lead 独立复核

**C 首批已执行的合成安全、备份恢复和基础体验用例通过复核。** 按 EXP-004/006/009/010 核对候选应用、部署和项目脚本与 `3f1b92e` 一致，冻结构建 JS/CSS 与记录相符，15152 的实际 CSS 散列与构建相同。

- **会话与对象权限。** 独立复跑七个真实 API 入口，A 为 200，B 和无归属 admin 为 404，匿名为 401。自测探针把撤销后的 Cookie 设给了 `127.0.0.1`，请求目标是专用 `.localhost` 主机，原 401 无法单独证明会话已撤销。已修正本地探针并补测，在同一探针客户端携带同一专用 Cookie，退出前七处为 200，退出后七处为 401。修正后的矩阵也验证定向到期的七个入口为 401。产品代码未变。新探针 SHA-256 `325ffdb5404a547e6efb2e8ca31a536e280342295df4a845271109317ed58259`，独立前后状态在 `storage/local/v08-c/evidence/lead-security.json`。旧预览与导出按钮清除沿用 Dev 的 Ego 现场证据。
- **备份恢复。** 复核数据库 dump 和源、备份、恢复三份图片散列，均与对应记录一致。独立调用恢复 API 复验真实登录、v1/v2 历史和所选 Check、五项 Evidence 与源相等，实际源图字节散列一致。恢复后的 B 和无归属 admin 仍被拒绝。备份与空库导入使用 Dev 已完成的同一批物理产物。
- **基础体验。** 核对 1440px 与 390px 的四页宽度数据和 390px 报告截图，四页均未发生根级横向溢出。菜单、历史返回与空输入提示采用 Dev 页面证据，报告控件的原生 Tab 及可见焦点范围按上文。完整交互链、错误焦点定位、支持设备真机及 Owner 最终视觉仍待验收。

本批保留 v0.7 D 的迟到响应和自然切号证据边界，C/G3 整体仍开放。首批专用 API 18251/18252、Web 15152 和两个 PostgreSQL 容器已停止，原卷、证据及 B 的 15149 服务保留。工作台 Enter 专项移除，断网续做暂缓。

### C 首批复盘

- 会话撤销探针须先在同一请求客户端证明原 Cookie 可用。保留同一会话撤销前后的响应，避免把未携带凭据产生的 401 当成撤销成功。
- 数据库与私有文件应在同一停写窗口备份，恢复到独立空库和另一文件根。读回历史、Checks、原值和图像之后再用异号及无归属管理员复验。
- 桌面及窄屏分别记录布局、可信键盘事件和 DOM 激活。错误文案出现后还需记录焦点所在位置及纠错路线。
