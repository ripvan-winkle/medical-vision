// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { App } from "./App";
import { reportFixture } from "./report/reportFixtures";

const ok = (value: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(value), { status }));
const user = (id: string) => ({
  id,
  username: id,
  role: "user",
  expires_at: "2099-01-01T00:00:00Z",
});
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}
const fixture = () => {
  const input = reportFixture(1, 2);
  input.selection.runId = "run-a";
  input.selection.revisionId = "revision-1";
  return input;
};
function history() {
  const f = fixture();
  return {
    revision: {
      id: "revision-1",
      number: 1,
      saved_at: "2026-01-01T00:00:00Z",
      is_latest: false,
    },
    content: f.revision.content,
    source: f.revision.source,
    check: {
      status: "completed",
      rule_version: "reference-score-check-v1",
      result: { issues: [] },
    },
  };
}
const attempts = {
  items: [
    {
      id: "check-1-1",
      attempt: 1,
      status: "failed",
      createdAt: "2026-01-01T00:00:00Z",
      ruleVersion: "reference-score-check-v1",
    },
    {
      id: "check-1-2",
      attempt: 2,
      status: "completed",
      createdAt: "2026-01-02T00:00:00Z",
      ruleVersion: "reference-score-check-v1",
    },
  ],
};
async function chooseAttempt(select: HTMLElement, attempt: number) {
  fireEvent.mouseDown(select);
  fireEvent.click(await screen.findByRole("option", { name: new RegExp(`^尝试 ${attempt} ·`) }));
}
beforeEach(() => {
  sessionStorage.clear();
  vi.stubGlobal("matchMedia", (media: string) => ({
    media,
    matches: false,
    addEventListener() {},
    removeEventListener() {},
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
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

it("binds the private image to the chosen check and waits for decoding before printing", async () => {
  const imageResponse = deferred<Response>();
  const print = vi.spyOn(window, "print").mockImplementation(() => {});
  const makeUrl = vi.fn(() => "blob:report-image");
  vi.stubGlobal(
    "URL",
    class extends URL {
      static createObjectURL = makeUrl;
      static revokeObjectURL = vi.fn();
    },
  );
  const fetchMock = vi.fn((path: string) => {
    if (path === "/api/auth/me") return ok(user("owner-a"));
    if (path.endsWith("/report/attempts")) return ok(attempts);
    if (path.endsWith("/check-1-2/snapshot")) return ok(fixture());
    if (path.endsWith("/check-1-2/image")) return imageResponse.promise;
    if (path.endsWith("/check-1-2/access"))
      return ok({ authorized: true, userId: "owner-a" });
    return ok({}, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  const button = await screen.findByRole("button", { name: "打印 / 另存 PDF" });
  expect((button as HTMLButtonElement).disabled).toBe(true);
  imageResponse.resolve(
    new Response(new Uint8Array([137, 80, 78, 71]), {
      headers: { "Content-Type": "image/png" },
    }),
  );
  const image = await screen.findByAltText("所选报告的保存影像");
  expect((button as HTMLButtonElement).disabled).toBe(true);
  fireEvent.load(image);
  await waitFor(() =>
    expect((button as HTMLButtonElement).disabled).toBe(false),
  );
  fireEvent.click(button);
  await waitFor(() => expect(print).toHaveBeenCalledTimes(1));
  expect(
    fetchMock.mock.calls.some(([path]) => path.endsWith("/check-1-2/image")),
  ).toBe(true);
});

it("discards a late private image when the session changes", async () => {
  let account = "owner-a";
  const pending = deferred<Response>();
  const makeUrl = vi.fn(() => "blob:late");
  vi.stubGlobal(
    "URL",
    class extends URL {
      static createObjectURL = makeUrl;
      static revokeObjectURL = vi.fn();
    },
  );
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user(account));
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/snapshot")) return ok(fixture());
      if (path.endsWith("/image")) return pending.promise;
      return ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/固定报告 · 人工 v1/);
  account = "owner-b";
  fireEvent.focus(window);
  await screen.findByRole("button", { name: "owner-b的用户菜单" });
  pending.resolve(
    new Response(new Uint8Array([137, 80, 78, 71]), {
      headers: { "Content-Type": "image/png" },
    }),
  );
  await waitFor(() =>
    expect(screen.queryByText(/固定报告 · 人工 v1/)).toBeNull(),
  );
  expect(screen.queryByAltText("所选报告的保存影像")).toBeNull();
  expect(makeUrl).not.toHaveBeenCalled();
});

it("does not show a late image from a previously opened check", async () => {
  const firstImage = deferred<Response>();
  const makeUrl = vi.fn(() => "blob:second");
  vi.stubGlobal(
    "URL",
    class extends URL {
      static createObjectURL = makeUrl;
      static revokeObjectURL = vi.fn();
    },
  );
  const first = reportFixture(1, 1),
    second = fixture();
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/check-1-1/snapshot")) return ok(first);
      if (path.endsWith("/check-1-2/snapshot")) return ok(second);
      if (path.endsWith("/check-1-1/image")) return firstImage.promise;
      if (path.endsWith("/check-1-2/image"))
        return Promise.resolve(
          new Response(new Uint8Array([137, 80, 78, 71]), {
            headers: { "Content-Type": "image/png" },
          }),
        );
      return ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  const select = await screen.findByLabelText("检查尝试");
  await chooseAttempt(select, 1);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/状态：失败/);
  fireEvent.click(screen.getByRole("button", { name: "报告设置" }));
  const checkbox = () => screen.getByRole("checkbox", { name: "总体备注" }) as HTMLInputElement;
  fireEvent.click(checkbox());
  expect(checkbox().checked).toBe(false);
  await chooseAttempt(select, 2);
  fireEvent.click(screen.getByRole("button", { name: "切换报告预览" }));
  await screen.findByText(/状态：已完成/);
  expect(screen.queryByRole("checkbox", { name: "总体备注" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "报告设置" }));
  expect(checkbox().checked).toBe(true);
  const image = await screen.findByAltText("所选报告的保存影像");
  expect(image.getAttribute("src")).toBe("blob:second");
  await act(async () => {
    firstImage.resolve(
      new Response(new Uint8Array([137, 80, 78, 71]), {
        headers: { "Content-Type": "image/png" },
      }),
    );
    await Promise.resolve();
  });
  await waitFor(() => expect(makeUrl).toHaveBeenCalledTimes(1));
  expect(screen.getByAltText("所选报告的保存影像").getAttribute("src")).toBe(
    "blob:second",
  );
});

it("keeps the authorized report printable when its image is missing", async () => {
  const print = vi.spyOn(window, "print").mockImplementation(() => {});
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/snapshot")) return ok(fixture());
      if (path.endsWith("/image")) return ok({}, 410);
      if (path.endsWith("/access"))
        return ok({ authorized: true, userId: "owner-a" });
      return ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/报告影像不可用/);
  expect(screen.getByText(/固定报告 · 人工 v1/)).toBeTruthy();
  const button = screen.getByRole("button", { name: "打印 / 另存 PDF" });
  expect((button as HTMLButtonElement).disabled).toBe(false);
  fireEvent.click(button);
  await waitFor(() => expect(print).toHaveBeenCalledTimes(1));
});

it("shows an unavailable image state when the browser cannot decode it", async () => {
  vi.stubGlobal(
    "URL",
    class extends URL {
      static createObjectURL = vi.fn(() => "blob:corrupt");
      static revokeObjectURL = vi.fn();
    },
  );
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/snapshot")) return ok(fixture());
      if (path.endsWith("/image"))
        return Promise.resolve(
          new Response("bad", { headers: { "Content-Type": "image/png" } }),
        );
      return ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  const image = await screen.findByAltText("所选报告的保存影像");
  fireEvent.error(image);
  expect(await screen.findByText(/报告影像不可用/)).toBeTruthy();
  expect(screen.getByText(/固定报告 · 人工 v1/)).toBeTruthy();
  expect(
    (
      screen.getByRole("button", {
        name: "打印 / 另存 PDF",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(false);
});

it("opens from owned history, requires explicit choice and downloads the frozen preview as JSON", async () => {
  const input = fixture();
  let blob: Blob | undefined;
  const create = vi.fn((value: Blob) => {
    blob = value;
    return "blob:synthetic";
  });
  vi.stubGlobal(
    "URL",
    class extends URL {
      static createObjectURL = create;
      static revokeObjectURL = vi.fn();
    },
  );
  const click = vi
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => {});
  const mock = vi.fn((path: string, options?: RequestInit) => {
    if (path === "/api/auth/me") return ok(user("owner-a"));
    if (path.endsWith("/history/revision-1")) return ok(history());
    if (path.endsWith("/research-runs/run-a/revisions/revision-1"))
      return ok(history());
    if (path.endsWith("/report/attempts")) return ok(attempts);
    if (path.endsWith("/check-1-2/snapshot")) return ok(input);
    if (path.endsWith("/check-1-2/access"))
      return ok({ authorized: true, userId: "owner-a" });
    if (options?.method && options.method !== "GET") return ok({}, 405);
    return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
  });
  vi.stubGlobal("fetch", mock);
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1"]}>
      <App />
    </MemoryRouter>,
  );
  fireEvent.click(
    await screen.findByRole("link", { name: "选择检查并预览报告" }),
  );
  const select = await screen.findByLabelText("检查尝试");
  expect(screen.getByText("请选择检查尝试")).toBeTruthy();
  expect(
    (screen.getByRole("button", { name: "打开报告预览" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
  await chooseAttempt(select, 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  expect(await screen.findByText(/固定报告 · 人工 v1/)).toBeTruthy();
  const modal = screen.getByRole("dialog", { name: "报告预览" });
  expect(within(modal).getByText(/状态：已完成/)).toBeTruthy();
  fireEvent.click(within(modal).getByText("查看 JSON"));
  const previewText = modal.querySelector(
    ".report-json-preview pre",
  )?.textContent;
  expect(previewText).toContain('"attemptId": "check-1-2"');
  await chooseAttempt(select, 1);
  expect(modal.querySelector(".report-json-preview pre")?.textContent).toBe(
    previewText,
  );
  input.check!.status = "interrupted";
  input.revision.content.note = "changed after preview";
  fireEvent.click(screen.getByRole("button", { name: "下载 JSON" }));
  await waitFor(() => expect(create).toHaveBeenCalledTimes(1));
  expect(click).toHaveBeenCalledTimes(1);
  const raw = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(blob!);
  });
  const saved = JSON.parse(raw);
  expect(raw).toBe(previewText);
  expect(saved.check.status).toBe("completed");
  expect(saved.note).toBe("备注1");
  expect(saved.items[1].score.value).toBe(0.123456789012345);
  expect(saved.items[2].score).toEqual({ state: "missing", value: null });
  expect(
    mock.mock.calls.filter(([path]) => path.endsWith("/snapshot")),
  ).toHaveLength(1);
  expect(
    mock.mock.calls.every(([, opts]) => !opts?.method || opts.method === "GET"),
  ).toBe(true);
});

it("retries a failed snapshot while keeping the selected attempt", async () => {
  let calls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/check-1-2/snapshot"))
        return ++calls === 1 ? ok({}, 503) : ok(fixture());
      return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  expect(await screen.findByText(/报告读取失败/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  expect(await screen.findByText(/固定报告 · 人工 v1/)).toBeTruthy();
  expect(calls).toBe(2);
});

it("closes a direct report to its revision and discards a pending preview", async () => {
  const pending = deferred<Response>();
  let snapshotSignal: AbortSignal | null | undefined;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, options?: RequestInit) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/revisions/revision-1")) return ok(history());
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/snapshot")) {
        snapshotSignal = options?.signal;
        return pending.promise;
      }
      return ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  const dialog = await screen.findByRole("dialog", { name: "报告预览" });
  await chooseAttempt(await within(dialog).findByLabelText("检查尝试"), 2);
  fireEvent.click(within(dialog).getByRole("button", { name: "打开报告预览" }));
  expect(snapshotSignal?.aborted).toBe(false);
  fireEvent.click(within(dialog).getByRole("button", { name: "Close" }));
  expect(
    await screen.findByRole("link", { name: "选择检查并预览报告" }),
  ).toBeTruthy();
  expect(snapshotSignal?.aborted).toBe(true);
  await act(async () => pending.resolve(await ok(fixture())));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.queryByText(/固定报告 · 人工 v1/)).toBeNull();
});

it("clears the old account report and ignores a late snapshot after account changes", async () => {
  let account = "owner-a";
  const pending = deferred<Response>();
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user(account));
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/snapshot")) return pending.promise;
      return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  account = "owner-b";
  fireEvent.focus(window);
  await screen.findByRole("button", { name: "owner-b的用户菜单" });
  pending.resolve(new Response(JSON.stringify(fixture())));
  await waitFor(() =>
    expect(screen.queryByText(/固定报告 · 人工 v1/)).toBeNull(),
  );
  expect(screen.queryByRole("button", { name: "下载 JSON" })).toBeNull();
});

it("reports no available attempts without selecting or producing a report", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path === "/api/auth/me" ? ok(user("owner-a")) : ok({ items: [] }),
    ),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText(/没有可用的检查尝试/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "下载 JSON" })).toBeNull();
});

it("prompts to save before opening a report from a run with no formal version", async () => {
  const mock = vi.fn((path: string) => {
    if (path === "/api/auth/me") return ok(user("owner-a"));
    if (path === "/api/research-runs/run-a")
      return ok({
        id: "run-a",
        record_id: "record-a",
        status: "succeeded",
        stages: [],
        evidence: null,
      });
    if (path === "/api/research-runs/run-a/revisions")
      return ok({ items: [], next_cursor: null });
    return ok({}, 404);
  });
  vi.stubGlobal("fetch", mock);
  render(
    <MemoryRouter initialEntries={["/runs/run-a"]}>
      <App />
    </MemoryRouter>,
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "查看报告" }),
  );
  expect(
    await screen.findByText("请先保存正式版本，再打开报告。"),
  ).toBeTruthy();
  expect(screen.queryByRole("dialog", { name: "报告预览" })).toBeNull();
  expect(
    mock.mock.calls.some(([path]) => path.includes("/report/attempts")),
  ).toBe(false);
});

it("retains the fixed report after the print call fails and permits another try", async () => {
  const print = vi
    .spyOn(window, "print")
    .mockImplementationOnce(() => {
      throw new Error("print failed");
    })
    .mockImplementation(() => {});
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/snapshot")) return ok(fixture());
      if (path.endsWith("/access"))
        return ok({ authorized: true, userId: "owner-a" });
      return ok({}, 410);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/报告影像不可用/);
  fireEvent.click(screen.getByRole("button", { name: "打印 / 另存 PDF" }));
  expect(await screen.findByText("无法打开打印对话框，请重试。")).toBeTruthy();
  expect(screen.getByText(/固定报告 · 人工 v1/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "打印 / 另存 PDF" }));
  await waitFor(() => expect(print).toHaveBeenCalledTimes(2));
  expect(screen.getByText(/固定报告 · 人工 v1/)).toBeTruthy();
});

it("keeps the opened report when another attempt is selected and switches only on request", async () => {
  const first = reportFixture(1, 1),
    second = fixture();
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/check-1-1/snapshot")) return ok(first);
      if (path.endsWith("/check-1-2/snapshot")) return ok(second);
      return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  const select = await screen.findByLabelText("检查尝试");
  await chooseAttempt(select, 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/状态：已完成/);
  fireEvent.click(screen.getByRole("button", { name: "报告设置" }));
  await chooseAttempt(select, 1);
  expect(screen.getByText(/状态：已完成/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "切换报告预览" }));
  expect(await screen.findByText(/状态：失败/)).toBeTruthy();
});

it("surfaces an access failure without producing JSON and allows retry", async () => {
  let accessCalls = 0;
  const create = vi.fn(() => "blob:synthetic");
  vi.stubGlobal(
    "URL",
    class extends URL {
      static createObjectURL = create;
      static revokeObjectURL = vi.fn();
    },
  );
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/snapshot")) return ok(fixture());
      if (path.endsWith("/access"))
        return ++accessCalls === 1
          ? ok({}, 503)
          : ok({ authorized: true, userId: "owner-a" });
      return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/固定报告 · 人工 v1/);
  fireEvent.click(screen.getByRole("button", { name: "下载 JSON" }));
  expect(await screen.findByText(/下载未完成/)).toBeTruthy();
  expect(create).not.toHaveBeenCalled();
  expect(screen.getByText(/固定报告 · 人工 v1/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "下载 JSON" }));
  await waitFor(() => expect(create).toHaveBeenCalledTimes(1));
});

it("clears private preview after explicit logout", async () => {
  let loggedIn = true;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, options?: RequestInit) => {
      if (path === "/api/auth/me")
        return loggedIn ? ok(user("owner-a")) : ok({}, 401);
      if (path === "/api/auth/logout" && options?.method === "POST") {
        loggedIn = false;
        return ok({});
      }
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/snapshot")) return ok(fixture());
      return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/固定报告 · 人工 v1/);
  fireEvent.click(screen.getByRole("button", { name: "owner-a的用户菜单" }));
  fireEvent.click(await screen.findByRole("menuitem", { name: "退出" }));
  expect(await screen.findByText("登录系统")).toBeTruthy();
  expect(screen.queryByText(/固定报告 · 人工 v1/)).toBeNull();
});

it("preserves the frozen report across successful same-account revalidation", async () => {
  let snapshots = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/snapshot")) {
        snapshots++;
        return ok(fixture());
      }
      return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/固定报告 · 人工 v1/);
  fireEvent.click(screen.getByRole("button", { name: "报告设置" }));
  await chooseAttempt(screen.getByLabelText("检查尝试"), 1);
  fireEvent.focus(window);
  expect(await screen.findByText(/固定报告 · 人工 v1/)).toBeTruthy();
  expect(screen.getByText("尝试 1 · 失败")).toBeTruthy();
  expect(screen.getByText(/状态：已完成/)).toBeTruthy();
  expect(snapshots).toBe(1);
});

it("keeps the report entry available for an older history with missing source fields", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/research-runs/run-a/revisions/revision-1"))
        return ok({
          revision: {
            id: "revision-1",
            number: 1,
            saved_at: "2026-01-01T00:00:00Z",
            is_latest: false,
          },
          content: {},
          source: {},
          check: null,
        });
      if (path.endsWith("/report/attempts")) return ok({ items: [] });
      return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("历史 Evidence 不可用。")).toBeTruthy();
  fireEvent.click(screen.getByRole("link", { name: "选择检查并预览报告" }));
  expect(await screen.findByText(/没有可用的检查尝试/)).toBeTruthy();
});

it("clears the snapshot if report access is revoked during same-account revalidation", async () => {
  let attemptRequests = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/report/attempts"))
        return ++attemptRequests === 1 ? ok(attempts) : ok({}, 404);
      if (path.endsWith("/snapshot")) return ok(fixture());
      return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/固定报告 · 人工 v1/);
  fireEvent.focus(window);
  expect(await screen.findByText(/访问权限已变化/)).toBeTruthy();
  expect(screen.queryByText(/固定报告 · 人工 v1/)).toBeNull();
  expect(screen.queryByRole("button", { name: "下载 JSON" })).toBeNull();
});

it("constrains report and history content while retaining full selected time and long values", async () => {
  const input = fixture();
  const longAttempt = "attempt-" + "a".repeat(64);
  const inputHash = "b".repeat(64);
  const savedHash = "c".repeat(64);
  const timestamp = "2026-11-16T02:08:05.577297+00:00";
  input.selection.attemptId = longAttempt;
  input.check!.id = longAttempt;
  input.check!.createdAt = timestamp;
  input.revision.source.input_sha256 = inputHash;
  input.revision.source.saved_sha256 = savedHash;
  input.revision.content.note = "长文字" + "d".repeat(120);
  const historyData = {
    ...history(),
    content: input.revision.content,
    source: input.revision.source,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/research-runs/run-a/revisions/revision-1"))
        return ok(historyData);
      if (path.endsWith("/report/attempts"))
        return ok({
          items: [
            {
              id: longAttempt,
              attempt: 2,
              status: "completed",
              createdAt: timestamp,
              ruleVersion: "reference-score-check-v1",
            },
          ],
        });
      if (path.endsWith("/snapshot")) return ok(input);
      return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
    }),
  );
  const { container } = render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1"]}>
      <App />
    </MemoryRouter>,
  );
  await screen.findByText("历史版本 · 人工 v1", { exact: false });
  const historyLayout = container.querySelector(
    ".report-history-layout",
  ) as HTMLElement;
  expect(historyLayout.style.minWidth).toBe("0px");
  expect(historyLayout.style.maxWidth).toBe("100%");
  expect(historyLayout.style.overflowWrap).toBe("anywhere");
  expect(historyLayout.textContent).toContain(input.revision.content.note);
  fireEvent.click(screen.getByRole("link", { name: "选择检查并预览报告" }));
  const select = await screen.findByLabelText("检查尝试");
  const reportLayout = container.querySelector(".report-layout") as HTMLElement;
  expect(reportLayout.style.minWidth).toBe("0px");
  expect(reportLayout.style.maxWidth).toBe("100%");
  expect(reportLayout.style.overflowWrap).toBe("anywhere");
  expect(select.closest(".report-attempt-select")).toBeTruthy();
  await chooseAttempt(select, 2);
  expect(screen.getByText(value => value.includes(timestamp), {selector: "p"})).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/固定报告 · 人工 v1/);
  expect(reportLayout.textContent).toContain(inputHash);
  expect(reportLayout.textContent).toContain(savedHash);
  expect(reportLayout.textContent).toContain(longAttempt);
  expect(reportLayout.textContent).toContain(input.revision.content.note);
  expect(screen.getByRole("button", { name: "下载 JSON" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "报告设置" }));
  expect(screen.getByRole("link", { name: "返回历史版本" })).toBeTruthy();
});

it("keeps the open snapshot and its selection after the print callback returns without saving", async () => {
  const printer = vi.spyOn(window, "print").mockImplementation(() => {
    window.dispatchEvent(new Event("beforeprint"));
    window.dispatchEvent(new Event("afterprint"));
  });
  const mock = vi.fn((path: string, options?: RequestInit) => {
    if (path === "/api/auth/me") return ok(user("owner-a"));
    if (path.endsWith("/revisions/revision-1")) return ok(history());
    if (path.endsWith("/report/attempts")) return ok(attempts);
    if (path.endsWith("/check-1-2/snapshot")) return ok(fixture());
    if (path.endsWith("/check-1-2/access"))
      return ok({ authorized: true, userId: "owner-a" });
    if (options?.method && options.method !== "GET") return ok({}, 405);
    return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
  });
  vi.stubGlobal("fetch", mock);
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  const select = await screen.findByLabelText("检查尝试");
  const dialog = within(screen.getByRole("dialog", { name: "报告预览" }));
  await chooseAttempt(select, 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await dialog.findByText(/状态：已完成/);
  expect(dialog.queryByRole("checkbox", { name: "五项结果" })).toBeNull();
  fireEvent.click(dialog.getByRole("button", { name: "报告设置" }));
  const report = within(dialog.getByLabelText("报告内容"));
  for (const [label, content] of [
    ["五项结果", /模型原分/],
    ["解释", /人工解释：/],
    ["个人意见", /意见：.*原因：/],
  ] as const) {
    const checkbox = dialog.getByRole("checkbox", { name: label });
    expect(report.getAllByText(content).length).toBeGreaterThan(0);
    fireEvent.click(checkbox);
    expect(report.queryAllByText(content)).toHaveLength(0);
    expect(report.getByText(/Check 状态/)).toBeTruthy();
    expect(report.getByText("使用限制")).toBeTruthy();
    fireEvent.click(checkbox);
  }
  const note = dialog.getByRole<HTMLInputElement>("checkbox", { name: "总体备注" });
  fireEvent.click(note);
  expect(note.checked).toBe(false);
  fireEvent.click(dialog.getByRole("button", { name: "查看纸张预览" }));
  expect(dialog.getByLabelText("A4 纸张预览")).toBeTruthy();
  fireEvent.click(dialog.getByRole("button", { name: "返回栏目设置" }));
  expect(note.checked).toBe(false);
  await chooseAttempt(select, 1);
  fireEvent.click(screen.getByRole("button", { name: "打印 / 另存 PDF" }));
  await waitFor(() => expect(printer).toHaveBeenCalledTimes(1));
  expect(
    mock.mock.calls.some(([path]) => path.endsWith("/check-1-2/access")),
  ).toBe(true);
  expect(
    mock.mock.calls.filter(([path]) => path.endsWith("/snapshot")),
  ).toHaveLength(1);
  expect(dialog.getByText(/状态：已完成/)).toBeTruthy();
  expect(note.checked).toBe(false);
  expect(screen.queryByText(/已保存.*PDF/)).toBeNull();
  expect(
    mock.mock.calls.every(
      ([, options]) => !options?.method || options.method === "GET",
    ),
  ).toBe(true);
  fireEvent.click(screen.getByRole("link", { name: "返回历史版本" }));
  expect(await screen.findByRole("heading", { name: "历史版本 · 人工 v1" })).toBeTruthy();
  fireEvent.click(screen.getByRole("link", { name: "选择检查并预览报告" }));
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/状态：已完成/);
  fireEvent.click(screen.getByRole("button", { name: "报告设置" }));
  expect(screen.getByRole<HTMLInputElement>("checkbox", { name: "总体备注" }).checked).toBe(true);
});

it("returns from a selected report through its historical version to the applied record search", async () => {
  const version = {
    id: "revision-1", number: 1, saved_at: "2026-11-01T10:00:00Z", run_id: "run-a", run_number: 1,
  };
  const mock = vi.fn((path: string) => {
    if (path === "/api/auth/me") return ok(user("owner-a"));
    if (path.startsWith("/api/image-records?")) return ok({
      items: [{ id: "record-a", display_name: "同名记录", source_label: "合成样本", source_kind: "upload",
        run_id: "run-b", run_status: "failed", latest_saved_revision: version, updated_at: version.saved_at }],
      counts: { active: 1, archived: 0 }, matched_count: 1, next_cursor: null,
    });
    if (path.endsWith("/revisions/revision-1")) return ok(history());
    if (path.endsWith("/report/attempts")) return ok(attempts);
    if (path.endsWith("/check-1-2/snapshot")) return ok(fixture());
    return ok({}, 404);
  });
  vi.stubGlobal("fetch", mock);
  render(<MemoryRouter initialEntries={["/records?q=%E5%90%8C%E5%90%8D&source=upload"]}><App /></MemoryRouter>);
  fireEvent.click(await screen.findByRole("link", { name: /同名记录 的缩略图/ }));
  fireEvent.click(await screen.findByRole("link", { name: "选择检查并预览报告" }));
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/固定报告 · 人工 v1/);
  fireEvent.click(screen.getByRole("link", { name: "返回历史版本" }));
  const back = await screen.findByRole("button", { name: "返回影像记录" });
  fireEvent.click(back);
  expect((await screen.findByLabelText("名称或记录编号") as HTMLInputElement).value).toBe("同名");
  expect(mock.mock.calls.at(-1)?.[0]).toContain("q=%E5%90%8C%E5%90%8D&source=upload");
});

it("does not print if report access is revoked and clears the preview", async () => {
  const printer = vi.spyOn(window, "print").mockImplementation(() => {});
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me") return ok(user("owner-a"));
      if (path.endsWith("/report/attempts")) return ok(attempts);
      if (path.endsWith("/snapshot")) return ok(fixture());
      if (path.endsWith("/access")) return ok({}, 404);
      return path.endsWith("/image") ? ok({}, 410) : ok({}, 404);
    }),
  );
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}>
      <App />
    </MemoryRouter>,
  );
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 2);
  fireEvent.click(screen.getByRole("button", { name: "打开报告预览" }));
  await screen.findByText(/固定报告 · 人工 v1/);
  const printButton = screen.getByRole("button", {
    name: "打印 / 另存 PDF",
  }) as HTMLButtonElement;
  await waitFor(() => expect(printButton.disabled).toBe(false));
  fireEvent.click(printButton);
  expect(await screen.findByText(/访问权限已变化/)).toBeTruthy();
  expect(printer).not.toHaveBeenCalled();
  expect(screen.queryByRole("button", { name: "打印 / 另存 PDF" })).toBeNull();
});

it.each(["completed", "interrupted"])("preselects only a lone completed Check (%s)", async status => {
  const check = { ...attempts.items[1], status };
  const mock = vi.fn((path: string) => {
    if (path === "/api/auth/me") return ok(user("owner-a"));
    if (path.endsWith("/report/attempts")) return ok({ revisionNumber: 1, items: [check] });
    if (path.endsWith("/check-1-2/snapshot")) return ok(fixture());
    return ok({}, 404);
  });
  vi.stubGlobal("fetch", mock);
  render(<MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}><App /></MemoryRouter>);
  const open = await screen.findByRole<HTMLButtonElement>("button", { name: "打开报告预览" });
  expect(mock.mock.calls.some(([path]) => path.endsWith("/snapshot"))).toBe(false);
  if (status === "interrupted") {
    expect(open.disabled).toBe(true);
    expect(screen.queryByText(/已预选/)).toBeNull();
    return;
  }
  expect(screen.getByText(/已预选人工 v1 · Check 2 · 已完成/)).toBeTruthy();
  expect(open.disabled).toBe(false);
  fireEvent.click(open);
  await screen.findByText(/固定报告 · 人工 v1/);
  expect(mock.mock.calls.some(([path]) => path.endsWith("/check-1-2/snapshot"))).toBe(true);
});

it.each([false, true])("rereads an empty Check list and respects explicit selection (multiple: %s)", async multiple => {
  const completed = attempts.items[1];
  let reads = 0;
  const mock = vi.fn((path: string) => {
    if (path === "/api/auth/me") return ok(user("owner-a"));
    if (path.endsWith("/report/attempts"))
      return ok(++reads === 1 ? { items: [] }
        : { revisionNumber: 1, items: multiple ? attempts.items : [completed] });
    if (path.endsWith("/check-1-2/snapshot")) return ok(fixture());
    return ok({}, 404);
  });
  vi.stubGlobal("fetch", mock);
  render(<MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}><App /></MemoryRouter>);
  await screen.findByText(/此版本没有可用的检查尝试/);
  fireEvent.click(screen.getByRole("button", { name: "重新读取检查" }));
  const open = await screen.findByRole<HTMLButtonElement>("button", { name: "打开报告预览" });
  expect(reads).toBe(2);
  expect(mock.mock.calls.some(([path]) => path.endsWith("/snapshot"))).toBe(false);
  expect(open.disabled).toBe(multiple);
  if (multiple) await chooseAttempt(screen.getByLabelText("检查尝试"), 2);
  else expect(screen.getByText(/已预选人工 v1 · Check 2/)).toBeTruthy();
  fireEvent.click(open);
  await screen.findByText(/固定报告 · 人工 v1/);
  expect(mock.mock.calls.some(([path]) => path.endsWith("/check-1-2/snapshot"))).toBe(true);
});

it("keeps the reviewed item and its source sentence first with other fields available on demand", async () => {
  const input = fixture();
  input.revision.content.items = {
    E4: { text: "核对这条机器原句。", opinion: "存疑", reason: "原标注未列气胸" },
  };
  input.revision.source.explanation = { items: [{ reference: "E4", text: "核对这条机器原句。" }] };
  input.revision.source.result_reading = {
    version: "run-result-reading-v1", focus: ["E4"], common_original_limitation: null,
    items: [{ reference: "E4", text: "是本次最高响应。", show_original: false }],
  };
  vi.stubGlobal("fetch", vi.fn((path: string) => {
    if (path === "/api/auth/me") return ok(user("owner-a"));
    if (path.endsWith("/report/attempts")) return ok({ items: [attempts.items[1]] });
    if (path.endsWith("/check-1-2/snapshot")) return ok(input);
    if (path.endsWith("/check-1-2/image")) return ok({}, 503);
    return ok({}, 404);
  }));
  render(<MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}><App /></MemoryRouter>);
  fireEvent.click(await screen.findByRole("button", { name: "打开报告预览" }));
  await screen.findByText("已复核 1/5");
  const reportContent = await screen.findByLabelText("报告内容");
  expect(reportContent.querySelector(".report-review-passage")?.textContent)
    .toContain("对应机器原句：核对这条机器原句。");
  expect(screen.getByText(/本人理由：原标注未列气胸/)).toBeTruthy();
  expect(screen.queryByRole("combobox", { name: "检查尝试" })).toBeNull();
  expect(screen.queryByRole("checkbox", { name: "五项结果" })).toBeNull();
  expect(screen.getByRole("button", { name: "报告设置" }).getAttribute("aria-expanded")).toBe("false");
  const others = screen.getByRole("button", { name: "其他项目（4）" });
  expect(others.getAttribute("aria-expanded")).toBe("false");
  fireEvent.click(others);
  expect(others.getAttribute("aria-expanded")).toBe("true");
  fireEvent.click(screen.getByRole("button", { name: "查看纸张预览" }));
  const collapsed = screen.getByLabelText("A4 纸张预览").querySelectorAll(".report-detail-collapsed");
  expect(Array.from(collapsed).filter(detail => !detail.closest("#report-settings"))).toHaveLength(0);
});

it("does not replace a manually chosen Check with a different lone completed Check after rereading", async () => {
  let reads = 0;
  const mock = vi.fn((path: string) => {
    if (path === "/api/auth/me") return ok(user("owner-a"));
    if (path.endsWith("/report/attempts")) return ok(++reads === 1 ? attempts : { items: [attempts.items[1]] });
    return ok({}, 404);
  });
  vi.stubGlobal("fetch", mock);
  render(<MemoryRouter initialEntries={["/runs/run-a/history/revision-1/report"]}><App /></MemoryRouter>);
  await chooseAttempt(await screen.findByLabelText("检查尝试"), 1);
  fireEvent.click(screen.getByRole("button", { name: "重新读取检查" }));
  await screen.findByText("之前选择的检查已不可用，请重新选择。");
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "打开报告预览" }).disabled).toBe(true);
  expect(mock.mock.calls.some(([path]) => path.endsWith("/snapshot"))).toBe(false);
});
