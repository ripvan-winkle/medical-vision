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

await p.goto("http://127.0.0.1:15294/records?analysis=unrun&sort=created_asc");
await wait(()=>document.body.innerText.includes("匹配24条"));
await p.evaluate(()=>{
  const original=window.fetch;
  let calls=0;
  window.__v15restore=()=>{window.fetch=original;return calls;};
  window.fetch=async (input,init)=>{
    const url=new URL(String(input),location.origin);
    if(url.pathname==="/api/image-records" && url.searchParams.get("cursor") && ++calls===1){
      await new Promise(resolve=>setTimeout(resolve,500));
      return new Response("{}",{status:503});
    }
    return original(input,init);
  };
});
await click("下一页");
await wait(()=>document.body.innerText.includes("加载中")&&!document.querySelector("tbody tr[data-row-key]"));
await wait(()=>document.body.innerText.includes("操作未完成")&&!document.querySelector("tbody tr[data-row-key]"));
await click("重试当前页");
await wait(()=>document.body.innerText.includes("第 2 页")&&document.querySelector("tbody tr[data-row-key]"));
console.log(JSON.stringify(await p.evaluate(()=>({url:location.search,rows:document.querySelectorAll("tbody tr[data-row-key]").length,attempts:window.__v15restore()}))));
await p.goto("http://127.0.0.1:15294/records");
