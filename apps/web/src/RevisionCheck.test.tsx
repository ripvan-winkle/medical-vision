// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { useEffect, useState } from "react";
import { DraftMemoryProvider, useDraftMemory } from "./DraftMemory";
import { RevisionCheck } from "./RevisionCheck";

const response = (data: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(data), { status }));
const check = (status: string) => ({
  id: "attempt-1",
  status,
  rule_version: "reference-score-check-v1",
  finished_at: "now",
  result:
    status === "completed"
      ? { issues: [{ reference: "E1", code: "numeric_text_review" }] }
      : null,
});
function Host() {
  const memory = useDraftMemory()!;
  useEffect(() => memory.authorize("owner-a"), [memory.authorize]);
  return (
    <RevisionCheck
      runId="run-a"
      revisionId="revision-a"
      onIdentityFailure={() => memory.suspend()}
    />
  );
}
const mount = () =>
  render(
    <DraftMemoryProvider>
      <Host />
    </DraftMemoryProvider>,
  );
beforeEach(() => {
  sessionStorage.clear();
  vi.stubGlobal("matchMedia", (media: string) => ({
    media,
    matches: false,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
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
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

it("shows local check findings and their limits", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => response({ check: check("completed") })),
  );
  mount();
  expect(await screen.findByText(/工程检查完成 · 1 项待核对/)).toBeTruthy();
  expect(screen.getByText(/工程核对不代表医学正确/)).toBeTruthy();
  expect(screen.getByText(/正文含数字，请人工核对/)).toBeTruthy();
});

it("retries an interrupted check with its expected attempt and shows queued state", async () => {
  let status = "interrupted";
  const fetchMock = vi.fn((_path: string, options?: RequestInit) => {
    if (options?.method === "POST") {
      status = "queued";
      return response({ attempt_id: "attempt-2", status: "queued" }, 202);
    }
    return response({ check: check(status) });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.click(await screen.findByRole("button", { name: "重试工程检查" }));
  await screen.findByText(/等待工程检查/);
  const call = fetchMock.mock.calls.find(
    ([, options]) => options?.method === "POST",
  );
  expect(JSON.parse(String(call?.[1]?.body))).toEqual({
    expected_attempt_id: "attempt-1",
  });
  expect(
    (call?.[1]?.headers as Record<string, string>)["Idempotency-Key"],
  ).toBeTruthy();
});

it("queries an unknown retry before explicitly replaying the original key", async () => {
  let writes = 0;
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (path.includes("/check-operations/"))
      return response({ lookup: "unknown" });
    if (options?.method === "POST") {
      writes++;
      return writes === 1
        ? Promise.reject(new Error("lost"))
        : response({ attempt_id: "attempt-2", status: "queued" }, 202);
    }
    return response({ check: check(writes > 1 ? "queued" : "failed") });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.click(await screen.findByRole("button", { name: "重试工程检查" }));
  await screen.findByText(/检查重试结果未知/);
  expect(
    screen.queryByRole("button", { name: "用原操作重发检查重试" }),
  ).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "查询检查重试结果" }));
  fireEvent.click(
    await screen.findByRole("button", { name: "用原操作重发检查重试" }),
  );
  await screen.findByText(/等待工程检查/);
  const calls = fetchMock.mock.calls.filter(
    ([, options]) => options?.method === "POST",
  );
  expect(calls).toHaveLength(2);
  expect(calls[0][1]?.body).toEqual(calls[1][1]?.body);
  expect(calls[0][1]?.headers).toEqual(calls[1][1]?.headers);
});

it("does not claim a completed check is clean when the result is missing", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => response({ check: { ...check("completed"), result: null } })),
  );
  mount();
  await waitFor(() =>
    expect(screen.getByText(/工程检查结果暂不可用/)).toBeTruthy(),
  );
  expect(screen.queryByText(/未发现已定义冲突/)).toBeNull();
});

it.each(["direct", "lookup"])(
  "after confirmed %s with a 503 read offers a fresh read rather than an unknown retry",
  async (kind) => {
    let writes = 0,
      reads = 0;
    const fetchMock = vi.fn((path: string, options?: RequestInit) => {
      if (path.includes("/check-operations/"))
        return response({
          lookup: "resolved",
          revision_id: "revision-a",
          attempt_id: "attempt-2",
        });
      if (options?.method === "POST") {
        writes++;
        return kind === "lookup"
          ? Promise.reject(new Error("lost"))
          : response({ attempt_id: "attempt-2", status: "queued" }, 202);
      }
      reads++;
      return reads === 1
        ? response({ check: check("failed") })
        : reads === 2
          ? response({}, 503)
          : response({ check: check("queued") });
    });
    vi.stubGlobal("fetch", fetchMock);
    mount();
    fireEvent.click(
      await screen.findByRole("button", { name: "重试工程检查" }),
    );
    if (kind === "lookup") {
      await screen.findByText(/检查重试结果未知/);
      fireEvent.click(screen.getByRole("button", { name: "查询检查重试结果" }));
    }
    fireEvent.click(
      await screen.findByRole("button", { name: "重新读取工程检查" }),
    );
    await screen.findByText(/等待工程检查/);
    expect(
      screen.queryByRole("button", { name: "查询检查重试结果" }),
    ).toBeNull();
    expect(writes).toBe(1);
  },
);

it.each(["切版本", "切账号"])(
  "ignores a late retry response after %s",
  async (action) => {
    let resolveOld!: (value: Response) => void;
    const pending = new Promise<Response>((resolve) => {
      resolveOld = resolve;
    });
    const fetchMock = vi.fn((path: string, options?: RequestInit) => {
      if (options?.method === "POST") return pending;
      return response({
        check: {
          ...check(path.includes("revision-b") ? "completed" : "failed"),
          id: path.includes("revision-b") ? "attempt-b" : "attempt-1",
        },
      });
    });
    function SwitchingHost() {
      const memory = useDraftMemory()!;
      const [revision, setRevision] = useState("revision-a");
      useEffect(() => memory.authorize("owner-a"), [memory.authorize]);
      return (
        <>
          <button onClick={() => setRevision("revision-b")}>切版本</button>
          <button onClick={() => memory.authorize("owner-b")}>切账号</button>
          <RevisionCheck
            runId="run-a"
            revisionId={revision}
            onIdentityFailure={() => memory.suspend()}
          />
        </>
      );
    }
    vi.stubGlobal("fetch", fetchMock);
    render(
      <DraftMemoryProvider>
        <SwitchingHost />
      </DraftMemoryProvider>,
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "重试工程检查" }),
    );
    fireEvent.click(screen.getByRole("button", { name: action }));
    resolveOld(
      new Response(
        JSON.stringify({ attempt_id: "attempt-old", status: "queued" }),
        { status: 202 },
      ),
    );
    await waitFor(() =>
      expect(screen.queryByText("已提交工程检查重试。")).toBeNull(),
    );
    if (action === "切版本")
      expect(await screen.findByText(/工程检查完成 · 1 项待核对/)).toBeTruthy();
  },
);

it("ignores a late 409 JSON body after changing revision", async () => {
  let resolveBody!: (value: unknown) => void;
  const body = new Promise((resolve) => {
    resolveBody = resolve;
  });
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "POST")
      return Promise.resolve({
        status: 409,
        ok: false,
        json: () => body,
      } as Response);
    return response({
      check: check(path.includes("revision-b") ? "completed" : "failed"),
    });
  });
  function SwitchingHost() {
    const memory = useDraftMemory()!;
    const [revision, setRevision] = useState("revision-a");
    useEffect(() => memory.authorize("owner-a"), [memory.authorize]);
    return (
      <>
        <button onClick={() => setRevision("revision-b")}>切版本</button>
        <RevisionCheck
          runId="run-a"
          revisionId={revision}
          onIdentityFailure={() => memory.suspend()}
        />
      </>
    );
  }
  vi.stubGlobal("fetch", fetchMock);
  render(
    <DraftMemoryProvider>
      <SwitchingHost />
    </DraftMemoryProvider>,
  );
  fireEvent.click(await screen.findByRole("button", { name: "重试工程检查" }));
  await waitFor(() =>
    expect(
      fetchMock.mock.calls.some(([, options]) => options?.method === "POST"),
    ).toBe(true),
  );
  fireEvent.click(screen.getByRole("button", { name: "切版本" }));
  resolveBody({ detail: "操作标识与内容不一致" });
  expect(await screen.findByText(/工程检查完成 · 1 项待核对/)).toBeTruthy();
  expect(screen.queryByText(/检查重试结果未知/)).toBeNull();
});

it.each(["切版本", "切账号"])(
  "ignores a late post-confirmation refresh after %s",
  async (action) => {
    let resolveOld!: (value: Response) => void;
    const pending = new Promise<Response>((resolve) => {
      resolveOld = resolve;
    });
    let reads = 0;
    const fetchMock = vi.fn((path: string, options?: RequestInit) => {
      if (options?.method === "POST")
        return response({ attempt_id: "new", status: "queued" }, 202);
      if (path.includes("revision-b"))
        return response({ check: check("completed") });
      reads++;
      return reads === 1
        ? response({ check: check("failed") })
        : reads === 2
          ? pending
          : response({ check: check("completed") });
    });
    function SwitchingHost() {
      const memory = useDraftMemory()!;
      const [revision, setRevision] = useState("revision-a");
      useEffect(() => memory.authorize("owner-a"), [memory.authorize]);
      return (
        <>
          <button onClick={() => setRevision("revision-b")}>切版本</button>
          <button onClick={() => memory.authorize("owner-b")}>切账号</button>
          <RevisionCheck
            runId="run-a"
            revisionId={revision}
            onIdentityFailure={() => memory.suspend()}
          />
        </>
      );
    }
    vi.stubGlobal("fetch", fetchMock);
    render(
      <DraftMemoryProvider>
        <SwitchingHost />
      </DraftMemoryProvider>,
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "重试工程检查" }),
    );
    await waitFor(() => expect(reads).toBe(2));
    fireEvent.click(screen.getByRole("button", { name: action }));
    resolveOld(new Response(JSON.stringify({ check: check("queued") })));
    expect(await screen.findByText(/工程检查完成 · 1 项待核对/)).toBeTruthy();
    expect(screen.queryByText(/等待工程检查/)).toBeNull();
  },
);
