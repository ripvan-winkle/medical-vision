import { useEffect, useRef, useState } from "react";
import { Form, Modal } from "antd";
import { useDraftMemory } from "./DraftMemory";
import { Alert, Button, Input } from "./ui-contract/components";

export type RecordMeta = { id: string; display_name: string; source_label: string; archived: boolean; metadata_version: number };
const trimName = (raw: string) => raw.replace(/^\p{White_Space}+|\p{White_Space}+$/gu, "");
const validName = (raw: string) => {
  if (/[\p{Cc}\u2028\u2029]/u.test(raw)) return "名称不能包含换行或控制字符。";
  const length = Array.from(trimName(raw)).length;
  return length >= 1 && length <= 80 ? "" : "名称须为 1–80 个字符。";
};
export function RecordOrganization({ record, onChanged, onIdentityFailure, tableActions }: { record: RecordMeta; onChanged: () => void; onIdentityFailure: (reason: "401" | "503") => void; tableActions?: boolean }) {
  const memory = useDraftMemory();
  const owner = memory?.owner, epoch = memory?.epoch, active = memory?.active;
  const [action, setAction] = useState<"rename" | "archive" | "restore" | null>(null);
  const [name, setName] = useState(record.display_name);
  const [base, setBase] = useState(record.metadata_version);
  const [latest, setLatest] = useState<RecordMeta | null>(null);
  const [phase, setPhase] = useState<"ready" | "busy" | "unknown" | "conflict">("ready");
  const [error, setError] = useState("");
  const [nameError, setNameError] = useState("");
  const nameId = `record-name-${record.id}`;
  const life = useRef<AbortController | null>(null);
  const inFlight = useRef(false);
  const target = useRef<{ display_name?: string; archived?: boolean } | null>(null);
  useEffect(() => {
    const c = new AbortController(); life.current = c;
    const untrack = memory?.track(c);
    return () => {
      if (inFlight.current) { setPhase("unknown"); setError("身份正在重新核对，操作结果未知，请先查询当前状态。"); }
      c.abort(); untrack?.(); life.current = null;
    };
  }, [owner, epoch, record.id, memory?.track]);
  function open(next: "rename" | "archive" | "restore") {
    setAction(next); setName(record.display_name); setBase(record.metadata_version); setLatest(null);
    setError(""); setNameError(""); setPhase("ready"); target.current = null;
  }
  async function query() {
    const signal = life.current?.signal;
    if (!signal || signal.aborted || inFlight.current) return;
    inFlight.current = true; setPhase("busy");
    const aborted = () => { setPhase("unknown"); setError("身份正在重新核对，操作结果未知，请先查询当前状态。"); };
    signal.addEventListener("abort", aborted, {once:true});
    try {
      const response = await fetch(`/api/image-records/${record.id}`, {signal, credentials:"same-origin",cache:"no-store"});
      if (signal.aborted) return;
      if (response.status === 401) { onIdentityFailure("401"); return; }
      if (!response.ok) throw Error("query");
      const value = await response.json() as RecordMeta;
      if (signal.aborted) return;
      if ((value.id !== record.id) || typeof value.display_name !== "string" || typeof value.archived !== "boolean" || !Number.isSafeInteger(value.metadata_version) || value.metadata_version < 0) throw Error("invalid metadata");
      const desired = target.current;
      if (desired && (desired.display_name === undefined || desired.display_name === value.display_name) && (desired.archived === undefined || desired.archived === value.archived)) {
        setAction(null); setPhase("ready"); onChanged(); return;
      }
      setLatest({...value,id:record.id}); setPhase("conflict"); setError("当前服务器状态与原意图不同。请核对后明确采用最新状态，再重试。");
    } catch { if (!signal.aborted) { setPhase("unknown"); setError("暂时无法查询结果，请先重查当前状态。"); } }
    finally { signal.removeEventListener("abort", aborted); inFlight.current = false; }
  }
  async function submit() {
    const signal = life.current?.signal;
    if (!signal || signal.aborted || !active || inFlight.current || phase !== "ready") return;
    const invalid = action === "rename" ? validName(name) : "";
    if (invalid) { setNameError(invalid); return; }
    const desired = action === "rename" ? {display_name:trimName(name)} : {archived:action === "archive"};
    target.current = desired; inFlight.current = true; setPhase("busy"); setError("");
    const aborted = () => { setPhase("unknown"); setError("身份正在重新核对，操作结果未知，请先查询当前状态。"); };
    signal.addEventListener("abort", aborted, {once:true});
    try {
      const response = await fetch(`/api/image-records/${record.id}/organization`, {method:"PUT",credentials:"same-origin",cache:"no-store",signal,headers:{"Content-Type":"application/json"},body:JSON.stringify({expected_version:base,...desired})});
      if (signal.aborted) return;
      if (response.status === 401) { onIdentityFailure("401"); return; }
      if (response.status === 409) {
        const data = await response.json(); if (signal.aborted) return;
        setLatest(data.current); setPhase("conflict"); setError("记录已被其他操作修改，请核对最新状态。"); return;
      }
      if (response.status >= 500) { setPhase("unknown"); setError("结果未知，请先查询当前状态。"); return; }
      if (!response.ok) { setPhase("ready"); setError("操作被拒绝，请检查输入后重试。"); return; }
      const receipt = await response.json() as RecordMeta & {outcome:string};
      if (signal.aborted) return;
      if (receipt.id !== record.id || !["applied", "unchanged"].includes(receipt.outcome) || !Number.isSafeInteger(receipt.metadata_version) || receipt.metadata_version < base || (desired.display_name !== undefined && receipt.display_name !== desired.display_name) || (desired.archived !== undefined && receipt.archived !== desired.archived)) throw Error("invalid receipt");
      setAction(null); setPhase("ready"); onChanged();
    } catch { if (!signal.aborted) { setPhase("unknown"); setError("结果未知，请先查询当前状态。"); } }
    finally { signal.removeEventListener("abort", aborted); inFlight.current = false; }
  }
  return <>
    <Button size={tableActions ? "small" : undefined} type={tableActions ? "text" : "default"} color={tableActions ? "primary" : undefined} variant={tableActions ? "text" : undefined} onClick={() => open("rename")}>重命名</Button>{" "}
    <Button size={tableActions ? "small" : undefined} type={tableActions ? "text" : "default"} color={tableActions ? "primary" : undefined} variant={tableActions ? "text" : undefined} onClick={() => open(record.archived ? "restore" : "archive")}>{record.archived ? "恢复" : "归档"}</Button>
    <Modal className="record-organization-modal" title={action === "rename" ? "重命名记录" : action === "archive" ? "归档记录" : "恢复记录"}
      open={action !== null} onCancel={() => { if (phase !== "busy" && phase !== "unknown") setAction(null); }} footer={null} destroyOnHidden>
      {action === "rename" ? <Form layout="vertical" requiredMark={false} onFinish={() => void submit()}>
        <Form.Item label="记录名称" htmlFor={nameId} validateStatus={nameError ? "error" : undefined}
          help={nameError ? <span id={`${nameId}-error`} role="alert">{nameError}</span> : undefined}
          extra="前后空白将移除；名称为 1–80 个字符。">
          <Input.TextArea id={nameId} value={name} autoSize={{minRows:1,maxRows:3}}
            aria-invalid={Boolean(nameError)} aria-describedby={nameError ? `${nameId}-error` : undefined}
            onChange={e => { setName(e.target.value); setNameError(""); }}
            disabled={phase === "busy" || phase === "unknown"} />
        </Form.Item>
      </Form> : <p>{action === "archive" ? "归档后可随时恢复，影像及已有研究成果会保留。" : "恢复到未归档列表，已有研究成果保持不变。"}</p>}
      {error && <Alert type="warning" showIcon title={error} />}
      {latest && <p>当前服务器名称：{latest.display_name}；状态：{latest.archived ? "已归档" : "未归档"}。</p>}
      <div className="record-form-actions">
        {phase === "unknown" && <Button onClick={() => void query()}>查询当前状态</Button>}
        {phase === "conflict" && latest && <Button onClick={() => {setBase(latest.metadata_version);setLatest(null);setPhase("ready");setError("");}}>采用最新状态并保留输入</Button>}
        {phase === "ready" && <Button type="primary" onClick={() => void submit()}>确认{action === "rename" ? "保存" : action === "archive" ? "归档" : "恢复"}</Button>}
        {phase !== "unknown" && <Button disabled={phase === "busy"} onClick={() => setAction(null)}>取消</Button>}
      </div>
      {phase === "busy" && <p role="status">正在处理…</p>}
    </Modal>
  </>;
}
