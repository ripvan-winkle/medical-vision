import { sentenceChanges, splitSentences } from "../SentenceReview";

export type ResultReading = {
  version: "run-result-reading-v1";
  focus: string[];
  items: { reference: string; text: string | null; show_original: boolean }[];
  common_original_limitation: string | null;
  limitation?: string;
};

type ReviewPassage = {
  text: string;
  origin: "item_reading" | "machine_original";
};
export type ReviewBinding = ReviewPassage | {
  text: string;
  origin: "reviewer";
  basis: ReviewPassage;
};

export function reviewBinding(value: unknown): ReviewBinding {
  function passage(candidate: unknown): candidate is ReviewPassage {
    return Boolean(candidate && typeof candidate === "object" && "text" in candidate &&
      typeof candidate.text === "string" && candidate.text.trim() && "origin" in candidate &&
      (candidate.origin === "item_reading" || candidate.origin === "machine_original"));
  }
  if (passage(value)) return { text: value.text, origin: value.origin };
  if (value && typeof value === "object" && "text" in value && typeof value.text === "string" &&
    value.text.trim() && "origin" in value && value.origin === "reviewer" &&
    "basis" in value && passage(value.basis)) {
    return { text: value.text, origin: value.origin, basis: { text: value.basis.text, origin: value.basis.origin } };
  }
  throw new Error("invalid review binding");
}

const REPORT_LIMITATIONS = [
  "仅供研究和学习，不构成诊断、治疗或临床决策。",
  "模型分数未经校准，不能用于判断患病概率、判断把握或严重程度，低分不能排除疾病。",
  "人工意见及工程核对均不代表医学正确。",
] as const;

export function savedReadingLimitations(reading: ResultReading) {
  return reading.limitation
    ? [REPORT_LIMITATIONS[0], reading.limitation]
    : [...REPORT_LIMITATIONS];
}

function normalized(text: string) {
  return text.replace(/\r\n?/g, "\n").normalize("NFC");
}

export function attributedReading(reading: ResultReading, reference: string, original: string | null, edited: string | null) {
  const saved = reading.items.find(item => item.reference === reference);
  const limit = reading.common_original_limitation;
  const withoutCommonLimit = (text: string) => limit && text.endsWith(limit)
    ? text.slice(0, -limit.length).trimEnd() : text;
  const before = withoutCommonLimit(normalized(original ?? ""));
  const after = withoutCommonLimit(normalized(edited ?? original ?? ""));
  const changed = original !== null && edited !== null && normalized(original) !== normalized(edited);
  const changes = changed
    ? sentenceChanges(splitSentences(before), splitSentences(after))
    : [];
  return {
    machineReading: saved?.text ?? null,
    machineOriginal: !saved || saved.show_original || changes.length > 0 ? before || null : null,
    humanEdits: changes.map(change => ({
      before: change.before.map(sentence => sentence.raw).join("").trim(),
      after: change.after.map(sentence => sentence.raw).join("").trim(),
    })),
    changed,
  };
}
