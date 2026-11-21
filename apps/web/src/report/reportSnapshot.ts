import { attributedReading, reviewBinding, savedReadingLimitations, type ResultReading, type ReviewBinding } from "./reading";
import type { SummaryItem } from "../DraftMemory";
import type { ResultOverview } from "../ResultOverview";

/** Offline report data adapter. Binding and authorization must be supplied by the caller. */
const REFERENCES = ["E1", "E2", "E3", "E4", "E5"] as const;
type Reference = (typeof REFERENCES)[number];
type Score =
  | { state: "present"; value: number }
  | { state: "missing" | "unknown"; value: null };
type Text = string | null;
type Status = "queued" | "running" | "completed" | "failed" | "interrupted";
type Source = {
  result_overview?: ResultOverview;
  result_reading?: ResultReading;
  source_label?: Text;
  source_kind?: Text;
  view_evidence?: Text;
  model_version?: Text;
  preprocessing_version?: Text;
  is_synthetic?: boolean | null;
  input_sha256?: Text;
  saved_sha256?: Text;
  width?: number | null;
  height?: number | null;
  evidence?:
    { reference: string; label?: Text; score?: number | null }[] | null;
  explanation?: { items?: { reference: string; text?: Text }[] | null } | null;
};
type Content = {
  items?: Record<string, { text?: Text; opinion?: Text; reason?: Text }> | null;
  note?: Text;
  summary?: SummaryItem[];
  review_bindings?: Record<string, ReviewBinding>;
};
export type ReportInput = {
  selection: {
    recordId: string;
    runId: string;
    revisionId: string;
    contentDigest: string;
    sourceDigest: string;
    attemptId: string | null;
  };
  revision: {
    recordId: string;
    runId: string;
    id: string;
    contentDigest: string;
    sourceDigest: string;
    number: number;
    savedAt: string;
    continuationSource?: {id:string;number:number};
    parent?: {id:string;number:number};
    content: Content;
    source: Source;
  };
  check: null | {
    runId: string;
    revisionId: string;
    contentDigest: string;
    sourceDigest: string;
    id: string;
    attempt: number;
    status: Status;
    ruleVersion: string;
    createdAt: string;
    finishedAt: Text;
    errorCode: Text;
    result: null | { issues: { reference: string; code: string }[] };
  };
};
const statusSet = new Set<Status>([
  "queued",
  "running",
  "completed",
  "failed",
  "interrupted",
]);
const COVERAGE =
  "仅核对引用、标签、分数一致性及文本缺失、数字提示；不验证医学正确性。";
const LIMITATIONS = [
  "仅供研究和学习，不构成诊断、治疗或临床决策。",
  "模型分数未经校准；不是患病概率、判断把握或严重程度，低分不能排除疾病。",
  "人工意见及工程核对均不代表医学正确。",
] as const;
function assertId(value: unknown): asserts value is string {
  if (typeof value !== "string" || !value.trim())
    throw new Error("invalid binding");
}
function assertObject(
  value: unknown,
): asserts value is Record<string, unknown> {
  if (value === null || typeof value !== "object" || Array.isArray(value))
    throw new Error("invalid object");
}
function text(value: Text | undefined): Text {
  if (value == null) return null;
  if (typeof value !== "string") throw new Error("invalid text");
  return value;
}
function dimension(value: number | null | undefined): number | null {
  if (value == null) return null;
  if (!Number.isSafeInteger(value) || value <= 0)
    throw new Error("invalid dimension");
  return value;
}
function indexByReference<T extends { reference: string }>(
  items: T[] | null | undefined,
): Map<string, T> {
  const result = new Map<string, T>();
  if (items == null) return result;
  if (!Array.isArray(items)) throw new Error("invalid references");
  for (const item of items) {
    assertObject(item);
    if (
      !item ||
      !REFERENCES.includes(item.reference as Reference) ||
      result.has(item.reference)
    )
      throw new Error("invalid references");
    result.set(item.reference, item);
  }
  return result;
}
function frozen<T>(value: T): T {
  if (value && typeof value === "object") {
    for (const child of Object.values(value)) frozen(child);
    Object.freeze(value);
  }
  return value;
}

/** No I/O, latest lookup, attempt selection, authorization, rendering or export. */
export function createReportSnapshot(input: ReportInput) {
  assertObject(input);
  const { selection: s, revision: r, check: c } = input;
  assertObject(s);
  assertObject(r);
  assertObject(r.content);
  assertObject(r.source);
  if (r.content.items != null) {
    assertObject(r.content.items);
    for (const item of Object.values(r.content.items)) {
      if (item != null) assertObject(item);
    }
  }
  if (r.content.summary !== undefined && !Array.isArray(r.content.summary)) throw new Error("invalid summary");
  if (r.source.explanation != null) assertObject(r.source.explanation);
  if (c != null) {
    assertObject(c);
    if (c.result != null) {
      assertObject(c.result);
      if (!Array.isArray(c.result.issues)) throw new Error("invalid issues");
      for (const issue of c.result.issues) assertObject(issue);
    }
  }
  [
    s.recordId,
    s.runId,
    s.revisionId,
    s.contentDigest,
    s.sourceDigest,
    r.recordId,
    r.runId,
    r.id,
    r.contentDigest,
    r.sourceDigest,
    r.savedAt,
  ].forEach(assertId);
  if (
    s.recordId !== r.recordId ||
    s.runId !== r.runId ||
    s.revisionId !== r.id ||
    s.contentDigest !== r.contentDigest ||
    s.sourceDigest !== r.sourceDigest ||
    !Number.isSafeInteger(r.number) ||
    r.number < 1
  )
    throw new Error("revision binding mismatch");
  if (s.attemptId === null ? c !== null : !c || s.attemptId !== c.id)
    throw new Error("attempt binding mismatch");
  if (c) {
    [
      c.id,
      c.runId,
      c.revisionId,
      c.contentDigest,
      c.sourceDigest,
      c.ruleVersion,
      c.createdAt,
    ].forEach(assertId);
    if (
      c.runId !== r.runId ||
      c.revisionId !== r.id ||
      c.contentDigest !== r.contentDigest ||
      c.sourceDigest !== r.sourceDigest ||
      !Number.isSafeInteger(c.attempt) ||
      c.attempt < 1 ||
      !statusSet.has(c.status)
    )
      throw new Error("check binding mismatch");
  }
  const evidence = indexByReference(r.source.evidence);
  const originals = indexByReference(r.source.explanation?.items);
  if (
    r.content.items &&
    Object.keys(r.content.items).some(
      (key) => !REFERENCES.includes(key as Reference),
    )
  )
    throw new Error("invalid content references");
  const sourceLabel = text(r.source.source_label);
  if (sourceLabel && /[\\/]/.test(sourceLabel))
    throw new Error("source label must not contain a path");
  if (
    r.source.is_synthetic != null &&
    typeof r.source.is_synthetic !== "boolean"
  )
    throw new Error("invalid synthetic flag");
  const reading = r.source.result_reading?.version === "run-result-reading-v1"
    ? r.source.result_reading : undefined;
  const bindings = r.content.review_bindings;
  if (bindings !== undefined) {
    assertObject(bindings);
    if (Object.keys(bindings).length !== REFERENCES.length) throw new Error("invalid review references");
  }
  const items = REFERENCES.map((reference) => {
    const ev = evidence.get(reference),
      original = originals.get(reference),
      human = r.content.items?.[reference];
    let score: Score;
    if (!ev || !("score" in ev)) score = { state: "unknown", value: null };
    else if (ev.score === null) score = { state: "missing", value: null };
    else if (typeof ev.score === "number" && Number.isFinite(ev.score))
      score = { state: "present", value: ev.score };
    else throw new Error("invalid score");
    const originalText = text(original?.text);
    const humanText = text(human?.text);
    const binding = bindings ? reviewBinding(bindings[reference]) : undefined;
    const attribution = !binding && reading ? attributedReading(reading, reference, originalText, humanText) : undefined;
    return {
      reference,
      label: text(ev?.label),
      score,
      originalText: binding ? null : attribution ? attribution.machineOriginal : originalText,
      humanText: binding ? null : attribution
        ? attribution.humanEdits.length ? attribution.humanEdits.map(edit => edit.after).filter(Boolean).join("\n") || null : null
        : humanText,
      ...(binding ? { reviewBinding: binding } : {}),
      ...(attribution ? { reading: attribution } : {}),
      ...(binding || attribution ? {
        opinionAuthor: human?.opinion && human.opinion !== "未复核" ? "reviewer" as const : null,
        reasonAuthor: human?.reason ? "reviewer" as const : null,
      } : {}),
      opinion: text(human?.opinion),
      reason: text(human?.reason),
    };
  });
  const issues =
    c?.result == null
      ? null
      : c.result.issues.map((issue) => {
          assertId(issue.reference);
          assertId(issue.code);
          return { reference: issue.reference, code: issue.code };
        });
  return frozen({
    schema: "medical-vision-report-snapshot/0.1" as const,
    binding: {
      recordId: r.recordId,
      runId: r.runId,
      revisionId: r.id,
      contentDigest: r.contentDigest,
      sourceDigest: r.sourceDigest,
      attemptId: s.attemptId,
    },
    revision: { number: r.number, savedAt: r.savedAt,
      ...(r.continuationSource && r.parent ? {
        continuationSource: structuredClone(r.continuationSource),
        parent: structuredClone(r.parent),
      } : {}),
    },
    source: {
      label: sourceLabel,
      kind: text(r.source.source_kind),
      viewEvidence: text(r.source.view_evidence),
      modelVersion: text(r.source.model_version),
      preprocessingVersion: text(r.source.preprocessing_version),
      isSynthetic: r.source.is_synthetic ?? null,
      inputSha256: text(r.source.input_sha256),
      savedSha256: text(r.source.saved_sha256),
      width: dimension(r.source.width),
      height: dimension(r.source.height),
    },
    items,
    ...(r.source.result_overview?.run_id === r.runId
      ? { result_overview: {
          ...structuredClone(r.source.result_overview),
          ...(reading ? {
            sentences: r.source.result_overview.sentences.filter(sentence =>
              !r.source.result_overview?.sample || sentence.id !== "next"),
            limitation: "",
          } : {}),
        } } : {}),
    ...(reading ? { reading_version: reading.version, reading_focus: [...reading.focus] } : {}),
    note: text(r.content.note),
    ...(r.content.summary !== undefined ? { summary: structuredClone(r.content.summary) } : {}),
    check: c
      ? {
          id: c.id,
          attempt: c.attempt,
          status: c.status,
          ruleVersion: c.ruleVersion,
          createdAt: c.createdAt,
          finishedAt: text(c.finishedAt),
          errorCode: text(c.errorCode),
          issues,
          coverage:
            c.ruleVersion === "reference-score-check-v1" ? COVERAGE : null,
        }
      : null,
    limitations: reading ? savedReadingLimitations(reading) : [...LIMITATIONS],
  });
}
export type ReportSnapshot = ReturnType<typeof createReportSnapshot>;
