import { useCallback, useRef, useState, type ReactNode } from "react";
import { DownOutlined } from "@ant-design/icons";
import { Alert, Button, Input, StatusTag, SurfaceCard } from "./ui-contract/components";
import type { DraftContent } from "./DraftMemory";
import { SentenceEditor } from "./SentenceReview";

export const canonicalLabels: Record<string, string> = {
  E1: "肺不张",
  E2: "心影增大",
  E3: "积液",
  E4: "气胸",
  E5: "肿块",
};

export type ReviewEvidence = {
  reference: string;
  label: string;
  score: number | null;
};
export type ReviewOriginal = ReviewEvidence & { text: string };
type Opinion = "未复核" | "认可" | "存疑" | "不同意";
type Item = { opinion: Opinion; reason: string; text: string };

type Props = {
  originals: ReviewOriginal[];
  onLocate: (reference: string) => void;
  initial?: DraftContent;
  onChange?: (content: DraftContent) => void;
  onTentativeChange?: (changed: boolean) => void;
  syncPanel?: (heading: ReactNode) => ReactNode;
  sentenceBasis?: { label: string; texts: Record<string, string> } | null;
  readOnly?: boolean;
  quoteBase?: string;
  quoteBlocked?: boolean;
};

export function ScoreExplanation() {
  return (
    <p>
      模型分数未经校准。例如 0.8 不等于 80% 患病概率，也不代表有 80%
      的判断把握；分数不表示病情严重程度，低分也不能排除疾病。
    </p>
  );
}

function ReviewHeading({ reviewed, total }: { reviewed: number; total: number }) {
  return (
    <div className="review-summary-heading">
      <div className="review-heading-line">
        <h2>人工复核</h2>
        <span role="status"><StatusTag status="success">已复核 {reviewed}/{total} 项</StatusTag></span>
      </div>
      <p>复核对象是「本项模型输出与解释」的研究判断，不是疾病诊断标签。每项默认未复核；选「存疑」或「不同意」必须填写原因；你的判断保存为个人意见，不等同医学参考真值。</p>
    </div>
  );
}

/** Local-only draft. Its lifetime is the authenticated Run component. */
export function Review({
  originals,
  onLocate,
  initial,
  onChange,
  onTentativeChange,
  syncPanel,
  sentenceBasis,
  readOnly = false,
  quoteBase = "machine",
  quoteBlocked = false,
}: Props) {
  const [items, setItems] = useState<Record<string, Item>>(() =>
    Object.fromEntries(
      originals.map((item) => [
        item.reference,
        {
          opinion: initial?.items[item.reference]?.opinion ?? "未复核",
          reason: initial?.items[item.reference]?.reason ?? "",
          text: initial?.items[item.reference]?.text ?? item.text,
        },
      ]),
    ),
  );
  const [note, setNote] = useState(initial?.note ?? "");
  const [sentenceItem, setSentenceItem] = useState<string | null>(null);
  const [tentative, setTentative] = useState(false);
  const reportTentative = useCallback((changed: boolean) => {
    setTentative(changed);
    onTentativeChange?.(changed);
  }, [onTentativeChange]);
  const itemsRef = useRef(items);
  const noteRef = useRef(note);
  const reasonNodes = useRef(new Map<string, HTMLTextAreaElement>());
  function update(reference: string, changes: Partial<Item>) {
    if (readOnly) return;
    const next = {
      ...itemsRef.current,
      [reference]: { ...itemsRef.current[reference], ...changes },
    };
    itemsRef.current = next;
    setItems(next);
    emit(next, noteRef.current);
  }
  function emit(next: Record<string, Item>, nextNote: string) {
    onChange?.({
      items: Object.fromEntries(
        originals.map((original) => {
          const item = next[original.reference];
          return [
            original.reference,
            { ...item, text: item.text === original.text ? null : item.text },
          ];
        }),
      ),
      note: nextNote,
    });
  }
  function focusFirstMissingReason() {
    const first = originals.find(({ reference }) => {
      const item = items[reference];
      return (
        (item.opinion === "存疑" || item.opinion === "不同意") &&
        !item.reason.trim()
      );
    });
    if (first) reasonNodes.current.get(first.reference)?.focus();
  }
  const missingReason = originals.some(({ reference }) => {
    const item = items[reference];
    return (
      (item.opinion === "存疑" || item.opinion === "不同意") &&
      !item.reason.trim()
    );
  });
  const reviewed = originals.filter(({ reference }) => {
    const { opinion, reason } = items[reference];
    return opinion === "认可" || ((opinion === "存疑" || opinion === "不同意") && reason.trim());
  }).length;
  const heading = <ReviewHeading reviewed={reviewed} total={originals.length} />;
  return (
    <div className="review-panel" aria-label="人工复核">
      <SurfaceCard className="review-summary">
        {syncPanel?.(heading) ?? <>
          {heading}
          <Alert
            type="warning"
            showIcon
            title="仅保存在本页面内存，尚未同步；刷新、离开页面或切换账号会丢失。"
          />
        </>}
        {missingReason && (
          <Button onClick={focusFirstMissingReason}>定位未填写的理由</Button>
        )}
      </SurfaceCard>
      <div className="review-findings">
      <div className="review-column-headings" aria-hidden="true">
        <span>项目</span>
        <span>对「模型输出与解释」的意见</span>
        <span>原因 / 备注</span>
      </div>
      {originals.map((original) => {
        const item = items[original.reference];
        const needsReason =
          item.opinion === "存疑" || item.opinion === "不同意";
        const missing = needsReason && !item.reason.trim();
        const reasonId = `review-reason-${original.reference}`;
        return (
          <section className="review-finding" key={original.reference}>
            <div className="review-item-info">
              <span className="review-mobile-heading" aria-hidden="true">项目</span>
              <strong>{original.label}（{original.reference}）</strong>
              <p>{original.score === null ? "缺失" : original.score.toFixed(4)}</p>
              {!readOnly && <Button
                size="small"
                aria-label={`按句对照并编辑${original.label}`}
                aria-expanded={sentenceItem === original.reference}
                disabled={tentative}
                onClick={() => setSentenceItem(sentenceItem === original.reference ? null : original.reference)}
              >按句对照</Button>}
            </div>
            <div>
            <span className="review-mobile-heading" aria-hidden="true">对「模型输出与解释」的意见</span>
            <fieldset className="review-opinions">
              <legend>{original.label}的复核意见</legend>
              {(["未复核", "认可", "存疑", "不同意"] as const).map(
                (opinion) => (
                  <label key={opinion}>
                    <input
                      type="radio"
                      name={`opinion-${original.reference}`}
                      value={opinion}
                      checked={item.opinion === opinion}
                      disabled={readOnly}
                      onChange={() => update(original.reference, { opinion })}
                    />{" "}
                    {opinion}
                  </label>
                ),
              )}
            </fieldset>
            </div>
            <div className="review-reason">
            <span className="review-mobile-heading" aria-hidden="true">原因 / 备注</span>
            <label className="review-reason-label" htmlFor={reasonId}>
              {original.label}的理由{needsReason ? "（必填）" : "（可选）"}
            </label>
            <Input.TextArea
              id={reasonId}
              maxLength={8192}
              ref={(node) => {
                if (node?.resizableTextArea?.textArea)
                  reasonNodes.current.set(
                    original.reference,
                    node.resizableTextArea.textArea,
                  );
                else reasonNodes.current.delete(original.reference);
              }}
              value={item.reason}
              readOnly={readOnly}
              onChange={(e) =>
                update(original.reference, { reason: e.target.value })
              }
              aria-required={needsReason}
              aria-invalid={missing}
              aria-describedby={missing ? `${reasonId}-error` : undefined}
              placeholder={needsReason ? "请输入理由（必填）" : "备注（可选）"}
              autoSize={{ minRows: 1 }}
            />
            {missing && (
              <p id={`${reasonId}-error`} className="review-error">
                请填写此意见的理由；输入会保留在本页面。
              </p>
            )}
            </div>
            {sentenceItem !== original.reference && (
              <div className="review-compare research-sentence-text">
                <p data-quote-reference={original.reference} data-quote-base={quoteBase} data-quote-blocked={quoteBlocked}>{item.text}</p>
                <details className="ui-native-disclosure">
                  <summary><DownOutlined aria-hidden="true" />初始解释</summary>
                  <p data-quote-reference={original.reference} data-quote-base="machine">{original.text}</p>
                </details>
              </div>
            )}
            {sentenceItem === original.reference && !readOnly && (
              <div className="review-compare">
                <SentenceEditor
                  key={original.reference}
                  label={original.label}
                  reference={original.reference}
                  current={item.text}
                  machineText={original.text}
                  basis={sentenceBasis === undefined
                    ? { label: "机器原稿", text: original.text }
                    : sentenceBasis && { label: sentenceBasis.label, text: sentenceBasis.texts[original.reference] ?? "" }}
                  onLocate={() => onLocate(original.reference)}
                  onTentativeChange={reportTentative}
                  onApply={(before, after) => {
                    if (itemsRef.current[original.reference].text !== before) return false;
                    update(original.reference, { text: after });
                    return true;
                  }}
                />
              </div>
            )}
          </section>
        );
      })}
      </div>
      <SurfaceCard bodyStyle={{ paddingTop: 10 }}>
        <Input.TextArea
          id="review-note"
          aria-label="总体备注"
          placeholder="总体备注（可选）"
          maxLength={8192}
          value={note}
          readOnly={readOnly}
          onChange={(e) => {
            noteRef.current = e.target.value;
            setNote(e.target.value);
            emit(itemsRef.current, e.target.value);
          }}
          autoSize={{ minRows: 3 }}
        />
      </SurfaceCard>
      <details className="ui-native-disclosure review-editors">
        <summary><DownOutlined aria-hidden="true" />{readOnly ? "查看人工解释" : "编辑人工解释"}</summary>
        {originals.map(({ reference, label }) => (
          <div key={reference}>
            <label className="review-label" htmlFor={`review-edit-${reference}`}>{label}的人工解释</label>
            <Input.TextArea
              id={`review-edit-${reference}`}
              maxLength={8192}
              value={items[reference].text}
              readOnly={readOnly}
              onChange={event => update(reference, { text: event.target.value })}
              autoSize={{ minRows: 2 }}
            />
            <Button size="small" onClick={() => onLocate(reference)} aria-label={`定位${label}的原始证据（${reference}）`}>
              定位原始证据
            </Button>
          </div>
        ))}
      </details>
    </div>
  );
}
