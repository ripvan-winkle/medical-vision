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
const first=A.runs[0], second=A.second_run;
await p.cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
await p.goto(url+"/runs/"+first+"/history");
await wait(()=>document.body.innerText.includes("正式版本历史 · 第 1 次")&&document.body.innerText.includes("第 2 次"));
const r1=await p.evaluate(()=>({width:innerWidth,document:document.documentElement.scrollWidth,text:document.body.innerText.includes("人工 v1")&&document.body.innerText.includes("人工 v2")}));
await hit("正式版本",'a[href="/runs/'+second+'/history"]');
await wait(id=>location.pathname==="/runs/"+id+"/history"&&document.body.innerText.includes("正式版本历史 · 第 2 次"),second);
await hit("人工v1",'a[href="/runs/'+second+'/history/'+A.second_revisions[0]+'"]');
await wait(id=>location.pathname.endsWith(id)&&document.body.innerText.includes("历史版本 · 人工 v1"),A.second_revisions[0]);
await hit("返回版本列表");
await wait(id=>location.pathname==="/runs/"+id+"/history"&&document.body.innerText.includes("正式版本历史 · 第 2 次"),second);
await p.goto(url+"/runs/"+first+"/history/"+A.revisions[0]);
await wait(()=>document.body.innerText.includes("历史版本 · 人工 v1"));
console.log(JSON.stringify({r1,oldLink:await p.evaluate(()=>location.pathname),newV1Id:A.second_revisions[0],returnedToSecond:true}));
await p.goto(url+"/records/"+A.multi_record);
