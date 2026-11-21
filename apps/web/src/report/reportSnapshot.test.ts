import { describe, expect, it } from "vitest";
import {
  createReportSnapshot,
  type ReportInput,
  type ReportSnapshot,
} from "./reportSnapshot";
import { reportFixture } from "./reportFixtures";

// Placeholder projections exercise a shared data contract only: they do not render or print.
const previewProjection = (snapshot: ReportSnapshot) => snapshot;
const printProjection = (snapshot: ReportSnapshot) => snapshot;
const jsonProjection = (snapshot: ReportSnapshot) =>
  JSON.parse(JSON.stringify(snapshot));

describe("offline explicit report snapshot", () => {
  it("keeps two revisions and two explicitly bound attempts distinct across three consumers", () => {
    const inputs = [
      reportFixture(1, 1),
      reportFixture(1, 2),
      reportFixture(2, 1),
      reportFixture(2, 2),
    ];
    const reports = inputs.map(createReportSnapshot);
    expect(
      new Set(reports.map((x) => `${x.binding.revisionId}:${x.check?.id}`))
        .size,
    ).toBe(4);
    for (const report of reports) {
      expect(previewProjection(report)).toEqual(printProjection(report));
      expect(previewProjection(report)).toEqual(jsonProjection(report));
      expect(report.items.map((x) => x.reference)).toEqual([
        "E1",
        "E2",
        "E3",
        "E4",
        "E5",
      ]);
      expect(report.items[0].score).toEqual({ state: "present", value: 0 });
      expect(report.items[1].score).toEqual({
        state: "present",
        value: 0.123456789012345,
      });
      expect(report.items[2].score).toEqual({ state: "missing", value: null });
      expect(report.items[0]).toMatchObject({
        originalText: "机器原稿0",
        opinion: "存疑",
        reason: "合成原因",
      });
      expect(report.check?.coverage).toContain("不验证医学正确性");
    }
    expect(reports[0].check?.status).toBe("failed");
    expect(reports[1].check?.status).toBe("completed");
    expect(reports[2].items[0].humanText).toBe("人工2-0");
    expect(reports[2].note).toBe("备注2");
  });
  it("rejects wrong record, run, revision, digest or attempt binding", () => {
    for (const field of [
      "recordId",
      "runId",
      "revisionId",
      "contentDigest",
      "sourceDigest",
      "attemptId",
    ] as const) {
      const input = reportFixture(1, 1);
      input.selection[field] = "wrong";
      expect(() => createReportSnapshot(input)).toThrow(/binding mismatch/);
    }
    for (const field of [
      "runId",
      "revisionId",
      "contentDigest",
      "sourceDigest",
      "id",
    ] as const) {
      const input = reportFixture(1, 1);
      input.check![field] = "wrong";
      expect(() => createReportSnapshot(input)).toThrow(/binding mismatch/);
    }
    const mismatched = reportFixture(1, 1);
    mismatched.check = reportFixture(2, 1).check;
    expect(() => createReportSnapshot(mismatched)).toThrow(/binding mismatch/);
    const otherAttempt = reportFixture(1, 1);
    otherAttempt.check = reportFixture(1, 2).check;
    expect(() => createReportSnapshot(otherAttempt)).toThrow(
      /binding mismatch/,
    );
  });
  it("deep freezes an isolated snapshot when source, content, or check later changes", () => {
    const input = reportFixture(1, 2);
    const report = createReportSnapshot(input);
    input.revision.content.items!.E1.text = "changed";
    input.revision.source.evidence![1].score = 0.9;
    input.check!.status = "interrupted";
    input.check!.result!.issues[0].code = "changed";
    expect(report.items[0].humanText).toBe("人工1-0");
    expect(report.items[1].score.value).toBe(0.123456789012345);
    expect(report.check?.status).toBe("completed");
    expect(report.check?.issues?.[0].code).toBe("numeric_text_review");
    expect(Object.isFrozen(report)).toBe(true);
    expect(Object.isFrozen(report.items[0].score)).toBe(true);
    expect(Object.isFrozen(report.check?.issues)).toBe(true);
  });
  it("expresses older missing fields and explicitly absent check without fabricating values", () => {
    const input = reportFixture(1, 1);
    input.revision.source = {
      evidence: [{ reference: "E1", score: null }, { reference: "E2" }],
    };
    input.revision.content = { items: { E1: { text: "已有" } } };
    input.selection.attemptId = null;
    input.check = null;
    const report = createReportSnapshot(input);
    expect(report.items[0].score).toEqual({ state: "missing", value: null });
    expect(report.items[1].score).toEqual({ state: "unknown", value: null });
    expect(report.items[2]).toMatchObject({
      label: null,
      score: { state: "unknown", value: null },
      originalText: null,
      humanText: null,
      opinion: null,
      reason: null,
    });
    expect(report.note).toBeNull();
    expect(report.source.modelVersion).toBeNull();
    expect(report.check).toBeNull();
    const invalid = reportFixture(1, 1);
    invalid.selection.attemptId = null;
    expect(() => createReportSnapshot(invalid)).toThrow(/attempt binding/);
  });
  it("only projects allowlisted fields and rejects private source paths", () => {
    const input = reportFixture(1, 2) as ReportInput & {
      sessionToken?: string;
      draft?: string;
    };
    input.sessionToken = "secret-token";
    input.draft = "private-draft";
    Object.assign(input.revision.source, {
      storage_key: "/private/secret.png",
      account: "private-account",
      password: "credential",
    });
    Object.assign(input.check!, { execution_token: "private-token" });
    const output = JSON.stringify(createReportSnapshot(input));
    for (const secret of [
      "secret-token",
      "private-draft",
      "/private/secret.png",
      "private-account",
      "credential",
      "private-token",
    ])
      expect(output).not.toContain(secret);
    input.revision.source.source_label = "/Users/example/private.png";
    expect(() => createReportSnapshot(input)).toThrow(/path/);
  });
  it("preserves known status without assigning an export decision and marks unknown rule coverage", () => {
    for (const status of [
      "queued",
      "running",
      "completed",
      "failed",
      "interrupted",
    ] as const) {
      const input = reportFixture(1, 1);
      input.check!.status = status;
      input.check!.ruleVersion = "future-rule";
      const report = createReportSnapshot(input);
      expect(report.check?.status).toBe(status);
      expect(report.check?.coverage).toBeNull();
      expect(report).not.toHaveProperty("exportAllowed");
    }
  });
  it("rejects duplicated references and invalid scores", () => {
    const duplicated = reportFixture(1, 1);
    duplicated.revision.source.evidence!.push({
      ...duplicated.revision.source.evidence![0],
    });
    expect(() => createReportSnapshot(duplicated)).toThrow(/references/);
    const invalid = reportFixture(1, 1);
    invalid.revision.source.evidence![0].score = NaN;
    expect(() => createReportSnapshot(invalid)).toThrow(/score/);
  });
});

describe("JSON container validation", () => {
  const badCases: [string, string[], unknown][] = [
    ["content items false", ["revision", "content", "items"], false],
    ["content items array", ["revision", "content", "items"], []],
    ["human item number", ["revision", "content", "items", "E1"], 42],
    ["human item array", ["revision", "content", "items", "E1"], []],
    ["explanation number", ["revision", "source", "explanation"], 42],
    ["explanation array", ["revision", "source", "explanation"], []],
    ["content array", ["revision", "content"], []],
    ["source array", ["revision", "source"], []],
    ["revision array", ["revision"], []],
    ["selection array", ["selection"], []],
    ["check array", ["check"], []],
    ["check result array", ["check", "result"], []],
    ["check result scalar", ["check", "result"], false],
    ["issues object", ["check", "result", "issues"], {}],
    ["issue scalar", ["check", "result", "issues"], [42]],
    ["issue array", ["check", "result", "issues"], [[]]],
    ["evidence element scalar", ["revision", "source", "evidence"], [42]],
    [
      "original element array",
      ["revision", "source", "explanation", "items"],
      [[]],
    ],
  ];
  it.each(badCases)("rejects %s", (_label, path, value) => {
    const input = reportFixture(1, 2);
    let target = input as unknown as Record<string, unknown>;
    for (const key of path.slice(0, -1))
      target = target[key] as Record<string, unknown>;
    target[path[path.length - 1]] = value;
    expect(() => createReportSnapshot(input)).toThrow();
  });
  it("rejects a non-object root", () => {
    for (const value of [null, false, []])
      expect(() =>
        createReportSnapshot(value as unknown as ReportInput),
      ).toThrow();
  });
  it("keeps missing or null optional containers and fields unknown", () => {
    for (const missing of [null, undefined]) {
      const input = reportFixture(1, 2);
      input.revision.content.items = missing;
      input.revision.source.explanation = missing;
      input.revision.source.evidence = missing;
      input.check!.result = missing as null;
      const report = createReportSnapshot(input);
      expect(report.items[0]).toMatchObject({
        humanText: null,
        originalText: null,
        score: { state: "unknown", value: null },
      });
      expect(report.check?.issues).toBeNull();
    }
    const input = reportFixture(1, 2);
    (input.revision.content.items as unknown as Record<string, unknown>).E1 =
      null;
    expect(createReportSnapshot(input).items[0].humanText).toBeNull();
  });
  it("does not export a mutable reference-order array", async () => {
    const module = await import("./reportSnapshot");
    expect("REFERENCES" in module).toBe(false);
  });
});

it("freezes each version's summary with its E/K source and preserves legacy shape", () => {
  const legacy = createReportSnapshot(reportFixture(1, 1));
  expect("summary" in legacy).toBe(false);
  const input = reportFixture(1, 1);
  input.revision.content.summary = [{
    id: "summary-1", kind: "answer", run_id: "run-1", body_key: "machine:synthetic",
    body_label: "机器原稿", turn_id: "turn-1", text: "长中文摘要", references: ["E3", "K3"],
    evidence: [{reference: "E3", label: "合成", score: null}],
    knowledge_refs: [{reference: "K3", corpus_version: "v12", catalog_sha256: "synthetic", entry: {
      excerpt: {text: "原始长片段"}, source: {title: "出处", organization: "组织", version: "v1", location: "章节", url: "https://example.org"},
      license: {name: "许可", url: "https://example.org/license"}
    }}]
  }];
  const fixed = createReportSnapshot(input);
  const source = input.revision.content.summary[0];
  const saved = fixed.summary?.[0];
  if (source.kind === "personal" || !saved || saved.kind === "personal") throw Error("missing frozen source");
  source.knowledge_refs[0].entry.excerpt.text = "已修改";
  expect(saved.knowledge_refs[0].entry.excerpt.text).toBe("原始长片段");
  expect(saved.evidence[0].score).toBeNull();
  expect(JSON.parse(JSON.stringify(fixed)).summary).toEqual(fixed.summary);
  expect(Object.isFrozen(saved.knowledge_refs[0].entry)).toBe(true);
});


it("attributes only altered sentences and preserves a reason-only version", () => {
  const first = reportFixture(1, 1);
  const original = "这是原句。另一机器句。共同限制。";
  first.revision.source.explanation = { items: [{ reference: "E4", text: original }] };
  first.revision.source.result_reading = {
    version: "run-result-reading-v1",
    focus: ["E4"],
    items: [{ reference: "E4", text: "E4 是本次最高模型响应。", show_original: false }],
    common_original_limitation: "共同限制。",
  };
  first.revision.content.items = { E4: { text: original, opinion: "存疑", reason: "复核者理由" } };
  const firstReport = createReportSnapshot(first);
  expect(firstReport.items[3]).toMatchObject({
    humanText: null,
    opinion: "存疑",
    reason: "复核者理由",
    reading: { machineReading: "E4 是本次最高模型响应。", machineOriginal: null, humanEdits: [] },
  });

  const second = structuredClone(first);
  second.revision.content.items!.E4.text = "这是改句。另一机器句。共同限制。";
  expect(createReportSnapshot(second).items[3]).toMatchObject({
    humanText: "这是改句。",
    reading: { humanEdits: [{ before: "这是原句。", after: "这是改句。" }] },
  });
  expect(firstReport.items[3].reading?.humanEdits).toEqual([]);
});

it("exports a frozen review binding with its origin and keeps legacy snapshots unchanged", () => {
  const v1 = reportFixture(1, 1);
  const legacy = createReportSnapshot(v1);
  const basis = { text: "本项响应最高。原资料未列气胸。", origin: "item_reading" } as const;
  v1.revision.content.review_bindings = {
    E1: { text: "机器解释 E1", origin: "machine_original" },
    E2: { text: "机器解释 E2", origin: "machine_original" },
    E3: { text: "机器解释 E3", origin: "machine_original" },
    E4: basis,
    E5: { text: "机器解释 E5", origin: "machine_original" },
  };
  const v1Report = createReportSnapshot(v1);
  const v2 = structuredClone(v1);
  v2.revision.content.review_bindings!.E4 = {
    text: "本项响应最高。保留原资料待核。", origin: "reviewer", basis,
  };
  expect(createReportSnapshot(v2).items[3].reviewBinding).toEqual(v2.revision.content.review_bindings!.E4);
  expect(v1Report.items[3]).toMatchObject({ reviewBinding: basis, originalText: null, humanText: null });
  expect(legacy.items[3]).not.toHaveProperty("reviewBinding");
  delete v2.revision.content.review_bindings!.E4;
  expect(() => createReportSnapshot(v2)).toThrow(/invalid review references/);
});
