const fs=await import("node:fs/promises");
const root="/private/tmp/medical-vision-v17-candidate";
const A=JSON.parse(await fs.readFile(root+"/storage/v17-station/accounts.json","utf8")).a;
const t=await taskSpace(200),p=t.page("p1");
const url="http://127.0.0.1:15314";
const wait=(f,arg)=>p.waitForFunction(f,arg,{timeout:13000});
async function hit(text,selector="button,a",double=false) {
 const point=()=>p.evaluate(({text,selector})=>{
  const element=[...document.querySelectorAll(selector)].find(e=>e.offsetWidth&&e.offsetHeight&&e.innerText.replace(/\s+/g,"").includes(text));
  if(!element)throw Error("missing "+text);
  element.scrollIntoView({block:"center",inline:"nearest",behavior:"instant"});
  const r=element.getBoundingClientRect();
  return {x:r.x+r.width/2,y:r.y+r.height/2};
 },{text,selector});
 const ready=()=>wait(({text,selector})=>document.hasFocus()&&!document.querySelector(".session-mask")&&
   !document.querySelector(".vision-session[inert]")&&[...document.querySelectorAll(selector)].some(e=>
       e.offsetWidth&&e.offsetHeight&&!e.disabled&&e.innerText.replace(/\s+/g,"").includes(text)
   ),{text,selector});
 await p.cdp("Page.bringToFront");
 await ready();
 let xy=await point();
 await p.cdp("Input.dispatchMouseEvent",{type:"mouseMoved",...xy,button:"none",buttons:0});
 await ready();
 xy=await point();
 for(let count=1;count<=(double?2:1);count++){
  await p.cdp("Input.dispatchMouseEvent",{type:"mousePressed",...xy,button:"left",buttons:1,clickCount:count});
  await p.cdp("Input.dispatchMouseEvent",{type:"mouseReleased",...xy,button:"left",buttons:0,clickCount:count});
 }
}
const req=(path,options)=>p.evaluate(async({path,options})=>{const r=await fetch(path,options);return {status:r.status,value:await r.json()}},{path,options});
async function login(){
 if(await p.evaluate(()=>!!document.querySelector("input[type=password]"))){
  await p.fill('input[type=text]',A.username);
  await p.fill('input[type=password]',A.password);
  await hit("进入影像工作台");
  await wait(()=>!document.querySelector("input[type=password]"));
 }
}

await login();
const mode="desktop";
if(mode==="narrow") await p.cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
const run=mode==="narrow"?A.runs[1]:A.second_run;
const base="/api/research-runs/"+run;
const post=(path,json)=>req(path,{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":crypto.randomUUID()},body:JSON.stringify(json)});
let [v1,v2]=A.second_revisions;
if(mode==="narrow"){
 const head=(await req(base+"/revision-head")).value;
 const items=Object.fromEntries([1,2,3,4,5].map(i=>["E"+i,{text:null,opinion:"未复核",reason:""}]));
 const one=await post(base+"/revisions",{base_revision_id:null,source_digest:head.source_digest,items,note:"窄屏来源第一版",summary:[]});
 if(one.status!==201)throw Error(JSON.stringify(one));
 v1=one.value.revision.id;
 const two=await post(base+"/revisions",{base_revision_id:v1,source_digest:head.source_digest,items,note:"窄屏线性基准第二版",summary:[]});
 if(two.status!==201)throw Error(JSON.stringify(two));
 v2=two.value.revision.id;
}
const original=(await req(base+"/revisions/"+v1)).value;
await p.goto(url+"/runs/"+run+"/history/"+v1);
await wait(()=>document.body.innerText.includes("从此版本续编"));
if(mode==="narrow")await wait(()=>innerWidth===390&&document.querySelector(".app-main-layout")?.getBoundingClientRect().x===0);
await hit("从此版本续编");
await wait(()=>{const x=[...document.querySelectorAll('[role="dialog"]')].find(e=>e.innerText.includes("确认创建草稿"));return x&&getComputedStyle(x).opacity==="1"&&!x.classList.contains("ant-zoom-appear");});
await hit("取消",'[role="dialog"] button');
await wait(()=>![...document.querySelectorAll('[role="dialog"]')].some(x=>x.offsetHeight>0));
if((await req(base+"/draft")).value.draft!==null)throw Error("cancel created draft");
await p.evaluate(()=>{
 const raw=window.fetch;window.__v17={creates:0,lookups:0,saves:0};
 window.fetch=async(input,init)=>{
  const path=String(input);
  if(path.includes("/continuation-operations/"))window.__v17.lookups++;
  if(init?.method==="POST"&&path.endsWith("/continuation-draft")){
   window.__v17.creates++;const reply=await raw(input,init);
   if(window.__v17.creates===1){window.__v17.createStatus=reply.status;throw Error("synthetic lost continuation receipt");}
   return reply;
  }
  if(init?.method==="POST"&&path.endsWith("/revisions"))window.__v17.saves++;
  return raw(input,init);
 };
});
await hit("从此版本续编");
await wait(()=>{const x=[...document.querySelectorAll('[role="dialog"]')].find(e=>e.innerText.includes("确认创建草稿"));return x&&getComputedStyle(x).opacity==="1";});
await hit("确认创建草稿",'[role="dialog"] button',true);
await wait(()=>document.body.innerText.includes("续编结果待核实"));
await hit("查询续编结果",'[role="dialog"] button');
await wait(({run,note})=>location.pathname==="/runs/"+run&&document.querySelector("#review-note")?.value===note&&document.body.innerText.includes("续编来源：v1")&&document.body.innerText.includes("当前保存基准："),{run,note:original.content.note});
const copied=(await req(base+"/draft")).value.draft;
if(copied.continuation_source_id!==v1||copied.base_revision_id!==v2||copied.content.note!==original.content.note)throw Error("wrong draft");
const note=mode==="desktop"?"长中文报告核对开始。"+("这段文字用于验证合成研究报告的分页、续编来源和父版本。").repeat(47)+"长中文报告核对结束。":"窄屏用户实际续编正文";
await p.fill("#review-note",note);
await hit("同步草稿");
await wait(note=>document.body.innerText.includes("草稿已同步")&&document.querySelector("#review-note")?.value===note,note);
await hit("保存版本");
await wait(()=>document.body.innerText.includes("人工 v3"));
const latest=(await req(base+"/revision-head")).value.latest;
const postStats=await p.evaluate(()=>window.__v17);
if(postStats.creates!==1||postStats.lookups!==1||postStats.createStatus!==200||postStats.saves!==1)throw Error(JSON.stringify(postStats));
await hit("查看正式版本历史");
await wait(()=>!!document.querySelector('[aria-label="切换历史前处理草稿"]')||location.pathname.endsWith("/history"));
if(!await p.evaluate(()=>location.pathname.endsWith("/history"))){
 await hit("保存后查看历史",'[role="dialog"] button');
 await wait(()=>location.pathname.endsWith("/history"));
}
await hit("人工v3",'a[href="/runs/'+run+'/history/'+latest.id+'"]');
await wait(()=>document.body.innerText.includes("保存父版本"));
const geom=await p.evaluate(()=>({width:innerWidth,document:document.documentElement.scrollWidth}));
await fs.writeFile(root+"/docs/acceptance/v0.17/"+mode+"-case.json",JSON.stringify({run,v1,v2,v3:latest.id,geom,postStats},null,2)+"\n");
console.log(JSON.stringify({mode,run,v1,v2,v3:latest.id,geom,postStats}));
