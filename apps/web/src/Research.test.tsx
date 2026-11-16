// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { RunEntry, RunResult } from "./Research";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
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
it("shows fixed evidence including missing values and warns about synthetic output", async () => {
  const evidence = {
    is_synthetic: true,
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
  expect(await screen.findByText(/0\.1235/)).toBeTruthy();
  expect(screen.getByText(/E2 · 缺失/)).toBeTruthy();
  expect(screen.getByText(/合成测试替身结果/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "重试未完成阶段" })).toBeTruthy();
});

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
    expect(await screen.findByText(message)).toBeTruthy();
    expect(screen.getByText(/0\.1235/)).toBeTruthy();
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
  expect(await screen.findByText("运行阶段")).toBeTruthy();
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
