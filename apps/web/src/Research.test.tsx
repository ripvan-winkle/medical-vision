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
