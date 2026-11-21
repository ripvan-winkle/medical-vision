import { useEffect, useRef, useState } from "react";
import { request } from "./identity";
import { Button } from "./ui-contract/components";
import "./e3-pilot.css";

type Citation = {
  id: string;
  filename: string;
  page_start: number | null;
  page_end: number | null;
  section_label: string | null;
  operation_id?: string;
  assistant_message_id: number;
  excerpt_sha256: string;
  source_generation: string;
  source_revision: number;
};

export type PilotTurn = {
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
type Actions = {
  onIdentityFailure: (reason: "401" | "503") => void;
  onRefresh: () => void;
};

const questions = {
  definition: "胸腔积液中的液体积在哪里？",
  source: "上轮定义出自哪一段？",
};
const unavailable: Record<string, string> = {
  ACCESS_CHANGED: "当前资料已撤权。",
  EVIDENCE_CHANGED: "原文或资料版本已变化。",
  INVALID_RESPONSE: "回执未通过绑定或正文检查。",
  UPSTREAM_UNAVAILABLE: "知识服务暂不可用。",
  NO_MATCH: "本轮未找到获准资料。",
  NO_DOCUMENTS: "本轮未找到获准资料。",
};

function pilotRoot(run: string) {
  return `/api/research-runs/${run}/e3-pilot`;
}

export function E3Pilot({ runId, base, bodyKey, readOnly, refresh, onRefresh, onIdentityFailure }: Actions & {
  runId: string;
  base: string;
  bodyKey: string;
  readOnly: boolean;
  refresh: number;
}) {
  const root = pilotRoot(runId);
  const [trail, setTrail] = useState<Trail | null>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const pending = useRef<AbortController | null>(null);
  const staged = useRef<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void request<Trail>(`${root}?${new URLSearchParams({ base, body_key: bodyKey })}`, {
      signal: controller.signal,
    }).then(value => {
      if (!controller.signal.aborted && value.run_id === runId && value.body_key === bodyKey) {
        if (value.items.some(item => item.operation_id === staged.current)) staged.current = null;
        setTrail(value);
      }
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) {
        setTrail(null);
        if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      }
    });
    return () => controller.abort();
  }, [root, base, bodyKey, runId, refresh, onIdentityFailure]);
  useEffect(() => () => pending.current?.abort(), []);

  async function send(intent: "definition" | "source", parent?: string) {
    if (pending.current || staged.current) return;
    const controller = new AbortController();
    pending.current = controller;
    const operation = crypto.randomUUID();
    staged.current = operation;
    setBusy(true);
    setNotice("");
    try {
      const turn = await request<PilotTurn>(root, {
        method: "POST", headers: { "Idempotency-Key": operation }, signal: controller.signal,
        body: JSON.stringify({ base, body_key: bodyKey, intent, parent_operation_id: parent }),
      });
      if (controller.signal.aborted) return;
      if (turn.operation_id !== operation || turn.run_id !== runId || turn.body_key !== bodyKey) throw Error("scope");
      setTrail(previous => previous && { ...previous, items: [...previous.items, turn] });
      staged.current = null;
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      else setNotice("本轮未确认，可按原操作查回。");
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) {
        setBusy(false);
        onRefresh();
      }
    }
  }
  async function readReceipt() {
    const operation = staged.current;
    if (!operation || pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    try {
      await request(`${root}/${operation}/receipt`, { method: "POST", signal: controller.signal });
      if (!controller.signal.aborted) {
        staged.current = null;
        setNotice("");
      }
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      else {
        setNotice(error instanceof Error && error.message === "404" ? "未查到已登记的回合，请确认后再发问。" : "暂时无法确认原回执。");
        if (error instanceof Error && error.message === "404") staged.current = null;
      }
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) {
        setBusy(false);
        onRefresh();
      }
    }
  }

  const writable = trail && !readOnly && !trail.read_only;
  const prior = [...(trail?.items ?? [])].reverse().find(turn =>
    turn.intent === "definition" && turn.answer?.literature.length);
  const hasPending = trail?.items.some(turn => turn.status === "awaiting_receipt");
  const disabled = !writable || busy || hasPending || !!staged.current;
  return <div className="e3-pilot-panel">
    <strong>E3 知识增强（固定问题）</strong>
    <p>两条固定问题用于理解术语和核对出处，使用两份获准合成 PDF 的相关片段。胸片和私人复核内容留在 Vision。</p>
    <Button disabled={disabled} onClick={() => void send("definition")}>{questions.definition}</Button>
    <Button disabled={disabled || !prior}
      onClick={() => prior && void send("source", prior.operation_id)}>{questions.source}</Button>
    {!trail && <p role="status">{trail === null ? "当前正文的固定知识服务不可用。" : "正在核对本次许可…"}</p>}
    {writable && !prior && <p>获得首问的引用后可核对出处。</p>}
    {notice && <p role="status">{notice}</p>}
    {staged.current && !busy && <Button onClick={() => void readReceipt()}>按原操作查回</Button>}
  </div>;
}

export function E3PilotMessage({ turn, onEvidence, onIdentityFailure, onRefresh }: Actions & {
  turn: PilotTurn;
  onEvidence: () => void;
}) {
  const [source, setSource] = useState<{ citation: Citation; excerpt: string }>();
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef<AbortController | null>(null);
  const root = pilotRoot(turn.run_id);
  useEffect(() => () => pending.current?.abort(), []);
  async function act(citation?: Citation) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setNotice("");
    setSource(undefined);
    try {
      if (!citation) {
        await request(`${root}/${turn.operation_id}/receipt`, { method: "POST", signal: controller.signal });
        if (!controller.signal.aborted) onRefresh();
        return;
      }
      const value = await request<{ citation: Citation; excerpt: string }>(
        `${root}/${citation.operation_id ?? turn.operation_id}/sources/${encodeURIComponent(citation.id)}`, { signal: controller.signal },
      );
      if (controller.signal.aborted) return;
      if (value.citation.operation_id !== citation.operation_id || value.citation.id !== citation.id ||
          value.citation.assistant_message_id !== citation.assistant_message_id ||
          value.citation.excerpt_sha256 !== citation.excerpt_sha256 ||
          value.citation.source_generation !== citation.source_generation ||
          value.citation.source_revision !== citation.source_revision) throw Error("source");
      setSource(value);
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      else {
        setNotice("原文或回执暂不可用。");
        if (citation) onRefresh();
      }
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  function citations(title: string, entries: Citation[]) {
    return !!entries.length && <div>
      <p>{title}</p>
      {entries.map(citation => <Button key={citation.id} className="e3-pilot-citation" disabled={busy}
        onClick={() => void act(citation)}>{citation.filename}{citation.page_start ? ` · 第 ${citation.page_start}${citation.page_end && citation.page_end !== citation.page_start ? `–${citation.page_end}` : ""} 页` : ""}
        {citation.section_label ? ` · ${citation.section_label}` : ""}</Button>)}
    </div>;
  }
  return <>
    {turn.answer?.text && <p className="followup-message-answer">{turn.answer.text}</p>}
    <Button type="link" onClick={onEvidence}>本图 E3 · {turn.evidence.score.toFixed(4)}</Button>
    {turn.status === "awaiting_receipt" && <>
      <p role="status">正在等待本轮的确切回执。</p>
      <Button disabled={busy} onClick={() => void act()}>按原操作查回</Button>
    </>}
    {turn.error_code && <p role="status">{unavailable[turn.error_code] ?? "本轮知识回答暂不可用。"}</p>}
    {notice && <p role="status">{notice}</p>}
    {citations("本轮引用", turn.answer?.literature ?? [])}
    {citations("首轮原始引用", turn.answer?.parent_literature ?? [])}
    {source && <div role="region" aria-label="文献原文">
      <p>{source.citation.filename} · 资料版本 {source.citation.source_revision}</p>
      <Button onClick={() => setSource(undefined)}>收起原文</Button>
      <blockquote style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{source.excerpt}</blockquote>
    </div>}
  </>;
}
