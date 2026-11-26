// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router";
import { RunResult } from "./Research";
import type { ResultOverview } from "./ResultOverview";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const evidence = [
  { reference: "E1", label: "肺不张", score: 0.12 },
  { reference: "E2", label: "心影增大", score: null },
];
function result(id: string, items: object[], sources = evidence) {
  return {
    id,
    record_id: `record-${id}`,
    status: "succeeded",
    evidence: {
      is_synthetic: true,
      model_version: "synthetic",
      preprocessing_version: "synthetic",
      items: sources,
    },
    stages: [
      {
        name: "explanation",
        status: "succeeded",
        error_code: null,
        result: { items, source: "synthetic_stub" },
      },
      {
        name: "check",
        status: "succeeded",
        error_code: null,
        result: { issues: [{ code: "numeric_text_review", reference: sources[0].reference }] },
      },
    ],
  };
}
function view() {
  return (
    <MemoryRouter initialEntries={["/runs/a"]}>
      <Routes>
        <Route
          path="/runs/:id"
          element={<RunResult onIdentityFailure={() => {}} />}
        />
      </Routes>
    </MemoryRouter>
  );
}

async function openOriginals() {
  fireEvent.click(await screen.findByRole("button", { name: "运行核对详情" }));
  fireEvent.click(await screen.findByRole("button", { name: "定位解释" }));
}

it("uses a keyboard to focus the matching evidence, including a missing score", async () => {
  const items = evidence.map((item) => ({ ...item, text: "合成解释" }));
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(new Response(JSON.stringify(result("a", items)))),
    ),
  );
  render(view());
  fireEvent.click(await screen.findByRole("button", { name: "查看完整五项解释" }));
  const button = await screen.findByRole("button", {
    name: "定位心影增大的证据（E2）",
  });
  button.focus();
  await userEvent.keyboard("{Enter}");
  expect(
    await screen.findByRole("dialog", { name: /^依据/ }),
  ).toBeTruthy();
  expect(screen.getByText("原始分数：缺失")).toBeTruthy();
  expect(within(screen.getByRole("dialog", { name: /^依据/ })).getByText("缺少本项分数，未入选。")).toBeTruthy();
  expect(screen.getByText(/未经人工核实/)).toBeTruthy();
  expect(screen.getByText(/没有依据的部位/)).toBeTruthy();
  expect(screen.getByText(/工程核对通过不代表正文已验证/)).toBeTruthy();
});

it("does not offer incorrect targets for duplicate, unknown, missing or mismatched references", async () => {
  const items = [
    { ...evidence[0], text: "重复一" },
    { ...evidence[0], text: "重复二" },
    { reference: "E9", label: "未知", score: 0.5, text: "未知" },
    { label: "缺引用", score: 0.5, text: "缺引用" },
    { ...evidence[1], label: "错误标签", text: "标签错误" },
  ];
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(new Response(JSON.stringify(result("a", items)))),
    ),
  );
  render(view());
  await openOriginals();
  expect(await screen.findAllByText("引用无法定位")).toHaveLength(5);
  expect(screen.queryByRole("button", { name: /定位.*证据/ })).toBeNull();
});

it("does not locate a reference with a mismatched score", async () => {
  const item = { ...evidence[0], score: 0.99, text: "分数不一致" };
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(new Response(JSON.stringify(result("a", [item])))),
    ),
  );
  render(view());
  await openOriginals();
  expect(await screen.findByText("引用无法定位")).toBeTruthy();
  expect(screen.queryByRole("button", { name: /定位.*证据/ })).toBeNull();
});

it("does not locate an ambiguous duplicated evidence reference", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify(
            result(
              "a",
              [{ ...evidence[0], text: "合成" }],
              [evidence[0], evidence[0]],
            ),
          ),
        ),
      ),
    ),
  );
  render(view());
  await openOriginals();
  expect(await screen.findByText("引用无法定位")).toBeTruthy();
  expect(screen.queryByRole("button", { name: /定位.*证据/ })).toBeNull();
});

it("locates the current run after switching runs even if an old response arrives late", async () => {
  let resolveOld: (r: Response) => void = () => {};
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path.endsWith("/a")
        ? new Promise<Response>((resolve) => {
            resolveOld = resolve;
          })
        : Promise.resolve(
            new Response(
              JSON.stringify(
                result("b", [{ ...evidence[1], text: "新运行解释" }]),
              ),
            ),
          ),
    ),
  );
  function Switch() {
    const nav = useNavigate();
    return (
      <>
        <button onClick={() => nav("/runs/b")}>切换运行</button>
        <RunResult onIdentityFailure={() => {}} />
      </>
    );
  }
  render(
    <MemoryRouter initialEntries={["/runs/a"]}>
      <Routes>
        <Route path="/runs/:id" element={<Switch />} />
      </Routes>
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByRole("button", { name: "切换运行" }));
  await openOriginals();
  const button = await screen.findByRole("button", {
    name: "定位心影增大的证据（E2）",
  });
  resolveOld(
    new Response(
      JSON.stringify(result("a", [{ ...evidence[0], text: "旧运行解释" }])),
    ),
  );
  fireEvent.click(button);
  await waitFor(() => expect(screen.getByText("原始分数：缺失")).toBeTruthy());
  expect(screen.queryByText("旧运行解释")).toBeNull();
  expect(screen.getByText("原始分数：缺失").closest(".research-drawer-body")?.textContent).toContain("新运行解释");
});

it("locates a check issue in the matching explanation and exposes its evidence", async () => {
  const items = evidence.map((item) => ({ ...item, text: "合成解释" }));
  const run = result("a", items);
  (
    run.stages[1].result as { issues: { code: string; reference: string }[] }
  ).issues = [{ code: "numeric_text_review", reference: "E2" }];
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response(JSON.stringify(run)))),
  );
  const scroll = vi.fn();
  const original = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = scroll;
  try {
    render(view());
    fireEvent.click(await screen.findByRole("button", { name: "运行核对详情" }));
    fireEvent.click(screen.getByRole("button", { name: "定位解释" }));
    expect(
      screen.getByRole("tab", { name: "解释" }).getAttribute("aria-selected"),
    ).toBe("true");
    expect(screen.getByText("匹配依据：E2 · 缺失")).toBeTruthy();
    expect(screen.getByText(/旧核对回执仅记录了证据项/)).toBeTruthy();
    fireEvent.click(
      screen.getByRole("button", { name: "定位心影增大的证据（E2）" }),
    );
    expect(await screen.findByText("原始分数：缺失")).toBeTruthy();
  } finally {
    Element.prototype.scrollIntoView = original;
  }
});

it("highlights only the exact second sentence and reads the snapshot score even when the prose score differs", async () => {
  const item = { reference: "E4", label: "气胸", score: 0.6576123 };
  const snapshot = "保留这段描述。\r\n保留这段描述，分数 0.6576。";
  const exact = {
    number: 2, text: "保留这段描述，分数 0.6576。",
    body_sha256: "1ac6cc4074ca69f3276f597c8262a99e52212a1c40eb0aa3c4684b5929ece8aa",
  };
  const stale = { ...exact, body_sha256: "0".repeat(64) };
  vi.stubGlobal("crypto", { subtle: {
    digest: async (_algorithm: string, data: Uint8Array) => {
      expect(new TextDecoder().decode(data)).toBe(snapshot);
      return new Uint8Array(exact.body_sha256.match(/../g)!.map(byte => parseInt(byte, 16)));
    },
  } });
  const run = result("a", [{ ...item, score: 0.2, text: snapshot }], [...evidence, item]);
  Object.assign(run.stages[1].result, { issues: [
    { code: "numeric_text_review", reference: "E4", sentence_target: exact },
    { code: "numeric_text_review", reference: "E4", sentence_target: stale },
  ] });
  const fetchMock = vi.fn(async (path: string) => new Response(JSON.stringify(
    path.endsWith("/image-regions") ? { run_id: "a", record_id: "record-a", catalog: null } : run,
  )));
  vi.stubGlobal("fetch", fetchMock);
  render(view());
  fireEvent.click(await screen.findByRole("button", { name: "运行核对详情" }));
  expect(screen.getByText("心影增大 · E2 · 缺少模型分数")).toBeTruthy();
  fireEvent.click(screen.getAllByRole("button", { name: "定位句子" })[0]);
  const mark = await screen.findByLabelText("待核对第 2 句");
  expect(screen.getByRole("region", { name: "机器原稿与来源" })).toBeTruthy();
  expect(mark.textContent).toBe(exact.text);
  expect(document.querySelectorAll("mark")).toHaveLength(1);
  expect(mark.parentElement?.textContent).toBe(snapshot);
  expect(screen.getByText("匹配依据：E4 · 0.6576")).toBeTruthy();
  expect(screen.getByText("Evidence 原始分数：0.6576123")).toBeTruthy();
  await screen.findByText(/本项无可用区域依据/);
  expect(screen.getByRole("button", { name: "查看现有依据" })).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "运行核对详情" }));
  fireEvent.click(screen.getAllByRole("button", { name: "定位句子" })[1]);
  await screen.findByText(/与当前原稿不匹配/);
  expect(document.querySelector("mark")).toBeNull();
  expect(screen.getByRole("button", { name: "查看现有依据" })).toBeTruthy();
  expect(fetchMock.mock.calls.every(([path]) => !path.includes("/retry"))).toBe(true);
});

it("keeps zero, missing output and an unlisted source label distinct when knowledge fails", async () => {
  const cases = [
    { reference: "E1", label: "肺不张", score: 0 },
    { reference: "E2", label: "心影增大", score: null },
  ];
  const run = {
    ...result("a", cases.map(item => ({ ...item, text: "解释夹具" })), cases),
    sample_learning: {
      source_entry: "fixture.png",
      source_view: "PA",
      source_labels: [{ name: "Pleural_Thickening", meaning: "胸膜增厚", reference: null }],
      training_model: "synthetic",
      training_split: "absent",
      question: "如何读分数？",
    },
  };
  vi.stubGlobal("fetch", vi.fn((path: string) => Promise.resolve(
    path.includes("/knowledge/")
      ? new Response(JSON.stringify({ detail: {} }), { status: 503 })
      : new Response(JSON.stringify(run)),
  )));
  render(view());
  const zero = within(await screen.findByLabelText("肺不张的证据 E1"));
  const missing = within(screen.getByLabelText("心影增大的证据 E2"));
  expect(zero.getByText("0.0000")).toBeTruthy();
  expect(zero.getByText("本次模型输出为数值零。")).toBeTruthy();
  expect(missing.getByText("缺失")).toBeTruthy();
  expect(zero.queryByRole("button", { name: /查看原标注/ })).toBeNull();
  expect(zero.queryByRole("button", { name: /追问本项/ })).toBeNull();
  await userEvent.click(zero.getByRole("button", { name: "查看肺不张的通用知识" }));
  expect(await screen.findByText("知识读取失败。")).toBeTruthy();
  expect(screen.getByRole("button", { name: "重试读取" })).toBeTruthy();
});

it("marks only verified inline receipts when originals are opened", async () => {
  const item = { reference: "E1", label: "肺不张", score: 0.123456 };
  const body = "保留原句。模型分数 0.54。";
  const target = { number: 2, text: "模型分数 0.54。", body_sha256: "aa".repeat(32) };
  vi.stubGlobal("crypto", { subtle: { digest: async () => new Uint8Array(32).fill(0xaa) } });
  const run = { ...result("a", [{ ...item, score: 0.54, text: body }]), explanation_focus: ["E1"] };
  Object.assign(run.stages[1].result, { issues: [
    { code: "score_mismatch", reference: "E1", sentence_target: target },
    { code: "label_mismatch", reference: "E1", sentence_target: { ...target, body_sha256: "bb".repeat(32) } },
  ] });
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(run))));
  render(view());
  fireEvent.click(await screen.findByRole("button", { name: "查看完整五项解释" }));
  const mark = await screen.findByLabelText("待核对第 2 句");
  expect(mark.textContent).toBe(target.text);
  const row = within(screen.getByRole("region", { name: "机器原稿与来源" }));
  expect(row.getByText(/解释记录 0.54，Evidence 原值 0.12/)).toBeTruthy();
  expect(row.queryByText(/解释标签/)).toBeNull();
  fireEvent.click(row.getByRole("button", { name: "核对本句依据" }));
  expect(await screen.findByRole("dialog", { name: /^依据/ })).toBeTruthy();
});

it("shows the all-missing explanation and an entry to inspect the gaps", async () => {
  const items = evidence.map(item => ({ ...item, score: null, text: "缺失" }));
  const run = { ...result("a", items, items), explanation_focus: [] };
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(run))));
  render(view());
  await screen.findByRole("heading", { name: "固定五项结果" });
  expect(screen.queryByRole("region", { name: "机器原稿与来源" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "运行核对详情" }));
  expect(await screen.findByText("肺不张 · E1 · 缺少模型分数")).toBeTruthy();
});

it("shows shared local wording once while preserving each original evidence link", async () => {
  const cases = ["肺不张", "心影增大", "积液", "气胸", "肿块"].map((label, i) => ({
    reference: `E${i + 1}`, label, score: (i + 1) / 10,
  }));
  const text = "五项共享的本地确定性原稿";
  const run = result("a", cases.map(item => ({ ...item, text })), cases);
  run.stages[0].result!.source = "local_rules";
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify(run)))));
  render(view());
  const panel = within(await screen.findByRole("tabpanel", { name: "解释" }));
  expect(panel.getByRole("heading", { name: "本次结果说明" })).toBeTruthy();
  expect(panel.queryByRole("region", { name: "机器原稿与来源" })).toBeNull();
  await openOriginals();
  expect(await panel.findAllByText(text)).toHaveLength(1);
  expect(panel.getAllByRole("button", { name: /^定位.+的证据/ })).toHaveLength(5);
  expect(panel.getByText(/0\.4000/)).toBeTruthy();
});


const learning = {
  version: "nih-cxr14-sample-learning-v1",
  sample_id: "sample-2",
  source_entry: "00000019_000.png",
  source_name: "NIH Clinical Center",
  source_url: "https://example.invalid/nih",
  source_metadata_sha256: "a".repeat(64),
  source_view: "PA",
  source_labels: [
    { name: "Atelectasis", meaning: "肺不张", reference: "E1" },
    { name: "Effusion", meaning: "胸腔积液", reference: "E3" },
    { name: "Pleural_Thickening", meaning: "胸膜增厚", reference: null },
  ],
  training_model: "fixture",
  training_split: "holdout",
  question: "对照原标注",
  comparison: "核对本图",
};
const frozenOriginal = "机器原稿。该标签提供了模型分数。";

function localReading(scores: Array<number | null>, focus: string[], sample?: typeof learning, kind = sample ? "sample" : "upload", matchesEvidence = true,
  generation?: ResultOverview["generation"]) {
  const items = ["肺不张", "心影增大", "积液", "气胸", "肿块"].map((label, i) => ({
    reference: `E${i + 1}`, label, score: scores[i],
  }));
  const run = { ...result("a", items.map(item => ({ ...item, text: frozenOriginal })), items),
    explanation_focus: focus, sample_learning: sample,
    evidence_source: { kind, label: kind === "sample" ? "样例 2" : "本人上传", matches_evidence: matchesEvidence },
    explanation_selection: {
      threshold: 0.5,
      highest_reference: items.reduce<(typeof items)[number] | null>((highest, item) =>
        item.score !== null && (highest?.score == null || item.score > highest.score) ? item : highest, null)?.reference ?? null,
      above_threshold: items.filter(item => item.score !== null && item.score > 0.5).map(item => item.reference),
    },
    result_overview: {
      version: "run-result-overview-v1", run_id: "a", sample: sample ?? null, available: 5, total: 5, generation,
      sentences: [
        { id: "annotation", text: "只供已核样例显示的旧原标注说明。", sample: true },
        { id: "response", text: "整图响应为 0.123456。", sample: Boolean(sample), reference: "E3" },
        { id: "next", text: sample ? "旧快照的样例学习问题。" : "查看本图依据。" },
      ],
    },
  };
  run.evidence.is_synthetic = false;
  run.stages[0].result!.source = "local_rules";
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    if (path.includes("/followups?")) return new Response(JSON.stringify({
      run_id: "a", base: "machine", body_key: "machine:a", label: "机器原稿", items: [],
    }));
    return new Response(JSON.stringify(run));
  }));
  render(view());
}

it("opens the follow-up tab with the selected evidence", async () => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  localReading([0.1, 0.2, 0.688, 0.9, null], ["E3", "E4"], learning);
  const trigger = await screen.findByRole("button", { name: "追问本项 E3" });
  fireEvent.click(trigger);
  expect(screen.getByRole("tab", { name: "追问", selected: true })).toBeTruthy();

  const panel = within(screen.getByRole("tabpanel", { name: "追问" }));
  fireEvent.click(panel.getByText("快捷提问"));
  fireEvent.click(await panel.findByRole("button", { name: "问 E3 分数" }));
  const input = panel.getByRole<HTMLTextAreaElement>("textbox", { name: "输入问题" });
  expect(input.value).toBe("本图 E3 的分数和模型来源是什么？");
  fireEvent.change(input, { target: { value: "这张图的 E3 分数是多少？" } });
  expect(input.value).toBe("这张图的 E3 分数是多少？");
  expect((panel.getByRole("button", { name: "发送问题" }) as HTMLButtonElement).disabled).toBe(false);
  fireEvent.click(panel.getByRole("button", { name: "返回本项结果" }));
  await waitFor(() => expect(document.activeElement).toBe(trigger));
  expect(screen.getByRole("tab", { name: "解释", selected: true })).toBeTruthy();
});

const sampleScores = [0.5844978094100952, 0.050324853509664536, 0.6880325675010681,
  0.9316211938858032, 0.8275480270385742];

it("shows five model scores and the saved Qwen overview on initial render", async () => {
  const generatedText = "E3 的响应来自本次模型。\n该分数未经校准。";
  localReading(sampleScores, ["E1", "E3", "E4", "E5"], learning, "sample", true,
    { status: "generated", mode: "qwen", origin: "external", text: generatedText, highlights: [], evidence: [] });
  const outcomes = await screen.findByRole("region", { name: "固定五项证据" });
  expect(within(outcomes).getAllByRole("button", { name: /查看 E[1-5] 依据/ })).toHaveLength(5);
  expect(within(outcomes).getByRole("button", { name: "如何读分数" })).toBeTruthy();
  for (const score of sampleScores) expect(within(outcomes).getByText(score.toFixed(4))).toBeTruthy();
  expect(within(outcomes).queryByText(/超过解读阈值|原标注列有/)).toBeNull();
  const overview = screen.getByRole("region", { name: "本次结果说明" });
  expect(within(overview).getByRole("heading", { name: "Qwen 整图说明" })).toBeTruthy();
  expect(overview.textContent).toContain(generatedText);
  expect(screen.queryByText(frozenOriginal)).toBeNull();
  expect(screen.getByText("整图响应为 0.123456。")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "查看完整五项解释" }));
  const original = await screen.findByRole("region", { name: "机器原稿与来源" });
  expect(original.querySelector('[data-quote-base="machine"][data-quote-reference="E3"]')?.textContent).toBe(frozenOriginal);
});

it("shows the local overview when Qwen was not authorized for the run", async () => {
  localReading(sampleScores, ["E1", "E3", "E4", "E5"], learning, "sample", true,
    { status: "fallback", reason: "not_authorized" });
  const overview = within(await screen.findByRole("region", { name: "本次结果说明" }));
  expect(overview.getByText(/本轮未获得有效许可/)).toBeTruthy();
  expect(overview.getByText("整图响应为 0.123456。")).toBeTruthy();
  expect(overview.queryByRole("heading", { name: "Qwen 整图说明" })).toBeNull();
});

it("opens E3 original labels with their names and the out-of-scope label, without model numbers", async () => {
  localReading(sampleScores, ["E1", "E3", "E4", "E5"], learning);
  const overview = within(await screen.findByRole("region", { name: "本次结果说明" }));
  fireEvent.click(overview.getByRole("button", { name: "查看原标注" }));
  const detail = within(await screen.findByRole("dialog", { name: "对照样例原标注" }));
  expect(detail.getByText(/胸腔积液（Effusion）/, { selector: "li" })).toBeTruthy();
  expect(detail.getByText(/胸膜增厚（Pleural_Thickening）/)).toBeTruthy();
  expect(detail.queryByText(/0\.688/)).toBeNull();
});

it.each([
  { scores: sampleScores, target: "E3", focus: ["E1", "E3", "E4", "E5"], raw: "0.6880325675010681", reason: /^原始分数大于 0.5，列入解读。$/ },
  { scores: sampleScores, target: "E4", focus: ["E1", "E3", "E4", "E5"], raw: "0.9316211938858032", reason: /同时满足原始分数大于 0.5和本次最高项/ },
  { scores: [0.4, 0.4, null, null, null], target: "E1", focus: ["E1"], raw: "0.4", reason: /本项是本次最高项.*未大于 0.5/ },
  { scores: [0.4, 0.4, null, null, null], target: "E2", focus: ["E1"], raw: "0.4", reason: /未大于 0.5.*未被选为本次最高项/ },
  { scores: [0.5, 0.4, null, null, null], target: "E1", focus: ["E1"], raw: "0.5", reason: /本项是本次最高项.*未大于 0.5/ },
  { scores: [0.5, 0.8, 0.5000000000000001, null, 0], target: "E1", focus: ["E2", "E3"], raw: "0.5", reason: /未大于 0.5.*未入选/ },
  { scores: [0.5, 0.8, 0.5000000000000001, null, 0], target: "E3", focus: ["E2", "E3"], raw: "0.5000000000000001", reason: /^原始分数大于 0.5，列入解读。$/ },
  { scores: [null, null, null, null, null], target: "E4", focus: [], raw: "缺失", reason: /缺少本项分数，未入选/ },
  { scores: [0, null, null, null, null], target: "E1", focus: ["E1"], raw: "0", reason: /本项是本次最高项/ },
])("shows $target's original $raw and the backend selection reason", async ({ scores, focus, target, raw, reason }) => {
  localReading(scores, focus, learning, "upload");
  const findings = await screen.findByRole("region", { name: "固定五项证据" });
  expect(within(findings).queryByRole("button", { name: /查看原标注/ })).toBeNull();
  expect(screen.queryByText(/研究样例 2/)).toBeNull();
  fireEvent.click(within(findings).getByRole("button", { name: `查看 ${target} 依据` }));
  const drawer = within(await screen.findByRole("dialog", { name: new RegExp(`依据与模型解读.*${target}`) }));
  expect(drawer.getByText("本人上传影像，本次没有配套原始判读。")).toBeTruthy();
  expect(drawer.getByText(`原始分数：${raw}`)).toBeTruthy();
  expect(drawer.getByText(reason)).toBeTruthy();
  expect(drawer.getByText(/同一模型对不同影像的同一项/)).toBeTruthy();
  expect(drawer.queryByRole("button", { name: /原标注/ })).toBeNull();
});

it("keeps an unverified legacy sample separate from verified annotations", async () => {
  localReading(sampleScores, ["E1", "E3", "E4", "E5"], learning, "sample", false);
  const outcomes = within(await screen.findByRole("region", { name: "固定五项证据" }));
  expect(outcomes.queryByRole("button", { name: /查看原标注/ })).toBeNull();
  expect(screen.queryByText(/整图响应为|只供已核样例|旧快照的样例学习问题/)).toBeNull();
  fireEvent.click(outcomes.getByRole("button", { name: "查看 E1 依据" }));
  const drawer = within(await screen.findByRole("dialog", { name: /依据与模型解读.*E1/ }));
  expect(drawer.getByText("本次无法核实该样例的原标注。")).toBeTruthy();
});

it("opens E4 model reading and focuses exactly that item's review passage", async () => {
  localReading(sampleScores, ["E1", "E3", "E4", "E5"], learning);
  fireEvent.click(await screen.findByRole("button", { name: "查看 E4 依据" }));
  const drawer = within(await screen.findByRole("dialog", { name: /依据与模型解读.*E4/ }));
  expect(drawer.getByText("原标注未列气胸，该项状态未知。")).toBeTruthy();
  fireEvent.click(drawer.getByRole("button", { name: "复核本项" }));
  const review = within(await screen.findByRole("tabpanel", { name: "人工复核" }));
  await waitFor(() => expect(document.activeElement).toBe(review.getByText(/^气胸/, { selector: "#review-item-E4" })));
});
