import { Drawer } from "antd";
import { useEffect, useRef, useState } from "react";
import { request } from "./identity";
import { useDraftMemory } from "./DraftMemory";
import { Alert, Button, Disclosure } from "./ui-contract/components";
import "./grounded-followups.css";
import { SampleLearningDetails, type SampleLearning } from "./SampleLearning";

type Payload = {
  sample_details?: SampleLearning;
  knowledge_sources?: {knowledge_id:string;source:{title:string;organization:string;version:string;location:string;url:string};license:{name:string;url:string}}[];
  evidence: { reference: string; label: string; score: number | null; model_version?: string; limitation?: string }[];
  sample_source: { reference: string; labels: { name: string; meaning: string }[]; limitation?: string; training_relation?: {model_version:string;split:string;limitation:string} };
  knowledge: { reference: string; excerpt: string }[];
};
type QualityFix = {contract:string;batch_id:string;source_rejected_delivery_id:string;case:string;purpose:string};
type NextStep = {action:"open_evidence"|"open_sample_labels"|"open_knowledge";reference:string};
type SchemaRepair = {batch_id:string;source_attempt_id:string;case:string;purpose:string};
type HistoryReplay = {kind:"independently_reviewed_history_replay";answer:{text:string;references:string[];next_step?:NextStep};sources:Payload;model_refs:string[];derived_links:{reference:string;source_kind:"evidence"|"sample_source"|"knowledge";origin:"application-derived"}[]};
type Batch = {batch_id: string; case: string};
type Turn = { v27_batch?: Batch; reviewed_history_replay?:HistoryReplay; safe_check?:{kind:"local_frozen_fact_check";sources:Payload}; schema_repair?:SchemaRepair; quality_fix?:QualityFix; source_completed_delivery_id?: string; diagnostic_batch_id?: string; supersedes_attempt_id?: string | null; recovery_batch_id?: string | null; id: string; question: string; status: string; error_code?: string; answer?: { text: string; references: string[]; next_step?:NextStep }; sources?: Payload };
function historyReplay(turn:Turn) { return turn.status==="failed"&&turn.reviewed_history_replay?.kind==="independently_reviewed_history_replay"?turn.reviewed_history_replay:undefined; }
function sourceStep(reference:string,sources:Payload):NextStep { return {reference,action:sources.evidence.some(x=>x.reference===reference)?"open_evidence":sources.sample_source.reference===reference?"open_sample_labels":"open_knowledge"}; }
type Read = { run_id: string; base: string; body_key: string; trials_configured?: boolean; items: Turn[] };
type Recovery = { permit_id: string; batch_id: string; supersedes_attempt_id: string; authorized: boolean };
type DiagnosticRetest = { permit_id: string; batch_id: string; source_completed_delivery_id: string; authorized: boolean };
type Preview = { v27_batch?: Batch; slot_used?: boolean; wire_held?: boolean; schema_repair?:SchemaRepair; quality_fix?:QualityFix; diagnostic_retest?: DiagnosticRetest; recovery?: Recovery; body_key: string; request_digest: string; authorized: boolean; payload: Payload };
const statusLabels: Record<string,string> = {
  inflight: "请求已登记，正在处理；若处理中断先核查，不重复发送。",
  pending_review: "真实服务已返回，等待独立材料审核，正文尚未发布。",
  approved: "真实服务回答已通过本次材料审核；不是医学有效性认证。",
  unknown: "请求结果未知，不会自动重试。请先核查台账。",
  failed: "真实服务未产生可发布答复；本地追问仍可用。",
  rejected: "回答未通过材料审核，不发布正文。",
};
function CitationContents({reference, sources}: {reference: string; sources: Payload}) {
  const evidence=sources.evidence?.find(x=>x.reference===reference);
  const knowledge=sources.knowledge?.find(x=>x.reference===reference);
  const provenance=sources.knowledge_sources?.find(x=>x.knowledge_id===reference);
  return <>
    {evidence && <><p>本图模型数值：{evidence.label} · 原值 {evidence.score===null?"缺失":String(evidence.score)}</p><p>模型：{evidence.model_version || "未提供"}</p><p>{evidence.limitation}</p></>}
    {reference===sources.sample_source?.reference && <><p>数据集原始标注：{sources.sample_source.labels.map(x=>`${x.meaning}（${x.name}）`).join("、")}</p><p>{sources.sample_source.limitation}</p></>}
    {reference===sources.sample_source?.reference && sources.sample_source.training_relation && <p>本次实际发送的训练关系：{sources.sample_source.training_relation.model_version} · {sources.sample_source.training_relation.split}。{sources.sample_source.training_relation.limitation}</p>}
    {reference===sources.sample_source?.reference && sources.sample_details && <SampleLearningDetails sample={sources.sample_details}/>}
    {knowledge && <><p>本次实际发送的知识原文（不是本图发现）</p><blockquote>{knowledge.excerpt}</blockquote>{provenance&&<><p>{provenance.source.organization} · {provenance.source.version} · {provenance.source.location}</p><a href={provenance.source.url} target="_blank" rel="noreferrer">{provenance.source.title}</a>{" · "}<a href={provenance.license.url} target="_blank" rel="noreferrer">{provenance.license.name}</a></>}</>}
  </>;
}
function Citation({reference,sources}:{reference:string;sources:Payload}) {
 return <Disclosure label={`打开本次引用 ${reference}`}><CitationContents reference={reference} sources={sources}/></Disclosure>;
}
const actionLabels={open_evidence:"打开本次模型依据",open_sample_labels:"打开样例原标注",open_knowledge:"打开本次知识原文"};
function stepAvailable(step:NextStep,sources:Payload) {
 return step.action==="open_evidence"?sources.evidence.some(x=>x.reference===step.reference):step.action==="open_sample_labels"?sources.sample_source.reference===step.reference:step.action==="open_knowledge"?sources.knowledge.some(x=>x.reference===step.reference):false;
}

export function GroundedFollowups({runId,base,bodyKey,question,onIdentityFailure}: {
  runId:string;base:string;bodyKey:string;question:string;onIdentityFailure:(reason:"401"|"503")=>void;
}) {
  const memory=useDraftMemory();
  const active=memory ? memory.active && !!memory.owner : true;
  const scope=JSON.stringify([memory?.owner,memory?.epoch,runId,base,bodyKey]);
  const root=`/api/research-runs/${runId}/grounded-followups`;
  const [state,setState]=useState<{scope:string;data?:Read;failed?:boolean}|null>(null);
  const [preview,setPreview]=useState<{scope:string;question:string;value:Preview}|null>(null);
  const [notice,setNotice]=useState("");
  const [opened,setOpened]=useState<{scope:string;turn:string;step:NextStep}|null>(null);
  const [busy,setBusy]=useState(false),[reload,setReload]=useState(0);
  const action=useRef<AbortController|null>(null);
  useEffect(()=>()=>action.current?.abort(),[scope,active,question]);
  useEffect(()=>{
    if(!active)return;
    const c=new AbortController(); let timer:ReturnType<typeof setTimeout>|undefined;
    const read=()=>request<Read>(`${root}?base=${encodeURIComponent(base)}`,{signal:c.signal}).then(data=>{
      if(c.signal.aborted)return;
      if(data.run_id!==runId||data.base!==base||data.body_key!==bodyKey)throw Error("scope");
      setState({scope,data});
      if(data.items.some(x=>x.status==="inflight"||x.status==="pending_review"))timer=setTimeout(read,3000);
    }).catch(error=>{
      if(c.signal.aborted)return;
      if(error instanceof Error&&error.message==="401")onIdentityFailure("401");
      else setState({scope,failed:true});
    });
    void read();return()=>{c.abort();if(timer)clearTimeout(timer);};
  },[scope,active,root,runId,base,bodyKey,reload,onIdentityFailure]);
  const current=active&&state?.scope===scope?state:null;
  const openTurn=opened?.scope===scope&&active?current?.data?.items.find(x=>x.id===opened.turn&&(x.status==="approved"||historyReplay(x)||(["failed","rejected"].includes(x.status)&&x.safe_check?.kind==="local_frozen_fact_check"))):undefined;
  const openSources=openTurn?.status==="approved"?openTurn.sources:(openTurn&&historyReplay(openTurn)?.sources)||openTurn?.safe_check?.sources;
  const selected=preview?.scope===scope&&preview.question===question?preview.value:null;
  const diagnostic=selected?.diagnostic_retest;
  const recovery=diagnostic ? undefined : selected?.recovery;
  const canSend=selected ? (diagnostic ? diagnostic.authorized : recovery ? recovery.authorized : selected.authorized) : false;
  async function act(send:boolean,repairSource?:string){
    if(!active||busy||!question.trim()||(send&&!canSend))return;
    const c=new AbortController();action.current=c;setBusy(true);setNotice("");
    try{
      const sourceAttempt = send ? selected?.schema_repair?.source_attempt_id : repairSource;
      const path = send ? (diagnostic ? `${root}/diagnostic-retest` : recovery ? `${root}/recovery` : root) : `${root}/preview`;
      const value = await request<Preview>(path, {
        method: "POST",
        signal: c.signal,
        headers: send ? { "Idempotency-Key": crypto.randomUUID() } : {},
        body: JSON.stringify({
          base, body_key: bodyKey, question,
          ...(sourceAttempt ? { schema_repair_source_id: sourceAttempt } : {}),
          ...(send && {
            request_digest: selected!.request_digest,
            ...(selected?.v27_batch ? { batch_id: selected.v27_batch.batch_id } : {}),
            ...(diagnostic ? { diagnostic_permit_id: diagnostic.permit_id } : recovery ? { permit_id: recovery.permit_id } : {}),
          }),
        }),
      });
      if(c.signal.aborted)return;
      if(send){setNotice(diagnostic?"一次诊断复验已登记；既有未知和失败记录均保留，不自动再试。":recovery?"一次恢复请求已登记；原未知记录仍保留。请先读取状态，不重复发送。":"请求已登记；先重新读取状态，不重复点击发送。");setPreview(null);setReload(x=>x+1);}
      else {if(value.body_key!==bodyKey)throw Error("scope");setPreview({scope,question,value});}
    }catch(error){
      if(c.signal.aborted)return;
      if(send&&(recovery||diagnostic||selected?.schema_repair)){setPreview(null);setReload(x=>x+1);}
      if(error instanceof Error&&error.message==="401")onIdentityFailure("401");
      else setNotice(send?"未确认发送结果。请先重新读取状态，不自动重发；本地追问仍可用。":"此问题或配置尚未获真实出站放行；可使用上方本地追问。本次预检没有调用模型。");
    }finally{if(action.current===c){action.current=null;setBusy(false);}}
  }
  const data = current?.data;
  if (!active || (data?.trials_configured === false && data.items.length === 0)) return null;
  return <section className="grounded-followups" aria-label="获准问题的真实服务验证">
    <Disclosure label="获准问题的真实服务验证">
    <p>仅本轮已审核的测试问句和上下文可以外发。任意自由问题仍走上方本地规则，不代表一般自然问答已经开放。预检和读取不会调用模型。</p>
    {current?.failed&&<Alert type="info" title="真实服务测试尚未就绪，本地追问不受影响。"/>}
    <Button disabled={busy||!question.trim()} onClick={()=>void act(false)}>预检当前问题（不调用模型）</Button>
    {selected?.schema_repair&&<p>一次结构修复批次 {selected.schema_repair.batch_id}，关联失败交付 {selected.schema_repair.source_attempt_id}。仅修复来源引用和单个核对动作格式，不修改旧失败答复，每个来源最多一次。</p>}
    {selected?.quality_fix&&<p>正式结构化质量修复/评测批次：{selected.quality_fix.batch_id}；题号 {selected.quality_fix.case}；关联已拒绝答复 {selected.quality_fix.source_rejected_delivery_id}。不是恢复旧未知请求，历史失败均保留。</p>}
    {selected?.v27_batch&&<p>v0.27 批次 {selected.v27_batch.batch_id} · {selected.v27_batch.case}</p>}
    {selected&&<>{diagnostic?<>
      <p>这是对已收到 HTTP 200 但工程校验失败交付的独立诊断复验，不是再次恢复旧未知请求。旧记录和已消费许可均保留。</p>
      <p>诊断批次：{diagnostic.batch_id}；来源失败交付：{diagnostic.source_completed_delivery_id}。</p>
      <p>{diagnostic.authorized?"已获准仅发送一次相同正文用于诊断，可能产生额外调用。":"诊断复验许可尚未放行，不能发送。"}</p>
      <Button disabled={busy||!canSend} onClick={()=>void act(true)}>使用许可发送一次诊断复验</Button>
    </>:recovery?<>
      <Alert type="warning" title="原请求结果仍未知；恢复许可不消除原未知状态，也不证明提供方未执行。"/>
      <p>一次恢复许可：{recovery.permit_id}；批次：{recovery.batch_id}；关联原请求：{recovery.supersedes_attempt_id}。</p>
      <p>{recovery.authorized?"此许可仅允许显式发起一次恢复请求，可能产生额外调用。":"本次恢复许可尚未获放行，不能发送。"}</p>
      <Button disabled={busy||!canSend} onClick={()=>void act(true)}>使用许可发送一次恢复请求</Button>
    </>:<><p>{selected.slot_used ? "本批次已有本题记录，请读取状态。" : selected.wire_held ? "同一请求仍在处理、待审或结果未知，请核查台账。" : selected.authorized ? "本次精确请求已获放行。" : "本次精确请求尚未获放行，不能发送。"}</p><Button disabled={busy||!canSend} onClick={()=>void act(true)}>发送已获准的真实请求</Button></>}</>}
    {notice&&<p role="status">{notice}</p>}
    <Button onClick={()=>setReload(x=>x+1)}>读取真实请求状态（不重发）</Button>
    {current?.data?.items.map(turn=><article key={turn.id}>
      <p><strong>测试问题：</strong>{turn.question}</p><p>{statusLabels[turn.status]||"状态暂不可识别，请先核查。"}</p>
      {turn.v27_batch&&<p>v0.27 批次 {turn.v27_batch.batch_id} · {turn.v27_batch.case}</p>}
      {turn.schema_repair&&<p>结构修复交付，来源失败记录 {turn.schema_repair.source_attempt_id}；批次 {turn.schema_repair.batch_id}。旧失败保留。</p>}
      {turn.status==="failed"&&!turn.v27_batch&&!turn.schema_repair&&turn.question===question&&["invalid_response:invalid_response","invalid_response:unsent_or_undeclared_reference","invalid_response:answer_references_invalid"].includes(turn.error_code||"")&&<Button disabled={busy} onClick={()=>void act(false,turn.id)}>预检此失败的一次结构修复（不调用模型）</Button>}
      {turn.quality_fix&&<p>合约 {turn.quality_fix.contract}，批次 {turn.quality_fix.batch_id}，目的 {turn.quality_fix.purpose}，来源已拒绝答复 {turn.quality_fix.source_rejected_delivery_id}。</p>}
      {turn.source_completed_delivery_id&&<p>独立诊断复验交付，来源已完成失败交付：{turn.source_completed_delivery_id}；批次：{turn.diagnostic_batch_id}。旧记录不变。</p>}
      {turn.supersedes_attempt_id&&<p>本次为恢复交付，关联原未知请求：{turn.supersedes_attempt_id}；恢复批次：{turn.recovery_batch_id || "未提供"}。原未知记录仍保留。</p>}
      {["failed","rejected"].includes(turn.status)&&turn.safe_check?.kind==="local_frozen_fact_check"&&<section aria-label="本地安全降级核对">
        <h4>本地安全降级核对</h4>
        <p>模型答复未通过核验，以下是本次资料核对，不是模型回答。未生成新的医学解释，原失败或拒绝记录仍保留。</p>
        {turn.safe_check.sources.evidence.map(item=><div key={item.reference}><p>{item.reference} · {item.label} · 分数 {item.score===null?"缺失":item.score.toFixed(4)}</p><p>{item.limitation}</p><Button onClick={()=>setOpened({scope,turn:turn.id,step:{action:"open_evidence",reference:item.reference}})}>核对冻结模型依据 {item.reference}</Button></div>)}
        <p>S1 数据集原始标注：{turn.safe_check.sources.sample_source.labels.map(item=>`${item.meaning}（${item.name}）`).join("、")}</p>
        <p>{turn.safe_check.sources.sample_source.limitation}</p>
        <Button onClick={()=>setOpened({scope,turn:turn.id,step:{action:"open_sample_labels",reference:"S1"}})}>核对冻结原标注 S1</Button>
      </section>}
      {historyReplay(turn)&&<section aria-label="经审核历史输出离线回放">
        <h4>经审核历史输出离线回放</h4>
        <p>原调用状态仍为 failed，原错误与模型声明引用未修改。这里只回放经独立审核的历史实际输出，不是本次在线问答成功，不进入后续对话上下文。</p>
        <p>{historyReplay(turn)!.answer.text}</p>
        <h5>模型声明来源</h5>
        {historyReplay(turn)!.model_refs.map(ref=><Button key={ref} onClick={()=>setOpened({scope,turn:turn.id,step:sourceStep(ref,historyReplay(turn)!.sources)})}>模型声明来源 {ref}</Button>)}
        <h5>应用解析来源</h5>
        <p>以下链接仅从正文显式编号与该次已发送来源确定，不是模型补写的 references，也不新增医学解释。</p>
        {historyReplay(turn)!.derived_links.map(link=><Button key={link.reference} onClick={()=>setOpened({scope,turn:turn.id,step:sourceStep(link.reference,historyReplay(turn)!.sources)})}>应用解析来源 {link.reference}</Button>)}
      </section>}
      {turn.status==="approved"&&turn.answer&&turn.sources&&<><h4>实时服务回答</h4><p>{turn.answer.text}</p>{turn.answer.next_step&&<div><h4>模型建议的核对动作</h4><p>以下按钮由应用按模型返回的动作映射，不是追加的模型正文。</p><Button disabled={!stepAvailable(turn.answer.next_step,turn.sources)} onClick={()=>setOpened({scope,turn:turn.id,step:turn.answer!.next_step!})}>{actionLabels[turn.answer.next_step.action]} {turn.answer.next_step.reference}</Button></div>}{turn.answer.references.map(ref=><Citation key={ref} reference={ref} sources={turn.sources!}/>)}</>}
    </article>)}
    <Drawer title="本次核对来源" open={!!openTurn&&!!opened} onClose={()=>setOpened(null)} size="min(480px, 100vw)" rootClassName="grounded-followups-source-drawer">
      {openSources&&opened&&<div className="grounded-followups"><CitationContents reference={opened.step.reference} sources={openSources}/></div>}
    </Drawer>
    </Disclosure>
  </section>;
}
