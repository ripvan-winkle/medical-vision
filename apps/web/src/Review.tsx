import { useRef, useState, type ReactNode } from "react";
import { DownOutlined } from "@ant-design/icons";
import { Alert, Button, Input, SurfaceCard } from "./ui-contract/components";
import type { DraftContent } from "./DraftMemory";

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
  syncPanel?: ReactNode;
};

export function ScoreExplanation() {
  return (
    <p>
      模型分数未经校准。例如 0.8 不等于 80% 患病概率，也不代表有 80%
      的判断把握；分数不表示病情严重程度，低分也不能排除疾病。
    </p>
  );
}

export function ReviewHeading() {
  return (
    <div className="review-summary-heading">
      <h2>人工复核</h2>
      <p>逐项核对模型输出与解释，意见不是医学真值。</p>
    </div>
  );
}

/** Local-only draft. Its lifetime is the authenticated Run component. */
export function Review({
  originals,
  onLocate,
  initial,
  onChange,
  syncPanel,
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
  const itemsRef = useRef(items);
  const noteRef = useRef(note);
  const reasonNodes = useRef(new Map<string, HTMLTextAreaElement>());
  const incomplete = originals.filter(({ reference }) => {
    const item = items[reference];
    return (
      item.opinion === "未复核" ||
      ((item.opinion === "存疑" || item.opinion === "不同意") &&
        !item.reason.trim())
    );
  });
  function update(reference: string, changes: Partial<Item>) {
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
  return (
    <div className="review-panel" aria-label="人工复核">
      <SurfaceCard className="review-summary">
        {syncPanel ?? <>
          <ReviewHeading />
          <Alert
            type="warning"
            showIcon
            title="仅保存在本页面内存，尚未同步；刷新、离开页面或切换账号会丢失。"
          />
        </>}
        <div className="review-limitations">
          <ScoreExplanation />
          <p>本地复核内容未经过工程核对；原机器稿的检查结果不适用于人工稿。</p>
        </div>
        <p className="review-completeness" role="status">
          {incomplete.length
            ? <><span className="review-incomplete-count" aria-hidden="true">{incomplete.length}</span><span>还有 {incomplete.length} 项未完成。</span></>
            : "五项意见均已填写；内容仍仅在本页面。"}
        </p>
        {missingReason && (
          <Button onClick={focusFirstMissingReason}>定位未填写的理由</Button>
        )}
      </SurfaceCard>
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
        const editId = `review-edit-${original.reference}`;
        return (
          <section className="review-finding" key={original.reference}>
            <div className="review-item-info">
              <span className="review-mobile-heading" aria-hidden="true">项目</span>
              <strong>{original.label}（{original.reference}）</strong>
              <p>{original.score === null ? "缺失" : original.score.toFixed(4)}</p>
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
              onChange={(e) =>
                update(original.reference, { reason: e.target.value })
              }
              aria-required={needsReason}
              aria-invalid={missing}
              aria-describedby={missing ? `${reasonId}-error` : undefined}
              placeholder="备注（可选；存疑或不同意时必填）"
              autoSize={{ minRows: 1 }}
            />
            {missing && (
              <p id={`${reasonId}-error`} className="review-error">
                请填写此意见的理由；输入会保留在本页面。
              </p>
            )}
            </div>
            <details className="ui-native-disclosure review-compare">
              <summary><DownOutlined aria-hidden="true" />机器原稿与人工稿对照</summary>
              <div className="review-compare-columns">
                <div>
                  <strong>机器原稿（只读）：</strong>
                  <p>{original.text}</p>
                  <Button
                    onClick={() => onLocate(original.reference)}
                    aria-label={`定位${original.label}的原始证据（${original.reference}）`}
                  >
                    定位原始证据
                  </Button>
                </div>
                <div>
                  <label className="review-label" htmlFor={editId}>
                    {original.label}的人工解释
                  </label>
                  <Input.TextArea
                    id={editId}
                    maxLength={8192}
                    value={item.text}
                    onChange={(e) =>
                      update(original.reference, { text: e.target.value })
                    }
                    autoSize={{ minRows: 3 }}
                  />
                </div>
              </div>
            </details>
          </section>
        );
      })}
      <SurfaceCard title="总体备注">
        <label className="review-label" htmlFor="review-note">
          总体备注
        </label>
        <Input.TextArea
          id="review-note"
          maxLength={8192}
          value={note}
          onChange={(e) => {
            noteRef.current = e.target.value;
            setNote(e.target.value);
            emit(itemsRef.current, e.target.value);
          }}
          autoSize={{ minRows: 3 }}
        />
      </SurfaceCard>
    </div>
  );
}
