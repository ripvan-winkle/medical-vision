# v0.50 本机重启与回退

## 日常重启

1. 使用本机 Medical LLM 持久入口启动知识增强，等终端确认就绪。有需要时在 Medical LLM 仓根目录运行 `conda run --no-capture-output -n medical python -B docs/local-notes/vision-invited-learning/run.py`。
2. 回到 `/Users/winkle/project/medical_ai/medical-vision` 的 `dev`，按 [统一启动](../../../README.md#integrated-acceptance) 启动 PostgreSQL、Vision API 和 Web。API 读取已有的本机私有配置。前端已经运行且源码同步时，可复用 Vite 进程。
3. 打开 [15173](http://127.0.0.1:15173/)，用普通受邀账号打开自己的内置样例，在追问栏核对双路。`/api/ready` 只证明 API 与数据库就绪。遇到待回执先点「查看原操作回执」；服务未恢复时可用本机资料继续。回执明确找不到时，可主动提交新问题。

## 隔离回退

回退应用基线为 `acc9f58`，数据库版本为 `026`。本轮用同一份成套恢复库验证了候选换回基线后，可以读回候选的新报告和已有报告。

1. 停止隔离副本应用，确认写入连接归零。核对数据库转储与对应影像归档来自同一个静止窗口，并校验清单摘要。
2. 在独立空库及空影像根恢复两件备份。先按 [工程验收记录](LEAD-REPORT.md#成套备份还原和应用回退) 用候选复查旧报告、影像字节和本人归属，再换回基线源码或已验证的基线镜像启动隔离应用。
3. 复读旧、新报告的 Check 与 JSON，校验影像字节以及异号访问拒绝。对应报告通过后可回到候选代码，并继续使用该套恢复材料进行复验。

演练限定独立数据库和影像根。生产运行包的维护窗口、备份恢复和上线责任按 [生产运行包 B](../../deployment/production-package-b.md#一致性备份与隔离恢复) 办理。
