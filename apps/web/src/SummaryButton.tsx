import { useEffect, useRef, useState } from "react";
import { useDraftMemory, type SummarySource } from "./DraftMemory";
import { Button } from "./ui-contract/components";

export type SummaryEvent = {
  owner: string;
  runId: string;
  item: SummarySource;
  action: "add" | "remove";
  handled: boolean;
};
export function SummaryButton({
  runId,
  base,
  bodyKey,
  kind,
  turnId,
  reference,
  displaySha,
  knowledgeMode,
  knowledgeOrigin,
  onIdentityFailure,
}: {
  runId: string;
  base: string;
  bodyKey?: string;
  kind: "answer" | "knowledge" | "knowledge_answer";
  turnId?: string;
  reference?: string;
  displaySha?: string;
  knowledgeMode?: "catalog" | "local" | "library";
  knowledgeOrigin?: "study" | "library";
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const memory = useDraftMemory();
  const owner = memory?.owner ?? null;
  const active = !!memory?.active && !!owner;
  const [revision, setRevision] = useState(0),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState("");
  const controller = useRef<AbortController | null>(null);
  useEffect(() => {
    const f = () => setRevision((x) => x + 1);
    window.addEventListener("vision-summary-updated", f);
    return () => window.removeEventListener("vision-summary-updated", f);
  }, []);
  useEffect(
    () => () => {
      controller.current?.abort();
      controller.current = null;
    },
    [owner, runId, base, bodyKey, active],
  );
  void revision;
  const entries = active
    ? (memory?.drafts.get(runId)?.content.summary ?? [])
    : [];
  const selected = entries.find(
    (x): x is SummarySource =>
      x.kind !== "personal" && x.kind === (kind === "knowledge_answer" ? "answer" : kind) &&
      x.body_key === bodyKey &&
      (kind !== "knowledge"
        ? x.turn_id === turnId
        : x.knowledge_refs.some(
            (k) => k.reference === (turnId || knowledgeMode === "library" ? reference : `K${reference?.slice(1)}`) && x.turn_id === turnId && (turnId || k.catalog_sha256 === displaySha),
          )),
  );
  function dispatch(item: SummarySource, action: "add" | "remove") {
    if (!owner) return false;
    const detail: SummaryEvent = { owner, runId, item, action, handled: false };
    window.dispatchEvent(new CustomEvent("vision-summary-change", { detail }));
    return detail.handled;
  }
  async function change() {
    if (!active || busy || !owner || !bodyKey) return;
    if (selected) {
      if (!dispatch(selected, "remove"))
        setMessage("摘要草稿尚未就绪，请稍后重试。");
      else setMessage("已从当前草稿撤销，尚需同步。");
      return;
    }
    const c = new AbortController();
    controller.current = c;
    const untrack = memory!.track(c);
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch(
        `/api/research-runs/${runId}/summary-sources`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          cache: "no-store",
          signal: c.signal,
          body: JSON.stringify({
            kind,
            base,
            ...(knowledgeMode === "library" || kind === "knowledge_answer" || base.startsWith("draft:") ? { body_key: bodyKey } : {}),
            ...(kind === "knowledge_answer" ? { turn_id:turnId, knowledge_origin:knowledgeOrigin }
              : kind === "answer" ? { turn_id: turnId } : turnId ? { turn_id: turnId, reference } : { reference, display_sha256: displaySha, knowledge_mode: knowledgeMode }),
          }),
        },
      );
      if (c.signal.aborted) return;
      if (response.status === 401) {
        onIdentityFailure("401");
        return;
      }
      if (!response.ok) throw Error("unavailable");
      const value = await response.json();
      if (c.signal.aborted) return;
      if (
        value.source?.body_key !== bodyKey ||
        value.source?.run_id !== runId ||
        !dispatch(value.source, "add")
      )
        throw Error("stale");
      setMessage("已加入当前草稿，尚需同步。");
    } catch {
      if (!c.signal.aborted) setMessage("来源不可用或草稿尚未就绪，请重试。");
    } finally {
      untrack();
      if (controller.current === c) {
        controller.current = null;
        setBusy(false);
      }
    }
  }
  const subject = kind === "knowledge" ? "此知识条目" : "此回答";
  return (
    <>
      <Button
        color={kind === "answer" ? "primary" : undefined}
        variant={kind === "answer" ? "text" : undefined}
        disabled={!active || !bodyKey || busy}
        onClick={() => void change()}
      >
        {selected ? `从摘要移除${subject}` : `将${subject}加入摘要`}
      </Button>
      {message && <span role="status">{message}</span>}
    </>
  );
}
