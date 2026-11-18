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
const starting=A.runs[6];
await p.goto(url+"/runs/"+starting);
await wait(()=>!!document.querySelector("#reanalyze")&&document.body.innerText.includes("无已同步草稿"));
await hit("人工复核",'button[role="tab"]');
await wait(()=>document.querySelector("#review-note")?.offsetHeight>0);
await p.fill("#review-note","合成浏览器复核与重新分析");
await hit("重新分析","#reanalyze");
await wait(()=>document.body.innerText.includes("原运行的草稿"));
await hit("取消",'[role="dialog"] button');
await wait(()=>!document.querySelector('[role="dialog"]')&&document.querySelector("#review-note").value==="合成浏览器复核与重新分析");
await p.evaluate(()=>{
 const original=window.fetch;
 const probe={launch:[],formal:0,lookup:0};
 window.__v16proof=probe;
 window.fetch=async (input,init)=>{
  const path=String(input);
  if(init?.method==="POST"&&path.endsWith("/revisions"))probe.formal++;
  if(init?.method==="POST"&&path.endsWith("/runs")){
   probe.launch.push(init.headers["Idempotency-Key"]);
   if(probe.launch.length===1)return new Response(JSON.stringify({detail:"synthetic refusal"}),{status:409});
   if(probe.launch.length===2){const result=await original(input,init);probe.committedStatus=result.status;throw Error("synthetic lost response");}
  }
  if(path.includes("/runs/operations/"))probe.lookup++;
  return original(input,init);
 };
});
await hit("重新分析","#reanalyze");
await wait(()=>document.body.innerText.includes("原运行的草稿"));
await hit("保存后继续",'[role="dialog"] button');
await wait(()=>{const el=[...document.querySelectorAll('[role="dialog"]')].find(e=>e.innerText.includes("确认重新分析"));return el&&getComputedStyle(el).opacity==="1"&&el.innerText.includes("保存结果已确认");});
await hit("确认发起",'[role="dialog"] button');
await wait(()=>document.body.innerText.includes("发起被拒绝"));
await hit("重试发起",'[role="dialog"] button');
await wait(()=>document.body.innerText.includes("按原发起标识查询"));
await hit("查询发起结果",'[role="dialog"] button');
await wait(id=>!location.pathname.endsWith(id)&&location.pathname.startsWith("/runs/")&&document.body.innerText.includes("第 2 次"),starting);
const proof=await p.evaluate(()=>({...window.__v16proof,run:location.pathname,sameKey:window.__v16proof.launch[0]===window.__v16proof.launch[1]}));
if(proof.formal!==1||proof.lookup!==1||!proof.sameKey||proof.committedStatus!==200)throw Error(JSON.stringify(proof));
const old=await req("/api/research-runs/"+starting+"/revisions");
if(old.value.items.length!==1)throw Error("old run version count incorrect");
console.log(JSON.stringify({formal:proof.formal,launchCount:proof.launch.length,lookup:proof.lookup,sameKey:proof.sameKey,committedStatus:proof.committedStatus,oldVersions:old.value.items.length,run:proof.run}));
await p.goto(url+"/records/"+A.multi_record);
