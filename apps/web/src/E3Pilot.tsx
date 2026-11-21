import { useEffect, useRef, useState } from "react";
import { request } from "./identity";
import { Button, Disclosure } from "./ui-contract/components";
import "./e3-pilot.css";

type Citation = {
  id: string;
  filename: string;
  page_start: number | null;
  page_end: number | null;
  section_label: string | null;
  operation_id: string;
  assistant_message_id: number;
  excerpt_sha256: string;
  source_generation: string;
  source_revision: number;
};
type PilotTurn = {
  operation_id: string;
  run_id: string;
  body_key: string;
  status: string;
  intent: "definition" | "source" | "no_match_probe";
  error_code?: string | null;
  evidence: { score: number };
  answer?: { text: string | null; literature: Citation[]; parent_literature?: Citation[] };
};
type Trail = { run_id: string; body_key: string; read_only: boolean; items: PilotTurn[] };

const questions = {
  definition: "胸腔积液中的液体积在哪里？",
  source: "上轮定义出自哪一段？",
  no_match_probe: "库外无匹配验证",
};
const unavailable: Record<string, string> = {
  ACCESS_CHANGED: "当前资料已撤权。",
  EVIDENCE_CHANGED: "原文或资料版本已变化。",
  INVALID_RESPONSE: "回执未通过绑定或正文检查。",
  UPSTREAM_UNAVAILABLE: "知识服务暂不可用。",
  NO_MATCH: "本轮未找到获准资料。",
  NO_DOCUMENTS: "本轮未找到获准资料。",
};

export function E3Pilot({ runId, base, bodyKey, readOnly, onEvidence, onIdentityFailure }: {
  runId: string;
  base: string;
  bodyKey: string;
  readOnly: boolean;
  onEvidence: (reference: string) => void;
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const root = `/api/research-runs/${runId}/e3-pilot`;
  const [trail, setTrail] = useState<Trail | null>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [source, setSource] = useState<{ citation: Citation; excerpt: string }>();
  const pending = useRef<AbortController | null>(null);
  const staged = useRef<string | null>(null);
  const [open, setOpen] = useState(false);
  const [revision, setRevision] = useState(0);
  const [loadedRevision, setLoadedRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void request<Trail>(`${root}?${new URLSearchParams({ base, body_key: bodyKey })}`, {
      signal: controller.signal,
    }).then(value => {
      if (!controller.signal.aborted && value.run_id === runId && value.body_key === bodyKey) {
        if (value.items.some(item => item.operation_id === staged.current)) staged.current = null;
        setTrail(value);
        setLoadedRevision(revision);
        setBusy(false);
      }
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) {
        setTrail(null);
        if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      }
    });
    return () => {
      controller.abort();
      pending.current?.abort();
      pending.current = null;
    };
  }, [root, base, bodyKey, runId, revision, onIdentityFailure]);

  function accept(turn: PilotTurn) {
    if (turn.run_id !== runId || turn.body_key !== bodyKey) throw Error("scope");
    setTrail(previous => previous && {
      ...previous,
      items: previous.items.some(item => item.operation_id === turn.operation_id)
        ? previous.items.map(item => item.operation_id === turn.operation_id ? turn : item)
        : [...previous.items, turn],
    });
  }

  async function act(action: (signal: AbortSignal) => Promise<void>, refreshOnFailure = false) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setNotice("");
    setSource(undefined);
    try {
      await action(controller.signal);
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      else {
        setNotice("知识请求暂不可用，请重新核对。");
        if (refreshOnFailure) {
          setTrail(previous => previous && {
            ...previous,
            items: previous.items.map(item => ({ ...item, answer: undefined })),
          });
          setRevision(previous => previous + 1);
        }
      }
    } finally {
      if (pending.current === controller) pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  function send(intent: "definition" | "source", parent?: string) {
    const body = JSON.stringify({ base, body_key: bodyKey, intent, parent_operation_id: parent });
    if (staged.current) return;
    const operation = crypto.randomUUID();
    staged.current = operation;
    void act(async signal => {
      const turn = await request<PilotTurn>(root, {
        method: "POST", headers: { "Idempotency-Key": operation }, body, signal,
      });
      if (signal.aborted || turn.operation_id !== operation) return;
      accept(turn);
      staged.current = null;
    });
  }

  function receipt(operation: string) {
    void act(async signal => {
      const turn = await request<PilotTurn>(`${root}/${operation}/receipt`, { method: "POST", signal });
      if (!signal.aborted && turn.operation_id === operation) {
        accept(turn);
        staged.current = null;
      }
    });
  }

  function citations(title: string, entries: Citation[]) {
    return !!entries.length && <div>
      <p>{title}</p>
      {entries.map(citation => (
        <Button key={citation.id} className="e3-pilot-citation" disabled={busy} onClick={() => void act(async signal => {
          const value = await request<{ citation: Citation; excerpt: string }>(
            `${root}/${citation.operation_id}/sources/${encodeURIComponent(citation.id)}`, { signal },
          );
          if (signal.aborted) return;
          if (value.citation.operation_id !== citation.operation_id || value.citation.id !== citation.id ||
              value.citation.assistant_message_id !== citation.assistant_message_id ||
              value.citation.excerpt_sha256 !== citation.excerpt_sha256 ||
              value.citation.source_generation !== citation.source_generation ||
              value.citation.source_revision !== citation.source_revision) throw Error("source");
          setSource(value);
        }, true)}>{citation.filename}{citation.page_start ? ` · 第 ${citation.page_start}${citation.page_end && citation.page_end !== citation.page_start ? `–${citation.page_end}` : ""} 页` : ""}
          {citation.section_label ? ` · ${citation.section_label}` : ""}</Button>
      ))}
    </div>;
  }

  if (!trail) return null;
  const writable = !readOnly && !trail.read_only;
  const newestDefinition = [...trail.items].reverse().find(turn => turn.intent === "definition" && turn.answer?.literature.length);
  const hasPending = trail.items.some(turn => turn.status === "awaiting_receipt");
  const stagedOperation = staged.current;
  return <Disclosure label="E3 知识增强（固定问题）" className="e3-pilot-panel" open={open} onOpenChange={next => {
    setOpen(next);
    setSource(undefined);
    if (next) setRevision(previous => previous + 1);
  }}>
    {loadedRevision !== revision ? <p role="status">正在重新核对本次引用…</p> : <>
    <p>两条固定问题用于理解术语和核对出处，使用两份获准合成 PDF 的相关片段。胸片和私人复核内容留在 Vision。</p>
    <p>本图 E3 原始分数未经校准。</p>
    {writable && <Button disabled={busy || hasPending || !!staged.current} onClick={() => send("definition")}>
      {questions.definition}
    </Button>}
    {writable && newestDefinition && <Button disabled={busy || hasPending || !!staged.current}
      onClick={() => send("source", newestDefinition.operation_id)}>{questions.source}</Button>}
    {notice && <p role="status">{notice}</p>}
    {stagedOperation && !busy && <Button onClick={() => receipt(stagedOperation)}>按原操作查回</Button>}
    {trail.items.map(turn => <article key={turn.operation_id}>
      <p>{questions[turn.intent]}</p>
      <Button onClick={() => onEvidence("E3")}>本图 E3 · {turn.evidence.score.toFixed(4)}</Button>
      {turn.status === "awaiting_receipt" && <>
        <p role="status">正在等待本轮的确切回执。</p>
        <Button disabled={busy} onClick={() => receipt(turn.operation_id)}>按原操作查回</Button>
      </>}
      {turn.error_code && <p role="status">{unavailable[turn.error_code] ?? "本轮知识回答暂不可用。"}</p>}
      {turn.answer?.text && <p>{turn.answer.text}</p>}
      {citations("本轮引用", turn.answer?.literature ?? [])}
      {citations("首轮原始引用", turn.answer?.parent_literature ?? [])}
    </article>)}
    {source && <div role="region" aria-label="文献原文">
      <p>{source.citation.filename} · 资料版本 {source.citation.source_revision}</p>
      <Button onClick={() => setSource(undefined)}>收起原文</Button>
      <p style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{source.excerpt}</p>
    </div>}
    </>}
  </Disclosure>;
}
