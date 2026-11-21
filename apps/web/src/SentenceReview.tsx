import { useEffect, useState } from "react";
import { Alert, Button, Disclosure, Input } from "./ui-contract/components";
import "./sentence-review.css";

type Sentence = { raw: string; start: number; end: number };
type Change = { before: Sentence[]; after: Sentence[] };

export function splitSentences(text: string): Sentence[] {
  // Consume ending punctuation, closing quotes and separators without losing bytes.
  // A period between digits or within a word does not split that sentence.
  const boundary = /(?:[。！？!?；;]+|[.]{3,}|[…]+|[.](?=$|[\s”’」』）)】》〉\]])|\r\n|[\r\n])[”’」』）)】》〉\]]*[ \t]*(?:(?:\r\n|[\r\n])[ \t]*)*/gu;
  const sentences: Sentence[] = [];
  let start = 0;
  function append(end: number) {
    const raw = text.slice(start, end);
    if (!raw.trim() && sentences.length) {
      const previous = sentences[sentences.length - 1];
      previous.raw += raw;
      previous.end = end;
      start = end;
    } else if (raw.trim()) {
      sentences.push({ raw, start, end });
      start = end;
    }
  }
  for (const match of text.matchAll(boundary)) {
    append(match.index + match[0].length);
  }
  append(text.length);
  return sentences;
}

export function sentenceChanges(before: Sentence[], after: Sentence[]): Change[] {
  const width = after.length + 1;
  if ((before.length + 1) * width > 65536) {
    return before.map(x => x.raw).join("") === after.map(x => x.raw).join("")
      ? [] : [{ before, after }];
  }

  // Keep exact matching sentences as anchors. A consecutive replacement stays
  // together, so one sentence replaced by multiple lines is read as one change.
  const lengths = new Uint16Array((before.length + 1) * width);
  for (let i = before.length - 1; i >= 0; i--) {
    for (let j = after.length - 1; j >= 0; j--) {
      lengths[i * width + j] = before[i].raw === after[j].raw
        ? 1 + lengths[(i + 1) * width + j + 1]
        : Math.max(lengths[(i + 1) * width + j], lengths[i * width + j + 1]);
    }
  }
  const changes: Change[] = [];
  let pending: Change | null = null;
  let i = 0, j = 0;
  while (i < before.length || j < after.length) {
    if (i < before.length && j < after.length && before[i].raw === after[j].raw) {
      pending = null;
      i++;
      j++;
      continue;
    }
    if (!pending) {
      pending = { before: [], after: [] };
      changes.push(pending);
    }
    if (j === after.length || (i < before.length &&
      lengths[(i + 1) * width + j] >= lengths[i * width + j + 1])) {
      pending.before.push(before[i++]);
    } else {
      pending.after.push(after[j++]);
    }
  }
  return changes;
}

function ChangeText({ change }: { change: Change }) {
  return <div className="sentence-difference">
    <p><strong>对照正文</strong><del>{change.before.map(item => item.raw).join("")}</del>
      {!change.before.length && <span>此处无原句</span>}</p>
    <p><strong>当前正文</strong><ins>{change.after.map(item => item.raw).join("")}</ins>
      {!change.after.length && <span>此处已删除</span>}</p>
  </div>;
}

export function SentenceDifferences({ before, after, basis }: { before: string; after: string; basis: string }) {
  const changes = sentenceChanges(splitSentences(before), splitSentences(after));
  return <section className="sentence-review" aria-label="句级差异">
    <h4>句级差异 · {basis}</h4>
    {changes.length ? changes.map((change, index) => <ChangeText key={index} change={change} />)
      : <p>与对照正文一致。</p>}
  </section>;
}

export function SentenceEditor({
  basis, current, label, reference, machineText, onLocate, onApply, onTentativeChange,
}: {
  basis: { text: string; label: string } | null;
  current: string;
  machineText: string;
  label: string;
  reference: string;
  onLocate: () => void;
  onApply: (before: string, after: string) => boolean;
  onTentativeChange?: (changed: boolean) => void;
}) {
  const [editing, setEditing] = useState<{ index: number; body: string; original: string } | null>(null);
  const [value, setValue] = useState("");
  const [error, setError] = useState("");
  const parts = splitSentences(current);
  const changes = basis ? sentenceChanges(splitSentences(basis.text), parts) : [];
  const selected = editing && editing.body === current ? parts[editing.index] : null;
  const selectedChange = selected && changes.find(change => change.after.includes(selected));
  const originalText = selectedChange ? selectedChange.before.map(x => x.raw).join("").trim() : selected?.raw.trim();
  const hasTentativeChanges = Boolean(editing && value.trim() !== editing.original);
  useEffect(() => {
    onTentativeChange?.(hasTentativeChanges);
  }, [hasTentativeChanges, onTentativeChange]);
  useEffect(() => () => onTentativeChange?.(false), [onTentativeChange]);
  function choose(index: number) {
    const original = parts[index].raw.trim();
    setEditing({ index, body: current, original });
    setValue(original);
    setError("");
  }
  function close() {
    setEditing(null);
    setError("");
  }
  function apply() {
    if (!selected || !editing) {
      setError("正文已变化，请取消并重新选择句子。");
      return;
    }
    if (!value.trim()) {
      setError("请输入句子正文，或取消本次编辑。");
      return;
    }
    const raw = selected.raw;
    const left = raw.length - raw.trimStart().length;
    const right = raw.trimEnd().length;
    const next = current.slice(0, selected.start + left) + value.trim() + current.slice(selected.start + right);
    if (next.length > 8192) {
      setError("修改后的本项正文最多 8192 个字符。");
      return;
    }
    if (next !== current && !onApply(current, next)) {
      setError("正文已变化，请取消并重新选择句子。");
      return;
    }
    close();
  }
  return <section className="sentence-review" aria-label={`${label}的句级编辑`}>
    <p>对照正文：{basis?.label ?? "暂不可读"}</p>
    {basis?.label !== "机器原稿" && machineText.trim() && (
      <Disclosure label="查看机器原稿"><p className="sentence-text">{machineText}</p></Disclosure>
    )}
    {(!basis?.text.trim() || !parts.length) ? (
      <p>当前没有可对照的句子。可继续按项查看依据和进行复核。</p>
    ) : (
      <>
        <div className="sentence-choices" aria-label="选择当前正文中的句子">
          {parts.map((part, index) => (
            <Button
              type="text"
              key={part.start}
              aria-label={`选择第 ${index + 1} 句`}
              aria-pressed={Boolean(selected && editing?.index === index)}
              disabled={hasTentativeChanges}
              onClick={() => choose(index)}
            >{part.raw.trim()}</Button>
          ))}
        </div>
        {editing && (
          <div className="sentence-form">
            {selected
              ? <p className="sentence-text"><strong>原句或对应段落：</strong>{originalText || "此处无原句"}</p>
              : <p role="alert">正文已变化，请重新选择句子。</p>}
            <label htmlFor={`sentence-edit-${reference}`}>当前句子</label>
            <Input.TextArea
              id={`sentence-edit-${reference}`}
              value={value}
              maxLength={8192}
              autoSize={{ minRows: 2, maxRows: 8 }}
              onChange={event => { setValue(event.target.value); setError(""); }}
            />
            {error && <Alert type="error" showIcon title={error} />}
            <div className="sentence-actions">
              <Button type="primary" disabled={!selected} onClick={apply}>应用句子修改</Button>
              <Button onClick={close}>取消句子编辑</Button>
            </div>
          </div>
        )}
        {changes.length > 0 && <section aria-label="当前句级差异">
          <p>草稿改动尚未经过正式版本工程核对。</p>
          {changes.map((change, index) => <ChangeText key={index} change={change} />)}
        </section>}
      </>
    )}
    <Button onClick={onLocate} aria-label={`查看本句依据 ${reference}`}>查看本项依据（{reference}）</Button>
  </section>;
}
