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
        result: { issues: [] },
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

it("uses a keyboard to focus the matching evidence, including a missing score", async () => {
  const items = evidence.map((item) => ({ ...item, text: "合成解释" }));
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(new Response(JSON.stringify(result("a", items)))),
    ),
  );
  render(view());
  const button = await screen.findByRole("button", {
    name: "定位心影增大的证据（E2）",
  });
  button.focus();
  await userEvent.keyboard("{Enter}");
  expect(
    await screen.findByRole("dialog", { name: "证据详情（只读）" }),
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
    fireEvent.click(await screen.findByRole("tab", { name: "待核对" }));
    fireEvent.click(screen.getByRole("button", { name: "定位解释" }));
    expect(
      screen.getByRole("tab", { name: "解释" }).getAttribute("aria-selected"),
    ).toBe("true");
    expect(screen.getByText("匹配依据：E2 · 缺失")).toBeTruthy();
    fireEvent.click(
      screen.getByRole("button", { name: "定位心影增大的证据（E2）" }),
    );
    expect(await screen.findByText("原始分数：缺失")).toBeTruthy();
  } finally {
    Element.prototype.scrollIntoView = original;
  }
});
