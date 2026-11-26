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
type Actions = {
  onIdentityFailure: (reason: "401" | "503") => void;
  onRefresh: () => void;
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
