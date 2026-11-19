import { useEffect, useState, type RefObject } from "react";
import { Button } from "./ui-contract/components";

export type QuoteRequest = {
  run_id: string;
  base: string;
  kind: "body" | "answer";
  reference: string;
  text: string;
  start: number;
  end: number;
  body_sha256: string;
};
export type FrozenQuote = QuoteRequest & { record_id: string; body_key: string; label: string };
type Selection = Omit<QuoteRequest, "body_sha256"> & { body: string; blocked: boolean };

function sourceElement(node: Node | null) {
  const element = node instanceof Element ? node : node?.parentElement;
  if (element?.closest("[data-quote-ignore]")) return null;
  return element?.closest<HTMLElement>("[data-quote-reference]") ?? null;
}

function withoutControls(fragment: ParentNode) {
  fragment.querySelectorAll("[data-quote-ignore]").forEach(control => control.remove());
  return fragment.textContent ?? "";
}

function readSelection(root: HTMLElement, runId: string): Selection | null {
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed || selection.rangeCount !== 1) return null;
  const selected = selection.getRangeAt(0);
  const source = sourceElement(selected.startContainer);
  if (!source || source !== sourceElement(selected.endContainer) || !root.contains(source)) return null;
  const { quoteKind, quoteBase, quoteRun, quoteReference } = source.dataset;
  if (!quoteBase || !quoteReference) return null;
  const prefix = selected.cloneRange();
  prefix.selectNodeContents(source);
  prefix.setEnd(selected.startContainer, selected.startOffset);
  const start = Array.from(withoutControls(prefix.cloneContents())).length;
  const text = withoutControls(selected.cloneContents());
  const length = Array.from(text).length;
  if (!text.trim() || length > 500) return null;
  const body = withoutControls(source.cloneNode(true) as HTMLElement);
  return {
    run_id: quoteRun ?? runId, base: quoteBase, kind: quoteKind === "answer" ? "answer" : "body",
    reference: quoteReference, text, start, end: start + length, body,
    blocked: source.dataset.quoteBlocked === "true",
  };
}

export function QuoteSelection({ root, runId, onQuote }: {
  root: RefObject<HTMLElement | null>;
  runId: string;
  onQuote: (quote: QuoteRequest) => void;
}) {
  const [selected, setSelected] = useState<Selection | null>(null);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    function update() {
      const candidate = root.current ? readSelection(root.current, runId) : null;
      setSelected(candidate);
      if (candidate) setNotice("");
    }
    document.addEventListener("selectionchange", update);
    return () => document.removeEventListener("selectionchange", update);
  }, [root, runId]);

  async function quote() {
    if (!selected) return;
    const current = root.current ? readSelection(root.current, runId) : null;
    if (selected.blocked || current?.blocked) {
      setNotice("请先同步人工草稿，再选择正文并引用。");
      return;
    }
    const { body, blocked, ...value } = selected;
    if (blocked) return;
    try {
      const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(body));
      const body_sha256 = Array.from(new Uint8Array(bytes), byte => byte.toString(16).padStart(2, "0")).join("");
      onQuote({ ...value, body_sha256 });
      window.getSelection()?.removeAllRanges();
      setSelected(null);
    } catch {
      setNotice("暂无法校验所选文字，请重试。");
    }
  }
  if (!selected) return null;
  return <div className="followup-quote-action">
    <Button size="small" onMouseDown={event => event.preventDefault()} onClick={() => void quote()}>引用到追问</Button>
    {notice && <p role="status">{notice}</p>}
  </div>;
}
