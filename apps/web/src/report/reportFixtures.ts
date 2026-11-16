import type { ReportInput } from "./reportSnapshot";

/** Synthetic data only; no account, image, or user data. */
export function reportFixture(version: 1 | 2, attempt: 1 | 2): ReportInput {
  const revisionId = `revision-${version}`;
  const contentDigest = `synthetic-content-${version}`;
  const sourceDigest = "synthetic-source";
  const attemptId = `check-${version}-${attempt}`;
  const refs = ["E1", "E2", "E3", "E4", "E5"];
  return {
    selection: {
      recordId: "record-a",
      runId: "run-a",
      revisionId,
      contentDigest,
      sourceDigest,
      attemptId,
    },
    revision: {
      recordId: "record-a",
      runId: "run-a",
      id: revisionId,
      contentDigest,
      sourceDigest,
      number: version,
      savedAt: `2026-01-0${version}T00:00:00Z`,
      content: {
        items: Object.fromEntries(
          refs.map((reference, i) => [
            reference,
            {
              text: `人工${version}-${i}`,
              opinion: i === 0 ? "存疑" : "未复核",
              reason: i === 0 ? "合成原因" : "",
            },
          ]),
        ),
        note: `备注${version}`,
      },
      source: {
        source_label: "合成图",
        source_kind: "sample",
        view_evidence: "未知",
        model_version: "synthetic-model",
        preprocessing_version: "synthetic-preprocess",
        is_synthetic: true,
        input_sha256: "synthetic-input-digest",
        saved_sha256: "synthetic-saved-digest",
        width: 100,
        height: 120,
        evidence: refs.map((reference, i) => ({
          reference,
          label: `合成标签${i}`,
          score: [0, 0.123456789012345, null, 0.8, 1][i],
        })),
        explanation: {
          items: refs.map((reference, i) => ({
            reference,
            text: `机器原稿${i}`,
          })),
        },
      },
    },
    check: {
      runId: "run-a",
      revisionId,
      contentDigest,
      sourceDigest,
      id: attemptId,
      attempt,
      status: attempt === 1 ? "failed" : "completed",
      ruleVersion: "reference-score-check-v1",
      createdAt: "2026-01-02T00:00:00Z",
      finishedAt: "2026-01-02T00:00:03Z",
      errorCode: attempt === 1 ? "synthetic-failure" : null,
      result:
        attempt === 1
          ? null
          : { issues: [{ reference: "E2", code: "numeric_text_review" }] },
    },
  };
}
