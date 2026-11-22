// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { RunResult } from "./Research";
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
it("presents numeric text issues as a human review warning", async () => {
  const item = { reference: "E1", label: "肺不张", score: 0.123456 };
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            id: "r",
            record_id: "a",
            status: "succeeded",
            evidence: {
              is_synthetic: true,
              model_version: "test",
              preprocessing_version: "test",
              items: [item],
            },
            stages: [
              {
                name: "check",
                status: "succeeded",
                error_code: null,
                result: {
                  issues: [{ code: "numeric_text_review", reference: "E1" }],
                },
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
  await screen.findByRole("button", { name: "查看模型解读 E1" });
  expect(screen.queryByText("0.1235")).toBeNull();
  fireEvent.click(await screen.findByRole("button", { name: "运行核对详情" }));
  expect(await screen.findByText(/解释正文含数字，请人工核对/)).toBeTruthy();
});
it("reuses a retry request identifier after an uncertain response", async () => {
  let first = true;
  const fetchMock = vi.fn((_path: string, options?: RequestInit) => {
    if (options?.method === "POST") {
      if (first) {
        first = false;
        return Promise.reject(new Error("network"));
      }
      return Promise.resolve(new Response(JSON.stringify({ id: "r" })));
    }
    return Promise.resolve(
      new Response(
        JSON.stringify({
          id: "r",
          record_id: "a",
          status: "failed",
          stages: [],
          evidence: null,
        }),
      ),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  const { fireEvent, waitFor } = await import("@testing-library/react");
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
  const button = await screen.findByRole("button", { name: "重试未完成阶段" });
  fireEvent.click(button);
  await screen.findByText("服务暂不可用，请重试。");
  fireEvent.click(button);
  await waitFor(() =>
    expect(
      fetchMock.mock.calls.filter(([, o]) => o?.method === "POST"),
    ).toHaveLength(2),
  );
  const calls = fetchMock.mock.calls.filter(([, o]) => o?.method === "POST");
  const firstHeaders = calls[0][1]?.headers as Record<string, string>;
  const secondHeaders = calls[1][1]?.headers as Record<string, string>;
  expect(firstHeaders["Idempotency-Key"]).toBeTruthy();
  expect(secondHeaders["Idempotency-Key"]).toBe(
    firstHeaders["Idempotency-Key"],
  );
});

it.each([
  ["external", "外部解释"],
  ["test_transport", "模拟传输（未外发）"],
  ["synthetic_stub", "本地测试替身"],
])("identifies explanation provenance %s", async (source, expected) => {
  const item = {
    reference: "E1",
    label: "肺不张",
    score: 0.1,
    text: "测试文本",
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            id: "r",
            record_id: "a",
            status: "succeeded",
            evidence: null,
            stages: [
              {
                name: "explanation",
                status: "succeeded",
                error_code: null,
                result: {
                  source,
                  provider: "test-provider",
                  model: "test-model",
                  prompt_version: "v1",
                  items: [item],
                },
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
  fireEvent.click(await screen.findByRole("button", { name: "模型来源" }));
  expect(
    (await screen.findAllByText(new RegExp(expected.replace(/[（）]/g, "."))))
      .length,
  ).toBeTruthy();
});

it("keeps the retry identifier across a remount after an unknown response", async () => {
  let postCount = 0;
  const fetchMock = vi.fn((_path: string, options?: RequestInit) => {
    if (options?.method === "POST") {
      postCount += 1;
      return postCount === 1
        ? Promise.reject(new Error("lost"))
        : Promise.resolve(new Response(JSON.stringify({ id: "persist" })));
    }
    return Promise.resolve(
      new Response(
        JSON.stringify({
          id: "persist",
          record_id: "a",
          status: "failed",
          stages: [],
          evidence: null,
        }),
      ),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  const { fireEvent, waitFor } = await import("@testing-library/react");
  const component = () => (
    <MemoryRouter initialEntries={["/runs/persist"]}>
      <Routes>
        <Route
          path="/runs/:id"
          element={<RunResult onIdentityFailure={() => {}} />}
        />
      </Routes>
    </MemoryRouter>
  );
  const first = render(component());
  fireEvent.click(
    await screen.findByRole("button", { name: "重试未完成阶段" }),
  );
  await screen.findByText("服务暂不可用，请重试。");
  first.unmount();
  render(component());
  fireEvent.click(
    await screen.findByRole("button", { name: "重试未完成阶段" }),
  );
  await waitFor(() => expect(postCount).toBe(2));
  const calls = fetchMock.mock.calls.filter(
    ([, options]) => options?.method === "POST",
  );
  expect(
    (calls[0][1]?.headers as Record<string, string>)["Idempotency-Key"],
  ).toBe((calls[1][1]?.headers as Record<string, string>)["Idempotency-Key"]);
  sessionStorage.removeItem("vision-retry:persist");
});
