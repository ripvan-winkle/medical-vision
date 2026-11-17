"""Publish only redacted links and explicit commands, never accounts or file paths."""
import json
from pathlib import Path
from v081_fixtures import private_json
ORIGIN='http://vision-v081-acceptance.localhost:15190'
CMD='bash scripts/acceptance/v081.sh '

def publish(root):
    private=json.loads((root/'scenes.json').read_text());s=[]
    def add(id,title,description,steps,links,commands=()):s.append(dict(id=id,title=title,description=description,steps=steps,links=[{'label':a,'url':b} for a,b in links],commands=list(commands)))
    add('S01','身份、受邀与账号隔离','review_a 为普通验收用户；review_admin 为管理员；review_b 初始无记录。密码由 Owner 安全交付。',['先用普通 A 登录；受邀功能换 admin，在用户管理创建新账号并复制单次设置码，再退出到首次设置页。','管理员并无其他用户研究访问权。用 B/admin 访问 S04 中 A 的结果链接，应拒绝。','到期场景先登录 A，再执行 expire-a；重新加载应要求登录。执行 slow-login 后的一次登录延迟3秒，检查按钮防重。'],[('登录','/login'),('受邀首次设置','/setup'),('管理员用户列表','/users')],[CMD+'fault expire-a',CMD+'fault slow-login'])
    add('S02','输入、五样例与完整新建流程','主站工作台五张已批准真实样例可执行本地真实 CV 与百炼解释（用户已授权）；下载区另外提供明确标识的合成上传图用于无费用界面验证。',['真实流程：选择工作台五张样例之一，确认建记录，再手动启动研究；本地运行 CV 后发送五项结构化证据给百炼，原图不外发。合成流程：下载 PNG/JPEG 并上传。','三比例图可验证适应/复位四边完整。任何非本包登记的随机上传不会被偷偷作为合成图运行。','已有真实七格请看下方 S08，来源许可审阅手册 B08。'],[('工作台','/'),*[(f'下载 {n}',f'/acceptance/materials/{n}') for n in ['png.png','jpeg.jpg','wide.png','tall.png','square.png','invalid.png','over-10mib.png']]])
    add('S03','确认前模型信息的三种状态','三个站使用同一专用验收库和账号，配置状态不同。这里只审确认前信息，不启动真实模型。',['在每个站登录 A，选择样例，进入确认页读取模型/预处理说明。','主站配置为可识别的真实模型候选，15191缺失、15192无效；确认只创建待分析记录，实际执行结果在显式启动后核对。'],[('可识别候选站',ORIGIN+'/'),('配置缺失站','http://vision-v081-acceptance.localhost:15191/'),('配置无效站','http://vision-v081-acceptance.localhost:15192/')])
    titles={'success':'完整成功结果','missing_score':'五项缺项','partial':'CV/Evidence已就绪，解释待恢复','fail_prepare':'准备阶段失败','fail_cv':'CV失败','fail_evidence':'Evidence阶段失败','fail_explanation':'解释失败，可重试','fail_check':'仅运行核对失败，仍可复核保存'}
    add('S04','结果布局、五阶段与失败恢复','下列是明确标识的合成预置状态，真实应用处理后续复核/保存与重试。',['用 A 登录后依次打开。解释/运行核对失败不应抹掉已有证据。','对失败项点击重试后，该记录会改变；原始场景不自动重置，避免覆盖你的验收成果。'],[(titles[n],r['route']) for n,r in private['S04']['runs'].items()])
    add('S05','草稿、双页冲突与丢失回执','草稿已同步记录和双页竞争记录已准备。故障指令只作用本环境下一次匹配请求。',['打开草稿场景，看同步状态，改字同步并刷新读回。','冲突场景在两个标签打开同一链接；分别编辑，同步第一份后再同步第二份，核对保留与冲突提示。','回执演示：先输入变更，再运行对应 fault 命令，然后点击同步草稿或正式保存；若先显示“身份服务暂不可用”，点击重试恢复；应用会查询原操作，或显示“查询原操作”按钮。恢复后检查已同步/已保存及内容不变，不能直接重复造版。'],[(n,r['route']) for n,r in private['S05']['runs'].items()],[CMD+'fault draft-receipt',CMD+'fault save-receipt',CMD+'fault clear'])
    add('S06','两版、多次检查、报告与影像缺失','history 已保存两版，第二版含失败与完成两次 Check；长短报告已生成正式版本。',['打开对应结果顶部历史/报告入口。旧版只读，显式选版本和 Check 后查看报告或导出。','缺图记录初始影像已隔离，运行 image-show 恢复；需再次演示时用 image-hide。','新保存版本的 Check 失败：先运行 version-check-fail，然后改字并保存；正式版本应保留，随后在页面重试检查。'],[(n,r['route']) for n,r in private['S06']['runs'].items()],[CMD+'fault image-show',CMD+'fault image-hide',CMD+'fault version-check-fail'])
    add('S07','空列表、分页、读取失败与重启','A 有多于一页记录；B 初始为空。停止再启动保留账号、记录和你保存的版本。',['用 A 看分页，再用 B 看空列表。','用 A 登录，运行 records-error，再进入记录列表，应见可重试错误。','重启前记下所选记录/版本/Check，执行 stop 再 start，重新登录对照读回。','30天草稿到期演示仅作用预置 draft 场景：执行 draft-expire 后刷新；原正式版本不会删除。'],[('记录列表','/records')],[CMD+'fault records-error',CMD+'stop',CMD+'start',CMD+'fault draft-expire'])
    history=private.get('historical_real',[])
    add('S08','已有七组真实结果回看（历史证据）','五样例＋PNG＋JPEG 的已获准历史真实结果导入本专用库；原始分数与解释保留，新对象ID与原Run对应另有记录。这些是历史导入，主站新运行的五样例另外登记真实调用。',['用 A 登录逐条回看五项、真实模型/解释来源。图片、解释和Evidence源自本项目先前已验真的同一组结果。','可在本地继续人工复核和保存；这验证当前页面处理既有真实结果，不等同于本次又跑了七次真实模型。'],[(r['name']+' · 历史真实导入',r['route']) for r in history])
    live=root/'owner-real-probe.json'
    if live.exists():
        info=json.loads(live.read_text())
        if info.get('state')=='succeeded':add('S09','Owner 本次真实样例预检','2026-11-17 本站实际新跑样例1：真实本地CV、非合成Evidence、百炼解释及工程核对成功；新增1次外部请求。',['可先打开此记录确认真实影像和来源，再从工作台自行选择其他样例跑流程。'],[('本轮真实样例1结果','/runs/'+info['run_id'])])
    private_json(root/'scenarios.json',{'candidate':'41a8d9e application + local review harness','scenarios':s,'new_external_calls':'See local status / external-ledger.json; credentials never published','ready_scope':'local user review, synthetic scenarios and imported historical evidence'})
    print('Published scene links (no credentials)')
