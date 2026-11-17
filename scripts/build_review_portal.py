"""Build a loopback-only review portal from approved docs; never copy storage secrets."""
from __future__ import annotations
import argparse
import hashlib
import html
import json
import re
import shutil
from pathlib import Path
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'
REVIEW = DOCS / 'acceptance/v0.8.1-user-review'
CSS = '''*{box-sizing:border-box}body{margin:0;background:#f5f7fa;color:#19283c;font:16px/1.75 system-ui,sans-serif}header,main,footer{max-width:1160px;margin:auto;padding:24px}header{background:#fff;border-bottom:1px solid #d9e1ea}h1{font-size:28px;line-height:1.3}h2{font-size:22px}h3{font-size:19px}a{color:#175bb1;text-underline-offset:3px}nav{display:flex;gap:16px;flex-wrap:wrap}.notice{border-left:4px solid #b46b18;padding:12px 18px;background:#fff7e8}.card,article{background:white;border:1px solid #dae1e9;border-radius:10px;padding:24px;margin:18px 0;scroll-margin-top:16px;min-width:0}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}.grid article{margin:0}img{max-width:100%;height:auto;display:block;margin:12px auto}.grid img{height:300px;object-fit:contain}dt{font-weight:650;margin-top:16px}dd{margin:4px 0 12px}input,select,button{font:inherit;padding:9px;border:1px solid #b9c7d9;border-radius:6px}input[type=search]{width:380px;max-width:100%}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef2f7;padding:16px}code{overflow-wrap:anywhere}table{width:100%;border-collapse:collapse;display:block;overflow:auto}td,th{padding:10px;border:1px solid #d9e1ea;text-align:left;vertical-align:top}p,dd,li{overflow-wrap:anywhere}small,.muted{color:#526478}.tag{font-size:14px;border-radius:6px;background:#eef3f9;padding:4px 8px}.excluded{background:#f6f6f6}summary{cursor:pointer;font-weight:600}section{margin:24px 0}.record{border-top:1px dashed #b8c5d5;padding-top:12px;color:#526478}@media(max-width:700px){header,main,footer{padding:16px}.grid{grid-template-columns:1fr}article{padding:16px}h1{font-size:24px}}'''


def e(value):
    return html.escape(str(value), quote=True)


def page(title, body, active=''):
    return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'+e(title)+'</title><style>'+CSS+'</style><header><nav><a href="/acceptance/">验收首页</a><a href="/acceptance/manual.html">功能审查手册</a><a href="/acceptance/prototypes.html">81 张原型图</a><a href="/" target="_blank" rel="noopener">打开应用</a></nav><h1>'+e(title)+'</h1></header><main>'+body+'</main><footer>仅本机验收 · PRD 为准 · P1/P2 不纳入本期 · 技术预审不代替用户审批</footer></html>'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,default=ROOT/'storage/local/acceptance-review/portal')
    parser.add_argument('--prototype-root',type=Path,default=ROOT.parent/'medical-imaging/docs/product/screens')
    args=parser.parse_args(); out=args.output.resolve(); source=args.prototype_root.resolve()
    out.mkdir(parents=True,exist_ok=True)
    rows=json.loads((DOCS/'versions/v0.8.1/prototype-checklist.json').read_text())
    manual=json.loads((REVIEW/'review-items.json').read_text())
    assert len(rows)==81 and len(manual['items'])==72
    for r in rows:
        p=source/r['image']
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=r['sha256']:
            raise SystemExit('原型原文件缺失或散列不匹配：'+str(p))
    (out/'prototypes').mkdir(exist_ok=True)
    for r in rows: shutil.copy2(source/r['image'],out/'prototypes'/r['image'])
    # Only reachable files under docs and explicitly allowlisted 81 images are packaged.
    pending=[]; seen=set(); absent=[]
    def url_for(url, base):
        if url.startswith(('http://','https://','mailto:','#')): return url
        target,sep,anchor=url.partition('#'); target=re.sub(r':\d+$','',unquote(target))
        p=(base.parent/target).resolve()
        if p.parent==source and p.name in {x['image'] for x in rows}:
            return '/acceptance/prototypes/'+quote(p.name)
        if p.is_relative_to(DOCS) and p.is_file():
            pending.append(p); name=p.relative_to(ROOT).as_posix()
            if p.suffix=='.md': name+='.html'
            return '/acceptance/repo/'+quote(name,safe='/')+(('#'+quote(anchor)) if sep else '')
        absent.append(str(p));return ''
    def inline(text,base):
        parts=[]; last=0
        for match in re.finditer(r'(!?)\[([^\]]*)\]\(([^)]+)\)',text):
            parts.append(e(text[last:match.start()])); url=url_for(match[3],base)
            if match[1] and url:parts.append('<img loading="lazy" src="'+e(url)+'" alt="'+e(match[2])+'">')
            elif url:parts.append('<a href="'+e(url)+'">'+e(match[2])+'</a>')
            else:parts.append(e(match[2])+' <small>（实现文件见本地仓库）</small>')
            last=match.end()
        parts.append(e(text[last:])); s=''.join(parts)
        s=re.sub(r'`([^`]+)`',r'<code>\1</code>',s)
        return re.sub(r'\*\*([^*]+)\*\*',r'<strong>\1</strong>',s)
    def render_md(text,base):
        result=[];lines=text.splitlines();i=0;code=False;table=False
        while i<len(lines):
            line=lines[i]
            if line.startswith('```'):
                result.append('</code></pre>' if code else '<pre><code>');code=not code;i+=1;continue
            if code:result.append(e(line)+'\n');i+=1;continue
            if re.fullmatch(r'<a id="[a-z0-9-]+"></a>',line.strip()):result.append(line);i+=1;continue
            heading=re.match(r'^(#{1,6}) (.+)',line)
            if heading:
                level=len(heading[1]);title=heading[2];anchor=re.sub(r'[^\w\s-]','',title.lower()).replace(' ','-')
                result.append(f'<h{level} id="{e(anchor)}">'+inline(title,base)+f'</h{level}>')
            elif line.startswith('|'):
                if not table: result.append('<table>');table=True
                if not re.match(r'^\|[\s:|\-]+\|$',line):result.append('<tr>'+''.join('<td>'+inline(c.strip(),base)+'</td>' for c in line.strip('|').split('|'))+'</tr>')
            else:
                if table:result.append('</table>');table=False
                if line.startswith(('- ','> ')):result.append('<p>'+('• ' if line.startswith('- ') else '')+inline(line[2:],base)+'</p>')
                elif line.strip():result.append('<p>'+inline(line,base)+'</p>')
            i+=1
        if table:result.append('</table>')
        return ''.join(result)
    def evidence(url):
        return url_for(url, REVIEW/'USER-REVIEW.md')
    cards=[]
    for r in manual['items']:
        protos=' · '.join('<a href="prototypes.html#'+p+'">'+p+'</a>' for p in r['prototype_ids']) or '无本期原型控件；按 PRD 核对'
        fields=[('PRD 要求',r['criterion']),('PRD 位置',r['prd_reference']),('当前完成情况',r['current_status']),('页面位置 / 审查方式',r['entry']+'；'+r['mode']),('操作前准备',r['preparation']),('你怎么审',r['steps']),('应看到的结果',r['expected']),('后台保障与证据边界',r['backend_proof'])]
        cards.append('<article class="item" id="'+r['id']+'" data-group="'+r['requirement']+'"><h2>'+e(r['id']+' · '+r['criterion'].split('；')[0])+'</h2><p>对应原型：'+protos+'</p><dl>'+''.join('<dt>'+e(k)+'</dt><dd>'+e(v)+'</dd>' for k,v in fields)+'</dl><p><a href="'+e(evidence(r['evidence']))+'">查看技术证据</a></p><p class="record">用户审批：未填写。可在对话回复“'+e(r['id'])+' 通过／退回／待演示”，附实际结果和截图。</p></article>')
    for r in manual['backend_items']:
        cards.append('<article class="item" id="'+r['id']+'" data-group="后台"><h2>'+e(r['id']+' · '+r['title'])+'</h2><dl>'+''.join('<dt>'+k+'</dt><dd>'+e(r[v])+'</dd>' for k,v in [('PRD 位置','prd'),('PRD 要求','requirement'),('页面体现','visible'),('当前完成情况','current_status'),('你怎么审','steps'),('通过标准','expected')])+'</dl><a href="'+e(evidence(r['evidence']))+'">查看后台证据</a><p class="record">用户审批：未填写。证据足够／补证后再审／退回。</p></article>')
    groups=list(dict.fromkeys(r['requirement'] for r in manual['items']))+['后台']
    controls='<label>查找需求 <input id="search" type="search" placeholder="例如 R12、草稿、权限"></label> <label>需求组 <select id="group"><option value="">全部 82 个核对点</option>'+''.join('<option>'+g+'</option>' for g in groups)+'</select></label>'
    js='''<script>function filter(){const q=document.querySelector('#search').value.toLowerCase(),g=document.querySelector('#group').value;document.querySelectorAll('.item').forEach(a=>a.hidden=!!((g&&a.dataset.group!==g)||(q&&!a.textContent.toLowerCase().includes(q))))}document.querySelector('#search').addEventListener('input',filter);document.querySelector('#group').addEventListener('change',filter)</script>'''
    intro='<p class="notice">72 个功能行为点＋10 个后台保障点。后台项与功能交叉覆盖，不是额外 10 个产品功能。先在<a href="index.html#scenarios">首页找到 S01–S07 场景</a>，再按下列步骤操作。真实历史证据、合成演示和未执行项分别记录，技术通过不代签。</p><p><a href="'+e(url_for('USER-REVIEW.md',REVIEW/'index.md'))+'">完整手册（含范围、术语、准备清单和记录模板）</a> · <a href="'+e(url_for('../../PRD.md',REVIEW/'USER-REVIEW.md'))+'">PRD 全文</a></p>'
    (out/'manual.html').write_text(page('逐项功能审查手册',intro+controls+''.join(cards)+js))
    gallery=[]
    for r in rows:
        applicable=r['scope']=='P0对应部分';related=[x['id'] for x in manual['items'] if r['id'] in x['prototype_ids']]
        gallery.append('<article class="item'+('' if applicable else ' excluded')+'" id="'+r['id']+'" data-group="'+('P0' if applicable else '排除')+'"><h2>'+e(r['id']+' · '+r['image'])+'</h2><span class="tag">'+('本期 P0 对应部分' if applicable else '本期排除，不要求开发')+'</span><p>'+e(r['target'])+'</p><a href="prototypes/'+e(r['image'])+'" target="_blank" rel="noopener"><img loading="lazy" src="prototypes/'+e(r['image'])+'" alt="'+e(r['id']+' 原型原图')+'"></a><p>审查点：'+(' · '.join('<a href="manual.html#'+x+'">'+x+'</a>' for x in related) or '本期不适用')+'</p></article>')
    (out/'prototypes.html').write_text(page('81 张原型图对照','<p class="notice">50 张含本期 P0 部分；31 张排除。图片中的 P1/P2 控件不要求恢复。登录外壳等已批准差异按 PRD 和每图说明判断。</p><label>查找图号或功能 <input id="search" type="search" placeholder="P22、报告、登录"></label> <select id="group"><option value="">全部 81 张</option><option value="P0">本期 P0：50 张</option><option value="排除">本期排除：31 张</option></select><div class="grid">'+''.join(gallery)+'</div>'+js))
    home='''<p>按“登录应用 → 打开场景 → 对照手册与原型 → 记录结果”进行。应用在新标签页打开，本页保留作对照。</p><div class="grid"><article><h2>1. 登录与操作</h2><p><a href="/login" target="_blank" rel="noopener">打开本地应用</a></p><p>使用 Owner 交付的专用验收账号。密码不写入网页或仓库；普通 A 用于日常流程，admin 用于受邀开通，B 用于隔离检查。</p></article><article><h2>2. 对照验收</h2><p><a href="manual.html">功能审查手册：72＋10 项</a></p><p><a href="prototypes.html">浏览全部 81 张原型原图</a></p><p>每张图已标本期范围，可直接跳到对应需求。</p></article></div><section id="scenarios"><h2>3. 场景与操作入口</h2><p class="notice">这是独立本地验收环境。主站五张真实样例已获准手动运行本地 CV 与百炼解释，只发送五项结构化证据，不发送原图；启动服务本身不外发。合成异常场景与历史真实结果另行标明。</p><div id="scenario-list">正在读取本次环境的场景清单…</div></section><section><h2>4. 记录你的结果</h2><p>例如：“R12.3 通过；R16.2 退回，报告缺少备注；B03 补证后再审。”带上场景编号、浏览器和实际截图。没有看过的异常记“待演示”，不必猜。</p></section><script>const el=document.querySelector('#scenario-list');fetch('scenarios.json').then(r=>{if(!r.ok)throw Error('场景清单尚未就绪');return r.json()}).then(data=>{el.textContent='';for(const s of data.scenarios||[]){const a=document.createElement('article'),h=document.createElement('h3');h.textContent=s.id+' · '+s.title;a.append(h);const p=document.createElement('p');p.textContent=s.description||'';a.append(p);for(const step of s.steps||[]){const p=document.createElement('p');p.textContent=step;a.append(p)}for(const link of s.links||[]){const u=new URL(link.url,location.origin);if(u.hostname!==location.hostname||![location.port,'15190','15191','15192'].includes(u.port)||u.protocol!=='http:')continue;const p=document.createElement('p'),x=document.createElement('a');x.href=u.href;x.target='_blank';x.rel='noopener';x.textContent=link.label;p.append(x);a.append(p)}for(const cmd of s.commands||[]){const p=document.createElement('pre');p.textContent=cmd;a.append(p)}el.append(a)}if(!data.scenarios?.length)el.textContent='场景清单为空，请勿据此开始完整验收。'}).catch(err=>{el.textContent=err.message+'。请运行启动脚本并检查 status。'})</script>'''
    (out/'index.html').write_text(page('Medical Vision v0.8.1 本地验收',home))
    # Preserve referenced document paths, rendering Markdown without any external JS or libraries.
    while pending:
        p=pending.pop()
        if p in seen:continue
        seen.add(p);dest=out/'repo'/p.relative_to(ROOT)
        if p.suffix=='.md':
            dest=Path(str(dest)+'.html');dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_text(page(p.stem,render_md(p.read_text(),p)))
        elif p.suffix=='.html':
            dest.parent.mkdir(parents=True,exist_ok=True)
            def replace_attr(match):
                original=html.unescape(match[3])
                if original.startswith(('data:', 'javascript:')):return match[0]
                new=url_for(original,p)
                return match[1]+'='+match[2]+e(new or '#')+match[2]
            content=re.sub(r'''(href|src)=(['"])(.*?)\2''',replace_attr,p.read_text())
            dest.write_text(content)
        elif p.suffix in {'.png','.jpg','.jpeg','.svg','.pdf','.json','.jsonl','.sha256','.txt','.log','.css','.js'}:
            dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
    report={'prototype_count':len(rows),'prototype_hashes_verified':True,'functional_items':len(manual['items']),'backend_items':len(manual['backend_items']),'documents_packaged':len(seen),'source_code_links_not_published':sorted(set(absent)),'candidate':manual['review_baseline']}
    (out/'portal-build.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='source_code_links_not_published'},ensure_ascii=False))

if __name__=='__main__':main()
