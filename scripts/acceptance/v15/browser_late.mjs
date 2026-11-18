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


await p.goto("http://127.0.0.1:15294/records?analysis=unrun");
await wait(()=>document.body.innerText.includes("匹配24条"));
await p.evaluate(()=>{
 const original=window.fetch;
 const probe={ready:false,aborted:false,release:null};
 window.__v15late=probe;
 probe.restore=()=>{window.fetch=original;delete window.__v15late;};
 window.fetch=async(input,init)=>{
   const url=new URL(String(input),location.origin);
   const response=await original(input,init);
   if(url.pathname==="/api/image-records"&&!url.searchParams.has("mode")&&url.searchParams.get("sort")==="updated_asc"){
    init.signal.addEventListener("abort",()=>{probe.aborted=true;},{once:true});
    await new Promise(resolve=>{probe.release=resolve;probe.ready=true;});
   }
   return response;
 };
});
await p.selectOption("label:not(form label) > select",{value:"updated_asc"});
await wait(()=>window.__v15late.ready);
await p.selectOption("form label:nth-child(1) select",{value:"succeeded"});
await click("已归档");
await wait(()=>location.search.includes("mode=archived")&&document.body.innerText.includes("待应用更改")&&!!document.querySelector("tbody tr[data-row-key]"));
const infos=await p.evaluate(()=>({url:location.search,ids:[...document.querySelectorAll("tbody tr[data-row-key]")].map(row=>row.dataset.rowKey),aborted:window.__v15late.aborted,draft:document.querySelector("form select").value}));
await p.evaluate(()=>{window.__v15late.release();});
await wait(ids=>[...document.querySelectorAll("tbody tr[data-row-key]")].map(row=>row.dataset.rowKey).join()===ids.join(),infos.ids);
const result=await p.evaluate(()=>{window.__v15late.restore();return document.body.innerText.match(/当前模式匹配\d+条／全部\d+条/)?.[0]});
if(!infos.aborted||infos.draft!=="succeeded")throw Error("Old query or pending edit not isolated");
console.log(JSON.stringify({aborted:infos.aborted,draft:infos.draft,after:result,url:infos.url}));
await p.goto("http://127.0.0.1:15294/records");
