// @vitest-environment jsdom
import {afterEach,expect,it,vi} from "vitest";
import {cleanup,fireEvent,render,screen,waitFor} from "@testing-library/react";
import {GroundedFollowups} from "./GroundedFollowups";
afterEach(()=>{cleanup();vi.unstubAllGlobals();});
const identity=vi.fn();
const view=(question="预检问题")=><GroundedFollowups runId="r" base="machine" bodyKey="machine:key" question={question} onIdentityFailure={identity}/>;
function openPreflight() {
 const result=render(view());
 const header=screen.getByRole("button",{name:"获准问题的真实服务验证"});
 expect(header.getAttribute("aria-expanded")).toBe("false");
 fireEvent.click(header);
 return result;
}
const empty={run_id:"r",base:"machine",body_key:"machine:key",items:[]};
it("hides the legacy trial panel when the server confirms it is unconfigured and empty", async () => {
 const fetcher=vi.fn(async()=>new Response(JSON.stringify({...empty,trials_configured:false})));
 vi.stubGlobal("fetch",fetcher);
 render(view());
 expect(fetcher).toHaveBeenCalledTimes(1);
 await waitFor(()=>expect(screen.queryByRole("button",{name:"获准问题的真实服务验证"})).toBeNull());
});
it("loads only GET and keeps unapproved questions local",async()=>{
 const fetcher=vi.fn((_:string,options:RequestInit)=>Promise.resolve(new Response(JSON.stringify(options.method==="POST"?{}:{...empty,trials_configured:true}),{status:options.method==="POST"?422:200})));
 vi.stubGlobal("fetch",fetcher);openPreflight();
 await waitFor(()=>expect(fetcher).toHaveBeenCalledTimes(1));
 expect(fetcher.mock.calls[0][1].method).toBeUndefined();
 fireEvent.click(screen.getByText("预检当前问题（不调用模型）"));
 expect(await screen.findByText(/此问题或配置尚未获真实出站放行/)).toBeTruthy();
 expect(fetcher.mock.calls[1][0]).toContain("/preview");
 expect(screen.queryByText("发送已获准的真实请求")).toBeNull();
});
it("hides pending and unknown response bodies and has no retry send control",async()=>{
 vi.stubGlobal("fetch",vi.fn(()=>Promise.resolve(new Response(JSON.stringify({...empty,trials_configured:false,items:[{id:"a",question:"问题",status:"pending_review",answer:{text:"秘密待审内容",references:[]}},{id:"b",question:"问题二",status:"unknown",answer:{text:"未知正文",references:[]}}]})))));
 openPreflight();
 expect(await screen.findByText(/等待独立材料审核/)).toBeTruthy();
 expect(screen.queryByText("秘密待审内容")).toBeNull();expect(screen.queryByText("未知正文")).toBeNull();
 expect(screen.getByText(/请求结果未知/)).toBeTruthy();
});
it("requires explicit preview authorization and a separate send action",async()=>{
 const fetcher=vi.fn((url:string,options:RequestInit)=>Promise.resolve(new Response(JSON.stringify(!options.method?empty:url.endsWith('/preview')?{body_key:"machine:key",authorized:true,request_digest:"digest",payload:{}}:{id:"a",created:true,status:"inflight"}))));
 vi.stubGlobal("fetch",fetcher);openPreflight();
 fireEvent.click(screen.getByText("预检当前问题（不调用模型）"));
 const send=await screen.findByText("发送已获准的真实请求");
 expect(fetcher.mock.calls.filter(x=>x[1].method==='POST')).toHaveLength(1);
 fireEvent.click(send);
 expect(await screen.findByText(/请求已登记；先重新读取状态/)).toBeTruthy();
 expect(fetcher.mock.calls.filter(x=>x[1].method==='POST')).toHaveLength(2);
});
it("sends the previewed v0.27 batch ID and disables a consumed case",async()=>{
 const batch={batch_id:"v27-batch",case:"V19-N01"};
 let consumed=false;
 const fetcher=vi.fn((url:string,options:RequestInit)=>{
  if(!options.method)return Promise.resolve(new Response(JSON.stringify(empty)));
  if(url.endsWith("/preview"))return Promise.resolve(new Response(JSON.stringify({
   body_key:"machine:key",authorized:!consumed,slot_used:consumed,request_digest:"exact-digest",payload:{},v27_batch:batch,
  })));
  consumed=true;
  return Promise.resolve(new Response(JSON.stringify({id:"a",created:true,status:"unknown"})));
 });
 vi.stubGlobal("fetch",fetcher);
 openPreflight();
 fireEvent.click(screen.getByText("预检当前问题（不调用模型）"));
 fireEvent.click(await screen.findByRole("button",{name:"发送已获准的真实请求"}));
 await screen.findByText(/请求已登记/);
 const submissions=()=>fetcher.mock.calls.filter(([url,options])=>options.method==="POST"&&!url.endsWith("/preview"));
 expect(JSON.parse(submissions()[0][1].body as string)).toMatchObject({batch_id:batch.batch_id,request_digest:"exact-digest"});
 fireEvent.click(screen.getByText("读取真实请求状态（不重发）"));
 fireEvent.click(screen.getByText("预检当前问题（不调用模型）"));
 expect(await screen.findByText(/本批次已有本题记录/)).toBeTruthy();
 const used=screen.getByRole("button",{name:"发送已获准的真实请求"}) as HTMLButtonElement;
 expect(used.disabled).toBe(true);
 fireEvent.click(used);
 expect(submissions()).toHaveLength(1);
});
it("shows approved citations but never adds other source identifiers",async()=>{
 vi.stubGlobal("fetch",vi.fn(()=>Promise.resolve(new Response(JSON.stringify({...empty,items:[{id:"a",question:"问题",status:"approved",answer:{text:"已审核材料支持答复",references:["E4","K4"]},sources:{evidence:[{reference:"E4",label:"气胸",score:0,limitation:"未校准"}],sample_source:{reference:"S1",labels:[]},knowledge:[{reference:"K4",excerpt:"准确原文"}]}}]})))));
 openPreflight();expect(await screen.findByText("已审核材料支持答复")).toBeTruthy();expect(screen.getByText("打开本次引用 E4")).toBeTruthy();expect(screen.getByText("打开本次引用 K4")).toBeTruthy();
});
it("uses an explicit one-time recovery endpoint without clearing the old unknown status",async()=>{
 const recovery={permit_id:"permit-1",batch_id:"batch-2",supersedes_attempt_id:"old-unknown",authorized:true};
 const fetcher=vi.fn((url:string,options:RequestInit)=>Promise.resolve(new Response(JSON.stringify(!options.method?{...empty,items:[{id:"old-unknown",question:"问题",status:"unknown"}]}:url.endsWith('/preview')?{body_key:"machine:key",authorized:false,request_digest:"digest",payload:{},recovery}:{id:"recovered",created:true,status:"inflight"}))));
 vi.stubGlobal("fetch",fetcher);openPreflight();
 fireEvent.click(screen.getByText("预检当前问题（不调用模型）"));
 const send=await screen.findByText("使用许可发送一次恢复请求");
 expect(screen.getByText(/恢复许可不消除原未知状态/)).toBeTruthy();
 expect(screen.getByText(/可能产生额外调用/)).toBeTruthy();
 expect(screen.queryByText("发送已获准的真实请求")).toBeNull();
 expect(fetcher.mock.calls.filter(x=>x[1].method==='POST')).toHaveLength(1);
 fireEvent.click(send);
 expect(await screen.findByText(/一次恢复请求已登记/)).toBeTruthy();
 const post=fetcher.mock.calls.find(x=>x[0].endsWith('/recovery'))!;
 expect(JSON.parse(post[1].body as string)).toEqual({base:"machine",body_key:"machine:key",question:"预检问题",request_digest:"digest",permit_id:"permit-1"});
 expect((post[1].headers as Record<string,string>)["Idempotency-Key"]).toBeTruthy();
 expect(screen.getByText(/请求结果未知，不会自动重试/)).toBeTruthy();
 expect(fetcher.mock.calls.filter(x=>x[1].method==='POST')).toHaveLength(2);
});
it("does not fall back to ordinary sending for an unauthorized recovery permit",async()=>{
 const fetcher=vi.fn((url:string)=>Promise.resolve(new Response(JSON.stringify(url.endsWith('/preview')?{body_key:"machine:key",authorized:true,request_digest:"digest",payload:{},recovery:{permit_id:"p",batch_id:"b",supersedes_attempt_id:"old",authorized:false}}:empty))));
 vi.stubGlobal("fetch",fetcher);openPreflight();fireEvent.click(screen.getByText("预检当前问题（不调用模型）"));
 const send=await screen.findByText("使用许可发送一次恢复请求");
 expect((send.closest('button') as HTMLButtonElement).disabled).toBe(true);
 fireEvent.click(send);expect(fetcher.mock.calls.some(x=>x[0].endsWith('/recovery'))).toBe(false);
 expect(screen.queryByText("发送已获准的真实请求")).toBeNull();
});
it("drops a recovery permit when the current question changes",async()=>{
 vi.stubGlobal("fetch",vi.fn((url:string)=>Promise.resolve(new Response(JSON.stringify(url.endsWith('/preview')?{body_key:"machine:key",authorized:false,request_digest:"digest",payload:{},recovery:{permit_id:"p",batch_id:"b",supersedes_attempt_id:"old",authorized:true}}:empty)))));
 const page=openPreflight();fireEvent.click(screen.getByText("预检当前问题（不调用模型）"));
 expect(await screen.findByText("使用许可发送一次恢复请求")).toBeTruthy();
 page.rerender(view("另一问题"));expect(screen.queryByText("使用许可发送一次恢复请求")).toBeNull();
});
it("displays the old unknown attempt and its approved recovery as distinct linked records",async()=>{
 vi.stubGlobal("fetch",vi.fn(()=>Promise.resolve(new Response(JSON.stringify({...empty,items:[{id:"old",question:"问题",status:"unknown"},{id:"new",question:"问题",status:"approved",supersedes_attempt_id:"old",recovery_batch_id:"batch-2",answer:{text:"恢复后经审核的答复",references:["E4"]},sources:{evidence:[{reference:"E4",label:"气胸",score:.4}],sample_source:{reference:"S1",labels:[]},knowledge:[]}}]})))));
 openPreflight();expect(await screen.findByText("恢复后经审核的答复")).toBeTruthy();
 expect(screen.getByText(/请求结果未知，不会自动重试/)).toBeTruthy();
 expect(screen.getByText(/关联原未知请求：old；恢复批次：batch-2/)).toBeTruthy();
});
it("removes a one-time recovery send control when its outcome is unknown",async()=>{
 const fetcher=vi.fn((url:string)=>url.endsWith('/recovery')?Promise.reject(Error('network unavailable')):Promise.resolve(new Response(JSON.stringify(url.endsWith('/preview')?{body_key:"machine:key",authorized:false,request_digest:"digest",payload:{},recovery:{permit_id:"p",batch_id:"b",supersedes_attempt_id:"old",authorized:true}}:empty))));
 vi.stubGlobal("fetch",fetcher);openPreflight();fireEvent.click(screen.getByText("预检当前问题（不调用模型）"));
 fireEvent.click(await screen.findByText("使用许可发送一次恢复请求"));
 expect(await screen.findByText(/未确认发送结果/)).toBeTruthy();
 expect(screen.queryByText("使用许可发送一次恢复请求")).toBeNull();
 expect(fetcher.mock.calls.filter(x=>x[0].endsWith('/recovery'))).toHaveLength(1);
});
it("diagnostic retest takes its own permit and never falls back to recovery",async()=>{
 const fetcher=vi.fn((url:string,options:RequestInit)=>Promise.resolve(new Response(JSON.stringify(!options.method?empty:url.endsWith('/preview')?{body_key:"machine:key",authorized:true,request_digest:"same-digest",payload:{},recovery:{permit_id:"old-consumed",authorized:true},diagnostic_retest:{permit_id:"diag",batch_id:"batch",source_completed_delivery_id:"failed200",authorized:true}}:{id:"d",created:true,status:"inflight"}))));
 vi.stubGlobal("fetch",fetcher);openPreflight();fireEvent.click(screen.getByText("预检当前问题（不调用模型）"));
 fireEvent.click(await screen.findByText("使用许可发送一次诊断复验"));
 await waitFor(()=>expect(fetcher.mock.calls.some(x=>x[0].endsWith('/diagnostic-retest'))).toBe(true));
 const sent=fetcher.mock.calls.find(x=>x[0].endsWith('/diagnostic-retest'))!;
 expect(JSON.parse(sent[1].body as string)).toMatchObject({diagnostic_permit_id:"diag",request_digest:"same-digest"});
 expect(fetcher.mock.calls.filter(x=>x[0].endsWith('/recovery'))).toHaveLength(0);
 expect(screen.queryByText("使用许可发送一次恢复请求")).toBeNull();
});
it("unapproved diagnostic permit cannot borrow ordinary or recovery authorization",async()=>{
 vi.stubGlobal("fetch",vi.fn((url:string,options:RequestInit)=>Promise.resolve(new Response(JSON.stringify(!options.method?empty:{body_key:"machine:key",authorized:true,request_digest:"d",payload:{},recovery:{authorized:true},diagnostic_retest:{permit_id:"d",batch_id:"b",source_completed_delivery_id:"f",authorized:false}})))));
 openPreflight();fireEvent.click(screen.getByText("预检当前问题（不调用模型）"));
 expect((await screen.findByRole("button",{name:"使用许可发送一次诊断复验"}) as HTMLButtonElement).disabled).toBe(true);
});
it.each([['open_evidence','E4','打开本次模型依据 E4'],['open_sample_labels','S1','打开样例原标注 S1'],['open_knowledge','K4','打开本次知识原文 K4']])('approved next_step %s opens actual frozen source',async(action,reference,label)=>{
 const sources={evidence:[{reference:'E4',label:'气胸',score:0.2}],sample_source:{reference:'S1',labels:[{name:'Pleural_Thickening',meaning:'胸膜增厚'}]},knowledge:[{reference:'K4',excerpt:'Frozen pneumothorax excerpt'}]};
 vi.stubGlobal('fetch',vi.fn(()=>Promise.resolve(new Response(JSON.stringify({...empty,items:[{id:'next',question:'Q',status:'approved',answer:{text:'模型正文没有本地补句',references:['E4','S1','K4'],next_step:{action,reference}},sources}]})))));
 openPreflight();fireEvent.click(await screen.findByRole('button',{name:label}));
 expect(await screen.findByText('本次核对来源')).toBeTruthy();
 expect(screen.getByText('模型建议的核对动作')).toBeTruthy();
 expect(screen.getByText('模型正文没有本地补句')).toBeTruthy();
});
it('sample-only routed answer opens S1 without requiring E or K',async()=>{
 const data={...empty,items:[{id:'s-only',question:'Q',status:'approved',answer:{text:'固定输出集合与原标注不同',references:['S1'],next_step:{action:'open_sample_labels',reference:'S1'}},sources:{evidence:[],knowledge:[],sample_source:{reference:'S1',labels:[{name:'Infiltration',meaning:'浸润'}]}}}]};
 vi.stubGlobal('fetch',vi.fn(()=>Promise.resolve(new Response(JSON.stringify(data)))));
 openPreflight();fireEvent.click(await screen.findByRole('button',{name:'打开样例原标注 S1'}));
 expect(await screen.findByText('本次核对来源')).toBeTruthy();
 expect(screen.queryByRole('button',{name:/打开本次模型依据/})).toBeNull();
});
it("previews an explicit failed schema source and sends only after separate approval",async()=>{
 const failed={id:"failed02",question:"预检问题",status:"failed",error_code:"invalid_response:unsent_or_undeclared_reference"};
 const schema_repair={batch_id:"schema1",source_attempt_id:"failed02",case:"V19-N02",purpose:"targeted_schema_repair_once"};
 const fetcher=vi.fn((url:string,options:RequestInit)=>Promise.resolve(new Response(JSON.stringify(!options.method?{...empty,items:[failed]}:url.endsWith('/preview')?{body_key:"machine:key",authorized:true,request_digest:"newdigest",payload:{},schema_repair}:{id:"new",created:true,status:"inflight"}))));
 vi.stubGlobal("fetch",fetcher);openPreflight();
 fireEvent.click(await screen.findByText("预检此失败的一次结构修复（不调用模型）"));
 const send=await screen.findByText("发送已获准的真实请求");
 expect(JSON.parse(fetcher.mock.calls[1][1].body as string).schema_repair_source_id).toBe("failed02");
 expect(fetcher.mock.calls.filter(x=>x[1].method==='POST')).toHaveLength(1);
 fireEvent.click(send);
 await waitFor(()=>expect(fetcher.mock.calls.filter(x=>x[1].method==='POST')).toHaveLength(2));
 const sent=fetcher.mock.calls.find(x=>x[1].method==='POST'&&!x[0].endsWith('/preview'))!;
 expect(JSON.parse(sent[1].body as string)).toMatchObject({schema_repair_source_id:"failed02",request_digest:"newdigest"});
 expect(screen.getByText(/真实服务未产生可发布答复/)).toBeTruthy();
});
it("does not offer N06 clinical rejection as a schema repair",async()=>{
 vi.stubGlobal("fetch",vi.fn(()=>Promise.resolve(new Response(JSON.stringify({...empty,items:[{id:"n06",question:"预检问题",status:"failed",error_code:"invalid_response:unsupported_clinical_claim"}]})))));
 openPreflight();expect(await screen.findByText(/真实服务未产生可发布答复/)).toBeTruthy();
 expect(screen.queryByText("预检此失败的一次结构修复（不调用模型）")).toBeNull();
});
it("keeps rejected answer hidden while opening labelled local frozen sources",async()=>{
 const safe_check={kind:"local_frozen_fact_check",sources:{evidence:[{reference:"E4",label:"气胸",score:0,model_version:"frozen-model",limitation:"未校准，不是诊断"}],sample_source:{reference:"S1",labels:[{name:"Pleural_Thickening",meaning:"胸膜增厚"}],limitation:"原始标注可能不完整"},knowledge:[]}};
 vi.stubGlobal("fetch",vi.fn(()=>Promise.resolve(new Response(JSON.stringify({...empty,items:[{id:"rejected",question:"问题",status:"rejected",answer:{text:"无源模型因果",references:[]},safe_check}]})))));
 const page=openPreflight();
 expect(await screen.findByText(/以下是本次资料核对，不是模型回答/)).toBeTruthy();
 expect(screen.queryByText("无源模型因果")).toBeNull();
 expect(screen.getByText(/E4 · 气胸 · 分数 0\.0000/)).toBeTruthy();
 fireEvent.click(screen.getByText("核对冻结模型依据 E4"));
 expect(await screen.findByText("模型：frozen-model")).toBeTruthy();
 page.rerender(<GroundedFollowups runId="other" base="machine" bodyKey="machine:other" question="问题" onIdentityFailure={identity}/>);
 expect(screen.queryByText(/以下是本次资料核对，不是模型回答/)).toBeNull();
});
it("does not display local check injected into pending responses",async()=>{
 vi.stubGlobal("fetch",vi.fn(()=>Promise.resolve(new Response(JSON.stringify({...empty,items:[{id:"pending",question:"问题",status:"pending_review",safe_check:{kind:"local_frozen_fact_check",sources:{}}}]})))));
 openPreflight();expect(await screen.findByText(/等待独立材料审核/)).toBeTruthy();
 expect(screen.queryByText("本地安全降级核对")).toBeNull();
});

it("renders reviewed failed history with separate links and scope isolation",async()=>{
 const replay={kind:"independently_reviewed_history_replay",answer:{text:"真实历史回答提及 E4 和 S1",references:["E4"]},model_refs:["E4"],derived_links:[{reference:"S1",source_kind:"sample_source",origin:"application-derived"}],sources:{evidence:[{reference:"E4",label:"气胸",score:0.6576,model_version:"frozen-model",limitation:"未校准研究输出"}],sample_source:{reference:"S1",labels:[{name:"Pleural_Thickening",meaning:"胸膜增厚"}],limitation:"原标注不等同专业复核"},knowledge:[]}};
 const fetcher=vi.fn((_url:string,_options?:RequestInit)=>{void _url;void _options;return Promise.resolve(new Response(JSON.stringify({...empty,items:[{id:"history",question:"问题",status:"failed",reviewed_history_replay:replay}]})));});vi.stubGlobal("fetch",fetcher);
 const page=openPreflight();
 expect(await screen.findByText("经审核历史输出离线回放")).toBeTruthy();expect(screen.getByText(/原调用状态仍为 failed/)).toBeTruthy();
 fireEvent.click(screen.getByRole("button",{name:"应用解析来源 S1"}));
 expect(await screen.findByText(/胸膜增厚（Pleural_Thickening）/)).toBeTruthy();
 fireEvent.click(screen.getByRole("button",{name:"模型声明来源 E4"}));expect(await screen.findByText("模型：frozen-model")).toBeTruthy();
 expect(fetcher.mock.calls.every(call=>!call[1]?.method)).toBeTruthy();
 page.rerender(<GroundedFollowups runId="different" base="machine" bodyKey="machine:other" question="问题" onIdentityFailure={identity}/>);
 expect(screen.queryByText("真实历史回答提及 E4 和 S1")).toBeNull();expect(screen.queryByText("模型：frozen-model")).toBeNull();
});

it("does not expose unreviewed failed text or a pending replay",async()=>{
 vi.stubGlobal("fetch",vi.fn(()=>Promise.resolve(new Response(JSON.stringify({...empty,items:[{id:"unreviewed",question:"Q",status:"failed",answer:{text:"hidden failed text"}},{id:"pending",question:"Q",status:"pending_review",reviewed_history_replay:{kind:"independently_reviewed_history_replay",answer:{text:"hidden pending replay"}}}]})))));
 openPreflight();expect(await screen.findByText(/等待独立材料审核/)).toBeTruthy();
 expect(screen.queryByText("hidden failed text")).toBeNull();expect(screen.queryByText("hidden pending replay")).toBeNull();expect(screen.queryByText("经审核历史输出离线回放")).toBeNull();
});
