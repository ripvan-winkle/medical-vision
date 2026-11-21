import type { PersonalRecord, SummaryItem } from "./DraftMemory";
import { Button } from "./ui-contract/components";

export function summaryItemLabel(item: SummaryItem) {
  return item.kind === "personal" ? "本人记录" : item.kind === "answer" ? "原回答摘录" : "知识摘录";
}

export function SummaryList({ items, onRemove, onEdit }: {
  items: SummaryItem[];
  onRemove?: (item: SummaryItem) => void;
  onEdit?: (item: PersonalRecord) => void;
}) {
  if (!items.length) return <p>尚无摘要内容。</p>;
  return <div>{items.map((item) => <section key={item.id} style={{ overflowWrap: "anywhere" }}>
    <p><strong>{summaryItemLabel(item)}</strong>{item.kind !== "personal" && <>
      {" · "}{item.body_label}{item.turn_id ? ` · 回答 ${item.turn_id}` : ""}
    </>}</p>
    <p style={{ whiteSpace: "pre-wrap" }}>{item.text}</p>
    {item.kind !== "personal" && <>
    <p>引用：{item.references.join("、") || "无"}</p>
    {item.evidence.map((ev) => <p key={ev.reference}>{ev.reference} · {ev.label} · 分数：{ev.score === null ? "缺失" : String(ev.score)}</p>)}
    {item.knowledge_refs.map((k) => <div key={k.reference}>
      <p>{k.reference} · {k.corpus_version} · {k.catalog_sha256}</p>
      <p style={{ whiteSpace: "pre-wrap" }}>{k.entry.excerpt.text}</p>
      <p>{k.entry.source.title} · {k.entry.source.organization} · {k.entry.source.version} · {k.entry.source.location}</p>
      <p>出处：{k.entry.source.url} · 许可：{k.entry.license.name} {k.entry.license.url}</p>
    </div>)}
    </>}
    {item.kind === "personal" && onEdit && <Button htmlType="button" onClick={() => onEdit(item)}>编辑本人记录</Button>}
    {onRemove && <Button htmlType="button" onClick={() => onRemove(item)}>移除摘要</Button>}
  </section>)}</div>;
}
