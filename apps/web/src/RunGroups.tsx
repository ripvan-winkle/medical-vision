import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { carryRecordList, withRecordList } from "./recordQuery";
import { reanalysisPrefix, useDraftMemory, type ReanalysisDisposition } from "./DraftMemory";
import { request } from "./identity";
import { unsupportedImageDepthMessage } from "./imageInput";
import { RouteButton } from "./RouteButton";
import { Alert, Button, DialogActions, StatusTag, SurfaceCard } from "./ui-contract/components";
import { Modal, Timeline } from "antd";

type Props = {recordId:string; selectedRun?:string; selectedStatus?:string; historyOnly?:boolean; embedded?:boolean; recordsQuery?:string; onIdentityFailure:(reason:"401"|"503")=>void};
type Groups = {
  current_id:string|null;
  items:{id:string;run_number:number;status:string;created_at:string;version_count:number}[];
};
type Intent = {expected_run_id:string; save_operation_id:string|null};
type Pending = {owner:string; key:string; intent:Intent; disposition:string};
type Receipt = {id:string;run_number:number};
const labels:Record<string,string> = {queued:"排队中",running:"运行中",succeeded:"已完成",failed:"失败",interrupted:"中断"};

function readPending(recordId:string,owner:string|null):Pending|null {
  try {
    const value=JSON.parse(sessionStorage.getItem(reanalysisPrefix+recordId) ?? "null") as Pending|null;
    return value && value.owner===owner && typeof value.key==="string" && value.intent?.expected_run_id ? value : null;
  } catch { return null; }
}

export function RunGroups({recordId,selectedRun,selectedStatus,historyOnly=false,embedded=false,recordsQuery,onIdentityFailure}:Props) {
  const memory=useDraftMemory();
  const owner=memory?.owner ?? null;
  const active=memory?.active ?? true;
  const track=memory?.track;
  const epoch=memory?.epoch;
  const nav=useNavigate();
  const { search } = useLocation();
  const destination = (path: string) => recordsQuery === undefined ? carryRecordList(path, search) : withRecordList(path, recordsQuery);
  const path=`/api/image-records/${recordId}/runs`;
  const [data,setData]=useState<Groups|null>(null);
  const [loadError,setLoadError]=useState(false);
  const [refresh,setRefresh]=useState(0);
  const [dialog,setDialog]=useState(false);
  const [phase,setPhase]=useState<"ready"|"sending"|"unknown"|"missing"|"rejected">("ready");
  const [error,setError]=useState("");
  const [completedPreparation,setCompletedPreparation]=useState("");
  const [pending,setPending]=useState<Pending|null>(()=>readPending(recordId,owner));
  const life=useRef<AbortController|null>(null);
  const inflight=useRef(false);
  const pendingRef=useRef(pending);
  useEffect(()=>{
    if (!active || (memory && !owner)) return;
    const controller=new AbortController();
    const untrack=track?.(controller);
    life.current=controller;
    setLoadError(false);
    request<Groups>(path,{signal:controller.signal}).then(result=>{
      if (!Array.isArray(result.items)) throw new Error("invalid run list");
      if (!controller.signal.aborted) setData(result);
    }).catch(e=>{
      if (controller.signal.aborted) return;
      if (e instanceof Error && e.message==="401") onIdentityFailure("401");
      else setLoadError(true);
    });
    return ()=>{controller.abort();untrack?.();life.current=null;};
  },[active,owner,epoch,track,path,refresh,selectedStatus,onIdentityFailure]);

  function updatePending(value:Pending|null) {
    pendingRef.current=value;
    setPending(value);
    try {
      if (value) sessionStorage.setItem(reanalysisPrefix+recordId,JSON.stringify(value));
      else sessionStorage.removeItem(reanalysisPrefix+recordId);
    } catch { /* Current navigation session still retains the operation. */ }
  }
  function resolved(receipt:Receipt) {
    updatePending(null);
    setDialog(false);
    nav(destination(`/runs/${receipt.id}`),{state:{showProgress:true}});
  }
  async function send(value:Pending,lookup=false) {
    const signal=life.current?.signal;
    if (!active || !signal || signal.aborted || inflight.current || value.owner!==owner) return;
    inflight.current=true;
    setPhase("sending");
    setError("");
    const interrupted=()=>setPhase("unknown");
    signal.addEventListener("abort",interrupted,{once:true});
    try {
      if (lookup) {
        const result=await request<{lookup:"resolved"|"missing"}&Partial<Receipt>>(`${path}/operations/${value.key}`,{signal});
        if (signal.aborted) return;
        if (result.lookup==="resolved"&&result.id&&result.run_number) resolved({id:result.id,run_number:result.run_number});
        else if (result.lookup==="missing") setPhase("missing");
        else setPhase("unknown");
      } else {
        const receipt=await request<Receipt>(path,{signal,method:"POST",
          headers:{"Idempotency-Key":value.key},body:JSON.stringify(value.intent)});
        if (!signal.aborted) {
          if (receipt.id&&receipt.run_number) resolved(receipt);
          else setPhase("unknown");
        }
      }
    } catch (reason) {
      if (signal.aborted) return;
      const code=reason instanceof Error?reason.message:"";
      if (code==="401") onIdentityFailure("401");
      if (!lookup && ["400","403","404","409","415","422"].includes(code)) {
        setPhase("rejected");
        setError(code==="415"?unsupportedImageDepthMessage:code==="409"?"发起被拒绝：当前运行、在途状态或草稿可能已变化。请核查原运行后重试。":"服务拒绝了这次发起。");
      } else {
        setPhase("unknown");
        setError("结果未知，请按原发起标识查询。");
      }
    } finally {
      signal.removeEventListener("abort",interrupted);
      inflight.current=false;
    }
  }
  function prepare(disposition?:ReanalysisDisposition) {
    if (!owner || !selectedRun || !life.current || life.current.signal.aborted) return;
    if (pendingRef.current) {
      setPhase("unknown");
      setDialog(true);
      return;
    }
    const intent={expected_run_id:selectedRun,save_operation_id:disposition?.saveOperationId??null};
    const value={owner,key:crypto.randomUUID(),intent,disposition:disposition?.label??"原运行未提交草稿处置。"};
    updatePending(value);
    if (disposition) setCompletedPreparation(disposition.label);
    setPhase("ready");
    setDialog(true);
    setError("");
  }
  function begin() {
    if (pending) {setPhase("unknown");setDialog(true);return;}
    if (!selectedRun) return;
    if (!memory?.guardNavigation({to:`/runs/${selectedRun}#reanalyze`,kind:"reanalyze",resume:prepare})) prepare();
  }
  function close() {
    if (phase==="sending") return;
    if (phase==="ready") updatePending(null);
    setDialog(false);
  }
  if (!active) return null;
  const canStart=Boolean(!historyOnly && selectedRun && data?.current_id===selectedRun &&
    !data.items.some(item=>item.status==="running"||item.status==="queued"));
  const content = <>
    {loadError ? <><Alert type="error" title="运行历史读取失败。"/><Button onClick={()=>setRefresh(n=>n+1)}>重试运行历史</Button></> :
      !data ? <p role="status">正在读取运行历史…</p> : !data.items.length ? <p>尚未开始分析。</p> :
      <Timeline variant="filled" items={data.items.map(run => ({
        color: run.status === "succeeded" ? "green" : run.status === "failed" ? "red" : "blue",
        content: <div className="run-history-entry" key={run.id}>
          <div className="run-history-heading">
            <strong>第 {run.run_number} 次</strong>
            <StatusTag status={run.status === "succeeded" ? "success" : run.status === "failed" || run.status === "interrupted" ? "warning" : "info"}>{labels[run.status]}</StatusTag>
            {run.id === data.current_id && <StatusTag status="neutral">当前运行</StatusTag>}
          </div>
          <div className="run-history-meta">
            <time dateTime={run.created_at}>{new Date(run.created_at).toLocaleString()}</time>
            <span>{run.version_count ? `${run.version_count} 个正式版本` : "暂无正式版本"}</span>
          </div>
          <div className="run-history-actions">
            {!historyOnly && <RouteButton type="text" size="small" to={destination(`/runs/${run.id}`)}>{selectedRun === run.id ? "查看本次运行" : "查看运行"}</RouteButton>}
            {historyOnly && selectedRun === run.id ? <span aria-current="page">正在查看</span> :
              <RouteButton type="text" size="small" to={destination(`/runs/${run.id}/history`)}>正式版本</RouteButton>}
            {!historyOnly && !selectedRun && run.id === data.current_id && <RouteButton type="text" size="small" to={`${destination(`/runs/${run.id}`)}#reanalyze`}>前往重新分析</RouteButton>}
          </div>
        </div>,
      }))} />}
    {!historyOnly&&(canStart || pending)&&<Button id="reanalyze" onClick={begin}>{pending?"处理重新分析发起":"重新分析"}</Button>}
    {!dialog && completedPreparation && <p role="status">{completedPreparation}</p>}
    <Modal title="确认重新分析" open={dialog} onCancel={close}
      footer={<DialogActions cancel={<Button disabled={phase==="sending"} onClick={close}>取消</Button>}>
        {pending&&phase==="unknown"&&<Button onClick={()=>void send(pending,true)}>查询发起结果</Button>}
        {phase==="rejected"&&<Button onClick={()=>{updatePending(null);setDialog(false);setRefresh(n=>n+1);}}>结束此发起并刷新</Button>}
        {pending&&(phase==="ready"||phase==="missing"||phase==="rejected")&&
          <Button type="primary" onClick={()=>void send(pending)}>{phase==="ready"?"确认发起":"重试发起"}</Button>}
      </DialogActions>}>
      <p>将使用原影像发起一次独立运行，原运行和正式成果会保留。</p>
      {pending&&<p>{pending.disposition}</p>}
      {error&&<p role="alert">{error}</p>}
      {phase==="sending"&&<p role="status">正在处理发起请求…</p>}
      {phase==="unknown"&&<p role="status">请先查询原请求的结果。</p>}
      {phase==="missing"&&<p role="status">原发起尚未查到，可用同一标识重试。</p>}
    </Modal>
  </>;
  return embedded ? content : <SurfaceCard title="运行历史">{content}</SurfaceCard>;
}
