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
const data=JSON.parse(await fs.readFile(root+"/docs/acceptance/v0.17/desktop-case.json","utf8"));
const {run,v1,v2,v3}=data;
const route="/api/research-runs/"+run+"/revisions/"+v3+"/report/attempts";
await p.goto(url+"/runs/"+run+"/history/"+v3+"/report");
const attempts=(await req(route)).value.items;
const attempt=attempts[0].id;
await wait(id=>[...document.querySelectorAll("#report-attempt option")].some(x=>x.value===id),attempt);
await p.selectOption("#report-attempt",{value:attempt});
await hit("打开报告预览");
await wait(({run,v1,v2,v3,attempt})=>{
 const r=document.querySelector(".report-print-content");
 return [run,v1,v2,v3,attempt].every(id=>r?.innerText.includes(id));
},{run,v1,v2,v3,attempt});
const download=p.waitForEvent("download",{timeout:12000});
await hit("下载JSON");
const result=await download;
await result.saveAs(root+"/docs/acceptance/v0.17/dev-v3-report.json");
const json=JSON.parse(await fs.readFile(root+"/docs/acceptance/v0.17/dev-v3-report.json","utf8"));
if(json.binding.runId!==run||json.binding.revisionId!==v3||json.binding.attemptId!==attempt||
   json.revision.continuationSource.id!==v1||json.revision.parent.id!==v2||json.items.length!==5||json.items[2].score.state!=="missing"||json.items[2].score.value!==null||
   !json.summary.length||!json.note.includes("长中文报告核对结束。"))throw Error("bad report export");
await p.evaluate(()=>{window.print=()=>{window.__v17PrintCalls=(window.__v17PrintCalls??0)+1;};});
await hit("打印/另存PDF");
await wait(()=>window.__v17PrintCalls===1);
const pdf=await p.cdp("Page.printToPDF",{printBackground:true,preferCSSPageSize:true});
if(!pdf?.data)throw Error("No PDF data");
await fs.writeFile(root+"/docs/acceptance/v0.17/dev-v3-report.pdf",Buffer.from(pdf.data,"base64"));
console.log(JSON.stringify({jsonFilename:result.suggestedFilename(),run,v1,v2,v3,attempt,pdfBytes:Buffer.from(pdf.data,"base64").length}));
