// Set the station space ID and viewport for this invocation.
const t=await taskSpace(189), p=t.page("p1");
const mode="desktop";
const account=JSON.parse(await (await import("node:fs/promises")).readFile("/private/tmp/medical-vision-v15-candidate/storage/v15-station/accounts.json","utf8")).a;
const wait=async(f,arg)=>p.waitForFunction(f,arg,{timeout:10000});
async function click(label, selector="button,a"){
  const loc=()=>p.evaluate(({label,selector})=>{
    const e=[...document.querySelectorAll(selector)].find(x=>x.innerText.includes(label));
    if(!e)throw Error("Missing "+label);
    e.scrollIntoView({block:"nearest"});
    const box=e.getBoundingClientRect();
    return {x:box.x+box.width/2,y:box.y+box.height/2};
  },{label,selector});
  let xy=await loc();
  await p.cdp("Input.dispatchMouseEvent",{type:"mouseMoved",...xy,button:"none",buttons:0});
  await wait(()=>document.hasFocus()&&!document.querySelector(".session-mask")&&!document.querySelector(".vision-session[inert]"));
  xy=await loc();
  await p.cdp("Input.dispatchMouseEvent",{type:"mousePressed",...xy,button:"left",buttons:1,clickCount:1});
  await p.cdp("Input.dispatchMouseEvent",{type:"mouseReleased",...xy,button:"left",buttons:0,clickCount:1});
}
if(await p.evaluate(()=>!!document.querySelector("input[type=password]"))){
  await p.fill('input[type=text]',account.username);
  await p.fill('input[type=password]',account.password);
  await click("进入影像工作台");
  await wait(()=>!document.querySelector("input[type=password]"));
}
if(mode==="mobile") await p.cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
await p.goto("http://127.0.0.1:15294/records");
await wait(()=>document.body.innerText.includes("匹配60条")&&!document.querySelector(".session-mask"));
if(mode==="mobile") await wait(()=>innerWidth===390&&document.querySelector(".app-main-layout")?.getBoundingClientRect().x===0);
await p.selectOption("form label:nth-child(1) select",{value:"unrun"});
await p.selectOption("form label:nth-child(2) select",{value:"unsaved"});
await p.selectOption("form label:nth-child(3) select",{value:"upload"});
await p.evaluate(()=>{
  const el=document.querySelector("form label:nth-child(4) input");
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,"2026-01-26");
  el.dispatchEvent(new Event("input",{bubbles:true}));
});
await wait(()=>document.body.innerText.includes("待应用更改")&&document.body.innerText.includes("匹配60条"));
await click("应用筛选");
await wait(()=>location.search.includes("analysis=unrun")&&location.search.includes("start=2026-01-26")&&document.body.innerText.match(/匹配[2-9][0-9]条/));
await p.selectOption("label:not(form label) > select",{value:"updated_asc"});
await wait(()=>location.search.includes("sort=updated_asc")&&document.querySelector('tbody tr[data-row-key]'));
await click("下一页");
await wait(()=>document.body.innerText.includes("第 2 页")&&!!document.querySelector("tbody tr[data-row-key]"));
const page2=await p.evaluate(()=>({rows:document.querySelectorAll("tbody tr[data-row-key]").length,width:innerWidth,scroll:document.documentElement.scrollWidth,url:location.search}));
await click("查看","table a");
await wait(()=>location.pathname.startsWith("/records/"));
await click("返回记录");
await wait(()=>location.pathname==="/records"&&document.body.innerText.includes("第 1 页")&&!!document.querySelector("tbody tr[data-row-key]"));
await click("清空筛选");
await wait(()=>!location.search.includes("analysis=")&&document.body.innerText.includes("匹配60条"));
const cleared=await p.evaluate(()=>location.search);
await p.selectOption("form label:nth-child(1) select",{value:"unrun"});
await p.selectOption("form label:nth-child(2) select",{value:"complete"});
await click("应用筛选");
await wait(()=>document.body.innerText.includes("没有符合条件的记录"));
await click("清空筛选");
await wait(()=>document.body.innerText.includes("匹配60条"));
console.log(JSON.stringify({mode,page2,cleared,noMatchesRecovered:true}));
