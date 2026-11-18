// @vitest-environment jsdom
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
  expect(within(screen.getByRole("tabpanel", { name: "人工复核" })).getByText(/0.8 不等于 80% 患病概率/)).toBeTruthy();
  expect(screen.getByText(/刷新、离开页面或切换账号会丢失/)).toBeTruthy();
  expect(screen.getByText(/原机器稿的检查结果不适用于人工稿/)).toBeTruthy();
  const first = screen.getByRole("group", { name: "肺不张的复核意见" });
  fireEvent.click(within(first).getByLabelText("存疑"));
  expect(screen.getByText(/请填写此意见的理由/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "定位未填写的理由" }));
  const reason = screen.getByLabelText("肺不张的理由（必填）");
  expect(document.activeElement).toBe(reason);
  fireEvent.change(reason, { target: { value: "本地理由" } });
  fireEvent.click(within(first).getByLabelText("认可"));
  fireEvent.click(within(first).getByLabelText("不同意"));
  expect(
    (screen.getByLabelText("肺不张的理由（必填）") as HTMLTextAreaElement)
      .value,
  ).toBe("本地理由");
  fireEvent.change(screen.getByLabelText("肺不张的人工解释"), {
    target: { value: "我修改的人工解释" },
  });
  fireEvent.change(screen.getByLabelText("总体备注"), {
    target: { value: "本地备注" },
  });
  expect(screen.getAllByText(/a的肺不张机器原稿/).length).toBeGreaterThan(0);
  expect(within(screen.getByLabelText("积液的证据 E3")).getByText("缺失")).toBeTruthy();
  fireEvent.click(screen.getAllByText("机器原稿与人工稿对照")[0]);
  fireEvent.click(
    screen.getByRole("button", { name: "定位肺不张的原始证据（E1）" }),
  );
  expect(
    await screen.findByRole("dialog", { name: "证据详情（只读）" }),
  ).toBeTruthy();
  expect(
    fetchMock.mock.calls.every(([path]) =>
      path.startsWith("/api/research-runs/"),
    ),
  ).toBe(true);
  expect(setItem).not.toHaveBeenCalled();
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
  fireEvent.change(screen.getByLabelText("肺不张的人工解释"), {
    target: { value: "A的本地草稿" },
  });
  fireEvent.click(screen.getByRole("button", { name: "切换" }));
  fireEvent.click(await screen.findByRole("tab", { name: "人工复核" }));
  expect(
    (screen.getByLabelText("肺不张的人工解释") as HTMLTextAreaElement).value,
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
  expect(screen.getByText(/五项意见均已填写；内容仍仅在本页面/)).toBeTruthy();
  expect(within(screen.getByRole("tabpanel", { name: "人工复核" })).getByText("缺失")).toBeTruthy();
});
