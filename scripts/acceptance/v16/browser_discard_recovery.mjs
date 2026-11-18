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
const starting=A.second_run;
const path="/api/research-runs/"+starting;
await p.goto(url+"/runs/"+starting);
await wait(()=>!!document.querySelector("#reanalyze")&&document.body.innerText.includes("无已同步草稿"));
await hit("人工复核",'button[role="tab"]');
await wait(()=>document.querySelector("#review-note")?.offsetHeight>0);
await p.fill("#review-note","合成放弃草稿");
await hit("同步草稿");
await wait(()=>document.body.innerText.includes("草稿已同步"));
await p.evaluate(()=>{
 const raw=window.fetch;
 window.__discardProof={discard:0,lookup:0,launch:0};
 window.fetch=async(input,init)=>{
  const path=String(input);
  if(init?.method==="POST"&&path.endsWith("/runs"))window.__discardProof.launch++;
  if(path.includes("/draft-operations/"))window.__discardProof.lookup++;
  if(init?.method==="POST"&&path.endsWith("/draft/discard")){
    window.__discardProof.discard++;
    const result=await raw(input,init);
    window.__discardProof.committedStatus=result.status;
    throw Error("synthetic lost discard reply");
  }
  return raw(input,init);
 };
});
await hit("重新分析","#reanalyze");
await wait(()=>document.body.innerText.includes("原运行的草稿"));
await hit("放弃草稿并继续",'[role="dialog"] button');
await wait(()=>document.body.innerText.includes("查询放弃结果"));
await hit("查询放弃结果",'[role="dialog"] button');
await wait(()=>{const el=[...document.querySelectorAll('[role="dialog"]')].find(e=>e.innerText.includes("确认重新分析"));return el&&getComputedStyle(el).opacity==="1"&&el.innerText.includes("草稿已放弃");});
await hit("关闭",'[role="dialog"] button');
await wait(()=>![...document.querySelectorAll('[role="dialog"]')].some(el=>el.offsetHeight>0)&&document.body.innerText.includes("原运行草稿已放弃")&&document.querySelector("#review-note")?.value==="");
const evidence=await p.evaluate(()=>({...window.__discardProof,unsentCleared:!Object.keys(sessionStorage).some(key=>key.startsWith("vision-reanalysis-pending:"))}));
const draft=await req(path+"/draft");
if(evidence.discard!==1||evidence.lookup!==1||evidence.launch!==0||evidence.committedStatus!==200||!evidence.unsentCleared||draft.value.draft!==null)throw Error(JSON.stringify(evidence));
console.log(JSON.stringify({...evidence,draftCleared:draft.value.draft===null}));
await p.goto(url+"/records/"+A.multi_record);
