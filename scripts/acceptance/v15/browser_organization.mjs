const t=await taskSpace(189), p=t.page("p1");
const mode="desktop";
const account=JSON.parse(await (await import("node:fs/promises")).readFile("/private/tmp/medical-vision-v15-candidate/storage/v15-station/accounts.json","utf8")).a;
const wait=async(f,arg)=>p.waitForFunction(f,arg,{timeout:10000});
async function click(label, selector="button,a"){
  const loc=()=>p.evaluate(({label,selector})=>{
    const e=[...document.querySelectorAll(selector)].find(x=>x.innerText.replace(/\s+/g,"").includes(label));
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


const url="http://127.0.0.1:15294/records?analysis=unrun&source=upload&sort=created_asc";
await p.goto(url);
await wait(()=>document.body.innerText.includes("匹配24条"));
const rid=await p.evaluate(()=>document.querySelector("tbody tr[data-row-key]").getAttribute("data-row-key"));
const row='tr[data-row-key="'+rid+'"]';
async function modal(){await wait(()=>{const el=document.querySelector('[role="dialog"]');return el && !el.classList.contains("ant-zoom-appear")&&getComputedStyle(el).opacity==="1";});}
await click("归档",row+" button");
await modal();
await click("取消",'[role="dialog"] button');
await wait(()=>!document.querySelector('[role="dialog"]')&&document.body.innerText.includes("匹配24条"));
await click("归档",row+" button");
await modal();
await click("确认归档",'[role="dialog"] button');
await wait(()=>document.body.innerText.includes("匹配23条")&&!document.querySelector('[role="dialog"]'));
await click("已归档");
await wait(id=>document.querySelector('tr[data-row-key="'+id+'"]')||document.body.innerText.includes("匹配"),rid);
if(!await p.evaluate(id=>!!document.querySelector('tr[data-row-key="'+id+'"]'),rid)){
  await click("下一页");
  await wait(id=>!!document.querySelector('tr[data-row-key="'+id+'"]'),rid);
}
await click("恢复",row+" button");
await modal();
await click("确认恢复",'[role="dialog"] button');
await wait(()=>!document.querySelector('[role="dialog"]')&&document.body.innerText.includes("第 1 页"));
await p.goto(url);
await wait(()=>document.body.innerText.includes("匹配24条"));
console.log(JSON.stringify({restored:24,query:await p.evaluate(()=>location.search)}));
