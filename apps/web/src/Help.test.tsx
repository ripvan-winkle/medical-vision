// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { App } from "./App";

beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  vi.stubGlobal("matchMedia", (media: string) => ({
    media,
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const ok = (value: unknown) =>
  Promise.resolve(new Response(JSON.stringify(value)));

it("opens the private guide through the user menu, reads guidance and follows both links without writes or logout", async () => {
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method && options.method !== "GET")
      return Promise.resolve(new Response("{}", { status: 405 }));
    if (path === "/api/auth/me")
      return ok({
        id: "u1",
        username: "researcher",
        role: "user",
        expires_at: "2099-01-01T00:00:00Z",
      });
    if (path === "/api/samples") return ok([]);
    if (path === "/api/samples/sample-1/guide")
      return ok({
        label: "样例 1",
        available: true,
        record: { id: "record-a", run_id: "run-a", status: "succeeded", revision_id: "revision-1" },
      });
    if (path.startsWith("/api/image-records?"))
      return ok({ items: [], next_cursor: null });
    return Promise.resolve(new Response("{}", { status: 404 }));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MemoryRouter>
      <App />
    </MemoryRouter>,
  );
  const menu = await screen.findByRole("button", {
    name: "researcher的用户菜单",
  });
  fireEvent.click(menu);
  fireEvent.click(await screen.findByRole("menuitem", { name: "使用指南" }));
  expect(
    await screen.findByRole("heading", { level: 1, name: "使用指南" }),
  ).toBeTruthy();
  expect(
    screen.getByRole("heading", { level: 2, name: "选择影像与启动研究" }),
  ).toBeTruthy();
  expect(screen.getByText(/选择图片不会运行模型/)).toBeTruthy();
  expect(screen.getByText(/未同步内容在刷新或关闭页面后可能丢失/)).toBeTruthy();
  expect(screen.getByText(/查询原保存结果/)).toBeTruthy();
  expect(screen.getByText(/历史版本只读/)).toBeTruthy();
  expect(screen.getByText(/0.8 不等于 80% 患病概率/)).toBeTruthy();
  expect(screen.getByText(/分数缺失表示没有该值，不等于零/)).toBeTruthy();
  expect(screen.getByText(/不能证明医学正确/)).toBeTruthy();
  expect(screen.getByText(/普通读取失败/)).toBeTruthy();
  expect((await screen.findByRole("link", { name: "定位此样例" })).getAttribute("href")).toBe("/?sample=sample-1");
  expect(screen.getByRole("link", { name: "查看样例结果" }).getAttribute("href")).toBe("/runs/run-a");
  expect(screen.getByRole("link", { name: "查看样例正式版本历史" }).getAttribute("href")).toBe("/runs/run-a/history");
  expect(screen.getByRole("link", { name: "选择样例报告的 Check" }).getAttribute("href")).toBe("/runs/run-a/history/revision-1/report");
  const workbench = screen.getByRole("link", { name: "返回影像工作台" });
  const records = screen.getByRole("link", { name: "查看影像记录" });
  expect(workbench.getAttribute("href")).toBe("/");
  expect(records.getAttribute("href")).toBe("/records");
  workbench.focus();
  expect(document.activeElement).toBe(workbench);
  await userEvent.tab();
  expect(document.activeElement).toBe(records);
  fireEvent.click(records);
  expect(
    await screen.findByRole("heading", { name: "我的影像记录" }),
  ).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "researcher的用户菜单" }));
  fireEvent.click(await screen.findByRole("menuitem", { name: "使用指南" }));
  fireEvent.click(await screen.findByRole("link", { name: "返回影像工作台" }));
  expect(
    await screen.findByRole("heading", { name: "影像工作台" }),
  ).toBeTruthy();
  expect(
    fetchMock.mock.calls.every(
      ([, options]) => !options || !options.method || options.method === "GET",
    ),
  ).toBe(true);
  expect(
    fetchMock.mock.calls.some(([path]) => path === "/api/auth/logout"),
  ).toBe(false);
});

it("does not expose the guide to an unauthenticated direct route", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response("{}", { status: 401 }))),
  );
  render(
    <MemoryRouter initialEntries={["/help"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("登录系统")).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "使用指南" })).toBeNull();
});

it("loads the originating run for the evaluation guide, retries a failure and restores its reading position", async () => {
  let read = 0;
  let failGuide!: (response: Response) => void;
  const guideFailure = new Promise<Response>(resolve => { failGuide = resolve; });
  const run = {
    id: "run-a", record_id: "record-a", status: "succeeded",
    evidence_source: { kind: "sample", label: "样例来源", matches_evidence: true },
    evidence: {
      is_synthetic: false, model_version: "run-model", preprocessing_version: "run-preprocessing",
      items: [{ reference: "E3", label: "积液", score: 0 }],
    },
    sample_learning: {
      source_name: "样例清单", source_entry: "example.png",
      source_labels: [{ name: "Effusion", meaning: "积液", reference: "E3" }],
    },
    stages: [
      { name: "explanation", status: "succeeded", result: { source: "local_rules" } },
      { name: "check", status: "succeeded", result: { version: "test-rule", issues: [] } },
    ],
  };
  vi.stubGlobal("fetch", vi.fn((path: string) => {
    if (path === "/api/auth/me")
      return ok({ id: "u1", username: "researcher", role: "user", expires_at: "2099-01-01T00:00:00Z" });
    if (path === "/api/research-runs/run-a") return ++read === 2 ? guideFailure : ok(run);
    return Promise.resolve(new Response("{}", { status: 404 }));
  }));
  const url = "/runs/run-a?records=q%3Dexample";
  const { container } = render(<MemoryRouter initialEntries={[url]}><App /></MemoryRouter>);
  fireEvent.click(await screen.findByRole("button", { name: "模型来源" }));
  const source = await screen.findByRole("dialog", { name: "模型来源" });
  expect(within(source).getByText("run-model")).toBeTruthy();
  expect(within(source).getByText("run-preprocessing")).toBeTruthy();
  fireEvent.click(within(source).getByRole("button", { name: "关闭" }));

  const content = container.querySelector(".app-content")!;
  content.scrollTop = 240;
  fireEvent.click(screen.getByRole("button", { name: "评价" }));
  const evaluation = await screen.findByRole("dialog", { name: "评价证据" });
  expect(within(evaluation).getByText("输入摘要匹配")).toBeTruthy();
  expect(within(evaluation).getByText("工程核对无规则提示")).toBeTruthy();
  expect(within(evaluation).getByText("医学评价证据缺口")).toBeTruthy();
  fireEvent.click(within(evaluation).getByRole("button", { name: "查看模型与评价指南" }));
  expect(await screen.findByText("正在读取本次研究的评价依据…")).toBeTruthy();
  failGuide(new Response("{}", { status: 503 }));
  fireEvent.click(await screen.findByRole("button", { name: "重试读取评价依据" }));
  const table = await screen.findByRole("table");
  expect(within(table).getAllByText("本图分数缺失。")).toHaveLength(4);
  expect(within(table).getAllByText("本项无可对照原标注。")).toHaveLength(4);
  const row = within(table).getByRole("row", { name: /积液（E3）/ });
  expect(within(row).getByText(/源标注含 Effusion/)).toBeTruthy();
  expect(within(row).getByText(/本图分数 0.0000/)).toBeTruthy();
  expect(within(table).getAllByText("独立医学评价缺口。")).toHaveLength(5);
  const back = screen.getByRole("link", { name: "返回原研究" });
  expect(back.getAttribute("href")).toBe(url);
  fireEvent.click(back);
  expect(await screen.findByRole("dialog", { name: "评价证据" })).toBeTruthy();
  await waitFor(() => expect(content.scrollTop).toBe(240));
});

it("drops the guide's pending evidence and return link when the account changes", async () => {
  let owner = "owner-a";
  let signal: AbortSignal | null | undefined;
  let complete!: (response: Response) => void;
  const evaluation = new Promise<Response>(resolve => { complete = resolve; });
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (path === "/api/auth/me") return ok({
      id: owner, username: owner, role: "user", expires_at: "2099-01-01T00:00:00Z",
    });
    if (path === "/api/research-runs/run-a") {
      signal = options?.signal;
      return evaluation;
    }
    return Promise.resolve(new Response("{}", { status: 404 }));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<MemoryRouter initialEntries={[{
    pathname: "/help", hash: "#model-evaluation",
    state: { researchGuideReturn: { owner, runId: "run-a", search: "", scrollTop: 120 } },
  }]}><App /></MemoryRouter>);
  await screen.findByText("正在读取本次研究的评价依据…");
  owner = "owner-b";
  fireEvent(window, new StorageEvent("storage", { key: "vision-session-invalidated" }));
  await screen.findByRole("button", { name: "owner-b的用户菜单" });
  expect(signal?.aborted).toBe(true);
  complete(Response.json({
    id: "run-a", evidence: { model_version: "late-private-model", items: [] }, stages: [],
  }));
  await waitFor(() => expect(screen.queryByText(/late-private-model/)).toBeNull());
  expect(screen.queryByRole("link", { name: "返回原研究" })).toBeNull();
  expect(fetchMock.mock.calls.filter(([path]) => path === "/api/research-runs/run-a")).toHaveLength(1);
});

it("keeps guide navigation available at a simulated narrow viewport and exposes record-read retry", async () => {
  vi.stubGlobal("innerWidth", 390);
  vi.stubGlobal("matchMedia", (media: string) => ({
    media,
    matches: true,
    addEventListener() {},
    removeEventListener() {},
  }));
  let attempts = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me")
        return ok({
          id: "u1",
          username: "researcher",
          role: "user",
          expires_at: "2099-01-01T00:00:00Z",
        });
      if (path.startsWith("/api/image-records?"))
        return ++attempts === 1
          ? Promise.resolve(new Response("{}", { status: 503 }))
          : ok({ items: [], next_cursor: null });
      return Promise.resolve(new Response("{}", { status: 404 }));
    }),
  );
  render(
    <MemoryRouter initialEntries={["/help"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByRole("heading", { name: "使用指南" })).toBeTruthy();
  const link = screen.getByRole("link", { name: "查看影像记录" });
  link.focus();
  expect(document.activeElement).toBe(link);
  fireEvent.click(link);
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(screen.getByText("操作未完成，请重试。")).toBeTruthy();
  const retry = screen.getByRole("button", { name: "重试当前页" });
  retry.focus();
  expect(document.activeElement).toBe(retry);
  fireEvent.click(retry);
  expect(await screen.findByText("暂无记录，请先选择影像。")).toBeTruthy();
  expect(attempts).toBe(2);
});
