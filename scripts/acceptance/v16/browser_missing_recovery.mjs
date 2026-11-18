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
const record=(await req("/api/research-runs/"+A.runs[3])).value.record_id;
const current=(await req("/api/image-records/"+record+"/run")).value.id;
await p.goto(url+"/runs/"+current);
await wait(()=>document.querySelector("#reanalyze")&&document.body.innerText.includes("无已同步草稿"));
await p.evaluate(()=>{
 const raw=window.fetch;const proof={keys:[],lookup:0,committed:0};window.__v16Missing=proof;
 window.fetch=async(input,init)=>{
  const path=String(input);
  if(path.includes("/runs/operations/"))proof.lookup++;
  if(init?.method==="POST"&&path.endsWith("/runs")){
   proof.keys.push(init.headers["Idempotency-Key"]);
   if(proof.keys.length===1)throw Error("synthetic connection failure before send");
   const reply=await raw(input,init);proof.committed=reply.status;return reply;
  }
  return raw(input,init);
 };
});
await hit("重新分析","#reanalyze");
await wait(()=>{const x=[...document.querySelectorAll('[role="dialog"]')].find(e=>e.offsetHeight>0);return x&&getComputedStyle(x).opacity==="1"&&!x.classList.contains("ant-zoom-appear");});
await hit("确认发起",'[role="dialog"] button');
await wait(()=>document.body.innerText.includes("按原发起标识查询"));
await hit("查询发起结果",'[role="dialog"] button');
await wait(()=>document.body.innerText.includes("原发起尚未查到"));
const same=await req("/api/image-records/"+record+"/run");
if(same.value.id!==current)throw Error("unsent request mutated the record");
await hit("重试发起",'[role="dialog"] button');
await wait(id=>location.pathname.startsWith("/runs/")&&!location.pathname.endsWith(id)&&document.body.innerText.includes("第 3 次"),current);
const proof=await p.evaluate(()=>({sameKey:window.__v16Missing.keys[0]===window.__v16Missing.keys[1],lookup:window.__v16Missing.lookup,committed:window.__v16Missing.committed}));
if(!proof.sameKey||proof.lookup!==1||proof.committed!==200)throw Error(JSON.stringify(proof));
console.log(JSON.stringify({...proof,unchangedBeforeExplicitRetry:true}));
await p.goto(url+"/records/"+A.multi_record);
