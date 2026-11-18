const fs=await import("node:fs/promises");
const root="/private/tmp/medical-vision-v16-candidate";
const A=JSON.parse(await fs.readFile(root+"/storage/v16-station/accounts.json","utf8")).a;
const t=await taskSpace(191),p=t.page("p1");
const url="http://127.0.0.1:15304";
const wait=(f,arg)=>p.waitForFunction(f,arg,{timeout:13000});
async function hit(text,selector="button,a",double=false) {
 const point=()=>p.evaluate(({text,selector})=>{
  const element=[...document.querySelectorAll(selector)].find(e=>e.offsetWidth&&e.offsetHeight&&e.innerText.replace(/\s+/g,"").includes(text));
  if(!element)throw Error("missing "+text);
  element.scrollIntoView({block:"center",inline:"nearest",behavior:"instant"});
  const r=element.getBoundingClientRect();
  return {x:r.x+r.width/2,y:r.y+r.height/2};
 },{text,selector});
 let xy=await point();
 await p.cdp("Input.dispatchMouseEvent",{type:"mouseMoved",...xy,button:"none",buttons:0});
 await wait(()=>document.hasFocus()&&!document.querySelector(".session-mask")&&!document.querySelector(".vision-session[inert]"));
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
const starting=mode==="narrow"?A.runs[4]:A.runs[3];
const record=(await req("/api/research-runs/"+starting)).value.record_id;
await p.goto(url+"/records/"+record);
await wait(()=>document.body.innerText.includes("前往重新分析"));
if(mode==="narrow") await wait(()=>innerWidth===390&&document.querySelector(".app-main-layout")?.getBoundingClientRect().x===0);
await hit("前往重新分析");
await wait(()=>!!document.querySelector("#reanalyze")&&!document.querySelector(".session-mask"));
await wait(()=>document.body.innerText.includes("无已同步草稿"));
await p.evaluate(()=>{
 const original=window.fetch;
 window.__v16post=[];
 window.fetch=async (input,init)=>{
  if(init?.method==="POST"&&String(input).endsWith("/runs"))window.__v16post.push(init.headers["Idempotency-Key"]);
  return original(input,init);
 };
});
await hit("重新分析","#reanalyze");
await wait(()=>{const x=document.querySelector('[role="dialog"]');return x&&getComputedStyle(x).opacity==="1"&&!x.classList.contains("ant-zoom-appear");});
await hit("确认发起",'[role="dialog"] button',true);
await wait(id=>location.pathname.startsWith("/runs/")&&!location.pathname.endsWith(id)&&document.body.innerText.includes("第 2 次"),starting);
const next=await p.evaluate(()=>({location:location.pathname,count:window.__v16post.length,width:innerWidth,document:document.documentElement.scrollWidth}));
if(next.count!==1)throw Error("Expected one actual POST: "+JSON.stringify(next));
await wait(()=>document.body.innerText.includes("当前运行")&&document.body.innerText.includes("第 2 次"));
await p.goto(url+"/records/"+A.multi_record);
await wait(()=>document.body.innerText.includes("第 1 次")&&document.body.innerText.includes("第 2 次"));
await hit("正式版本",'a[href="/runs/'+A.runs[0]+'/history"]');
await wait(()=>document.body.innerText.includes("人工 v2")&&document.body.innerText.includes("人工 v1"));
await hit("人工v1",'a[href="/runs/'+A.runs[0]+'/history/'+A.revisions[0]+'"]');
await wait(()=>document.body.innerText.includes("历史版本 · 人工 v1"));
await hit("选择检查并预览报告");
await wait(()=>document.body.innerText.includes("检查尝试"));
const report=await p.evaluate(()=>({url:location.pathname,width:innerWidth,document:document.documentElement.scrollWidth}));
if(!report.url.includes(A.runs[0]+"/history/"+A.revisions[0]+"/report"))throw Error("wrong report route");
console.log(JSON.stringify({mode,record,next,report}));
await p.goto(url+"/records/"+A.multi_record);
