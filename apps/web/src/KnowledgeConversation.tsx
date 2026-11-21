import { useEffect, useRef, useState } from "react";
import { request, type IdentityFailure } from "./identity";
import { LibrarySource, type LibraryEntry } from "./KnowledgeSource";
import { SummaryButton } from "./SummaryButton";
import { Alert, Button, Disclosure, Input } from "./ui-contract/components";
import "./knowledge-library.css";

type Turn = {
  id: string;
  operation_id: string;
  question: string;
  status: "pending" | "succeeded" | "no_match" | "no_basis" | "failed";
  answer: string | null;
  attempt: number;
};
type Session = { id: string; run_id: string | null; body_key: string | null; entry: LibraryEntry; turns: Turn[] };
export type KnowledgeStart = { knowledge_id: string; version: string; catalog_sha?: string };
const root = "/api/knowledge-questions/conversations";

export function KnowledgeConversation({ start, initialId, runId, onIdentityFailure, onActivity, onTransfer, readOnly = false }: {
  readOnly?: boolean;
  start?: KnowledgeStart;
  initialId?: string;
  runId?: string;
  onIdentityFailure: IdentityFailure;
  onActivity?: () => void;
  onTransfer?: (entry: LibraryEntry, turnId: string) => void;
}) {
  const [id, setId] = useState(initialId);
  const [session, setSession] = useState<Session>();
  const [readFailed, setReadFailed] = useState(false);
  const [opening, setOpening] = useState(false);
  const [writing, setWriting] = useState(false);
  const [error, setError] = useState("");
  const [question, setQuestion] = useState("");
  const [reload, setReload] = useState(0);
  const action = useRef<AbortController | null>(null);
  const marker = useRef<{ question: string; operation: string } | null>(null);
  const panel = useRef<HTMLElement>(null);
  const suffix = runId ? `?run_id=${encodeURIComponent(runId)}` : "";
  useEffect(() => () => action.current?.abort(), []);
  useEffect(() => { if (id) panel.current?.focus(); }, [id]);
  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function read() {
      try {
        const value = await request<Session>(`${root}/${id}${suffix}`, {signal:controller.signal});
        if (controller.signal.aborted) return;
        if (value.id !== id || value.run_id !== (runId ?? null)) throw Error("scope");
        if (marker.current && value.turns.some(turn => turn.operation_id === marker.current?.operation)) {
          marker.current = null;
          setQuestion("");
          setError("");
        }
        setSession(value);
        setReadFailed(false);
        if (value.turns.some(turn => turn.status === "pending")) timer = setTimeout(() => void read(), 900);
      } catch (failure) {
        if (controller.signal.aborted) return;
        if (failure instanceof Error && failure.message === "401") onIdentityFailure("401");
        else setReadFailed(true);
      }
    }
    void read();
    return () => { controller.abort(); if (timer) clearTimeout(timer); };
  }, [id, runId, suffix, reload, onIdentityFailure]);

  async function open() {
    if (!start || action.current) return;
    const controller = new AbortController();
    action.current = controller;
    setOpening(true);
    setError("");
    try {
      let bodyKey: string | undefined;
      if (runId) {
        const scope = await request<{run_id:string; body_key:string}>(`/api/research-runs/${runId}/followups`, {signal:controller.signal});
        if (scope.run_id !== runId) throw Error("scope");
        bodyKey = scope.body_key;
      }
      const result = await request<{id:string}>(root, {method:"POST",signal:controller.signal,
        body:JSON.stringify({...start, ...(runId ? {run_id:runId,body_key:bodyKey} : {})})});
      if (!controller.signal.aborted) setId(result.id);
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (failure instanceof Error && failure.message === "401") onIdentityFailure("401");
      else setError("知识版本或会话读取失败，请重试；如版本已变化，请重新打开知识条目。");
    } finally {
      if (action.current === controller) action.current = null;
      if (!controller.signal.aborted) setOpening(false);
    }
  }

  async function write(retry?: Turn) {
    if (!id || !session || action.current || session.turns.some(turn => turn.status === "pending")) return;
    const prompt = question.trim();
    if (!retry && !prompt) return;
    if (!retry && marker.current && marker.current.question !== prompt) {
      setError("上一问题尚未确认，请重新读取会话或用原问题重试提交。");
      return;
    }
    if (!retry) marker.current ??= {question:prompt, operation:crypto.randomUUID()};
    const controller = new AbortController();
    action.current = controller;
    setWriting(true);
    setError("");
    try {
      const path = `${root}/${id}/turns${retry ? `/${retry.id}/retry` : ""}${suffix}`;
      await request<Turn>(path, {method:"POST",signal:controller.signal,
        headers:retry ? {} : {"Idempotency-Key":marker.current!.operation},
        body:JSON.stringify(retry ? {attempt:retry.attempt} : {question:prompt})});
      if (!controller.signal.aborted) {
        if (!retry) { marker.current = null; setQuestion(""); }
        setReload(n => n + 1);
        onActivity?.();
      }
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (failure instanceof Error && failure.message === "401") onIdentityFailure("401");
      else {
        setError("问题状态暂未确认，请重新读取会话。");
        setReload(n => n + 1);
      }
    } finally {
      if (action.current === controller) action.current = null;
      if (!controller.signal.aborted) setWriting(false);
    }
  }

  if (!id) return <>
    {!readOnly && start && <Button disabled={opening} onClick={() => void open()}>{opening ? "正在打开概念问答…" : "开始概念追问"}</Button>}
    {error && <Alert type="warning" title={error} />}
  </>;
  return <section ref={panel} tabIndex={-1} className="knowledge-conversation" aria-label="概念问答">
    <h3>概念问答{session ? ` · ${session.entry.label}` : ""}</h3>
    {session && <p>所用来源 {session.entry.source.organization} · {session.entry.source.version}。回答仅使用这一版通用知识。</p>}
    {!session && !readFailed && <p role="status">正在读取知识会话…</p>}
    {readFailed && <><Alert type="warning" title="会话读取失败，已保存的问题仍保留。" /><Button onClick={() => setReload(n => n + 1)}>重试读取会话</Button></>}
    {session?.turns.map(turn => <article className="followup-turn" key={turn.id}>
      <p><strong>问题</strong> {turn.question}</p>
      {turn.status === "pending" && <p role="status">正在回答，问题已保存…</p>}
      {turn.status === "no_match" && <p role="status">当前概念没有匹配到这个问题，可改问定义、原文或适用范围。</p>}
      {turn.status === "no_basis" && <p role="status">通用知识没有本图依据。可改问所选概念。</p>}
      {turn.status === "failed" && <><Alert type="warning" title="本机知识读取或回答失败，原问题已保留。" />
        {!readOnly && <Button disabled={writing || session.turns.some(item => item.status === "pending")} onClick={() => void write(turn)}>重试此知识问题</Button>}</>}
      {turn.status === "succeeded" && <>
        <p>{turn.answer}</p>
        <Disclosure label={`查看${session.entry.label}引用与原文`}><LibrarySource entry={session.entry} /></Disclosure>
        {runId && session.body_key && <SummaryButton runId={runId} base="machine" bodyKey={session.body_key} kind="knowledge_answer"
          turnId={turn.id} knowledgeOrigin="study" onIdentityFailure={onIdentityFailure} />}
        {onTransfer && <Button onClick={() => onTransfer(session.entry, turn.id)}>选择研究以添加回答</Button>}
      </>}
    </article>)}
    {error && <Alert type="warning" title={error} />}
    {session && !readOnly && <form className="knowledge-composer" onSubmit={event => { event.preventDefault(); void write(); }}>
      <Input.TextArea aria-label="知识问题" placeholder="问概念、原文或适用范围" value={question} maxLength={500}
        onChange={event => setQuestion(event.target.value)} autoSize={{minRows:1,maxRows:4}} />
      <Button type="primary" htmlType="submit" disabled={writing || !question.trim() || session.turns.some(turn => turn.status === "pending")}>发送知识问题</Button>
    </form>}
  </section>;
}
