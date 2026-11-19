import { useEffect, useState, type MouseEvent } from "react";
import { splitSentences } from "./SentenceReview";
import { Button } from "./ui-contract/components";

export type CheckIssue = {
  reference: string;
  code: string;
  reported_score?: string;
  sentence_target?: { number: number; text: string; body_sha256: string };
};

export const checkIssueText: Record<string, string> = {
  numeric_text_review: "解释正文含数字，请人工核对其含义与证据",
  score_mismatch: "解释记录的分数与 Evidence 不一致",
  score_text_mismatch: "解释正文的分数与 Evidence 不一致",
  label_mismatch: "解释标签与 Evidence 不一致",
  unknown_reference: "解释包含未识别的引用",
  duplicate_reference: "解释重复引用本项",
};

export async function matchCheckSentence(body: string, target: NonNullable<CheckIssue["sentence_target"]>) {
  const sentence = Number.isSafeInteger(target.number) ? splitSentences(body)[target.number - 1] : undefined;
  if (!sentence || sentence.raw.trim() !== target.text || !globalThis.crypto?.subtle) return undefined;
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(body));
  const digest = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, "0")).join("");
  return digest === target.body_sha256 ? sentence : undefined;
}

export function RunCheckedText({ body, reference, issues, evidenceScore, scoreDifference, labelDifference, onEvidence }: {
  body: string;
  reference: string;
  issues: readonly CheckIssue[];
  evidenceScore?: number | null;
  scoreDifference?: string;
  labelDifference?: string;
  onEvidence?: (event: MouseEvent<HTMLElement>) => void;
}) {
  const [verified, setVerified] = useState<{
    body: string;
    reference: string;
    source: readonly CheckIssue[];
    receipts: { number: number; code: string; reportedScore?: string }[];
  }>();
  useEffect(() => {
    if (!issues.some(issue => issue.reference === reference && issue.sentence_target)) return;
    let active = true;
    void Promise.all(issues.map(async ({ reference: issueReference, sentence_target: target, code, reported_score: reportedScore }) => {
      if (issueReference !== reference || !target) return null;
      try {
        return await matchCheckSentence(body, target) ? { number: target.number, code, reportedScore } : null;
      } catch {
        return null;
      }
    })).then(receipts => {
      if (active) setVerified({ body, reference, source: issues, receipts: receipts.filter(receipt => receipt !== null) });
    });
    return () => { active = false; };
  }, [body, reference, issues]);
  if (verified?.body !== body || verified.reference !== reference || verified.source !== issues || !verified.receipts.length)
    return <p className="research-sentence-text" data-quote-reference={reference} data-quote-base="machine">{body}</p>;
  return <div className="research-sentence-text" data-quote-reference={reference} data-quote-base="machine">{splitSentences(body).map((sentence, index) => {
    const number = index + 1;
    const reasons = [...new Set(verified.receipts.filter(receipt => receipt.number === number)
      .map(({ code, reportedScore }) => {
        if (code === "score_text_mismatch" && reportedScore && typeof evidenceScore === "number")
          return `解释正文 ${reportedScore}，Evidence 原值 ${evidenceScore}`;
        if (code === "score_mismatch" && scoreDifference) return scoreDifference;
        if (code === "label_mismatch" && labelDifference) return labelDifference;
        return checkIssueText[code] ?? code;
      }))];
    if (!reasons.length) return <span key={index}>{sentence.raw}</span>;
    return <span key={index}>
      {sentence.raw.slice(0, sentence.raw.length - sentence.raw.trimStart().length)}
      <mark aria-label={`待核对第 ${number} 句`}>{sentence.raw.trim()}</mark>
      <span className="research-inline-check" data-quote-ignore>
        {reasons.join("、")}
        {onEvidence && <Button type="link" size="small" onClick={onEvidence}>核对本句依据</Button>}
      </span>
      {sentence.raw.slice(sentence.raw.trimEnd().length)}
    </span>;
  })}</div>;
}
