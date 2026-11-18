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
await p.goto(url+"/records?analysis=unrun&source=upload&sort=created_asc");
await wait(()=>document.body.innerText.includes("匹配24条"));
const row=await p.evaluate(()=>document.querySelector("tbody tr[data-row-key]").dataset.rowKey);
const target='tr[data-row-key="'+row+'"]';
const modal=()=>wait(()=>[...document.querySelectorAll('[role="dialog"]')].some(e=>e.offsetHeight>0&&getComputedStyle(e).opacity==="1"&&!e.classList.contains("ant-zoom-appear")));
const closed=()=>wait(()=>![...document.querySelectorAll('[role="dialog"]')].some(e=>e.offsetHeight>0));
const before=(await req("/api/image-records/"+row)).value;
await hit("重命名",target+" button");
await modal();
await p.fill('[role="dialog"] textarea',"C阶段合成回归名称");
await hit("确认保存",'[role="dialog"] button');
await closed();
await wait(()=>document.body.innerText.includes("C阶段合成回归名称"));
await hit("下一页");
await wait(()=>document.body.innerText.includes("第 2 页")&&document.querySelector("tbody tr[data-row-key]"));
const pageTwo=await p.evaluate(()=>document.querySelectorAll("tbody tr[data-row-key]").length);
await hit("上一页");
await wait(id=>!!document.querySelector('tr[data-row-key="'+id+'"]'),row);
await hit("归档",target+" button");
await modal();
await hit("确认归档",'[role="dialog"] button');
await wait(()=>document.body.innerText.includes("匹配23条"));
await hit("已归档");
await wait(()=>location.search.includes("mode=archived")&&document.querySelector("tbody tr[data-row-key]"));
if(!await p.evaluate(id=>!!document.querySelector('tr[data-row-key="'+id+'"]'),row)){
 await hit("下一页");
 await wait(id=>!!document.querySelector('tr[data-row-key="'+id+'"]'),row);
}
await hit("恢复",target+" button");
await modal();
await hit("确认恢复",'[role="dialog"] button');
await closed();
const after=(await req("/api/image-records/"+row)).value;
if(after.archived||after.display_name!=="C阶段合成回归名称")throw Error("organization mismatch");
await req("/api/image-records/"+row+"/organization",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({expected_version:after.metadata_version,display_name:before.display_name})});
await p.goto(url+"/records/"+A.multi_record);
await wait(()=>document.body.innerText.includes("第 1 次")&&document.body.innerText.includes("第 2 次"));
console.log(JSON.stringify({afterRename:true,afterArchiveMatching:23,pageTwo,restored:true,twoRunGroups:true}));
