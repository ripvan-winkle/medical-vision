// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router";
import { RunEntry, RunResult } from "./Research";

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", class {
    observe() {}
    unobserve() {}
    disconnect() {}
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

it("keeps a late model source out of the next research run", async () => {
  let finish!: (response: Response) => void;
  const delayed = new Promise<Response>(resolve => { finish = resolve; });
  let firstSignal: AbortSignal | null | undefined;
  const run = (id: string) => ({
    id, record_id: "record-" + id, status: "succeeded", stages: [],
    evidence: { model_version: "model-" + id, preprocessing_version: "prep-" + id, is_synthetic: true, items: [] },
  });
  const mock = vi.fn((path: string, options?: RequestInit) => {
    if (path === "/api/research-runs/first") {
      firstSignal = options?.signal;
      return delayed;
    }
    if (path === "/api/research-runs/second") return Promise.resolve(Response.json(run("second")));
    return Promise.resolve(new Response("{}", { status: 404 }));
  });
  vi.stubGlobal("fetch", mock);
  function ResearchRoutes() {
    const navigate = useNavigate();
    return <>
      <button onClick={() => void navigate("/runs/second")}>切换研究</button>
      <Routes><Route path="/runs/:id" element={<RunResult onIdentityFailure={() => {}} />} /></Routes>
    </>;
  }
  render(<MemoryRouter initialEntries={["/runs/first"]}><ResearchRoutes /></MemoryRouter>);
  await waitFor(() => expect(mock.mock.calls.some(([path]) => path === "/api/research-runs/first")).toBe(true));
  fireEvent.click(screen.getByRole("button", { name: "切换研究" }));
  fireEvent.click(await screen.findByRole("button", { name: "模型来源" }));
  expect(await screen.findByText("model-second")).toBeTruthy();
  expect(firstSignal?.aborted).toBe(true);
  finish(Response.json(run("first")));
  await waitFor(() => expect(screen.queryByText("model-first")).toBeNull());
  expect(screen.getByText("model-second")).toBeTruthy();
});
it("requires an explicit action before starting a record run", async () => {
  const f = vi.fn((path: string, options?: RequestInit) =>
    Promise.resolve(
      new Response(
        JSON.stringify(
          path.endsWith("/run") && !options?.method
            ? { id: null }
            : { id: "run1" },
        ),
      ),
    ),
  );
  vi.stubGlobal("fetch", f);
  render(
    <MemoryRouter>
      <RunEntry recordId="record1" onIdentityFailure={() => {}} />
    </MemoryRouter>,
  );
  const button = await screen.findByRole("button", { name: "启动研究运行" });
  expect(f.mock.calls.filter(([, o]) => o?.method === "POST")).toHaveLength(0);
  fireEvent.click(button);
  await waitFor(() =>
    expect(f.mock.calls.filter(([, o]) => o?.method === "POST")).toHaveLength(
      1,
    ),
  );
});
it.each([true, false])("reveals a newly started result manually when DEV is %s", async (dev) => {
  vi.stubEnv("DEV", dev);
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify({
    id: "r", record_id: "a", status: "succeeded",
    stages: [{ name: "prepare", status: "succeeded", error_code: null, result: null }],
    evidence: null,
  })))));
  render(<MemoryRouter initialEntries={[{ pathname: "/runs/r", state: { showProgress: true } }]}>
    <Routes><Route path="/runs/:id" element={<RunResult onIdentityFailure={() => {}} />} /></Routes>
  </MemoryRouter>);
  expect(await screen.findByText("输入检查 · 完成")).toBeTruthy();
  expect(screen.queryByText("固定五项结果")).toBeNull();
  expect(screen.queryByText("本次结果说明")).toBeNull();
  expect(screen.queryByRole("button", { name: "模型来源" })).toBeNull();
  expect(screen.queryByRole("tab", { name: "人工复核" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "查看分析结果" }));
  expect(await screen.findByText("固定五项结果", {}, { timeout: 4000 })).toBeTruthy();
  expect(within(screen.getByRole("tabpanel", { name: "解释" })).getByText("本次结果说明")).toBeTruthy();
});
it("opens any of the five evidence items during a new run's explanation stage", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(Response.json({
    id: "r", record_id: "a", status: "running",
    stages: [{ name: "explanation", status: "running", error_code: null, result: null }],
    evidence: { is_synthetic: false, model_version: "local", preprocessing_version: "v1",
      items: ["肺不张", "心影增大", "积液", "气胸", "肿块"].map((label, index) =>
        ({ label, reference: `E${index + 1}`, score: index / 10 })) },
  }))));
  render(<MemoryRouter initialEntries={["/runs/r"]}>
    <Routes><Route path="/runs/:id" element={<RunResult onIdentityFailure={() => {}} />} /></Routes>
  </MemoryRouter>);
  expect(await screen.findByText("逐项解释 · 处理中")).toBeTruthy();
  const disclosure = screen.getByRole("button", { name: "查看已有证据" });
  expect(disclosure.getAttribute("aria-expanded")).toBe("false");
  expect(screen.queryByRole("button", { name: "查看 E5 依据" })).toBeNull();
  fireEvent.click(disclosure);
  expect(screen.getByText("解释 处理中 · 工程核对 尚未就绪")).toBeTruthy();
  const last = await screen.findByRole("group", { name: "肿块的证据 E5" });
  expect(within(last).getByText("0.4000")).toBeTruthy();
  fireEvent.click(within(last).getByRole("button", { name: "查看 E5 依据" }));
  expect(await screen.findByText("证据项：E5")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "查看分析结果" })).toBeNull();
});
it("shows fixed evidence including missing values and warns about synthetic output", async () => {
  const evidence = {
    is_synthetic: true,
    created_at: "2026-11-16T12:34:56+00:00",
    model_version: "synthetic-fixture-v1",
    preprocessing_version: "v1",
    items: [
      { reference: "E1", label: "肺不张", score: 0.123456789 },
      { reference: "E2", label: "心影增大", score: null },
    ],
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            id: "r",
            record_id: "a",
            status: "failed",
            stages: [
              {
                name: "explanation",
                status: "failed",
                error_code: "synthetic_test_failure",
                result: null,
              },
            ],
            evidence,
          }),
        ),
      ),
    ),
  );
  render(
    <MemoryRouter initialEntries={["/runs/r"]}>
      <Routes>
        <Route
          path="/runs/:id"
          element={<RunResult onIdentityFailure={() => {}} />}
        />
      </Routes>
    </MemoryRouter>,
  );
  const disclosure = await screen.findByRole("button", { name: "查看已有证据" });
  expect(disclosure.getAttribute("aria-expanded")).toBe("false");
  expect(screen.queryByRole("button", { name: "查看 E1 依据" })).toBeNull();
  fireEvent.click(disclosure);
  expect(screen.getByText("解释 失败 · 工程核对 尚未就绪")).toBeTruthy();
  expect(await screen.findByText("0.1235")).toBeTruthy();
  expect(within(screen.getByLabelText("心影增大的证据 E2")).getByText("缺失")).toBeTruthy();
  expect(screen.getByText(/合成测试替身结果/)).toBeTruthy();
  fireEvent.click(await screen.findByRole("button", { name: "查看 E1 依据" }));
  expect(
    await screen.findByText(/证据快照时间：2026-11-16T12:34:56/),
  ).toBeTruthy();
  expect(screen.getByRole("button", { name: "重试未完成阶段" })).toBeTruthy();
});

it.each([
  ["check-only", "succeeded", "failed", false, true],
  ["explanation failed", "failed", "failed", false, false],
  ["check not failed", "succeeded", "queued", false, false],
  ["mismatched original", "succeeded", "failed", true, false],
])(
  "controls review access for %s",
  async (_case, explanationStatus, checkStatus, mismatch, allowed) => {
    const labels = ["肺不张", "心影增大", "积液", "气胸", "肿块"];
    const items = labels.map((label, index) => ({
      reference: `E${index + 1}`,
      label,
      score: index === 1 ? null : 0.1,
    }));
    const originals = items.map((item) => ({ ...item, text: "合成解释" }));
    if (mismatch) originals[0].label = "不匹配";
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              id: "r",
              record_id: "a",
              status: "failed",
              evidence: {
                is_synthetic: true,
                model_version: "test",
                preprocessing_version: "test",
                items,
              },
              stages: [
                ...["prepare", "cv", "evidence"].map((name) => ({
                  name,
                  status: "succeeded",
                  error_code: null,
                  result: null,
                })),
                {
                  name: "explanation",
                  status: explanationStatus,
                  error_code: null,
                  result: { items: originals },
                },
                {
                  name: "check",
                  status: checkStatus,
                  error_code: null,
                  result: null,
                },
              ],
            }),
          ),
        ),
      ),
    );
    render(
      <MemoryRouter initialEntries={["/runs/r"]}>
        <Routes>
          <Route
            path="/runs/:id"
            element={<RunResult onIdentityFailure={() => {}} />}
          />
        </Routes>
      </MemoryRouter>,
    );
    await screen.findAllByText(/0\.1000/);
    const entry = screen.queryByRole("button", { name: "打开人工复核" });
    expect(Boolean(entry)).toBe(allowed);
    if (entry) fireEvent.click(entry);
    await waitFor(() =>
      expect(
        Boolean(screen.queryByRole("group", { name: "肺不张的复核意见" })),
      ).toBe(allowed),
    );
    if (allowed)
      expect(screen.getByText(/本次运行的工程核对失败/)).toBeTruthy();
  },
);

it.each([
  ["explanation_content_unsafe", "解释内容超出研究范围，已完成的证据仍保留。"],
  [
    "explanation_content_mismatch",
    "解释与原始证据不一致，已完成的证据仍保留。",
  ],
])(
  "shows diagnostic failure and retained evidence for %s",
  async (code, message) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              id: "r",
              record_id: "a",
              status: "failed",
              stages: [
                {
                  name: "explanation",
                  status: "failed",
                  error_code: code,
                  result: null,
                },
              ],
              evidence: {
                is_synthetic: false,
                model_version: "test",
                preprocessing_version: "test",
                items: [
                  { reference: "E1", label: "肺不张", score: 0.123456789 },
                ],
              },
            }),
          ),
        ),
      ),
    );
    render(
      <MemoryRouter initialEntries={["/runs/r"]}>
        <Routes>
          <Route
            path="/runs/:id"
            element={<RunResult onIdentityFailure={() => {}} />}
          />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText(text => text.includes(message))).toBeTruthy();
    expect(screen.getByText("0.1235")).toBeTruthy();
    expect(screen.getByRole("button", { name: "重试未完成阶段" })).toBeTruthy();
  },
);

it("reconciles an unknown start response before allowing another start", async () => {
  let reads = 0;
  const f = vi.fn((_path: string, options?: RequestInit) => {
    if (options?.method === "POST")
      return Promise.reject(new Error("lost response"));
    reads += 1;
    return Promise.resolve(
      new Response(JSON.stringify({ id: reads === 1 ? null : "run1" })),
    );
  });
  vi.stubGlobal("fetch", f);
  render(
    <MemoryRouter>
      <RunEntry recordId="record1" onIdentityFailure={() => {}} />
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByRole("button", { name: "启动研究运行" }));
  expect(
    await screen.findByRole("button", { name: "重新查询运行状态" }),
  ).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重新查询运行状态" }));
  expect(
    await screen.findByRole("link", { name: "查看研究运行" }),
  ).toBeTruthy();
  expect(f.mock.calls.filter(([, o]) => o?.method === "POST")).toHaveLength(1);
});

it("allows recovery after the initial run query fails", async () => {
  let reads = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(() => {
      reads += 1;
      return reads === 1
        ? Promise.reject(new Error("offline"))
        : Promise.resolve(new Response(JSON.stringify({ id: null })));
    }),
  );
  render(
    <MemoryRouter>
      <RunEntry recordId="record1" onIdentityFailure={() => {}} />
    </MemoryRouter>,
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "重新查询运行状态" }),
  );
  expect(
    await screen.findByRole("button", { name: "启动研究运行" }),
  ).toBeTruthy();
});

it("allows an explicit reload when run polling fails", async () => {
  let reads = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(() => {
      reads += 1;
      return reads === 1
        ? Promise.reject(new Error("offline"))
        : Promise.resolve(
            new Response(
              JSON.stringify({
                id: "r",
                record_id: "a",
                status: "succeeded",
                stages: [],
                evidence: null,
              }),
            ),
          );
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/r"]}>
      <Routes>
        <Route
          path="/runs/:id"
          element={<RunResult onIdentityFailure={() => {}} />}
        />
      </Routes>
    </MemoryRouter>,
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "重新查询运行状态" }),
  );
  expect(await screen.findByRole("heading", { name: "固定五项结果" })).toBeTruthy();
});

it("only permits another explicit start after a successful lookup finds no run", async () => {
  let postCount = 0;
  const f = vi.fn((_path: string, options?: RequestInit) => {
    if (options?.method === "POST") {
      postCount++;
      return postCount === 1
        ? Promise.reject(new Error("lost"))
        : Promise.resolve(new Response(JSON.stringify({ id: "r" })));
    }
    return Promise.resolve(new Response(JSON.stringify({ id: null })));
  });
  vi.stubGlobal("fetch", f);
  render(
    <MemoryRouter>
      <RunEntry recordId="a" onIdentityFailure={() => {}} />
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByRole("button", { name: "启动研究运行" }));
  fireEvent.click(
    await screen.findByRole("button", { name: "重新查询运行状态" }),
  );
  fireEvent.click(await screen.findByRole("button", { name: "启动研究运行" }));
  await waitFor(() => expect(postCount).toBe(2));
});

it("ignores a late lookup when changing records", async () => {
  let resolveOld: (response: Response) => void = () => {};
  const f = vi.fn((path: string) =>
    path.includes("/old/")
      ? new Promise<Response>((resolve) => {
          resolveOld = resolve;
        })
      : Promise.resolve(new Response(JSON.stringify({ id: null }))),
  );
  vi.stubGlobal("fetch", f);
  const onIdentityFailure = () => {};
  const view = render(
    <MemoryRouter>
      <RunEntry recordId="old" onIdentityFailure={onIdentityFailure} />
    </MemoryRouter>,
  );
  view.rerender(
    <MemoryRouter>
      <RunEntry recordId="new" onIdentityFailure={onIdentityFailure} />
    </MemoryRouter>,
  );
  expect(
    await screen.findByRole("button", { name: "启动研究运行" }),
  ).toBeTruthy();
  resolveOld(new Response(JSON.stringify({ id: "old-run" })));
  await waitFor(() =>
    expect(screen.queryByRole("link", { name: "查看研究运行" })).toBeNull(),
  );
});

it("guards an in-flight start against double submission", async () => {
  let resolvePost: (response: Response) => void = () => {};
  const f = vi.fn((_path: string, options?: RequestInit) =>
    options?.method === "POST"
      ? new Promise<Response>((resolve) => {
          resolvePost = resolve;
        })
      : Promise.resolve(new Response(JSON.stringify({ id: null }))),
  );
  vi.stubGlobal("fetch", f);
  render(
    <MemoryRouter>
      <RunEntry recordId="a" onIdentityFailure={() => {}} />
    </MemoryRouter>,
  );
  const button = await screen.findByRole("button", { name: "启动研究运行" });
  fireEvent.click(button);
  fireEvent.click(button);
  expect(f.mock.calls.filter(([, o]) => o?.method === "POST")).toHaveLength(1);
  resolvePost(new Response(JSON.stringify({ id: "r" })));
});
