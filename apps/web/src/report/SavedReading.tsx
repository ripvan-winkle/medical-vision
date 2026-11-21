import { sentenceChanges, splitSentences } from "../SentenceReview";
import type { attributedReading, ReviewBinding } from "./reading";

const originLabel = {
  item_reading: "机器解读",
  machine_original: "机器原句",
};

export function SavedReviewBinding({ value }: { value: ReviewBinding }) {
  if (value.origin !== "reviewer") return <p className="report-review-passage" style={{whiteSpace: "pre-wrap"}}>
    <strong>{originLabel[value.origin]}：</strong>{value.text}
  </p>;
  const sentences = splitSentences(value.text);
  const changes = sentenceChanges(splitSentences(value.basis.text), sentences);
  const edited = new Set(changes.flatMap(change => change.after));
  const groups: { label: string; text: string }[] = [];
  for (const sentence of sentences) {
    const label = edited.has(sentence) ? "本人改写" : originLabel[value.basis.origin];
    const last = groups.at(-1);
    if (last?.label === label) last.text += sentence.raw;
    else groups.push({ label, text: sentence.raw });
  }
  return <div className="report-review-passage">
    {groups.map(({ label, text }, index) => <p key={index} style={{whiteSpace: "pre-wrap"}}><strong>{label}：</strong>{text}</p>)}
    {changes.some(change => change.before.length > 0 && change.after.length === 0) && <p>本人删减了部分正文。</p>}
  </div>;
}

export function SavedReading({ value }: { value: ReturnType<typeof attributedReading> }) {
  return <>
    {value.machineReading && <p style={{whiteSpace: "pre-wrap"}}><strong>机器解读：</strong>{value.machineReading}</p>}
    {value.machineOriginal && <p style={{whiteSpace: "pre-wrap"}}>
      <strong>{value.machineReading ? "机器原句：" : "机器解读："}</strong>{value.machineOriginal}
    </p>}
    {value.humanEdits.map((edit, index) => <p key={index} style={{whiteSpace: "pre-wrap"}}>
      <strong>{edit.after ? "本人改写：" : "本人删除："}</strong>{edit.after || edit.before}
    </p>)}
    {value.changed && !value.humanEdits.length && <p>本人调整了正文中的共同限制。</p>}
  </>;
}
