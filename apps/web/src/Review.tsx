import { useCallback, useRef, useState, type ReactNode } from "react";
import { Radio } from "antd";
import { Alert, Button, Input, StatusTag, SurfaceCard } from "./ui-contract/components";
import type { DraftContent } from "./DraftMemory";
import { SentenceEditor } from "./SentenceReview";
import { SavedReviewBinding } from "./report/SavedReading";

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
export type ReviewOriginal = ReviewEvidence & { text: string; reviewText?: string };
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
  commonOriginalLimitation?: string | null;
  readOnly?: boolean;
  onSkipReview?: () => void;
};

export function ScoreExplanation() {
  return (
    <p>
      模型分数未经校准。例如 0.8 不等于 80% 患病概率，也不代表有 80%
      的判断把握；分数不表示病情严重程度，低分也不能排除疾病。
    </p>
  );
}

export function hasReviewOpinion(opinion: string | null, reason: string | null) {
  return opinion === "认可" || ((opinion === "存疑" || opinion === "不同意") && Boolean(reason?.trim()));
}

export function reviewPassage(text: string, common?: string | null) {
  return common && text.endsWith(common) ? text.slice(0, -common.length).trimEnd() || text : text;
}

function normalized(text: string) {
  return text.replace(/\r\n?/g, "\n").normalize("NFC");
}

function isDefaultText(original: ReviewOriginal, text: string) {
  const value = normalized(text);
  return value === normalized(original.text) ||
    (original.reviewText !== undefined && value === normalized(original.reviewText));
}

function currentText(original: ReviewOriginal, text: string) {
  return isDefaultText(original, text) ? original.reviewText ?? original.text : text;
}

function ReviewHeading({ reviewed, total, onSkipReview }: {
  reviewed: number;
  total: number;
  onSkipReview?: () => void;
}) {
  return (
    <div className="review-summary-heading">
      <div className="review-heading-line">
        <h2>人工复核</h2>
        <span role="status"><StatusTag status="success">已复核 {reviewed}/{total} 项</StatusTag></span>
      </div>
      <p>选择你想核对的一项，对照原句给出意见。保存版本后，被评正文、你的意见和理由会列在报告中。</p>
      {onSkipReview && <Button type="link" className="review-skip" onClick={onSkipReview}>跳过复核，继续追问</Button>}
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
  commonOriginalLimitation,
  readOnly = false,
  onSkipReview,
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
  const [editWholeItem, setEditWholeItem] = useState(false);
  const [tentative, setTentative] = useState(false);
  const reportTentative = useCallback((changed: boolean) => {
    setTentative(changed);
    onTentativeChange?.(changed);
  }, [onTentativeChange]);
  const itemsRef = useRef(items);
  const noteRef = useRef(note);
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
          const startingText = initial?.items[original.reference]?.text;
          const resetsEdit = startingText != null && !isDefaultText(original, startingText);
          return [
            original.reference,
            { ...item, text: isDefaultText(original, item.text) ? (resetsEdit ? original.text : null) : item.text },
          ];
        }),
      ),
      note: nextNote,
    });
  }
  const reviewed = originals.filter(({ reference }) => {
    const { opinion, reason } = items[reference];
    return hasReviewOpinion(opinion, reason);
  }).length;
  const heading = <ReviewHeading reviewed={reviewed} total={originals.length} onSkipReview={onSkipReview} />;
  return (
    <div className="review-panel" aria-label="人工复核">
      <SurfaceCard className="review-summary" style={{ overflow: "visible" }}>
        {syncPanel?.(heading) ?? <>
          {heading}
          <Alert
            type="warning"
            showIcon
            title="仅保存在本页面内存，尚未同步；刷新、离开页面或切换账号会丢失。"
          />
        </>}
      </SurfaceCard>
      <div className="review-findings">
      {originals.map((original) => {
        const item = items[original.reference];
        const text = currentText(original, item.text);
        const reviewerEdited = !isDefaultText(original, item.text);
        const machineOrigin = original.reviewText ? "item_reading" : "machine_original";
        const machinePassage = reviewPassage(original.reviewText ?? original.text, commonOriginalLimitation);
        const passage = reviewPassage(text, commonOriginalLimitation);
        const passageLabel = reviewerEdited ? "含本人改写" : original.reviewText ? "机器逐项解读" : "机器原句";
        const needsReason =
          item.opinion === "存疑" || item.opinion === "不同意";
        const missing = needsReason && !item.reason.trim();
        const reasonId = `review-reason-${original.reference}`;
        return (
          <section className="review-finding" key={original.reference}
            aria-labelledby={`review-item-${original.reference}`}>
            <div className="review-item-info">
              <div className="review-item-line">
                <strong id={`review-item-${original.reference}`}>{original.label}<span className="review-item-reference">（{original.reference}）</span></strong>
                <p>{original.score === null ? "缺失" : original.score.toFixed(4)}</p>
                {!readOnly && <Button
                  type="link"
                  size="small"
                  aria-label={`按句对照并编辑${original.label}`}
                  id={`review-open-editor-${original.reference}`}
                  aria-expanded={sentenceItem === original.reference}
                  disabled={tentative}
                  onClick={() => {
                    setEditWholeItem(false);
                    setSentenceItem(sentenceItem === original.reference ? null : original.reference);
                  }}
                >按句对照</Button>}
              </div>
              <blockquote id={`review-passage-${original.reference}`} className="review-passage">
                <span className="review-passage-caption">被评正文 · {passageLabel}</span>
                {reviewerEdited
                  ? <SavedReviewBinding value={{ origin: "reviewer", text: passage,
                    basis: { text: machinePassage, origin: machineOrigin } }} />
                  : <p>{passage}</p>}
              </blockquote>
            </div>
            <div className="review-decision">
              <fieldset className="review-opinions" aria-label={`${original.label}的复核意见`}
                aria-describedby={`review-passage-${original.reference}`}>
                <legend>本人意见</legend>
                <Radio.Group name={`opinion-${original.reference}`} value={item.opinion} disabled={readOnly}
                  onChange={event => update(original.reference, { opinion: event.target.value as Opinion })}>
                  {(["未复核", "认可", "存疑", "不同意"] as const).map(opinion =>
                    <Radio.Button key={opinion} value={opinion}>{opinion}</Radio.Button>
                  )}
                </Radio.Group>
              </fieldset>
              <details className="review-reason" open={needsReason || item.reason ? true : undefined}>
                <summary hidden={needsReason}>{item.reason ? "查看补充理由" : "补充理由（可选）"}</summary>
                <label className="review-reason-label" hidden={!needsReason} htmlFor={reasonId}>
                  理由{needsReason ? "（必填）" : "（可选）"}
                </label>
                <Input.TextArea
                  id={reasonId}
                  aria-label={`${original.label}的理由${needsReason ? "（必填）" : "（可选）"}`}
                  maxLength={8192}
                  value={item.reason}
                  readOnly={readOnly}
                  onChange={event => update(original.reference, { reason: event.target.value })}
                  aria-required={needsReason}
                  aria-invalid={missing}
                  aria-describedby={missing ? `${reasonId}-error` : undefined}
                  status={missing ? "error" : undefined}
                  placeholder={needsReason ? "请填写理由" : "补充理由"}
                  autoSize={{ minRows: 1 }}
                />
                {missing && (
                  <p id={`${reasonId}-error`} className="review-error">请填写此意见的理由。</p>
                )}
              </details>
            </div>
            {sentenceItem === original.reference && !readOnly && (
              <div className="review-compare">
                <Button type="link" size="small" disabled={tentative} aria-expanded={editWholeItem}
                  onClick={() => setEditWholeItem(value => !value)}>
                  {editWholeItem ? "返回按句对照" : "编辑整项"}
                </Button>
                {editWholeItem ? (
                  <div className="review-whole-editor">
                    <label htmlFor={`review-edit-${original.reference}`}>{original.label}的人工解释</label>
                    <Input.TextArea id={`review-edit-${original.reference}`}
                      maxLength={8192} value={text} autoSize={{ minRows: 2, maxRows: 8 }}
                      onChange={event => update(original.reference, { text: event.target.value })} />
                  </div>
                ) : <SentenceEditor
                  key={original.reference}
                  label={original.label}
                  reference={original.reference}
                  current={text}
                  machineText={original.text}
                  basis={sentenceBasis === undefined
                    ? original.reviewText
                      ? { label: "本次逐项解读", text: original.reviewText }
                      : { label: "机器原稿", text: original.text }
                    : sentenceBasis && { label: sentenceBasis.label, text: sentenceBasis.texts[original.reference] ?? "" }}
                  onLocate={() => onLocate(original.reference)}
                  onTentativeChange={reportTentative}
                  onApply={(before, after) => {
                    if (currentText(original, itemsRef.current[original.reference].text) !== before) return false;
                    update(original.reference, { text: after });
                    return true;
                  }}
                />}
              </div>
            )}
          </section>
        );
      })}
      </div>
      {commonOriginalLimitation && <p className="review-shared-limit">{commonOriginalLimitation}</p>}
      <details className="review-note" open={note ? true : undefined}>
        <summary>总体备注（可选）</summary>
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
          autoSize={{ minRows: 2 }}
        />
      </details>
    </div>
  );
}
