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
  expect(within(screen.getByLabelText("心影增大的证据 E2")).getByText("缺失")).toBeTruthy();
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
  expect(screen.getByText(/新运行解释/)).toBeTruthy();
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
  expect(missing.getByText("模型未提供本项分数。")).toBeTruthy();
  expect(zero.queryByText("原资料未标本项，可能存在漏标。")).toBeNull();
  expect(zero.queryByRole("button", { name: "对照肺不张的原标注" })).toBeNull();
  expect(zero.queryByRole("button", { name: "追问肺不张" })).toBeNull();
  await userEvent.click(zero.getByRole("button", { name: "查看肺不张的通用知识" }));
  expect(await screen.findByText("知识读取失败。")).toBeTruthy();
  expect(screen.getByRole("button", { name: "重试读取" })).toBeTruthy();
  expect(zero.getByText("0.0000")).toBeTruthy();
});

it("marks only verified inline receipts for a default selected item", async () => {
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
  expect(await screen.findByText(/五项分数均缺失/)).toBeTruthy();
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
  expect(panel.getByRole("heading", { name: "总体解读" })).toBeTruthy();
  expect(panel.queryByRole("region", { name: "机器原稿与来源" })).toBeNull();
  await openOriginals();
  expect(await panel.findAllByText(text)).toHaveLength(1);
  expect(panel.getAllByRole("button", { name: /^定位.+的证据/ })).toHaveLength(5);
  expect(panel.getByText(/0\.4000/)).toBeTruthy();
});

it("reads availability from local evidence and shows each concept next to its actions", async () => {
  vi.stubGlobal("ResizeObserver", class {
    observe() {}
    unobserve() {}
    disconnect() {}
  });
  const items = [
    { reference: "E1", label: "肺不张", score: 0 },
    { reference: "E2", label: "心影增大", score: 0.8 },
    { reference: "E3", label: "积液", score: null },
    { reference: "E4", label: "气胸", score: 0.5 },
    { reference: "E5", label: "肿块", score: 0.50001 },
  ];
  const fetchMock = vi.fn<(path: string, options?: RequestInit) => Promise<Response>>(() =>
    Promise.resolve(Response.json(result("a", items.map(item => ({ ...item, text: "单独保存的原稿" })), items))));
  vi.stubGlobal("fetch", fetchMock);
  render(view());
  const overview = (await screen.findByRole("heading", { name: "总体解读" })).closest("section")!;
  expect(overview.textContent).toContain("五项里有 4 项有分数");
  expect(overview.textContent).toContain("积液没有可用分数");
  expect(overview.textContent).toContain("有数值零");
  expect(overview.textContent).toContain("来自本地证据");
  expect(overview.textContent).not.toMatch(/0\.8000|单独保存的原稿/);
  const score = screen.getByRole("button", { name: "如何读分数" });
  const lung = within(screen.getByLabelText("肺不张的证据 E1"));
  expect(lung.getByText("肺组织部分或全部含气减少。")).toBeTruthy();
  expect(lung.getByText("本次模型输出为数值零。")).toBeTruthy();
  expect(lung.getByRole("button", { name: "查看依据" })).toBeTruthy();
  const effusion = within(screen.getByLabelText("积液的证据 E3"));
  expect(effusion.getByText("胸膜腔内出现液体。")).toBeTruthy();
  expect(effusion.getByText("模型未提供本项分数。")).toBeTruthy();
  expect(lung.queryByRole("button", { name: "了解肺不张（E1）" })).toBeNull();
  expect(screen.getAllByText("超过解读阈值")).toHaveLength(2);
  expect(within(screen.getByLabelText("气胸的证据 E4")).queryByText("超过解读阈值")).toBeNull();
  expect(within(screen.getByLabelText("肿块的证据 E5")).getByText("0.50001")).toBeTruthy();
  fireEvent.focus(score);
  expect(await screen.findByText(/分数不表示病情严重程度/)).toBeTruthy();
  fireEvent.click(overview);
  expect(score.hasAttribute("aria-describedby")).toBe(false);
  expect(fetchMock.mock.calls.every(([, options]) => !options?.method || options.method === "GET")).toBe(true);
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

function localReading(scores: Array<number | null>, focus: string[], sample?: typeof learning) {
  const items = ["肺不张", "心影增大", "积液", "气胸", "肿块"].map((label, i) => ({
    reference: `E${i + 1}`, label, score: scores[i],
  }));
  const run = { ...result("a", items.map(item => ({ ...item, text: frozenOriginal })), items),
    explanation_focus: focus, sample_learning: sample };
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
  fireEvent.click(await panel.findByRole("button", { name: "E3 的分数和来源是什么？" }));
  expect((panel.getByRole("textbox", { name: "输入问题" }) as HTMLTextAreaElement).value)
    .toBe("E3 的分数和来源是什么？");
  expect((panel.getByRole("button", { name: "发送问题" }) as HTMLButtonElement).disabled).toBe(false);
  fireEvent.click(panel.getByRole("button", { name: "返回本项结果" }));
  await waitFor(() => expect(document.activeElement).toBe(trigger));
  expect(screen.getByRole("tab", { name: "解释", selected: true })).toBeTruthy();
});

it("reads sample 2's E3 and E4 separately and preserves the quoteable machine body", async () => {
  localReading([0.5844978094100952, 0.050324853509664536, 0.6880325675010681,
    0.9316211938858032, 0.8275480270385742], ["E1", "E3", "E4", "E5"], learning);
  const region = await screen.findByRole("region", { name: "本次重点项说明" });
  expect(Array.from(region.querySelectorAll("[data-reading-reference]"), row => row.getAttribute("data-reading-reference")))
    .toEqual(["E1", "E3", "E4", "E5"]);
  const effusion = within(region.querySelector('[data-reading-reference="E3"]')! as HTMLElement);
  const pneumothorax = within(region.querySelector('[data-reading-reference="E4"]')! as HTMLElement);
  expect(effusion.getByText(/0\.6880/)).toBeTruthy();
  expect(effusion.getByText(/大于 0.5.*原资料标有胸腔积液/)).toBeTruthy();
  expect(pneumothorax.getByText(/最高模型响应.*原资料未列气胸.*参考状态仍未知/)).toBeTruthy();
  expect(within(region).queryByText(frozenOriginal)).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "查看完整五项解释" }));
  const original = await screen.findByRole("region", { name: "机器原稿与来源" });
  expect(original.querySelector('[data-quote-base="machine"][data-quote-reference="E3"]')?.textContent).toBe(frozenOriginal);
});

it.each([
  { button: "查看积液原标注（E3）", dialog: /样例原标注/, text: /胸腔积液（Effusion）/ },
  { button: "定位积液的证据（E3）", dialog: /^依据/, text: /0\.6880325675010681/ },
])("opens the matching source from $button", async ({ button, dialog, text }) => {
  localReading([0.1, 0.2, 0.6880325675010681, 0.9, null], ["E3", "E4"], learning);
  const region = within(await screen.findByRole("region", { name: "本次重点项说明" }));
  fireEvent.click(region.getByRole("button", { name: button }));
  const detail = await screen.findByRole("dialog", { name: dialog });
  expect(within(detail).getByText(text)).toBeTruthy();
});

it.each([
  { scores: [null, 0.4, 0.2, null, null], focus: ["E2"], score: "0.4000", title: "低于阈值的最高项" },
  { scores: [0.5, 0.4, null, null, null], focus: ["E1"], score: "0.5000", title: "恰在阈值的最高项" },
  { scores: [0.5, 0.6, null, null, null], focus: ["E2"], score: "0.6000", title: "非最高的阈值项不入选" },
])("explains $title without inferring an annotation for uploads", async ({ scores, focus, score }) => {
  localReading(scores, focus);
  const region = within(await screen.findByRole("region", { name: "本次重点项说明" }));
  expect(region.getAllByText(/本次最高模型响应/)).toHaveLength(1);
  expect(region.getByText(/未提供可对照的样例原标注/)).toBeTruthy();
  expect(region.getByText(new RegExp(score.replace(".", "\\.")))).toBeTruthy();
  expect(region.queryByText("缺失")).toBeNull();
});
