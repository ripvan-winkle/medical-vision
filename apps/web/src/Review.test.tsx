// @vitest-environment jsdom
import { openLungReviewEditor } from "./reviewTestActions";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router";
import { RunResult } from "./Research";
import { Review } from "./Review";
import { sentenceChanges, splitSentences } from "./SentenceReview";

beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
const labels = ["肺不张", "心影增大", "积液", "气胸", "肿块"];
function result(id: string, valid = true, status = "succeeded") {
  const items = labels.map((label, i) => ({
    reference: `E${i + 1}`,
    label,
    score: i === 2 ? null : (i + 1) / 10,
  }));
  const explanations = items.map((item) => ({
    ...item,
    text: `${id}的${item.label}机器原稿`,
  }));
  if (!valid) explanations[4].reference = "E1";
  return {
    id,
    record_id: `record-${id}`,
    status,
    evidence: {
      is_synthetic: true,
      model_version: "fixture",
      preprocessing_version: "fixture",
      items,
    },
    stages: [
      {
        name: "explanation",
        status: "succeeded",
        error_code: null,
        result: { items: explanations, source: "synthetic_stub" },
      },
      {
        name: "check",
        status: "succeeded",
        error_code: null,
        result: { issues: [] },
      },
    ],
  };
}
function renderRun() {
  render(
    <MemoryRouter initialEntries={["/runs/a"]}>
      <Routes>
        <Route
          path="/runs/:id"
          element={<RunResult onIdentityFailure={() => {}} />}
        />
      </Routes>
    </MemoryRouter>,
  );
}

it("edits five local opinions, preserves reasons and original evidence, and locates errors", async () => {
  const setItem = vi.spyOn(Storage.prototype, "setItem");
  const fetchMock = vi.fn((path: string) =>
    Promise.resolve(
      new Response(JSON.stringify(result(path.endsWith("/a") ? "a" : "b"))),
    ),
  );
  vi.stubGlobal("fetch", fetchMock);
  renderRun();
  fireEvent.click(await screen.findByRole("tab", { name: "人工复核" }));
  expect(screen.getByText(/被评正文、你的意见和理由会列在报告中/)).toBeTruthy();
  expect(screen.getByText(/刷新、离开页面或切换账号会丢失/)).toBeTruthy();
  const first = screen.getByRole("group", { name: "肺不张的复核意见" });
  fireEvent.click(within(first).getByLabelText("存疑"));
  expect(screen.getByText(/请填写此意见的理由/)).toBeTruthy();
  const reason = screen.getByLabelText("肺不张的理由（必填）");
  fireEvent.change(reason, { target: { value: "本地理由" } });
  fireEvent.click(within(first).getByLabelText("认可"));
  fireEvent.click(within(first).getByLabelText("不同意"));
  expect(
    (screen.getByLabelText("肺不张的理由（必填）") as HTMLTextAreaElement)
      .value,
  ).toBe("本地理由");
  fireEvent.change(screen.getByLabelText("总体备注"), {
    target: { value: "本地备注" },
  });
  fireEvent.click(screen.getByRole("button", { name: "按句对照并编辑肺不张" }));
  expect(screen.getAllByText(/a的肺不张机器原稿/).length).toBeGreaterThan(0);
  expect(within(screen.getByLabelText("胸腔积液的证据 E3")).queryByText("缺失")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "选择第 1 句" }));
  fireEvent.change(screen.getByLabelText("当前句子"), { target: { value: "我修改的人工解释" } });
  fireEvent.click(screen.getByRole("button", { name: "应用句子修改" }));
  fireEvent.click(screen.getByRole("button", { name: "查看本句依据 E1" }));
  expect(
    await screen.findByRole("dialog", { name: /^依据/ }),
  ).toBeTruthy();
  expect(
    fetchMock.mock.calls.every(([path]) =>
      path.startsWith("/api/research-runs/"),
    ),
  ).toBe(true);
  expect(setItem).not.toHaveBeenCalled();
});

it("uses the displayed item reading for opinion and single-sentence editing", () => {
  const onChange = vi.fn();
  const reading = "本项是本次最高模型响应。原资料未列气胸。";
  render(<Review originals={[{ reference: "E4", label: "气胸", score: 0.8,
    text: "该标签提供了模型分数，请查看结果分数栏。", reviewText: reading }]}
    onChange={onChange} onLocate={vi.fn()} />);
  const opinion = screen.getByRole("group", { name: "气胸的复核意见" });
  expect(opinion.getAttribute("aria-describedby")).toBe("review-passage-E4");
  expect(within(screen.getByRole("region", { name: "气胸（E4）" })).getByText("被评正文 · 机器逐项解读")).toBeTruthy();
  expect(document.getElementById("review-passage-E4")?.textContent).toContain(reading);
  fireEvent.click(within(opinion).getByLabelText("存疑"));
  fireEvent.change(screen.getByLabelText("气胸的理由（必填）"), { target: { value: "需要核对" } });
  expect(onChange.mock.lastCall?.[0].items.E4).toEqual({ opinion: "存疑", reason: "需要核对", text: null });
  fireEvent.click(screen.getByRole("button", { name: "按句对照并编辑气胸" }));
  fireEvent.click(screen.getByRole("button", { name: "选择第 2 句" }));
  expect((screen.getByLabelText("当前句子") as HTMLTextAreaElement).value).toBe("原资料未列气胸。");
  fireEvent.change(screen.getByLabelText("当前句子"), { target: { value: "保留待对照的标注说明。" } });
  fireEvent.click(screen.getByRole("button", { name: "应用句子修改" }));
  expect(onChange.mock.lastCall?.[0].items.E4.text).toBe("本项是本次最高模型响应。保留待对照的标注说明。");
  const evaluated = document.getElementById("review-passage-E4")!;
  expect(within(evaluated).getByText("被评正文 · 含本人改写")).toBeTruthy();
  expect(within(evaluated).getByText("本人改写：").parentElement?.textContent).toContain("保留待对照的标注说明。");
  expect(within(evaluated).getByText("机器解读：").parentElement?.textContent).toContain("本项是本次最高模型响应。");
  expect((within(opinion).getByLabelText("存疑") as HTMLInputElement).checked).toBe(true);
});

it("lets learners skip review without writing or changing opinions", async () => {
  const fetchMock = vi.fn<(path: string, options?: RequestInit) => Promise<Response>>(
    () => Promise.resolve(Response.json(result("a"))),
  );
  vi.stubGlobal("fetch", fetchMock);
  renderRun();
  const review = await screen.findByRole("tab", { name: "人工复核" });
  fireEvent.click(review);
  expect(screen.queryByRole("button", { name: "跳过复核，继续追问" })).toBeNull();
  fireEvent.click(screen.getByRole("tab", { name: "追问" }));
  expect(screen.getByRole("tab", { name: "追问" }).getAttribute("aria-selected")).toBe("true");
  fireEvent.click(review);
  expect(screen.getAllByRole("radio", { name: "未复核", checked: true })).toHaveLength(5);
  expect(fetchMock.mock.calls.every(([, options]) => !options?.method || options.method === "GET")).toBe(true);
});

it.each([
  [false, "succeeded"],
  [true, "failed"],
])(
  "requires a completed run with five unique locatable originals",
  async (valid, status) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(JSON.stringify(result("a", valid, status))),
        ),
      ),
    );
    renderRun();
    if (status === "failed") {
      expect(await screen.findByRole("heading", { name: "研究分析进度" })).toBeTruthy();
      expect(screen.queryByRole("tab", { name: "人工复核" })).toBeNull();
      return;
    }
    expect(
      await screen.findByText(/完整运行和可定位的五项机器原稿就绪后/),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "人工复核" }));
    expect(screen.queryByRole("group", { name: /的复核意见/ })).toBeNull();
  },
);

it("discards local edits when switching runs", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      Promise.resolve(
        new Response(JSON.stringify(result(path.endsWith("/a") ? "a" : "b"))),
      ),
    ),
  );
  function Page() {
    const nav = useNavigate();
    return (
      <>
        <button onClick={() => nav("/runs/b")}>切换</button>
        <RunResult onIdentityFailure={() => {}} />
      </>
    );
  }
  render(
    <MemoryRouter initialEntries={["/runs/a"]}>
      <Routes>
        <Route path="/runs/:id" element={<Page />} />
      </Routes>
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByRole("tab", { name: "人工复核" }));
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "A的本地草稿" },
  });
  fireEvent.click(screen.getByRole("button", { name: "切换" }));
  fireEvent.click(await screen.findByRole("tab", { name: "人工复核" }));
  expect(
    (await openLungReviewEditor() as HTMLTextAreaElement).value,
  ).toBe("b的肺不张机器原稿");
  expect(screen.queryByDisplayValue("A的本地草稿")).toBeNull();
});

it("marks all five opinions complete without turning a missing score into zero", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response(JSON.stringify(result("a"))))),
  );
  renderRun();
  fireEvent.click(await screen.findByRole("tab", { name: "人工复核" }));
  for (const label of labels) {
    fireEvent.click(
      within(
        screen.getByRole("group", { name: `${label}的复核意见` }),
      ).getByLabelText("认可"),
    );
  }
  expect(screen.getAllByRole("radio", { name: "认可", checked: true })).toHaveLength(5);
  expect(within(screen.getByRole("tabpanel", { name: "人工复核" })).getByText("缺失")).toBeTruthy();
});


it("tracks two confirmed sentence edits without changing neighboring text or writing on source open", () => {
  const original = "分数 0.65。\n“核对依据！” 保留原句。";
  const onChange = vi.fn();
  const onLocate = vi.fn();
  render(<Review originals={[
    { reference: "E1", label: "肺不张", score: 0.65, text: original },
    { reference: "E2", label: "心影增大", score: 0.2, text: "另一项原稿。" },
  ]} onChange={onChange} onLocate={onLocate} />);
  fireEvent.click(screen.getByRole("button", { name: "按句对照并编辑肺不张" }));
  fireEvent.click(screen.getByRole("button", { name: "选择第 1 句" }));
  expect((screen.getByLabelText("当前句子") as HTMLTextAreaElement).value).toBe("分数 0.65。");
  fireEvent.change(screen.getByLabelText("当前句子"), { target: { value: "先取消。" } });
  fireEvent.click(screen.getByRole("button", { name: "查看本句依据 E1" }));
  expect(onLocate).toHaveBeenCalledWith("E1");
  expect(onChange).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "取消句子编辑" }));
  fireEvent.click(screen.getByRole("button", { name: "选择第 1 句" }));
  fireEvent.change(screen.getByLabelText("当前句子"), { target: { value: "  " } });
  fireEvent.click(screen.getByRole("button", { name: "应用句子修改" }));
  expect(screen.getByText("请输入句子正文，或取消本次编辑。")).toBeTruthy();
  expect(onChange).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("当前句子"), { target: { value: "记录原值。\n补记第一句。" } });
  fireEvent.click(screen.getByRole("button", { name: "应用句子修改" }));
  fireEvent.click(screen.getByRole("button", { name: "选择第 3 句" }));
  fireEvent.change(screen.getByLabelText("当前句子"), { target: { value: "再核对！" } });
  fireEvent.click(screen.getByRole("button", { name: "应用句子修改" }));
  expect(onChange).toHaveBeenCalledTimes(2);
  expect(onChange.mock.lastCall?.[0].items).toEqual({
    E1: { text: "记录原值。\n补记第一句。\n再核对！ 保留原句。", opinion: "未复核", reason: "" },
    E2: { text: null, opinion: "未复核", reason: "" },
  });
  expect(screen.getByLabelText("当前句级差异").querySelector("del")?.textContent).toContain("分数 0.65。");
  expect(screen.getByLabelText("当前句级差异").querySelector("ins")?.textContent).toContain("补记第一句。");
});

it("round-trips punctuation, repeated sentences and blank lines for deterministic diffs", () => {
  const a = "引号“结束！”\r\n\r\nE4=0.6576。 重复。重复。末句";
  const b = a.replace("重复。重复。", "重复。新增一行。\n重复。");
  const original = splitSentences(a);
  const changed = splitSentences(b);
  expect(original.map(item => item.raw).join("")).toBe(a);
  expect(changed.map(item => item.raw).join("")).toBe(b);
  expect(sentenceChanges(original, changed).flatMap(change => change.after.map(x => x.raw))).toEqual(["新增一行。\n"]);
});
