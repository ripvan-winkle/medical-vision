// @vitest-environment jsdom
import { openLungReviewEditor } from "./reviewTestActions";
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
import { useEffect } from "react";
import { ConfigProvider } from "antd";
import { createMemoryRouter, MemoryRouter, Route, RouterProvider, Routes, useNavigate } from "react-router";
import { HistoryNavigationGuard } from "./HistoryNavigationGuard";
import {
  DraftMemoryProvider,
  useDraftMemory,
  type DraftContent,
} from "./DraftMemory";
import { ConnectedReview } from "./ConnectedReview";
import { RevisionHistory } from "./RevisionHistory";
import { RouteButton } from "./RouteButton";
import { Report } from "./Report";

const originals = ["肺不张", "心影增大", "积液", "气胸", "肿块"].map(
  (label, i) => ({
    reference: `E${i + 1}`,
    label,
    score: 0.1,
    text: `机器原稿${i}`,
  }),
);
const base = "a".repeat(64);
const workspacePath = "/runs/run-a";
const versionPath = `${workspacePath}/history/v1`;
const reportPath = `${versionPath}/report`;
const blank = (): DraftContent => ({
  items: Object.fromEntries(
    originals.map((x) => [
      x.reference,
      { text: null, opinion: "未复核", reason: "" },
    ]),
  ),
  note: "",
});
const reply = (value: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(value), { status }));
function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}
function Editor() {
  const memory = useDraftMemory()!;
  useEffect(() => memory.authorize("owner-a"), [memory.authorize]);
  return (
    <>
      <RouteButton to="/records">离开工作区</RouteButton>
      <RouteButton to={reportPath} state={{ reportFrom: workspacePath }}>
        打开固定报告
      </RouteButton>
      <ConnectedReview
        runId="run-a"
        originals={originals}
        onLocate={() => {}}
        onIdentityFailure={() => memory.suspend()}
        onRefreshOriginal={() => {}}
      />
    </>
  );
}
function mountReportEditor(entry = workspacePath) {
  return render(
    <ConfigProvider theme={{ token: { motion: false } }}>
      <MemoryRouter initialEntries={[entry]}>
        <DraftMemoryProvider>
          <Routes>
            <Route path={workspacePath} element={<Editor />} />
            <Route path="/records" element={<>
              <p>记录页已打开</p>
              <RouteButton to={`${workspacePath}/history`}>读回版本列表</RouteButton>
              <RouteButton to={reportPath}>读回固定报告</RouteButton>
            </>} />
            <Route path="/runs/:id/history" element={<RevisionHistory onIdentityFailure={() => {}} />} />
            <Route
              path="/runs/:id/history/:revisionId"
              element={<p>已返回历史版本</p>}
            />
            <Route
              path="/runs/:id/history/:revisionId/report"
              element={<Report onIdentityFailure={() => {}} />}
            />
          </Routes>
        </DraftMemoryProvider>
      </MemoryRouter>
    </ConfigProvider>,
  );
}
function mountEditor() {
  return render(
    <MemoryRouter>
      <DraftMemoryProvider>
        <Routes>
          <Route path="/" element={<Editor />} />
          <Route path="/runs/run-a/history" element={<p>历史已打开</p>} />
          <Route path="/records" element={<p>记录页已打开</p>} />
        </Routes>
      </DraftMemoryProvider>
    </MemoryRouter>,
  );
}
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

it.each([
  { choice: "保存后查看历史", saves: 1 },
  { choice: "放弃草稿并查看历史", saves: 0 },
  { choice: "取消", saves: 0 },
])(
  "keeps the report source workspace when the draft choice is $choice",
  async ({ choice, saves }) => {
    const mock = vi.fn((path: string, options?: RequestInit) => {
      if (path.endsWith("/report/attempts")) return reply({ items: [] });
      if (path.endsWith("/revisions") && options?.method === "POST")
        return reply(
          {
            outcome: "created",
            revision: { id: "v2", number: 2, saved_at: "now" },
            initial_check: { status: "queued" },
          },
          201,
        );
      if (path.endsWith("/revision-head"))
        return reply({ latest: null, content: null, source_digest: base });
      if (path.endsWith("/draft")) return reply({ base, draft: null });
      return reply({
        stages: [{ name: "explanation", result: { items: originals } }],
      });
    });
    vi.stubGlobal("fetch", mock);
    mountReportEditor();
    const input = (await openLungReviewEditor()) as HTMLTextAreaElement;
    fireEvent.change(input, { target: { value: "本轮草稿" } });
    fireEvent.click(screen.getByRole("link", { name: "打开固定报告" }));
    expect(
      screen.getByRole("dialog", { name: "切换历史前处理草稿" }),
    ).toBeTruthy();
    if (saves)
      await waitFor(() =>
        expect(
          (
            screen.getByRole("button", {
              name: "保存版本",
            }) as HTMLButtonElement
          ).disabled,
        ).toBe(false),
      );
    fireEvent.click(
      screen.getByRole("button", {
        name: choice === "取消" ? /取\s*消/ : choice,
      }),
    );
    if (choice.startsWith("放弃"))
      fireEvent.click(screen.getByRole("button", { name: "确认放弃并继续" }));
    if (choice === "取消") {
      expect(input.value).toBe("本轮草稿");
      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    } else {
      await screen.findByRole("dialog", { name: "报告预览" });
      fireEvent.click(screen.getByRole("button", { name: "Close" }));
    }
    expect(
      await screen.findByRole("link", { name: "打开固定报告" }),
    ).toBeTruthy();
    expect(screen.queryByText("已返回历史版本")).toBeNull();
    expect(
      mock.mock.calls.filter(([, options]) => options?.method === "POST"),
    ).toHaveLength(saves);
  },
);

it("falls back to the selected version when a report is reached directly", async () => {
  mountReportEditor(reportPath);
  await screen.findByRole("dialog", { name: "报告预览" });
  fireEvent.click(screen.getByRole("button", { name: "Close" }));
  expect(await screen.findByText("已返回历史版本")).toBeTruthy();
  expect(screen.queryByRole("link", { name: "打开固定报告" })).toBeNull();
});

it("offers cancel and opens history only after the frozen draft is saved", async () => {
  const mock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "POST")
      return reply(
        {
          outcome: "created",
          revision: { id: "v1", number: 1, saved_at: "now" },
          initial_check: { status: "queued" },
        },
        201,
      );
    if (path.endsWith("/revision-head"))
      return reply({ latest: null, content: null, source_digest: base });
    if (path.endsWith("/draft")) return reply({ base, draft: null });
    return reply({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", mock);
  mountEditor();
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "待保存" },
  });
  fireEvent.click(screen.getByRole("button", { name: "查看正式版本历史" }));
  expect(
    screen.getByRole("dialog", { name: "切换历史前处理草稿" }),
  ).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /取\s*消/ }));
  expect(
    (await openLungReviewEditor() as HTMLTextAreaElement).value,
  ).toBe("待保存");
  fireEvent.click(screen.getByRole("button", { name: "查看正式版本历史" }));
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "保存后查看历史" }));
  expect(await screen.findByText("历史已打开")).toBeTruthy();
});

it("keeps synchronized draft when discard CAS reports another tab changed it", async () => {
  const old = blank();
  old.items.E1.text = "旧草稿";
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, options?: RequestInit) => {
      if (path.endsWith("/draft/discard") && options?.method === "POST")
        return reply({ detail: "草稿已变化" }, 409);
      if (path.endsWith("/revision-head"))
        return reply({ latest: null, content: null, source_digest: base });
      if (path.endsWith("/draft"))
        return reply({
          base,
          draft: {
            base_token: base,
            base_revision_id: null,
            revision: 7,
            content: old,
          },
        });
      return reply({
        stages: [{ name: "explanation", result: { items: originals } }],
      });
    }),
  );
  mountEditor();
  expect(
    ((await openLungReviewEditor()) as HTMLTextAreaElement)
      .value,
  ).toBe("旧草稿");
  fireEvent.click(screen.getByRole("button", { name: "查看正式版本历史" }));
  fireEvent.click(await screen.findByRole("button", { name: "放弃草稿并查看历史" }));
  fireEvent.click(screen.getByRole("button", { name: "确认放弃并继续" }));
  await screen.findByText(/无法确认放弃草稿/);
  expect(screen.queryByText("历史已打开")).toBeNull();
  expect(
    (await openLungReviewEditor() as HTMLTextAreaElement).value,
  ).toBe("旧草稿");
});

it("keeps later local input when synchronized discard completes late", async () => {
  const old = blank();
  old.items.E1.text = "旧草稿";
  const pending = deferred<Response>();
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, options?: RequestInit) => {
      if (path.endsWith("/draft/discard") && options?.method === "POST")
        return pending.promise;
      if (path.endsWith("/revision-head"))
        return reply({ latest: null, content: null, source_digest: base });
      if (path.endsWith("/draft"))
        return reply({
          base,
          draft: {
            base_token: base,
            base_revision_id: null,
            revision: 7,
            content: old,
          },
        });
      return reply({
        stages: [{ name: "explanation", result: { items: originals } }],
      });
    }),
  );
  mountEditor();
  await openLungReviewEditor();
  fireEvent.click(screen.getByRole("button", { name: "查看正式版本历史" }));
  fireEvent.click(await screen.findByRole("button", { name: "放弃草稿并查看历史" }));
  fireEvent.click(screen.getByRole("button", { name: "确认放弃并继续" }));
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "后续输入" },
  });
  pending.resolve(new Response(JSON.stringify({ outcome: "discarded" })));
  await screen.findByText(/放弃期间草稿有新变化/);
  expect(
    (await openLungReviewEditor() as HTMLTextAreaElement).value,
  ).toBe("后续输入");
  expect(screen.queryByText("历史已打开")).toBeNull();
});

it("shows a version snapshot read only with the original evidence", async () => {
  const content = blank();
  for (const x of originals)
    content.items[x.reference].text = `历史正文${x.reference}`;
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      reply({
        revision: {
          id: "v1",
          number: 1,
          saved_at: "2026-01-01T00:00:00Z",
          is_latest: false,
        },
        content,
        source: {
          source_label: "合成图",
          source_kind: "upload",
          view_evidence: "未知",
          model_version: "model",
          preprocessing_version: "prep",
          evidence: originals.map(({ reference, label, score }) => ({
            reference,
            label,
            score,
          })),
          explanation: { items: originals },
        },
        check: {
          status: "completed",
          rule_version: "test",
          finished_at: "now",
          result: { issues: [] },
        },
      }),
    ),
  );
  function HistoryHost() {
    const memory = useDraftMemory()!;
    useEffect(() => memory.authorize("owner-a"), [memory.authorize]);
    return <RevisionHistory onIdentityFailure={() => memory.suspend()} />;
  }
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/v1"]}>
      <DraftMemoryProvider>
        <Routes>
          <Route
            path="/runs/:id/history/:revisionId"
            element={<HistoryHost />}
          />
        </Routes>
      </DraftMemoryProvider>
    </MemoryRouter>,
  );
  expect(await screen.findByText(/历史版本 · 人工 v1/)).toBeTruthy();
  expect(screen.getByText("人工解释：历史正文E1")).toBeTruthy();
  expect(screen.getByText("历史正文E1", { selector: "ins" })).toBeTruthy();
  expect(screen.getByText("机器原稿：机器原稿0")).toBeTruthy();
  expect(screen.getByText("机器原稿0", { selector: "del" })).toBeTruthy();
  expect(screen.getByText(/模型分数未经校准/)).toBeTruthy();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(
    screen.queryByRole("button", { name: /重试工程检查|保存版本/ }),
  ).toBeNull();
});

it("ignores a late old revision response after selection changes", async () => {
  const pending = deferred<Response>();
  const content = blank();
  for (const x of originals) content.items[x.reference].text = "第二版";
  const snapshot = {
    revision: {
      id: "v2",
      number: 2,
      saved_at: "2026-01-01T00:00:00Z",
      is_latest: true,
    },
    content,
    source: {
      source_label: "合成",
      source_kind: "upload",
      view_evidence: "未知",
      model_version: "m",
      preprocessing_version: "p",
      evidence: originals,
      explanation: { items: originals },
    },
    check: null,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path.endsWith("/v1") ? pending.promise : reply(snapshot),
    ),
  );
  function Host() {
    const memory = useDraftMemory()!;
    const nav = useNavigate();
    useEffect(() => memory.authorize("owner-a"), [memory.authorize]);
    return (
      <>
        <button onClick={() => nav("/runs/run-a/history/v2")}>选第二版</button>
        <RevisionHistory onIdentityFailure={() => memory.suspend()} />
      </>
    );
  }
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history/v1"]}>
      <DraftMemoryProvider>
        <Routes>
          <Route path="/runs/:id/history/:revisionId" element={<Host />} />
        </Routes>
      </DraftMemoryProvider>
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByRole("button", { name: "选第二版" }));
  expect(await screen.findByText(/历史版本 · 人工 v2/)).toBeTruthy();
  pending.resolve(
    new Response(
      JSON.stringify({
        ...snapshot,
        revision: { ...snapshot.revision, number: 1, id: "v1" },
      }),
    ),
  );
  await waitFor(() =>
    expect(screen.queryByText(/历史版本 · 人工 v1/)).toBeNull(),
  );
});

it("blocks direct history navigation while the current in-memory draft is dirty", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path.endsWith("/revision-head")
        ? reply({ latest: null, content: null, source_digest: base })
        : path.endsWith("/draft")
          ? reply({ base, draft: null })
          : reply({
              stages: [{ name: "explanation", result: { items: originals } }],
            }),
    ),
  );
  function EditorWithDirectLink() {
    const nav = useNavigate();
    return (
      <>
        <button onClick={() => nav("/runs/run-a/history")}>直接切换</button>
        <Editor />
      </>
    );
  }
  function HistoryHost() {
    const memory = useDraftMemory()!;
    return <RevisionHistory onIdentityFailure={() => memory.suspend()} />;
  }
  render(
    <MemoryRouter>
      <DraftMemoryProvider>
        <Routes>
          <Route path="/" element={<EditorWithDirectLink />} />
          <Route path="/runs/:id/history" element={<HistoryHost />} />
        </Routes>
      </DraftMemoryProvider>
    </MemoryRouter>,
  );
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "尚未保存" },
  });
  fireEvent.click(screen.getByRole("button", { name: "直接切换" }));
  expect(await screen.findByText(/当前草稿或保存操作尚未处理/)).toBeTruthy();
});

it("does not navigate when input changes and returns to its old value during a save", async () => {
  const pending = deferred<Response>();
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, options?: RequestInit) => {
      if (path.endsWith("/revisions") && options?.method === "POST")
        return pending.promise;
      if (path.endsWith("/revision-head"))
        return reply({ latest: null, content: null, source_digest: base });
      if (path.endsWith("/draft")) return reply({ base, draft: null });
      return reply({
        stages: [{ name: "explanation", result: { items: originals } }],
      });
    }),
  );
  mountEditor();
  const input = await openLungReviewEditor();
  fireEvent.change(input, { target: { value: "原输入" } });
  fireEvent.click(screen.getByRole("button", { name: "查看正式版本历史" }));
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "保存后查看历史" }));
  fireEvent.change(input, { target: { value: "后续输入" } });
  fireEvent.change(input, { target: { value: "原输入" } });
  pending.resolve(
    new Response(
      JSON.stringify({
        outcome: "created",
        revision: { id: "v1", number: 1, saved_at: "now" },
        initial_check: { status: "queued" },
      }),
      { status: 201 },
    ),
  );
  expect(await screen.findByText(/保存后草稿又有变化/)).toBeTruthy();
  expect(screen.queryByText("历史已打开")).toBeNull();
  expect((input as HTMLTextAreaElement).value).toBe("原输入");
});

it.each(["history", "report"])(
  "keeps the editor and operation marker on an unknown save receipt before opening %s",
  async (destination) => {
    vi.stubGlobal(
      "fetch",
      vi.fn((path: string, options?: RequestInit) => {
        if (path.endsWith("/revisions") && options?.method === "POST")
          return reply({}, 503);
        if (path.endsWith("/revision-head"))
          return reply({ latest: null, content: null, source_digest: base });
        if (path.endsWith("/draft")) return reply({ base, draft: null });
        return reply({
          stages: [{ name: "explanation", result: { items: originals } }],
        });
      }),
    );
    if (destination === "report") mountReportEditor();
    else mountEditor();
    fireEvent.change(await openLungReviewEditor(), {
      target: { value: "待确认" },
    });
    if (destination === "report")
      fireEvent.click(screen.getByRole("link", { name: "打开固定报告" }));
    else
      fireEvent.click(screen.getByRole("button", { name: "查看正式版本历史" }));
    await waitFor(() =>
      expect(
        (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
          .disabled,
      ).toBe(false),
    );
    fireEvent.click(screen.getByRole("button", { name: "保存后查看历史" }));
    const dialog = within(screen.getByRole("dialog", { name: "切换历史前处理草稿" }));
    expect(await dialog.findByText(/保存结果未知/)).toBeTruthy();
    expect(dialog.getByRole("button", { name: "查询原保存结果" })).toBeTruthy();
    expect(sessionStorage.getItem("vision-save-pending:run-a")).toBeTruthy();
    expect(screen.queryByText("历史已打开")).toBeNull();
    expect(screen.queryByRole("dialog", { name: "报告预览" })).toBeNull();
    expect(
      (await openLungReviewEditor() as HTMLTextAreaElement).value,
    ).toBe("待确认");
  },
);

it("ignores a late history response after switching accounts", async () => {
  const pending = deferred<Response>();
  let calls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      ++calls === 1 ? pending.promise : reply({ items: [], next_cursor: null }),
    ),
  );
  function Host() {
    const memory = useDraftMemory()!;
    useEffect(() => memory.authorize("owner-a"), [memory.authorize]);
    return (
      <>
        <button onClick={() => memory.authorize("owner-b")}>换账号</button>
        <RevisionHistory onIdentityFailure={() => memory.suspend()} />
      </>
    );
  }
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history"]}>
      <DraftMemoryProvider>
        <Routes>
          <Route path="/runs/:id/history" element={<Host />} />
        </Routes>
      </DraftMemoryProvider>
    </MemoryRouter>,
  );
  await waitFor(() => expect(calls).toBe(1));
  fireEvent.click(screen.getByRole("button", { name: "换账号" }));
  expect(await screen.findByText("尚无已保存版本。")).toBeTruthy();
  pending.resolve(
    new Response(
      JSON.stringify({
        items: [{ id: "old", number: 99, saved_at: "2026-01-01T00:00:00Z" }],
        next_cursor: null,
      }),
    ),
  );
  await waitFor(() => expect(screen.queryByText("人工 v99")).toBeNull());
});

it("offers the first page when a history cursor expires", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path.includes("cursor=expired")
        ? reply({}, 400)
        : reply({
            items: [{ id: "v", number: 21, saved_at: "2026-01-01T00:00:00Z" }],
            next_cursor: "expired",
          }),
    ),
  );
  function Host() {
    const memory = useDraftMemory()!;
    useEffect(() => memory.authorize("owner-a"), [memory.authorize]);
    return <RevisionHistory onIdentityFailure={() => memory.suspend()} />;
  }
  render(
    <MemoryRouter initialEntries={["/runs/run-a/history"]}>
      <DraftMemoryProvider>
        <Routes>
          <Route path="/runs/:id/history" element={<Host />} />
        </Routes>
      </DraftMemoryProvider>
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByRole("button", { name: "下一页" }));
  expect(await screen.findByText(/分页已失效/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "刷新第一页" }));
  expect(await screen.findByText("人工 v21")).toBeTruthy();
});

it("guards an ordinary page link and preserves the input on cancel", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path.endsWith("/revision-head")
        ? reply({ latest: null, content: null, source_digest: base })
        : path.endsWith("/draft")
          ? reply({ base, draft: null })
          : reply({
              stages: [{ name: "explanation", result: { items: originals } }],
            }),
    ),
  );
  mountEditor();
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "待保留" },
  });
  fireEvent.click(screen.getByRole("link", { name: "离开工作区" }));
  expect(screen.getByRole("dialog", { name: "离开前处理草稿" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /取\s*消/ }));
  expect(
    (await openLungReviewEditor() as HTMLTextAreaElement).value,
  ).toBe("待保留");
  expect(screen.queryByText("记录页已打开")).toBeNull();
  fireEvent.click(screen.getByRole("link", { name: "离开工作区" }));
  fireEvent.click(screen.getByRole("button", { name: "放弃草稿并继续" }));
  expect(screen.getByRole("dialog", { name: "确认放弃本次草稿" })).toBeTruthy();
  expect(screen.queryByText("记录页已打开")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "确认放弃并继续" }));
  expect(await screen.findByText("记录页已打开")).toBeTruthy();
});

it.each(["link", "browser back"] as const)(
  "leaves through %s after a successful draft sync without an additional edit",
  async navigation => {
    const mock = vi.fn((path: string, options?: RequestInit) => {
      if (path.endsWith("/draft") && options?.method === "PUT")
        return reply({ outcome: "applied", revision: 1 });
      if (path.endsWith("/draft")) return reply({ base, draft: null });
      if (path.endsWith("/revision-head")) return reply({ latest: null, source_digest: base });
      return reply({ stages: [{ name: "explanation", result: { items: originals } }] });
    });
    vi.stubGlobal("fetch", mock);
    const router = createMemoryRouter([{
      path: "*",
      element: <DraftMemoryProvider>
        <HistoryNavigationGuard />
        <Routes>
          <Route path={workspacePath} element={<Editor />} />
          <Route path="/records" element={<p>记录页已打开</p>} />
        </Routes>
      </DraftMemoryProvider>,
    }], { initialEntries: ["/records", workspacePath], initialIndex: 1 });
    render(<RouterProvider router={router} />);
    fireEvent.change(await openLungReviewEditor(), { target: { value: "已暂存的修改" } });
    fireEvent.click(screen.getByRole("button", { name: "暂存草稿" }));
    await screen.findByText("草稿已同步。");
    if (navigation === "link") fireEvent.click(screen.getByRole("link", { name: "离开工作区" }));
    else await act(async () => { await router.navigate(-1); });
    expect(screen.queryByRole("dialog", { name: "离开前处理草稿" })).toBeNull();
    expect(await screen.findByText("记录页已打开")).toBeTruthy();
    expect(mock.mock.calls.filter(([, options]) => options?.method)).toHaveLength(1);
  },
);

it.each(["direct", "return from report"] as const)(
  "leaves after saving a synced draft as v1: %s",
  async path => {
    const revision = { id: "v1", number: 1, saved_at: "now" };
    let saved: DraftContent | null = null;
    let draft: { base_token: string; base_revision_id: null; revision: number; content: DraftContent } | null = null;
    const mock = vi.fn((url: string, options?: RequestInit) => {
      if (url.endsWith("/report/attempts")) return reply({ items: [] });
      if (url.endsWith("/draft") && options?.method === "PUT") {
        const { items, note } = JSON.parse(String(options.body));
        draft = { base_token: base, base_revision_id: null, revision: 1, content: { items, note } };
        return reply({ outcome: "applied", revision: 1 });
      }
      if (url.endsWith("/revisions") && options?.method === "POST") {
        const { items, note, covered_draft_revision } = JSON.parse(String(options.body));
        expect(covered_draft_revision).toBe(1);
        saved = { items, note };
        return reply({ outcome: "created", revision }, 201);
      }
      if (url.endsWith("/revision-head"))
        return reply({ latest: saved && revision, content: saved, source_digest: base });
      if (url.includes("/revisions?cursor=")) return reply({ items: [revision], next_cursor: null });
      if (url.includes("/draft"))
        return reply({ base, draft, ...(saved ? {
          saved_draft: { id: revision.id, content: saved },
          covered_revision_id: revision.id,
          formal_head_id: revision.id,
        } : {}) });
      return reply({ stages: [{ name: "explanation", result: { items: originals } }] });
    });
    vi.stubGlobal("fetch", mock);
    mountReportEditor();
    fireEvent.change(await openLungReviewEditor(), { target: { value: "已定稿的 v1" } });
    fireEvent.click(screen.getByRole("button", { name: "暂存草稿" }));
    await screen.findByText("草稿已同步。");
    fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
    await screen.findByText("人工 v1 已保存。");
    if (path === "return from report") {
      fireEvent.click(screen.getByRole("link", { name: "打开固定报告" }));
      await screen.findByRole("dialog", { name: "报告预览" });
      fireEvent.click(screen.getByRole("button", { name: "Close" }));
      expect((await openLungReviewEditor() as HTMLTextAreaElement).value).toBe("已定稿的 v1");
    }
    fireEvent.click(screen.getByRole("link", { name: "离开工作区" }));
    expect(screen.queryByRole("dialog", { name: "离开前处理草稿" })).toBeNull();
    expect(await screen.findByText("记录页已打开")).toBeTruthy();
    if (path === "return from report") {
      fireEvent.click(screen.getByRole("link", { name: "读回固定报告" }));
      expect(await screen.findByRole("link", { name: "返回历史版本" })).toBeTruthy();
    } else {
      fireEvent.click(screen.getByRole("link", { name: "读回版本列表" }));
      expect(await screen.findByRole("link", { name: "返回最新继续复核" })).toBeTruthy();
    }
    expect(mock.mock.calls.filter(([, options]) => options?.method)).toHaveLength(2);
  },
);

it.each(["edit after sync", "rejected draft", "rejected formal save"] as const)(
  "keeps the leave prompt with %s",
  async scenario => {
    vi.stubGlobal("fetch", vi.fn((path: string, options?: RequestInit) => {
      if (path.endsWith("/draft") && options?.method === "PUT") {
        return scenario === "rejected draft" ? reply({}, 422) : reply({ outcome: "applied", revision: 1 });
      }
      if (path.endsWith("/revisions") && options?.method === "POST") return reply({}, 403);
      if (path.endsWith("/draft")) return reply({ base, draft: null });
      if (path.endsWith("/revision-head")) return reply({ latest: null, source_digest: base });
      return reply({ stages: [{ name: "explanation", result: { items: originals } }] });
    }));
    mountEditor();
    const input = await openLungReviewEditor() as HTMLTextAreaElement;
    fireEvent.change(input, { target: { value: "仍需保护的复核" } });
    fireEvent.click(screen.getByRole("button", { name: "暂存草稿" }));
    if (scenario === "rejected draft") {
      await screen.findByText(/同步请求被拒绝/);
    } else {
      await screen.findByText("草稿已同步。");
      if (scenario === "edit after sync") {
        fireEvent.change(input, { target: { value: "暂存后的新编辑" } });
      } else {
        fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
        await screen.findByText(/拒绝了保存请求/);
      }
    }
    fireEvent.click(screen.getByRole("link", { name: "离开工作区" }));
    const prompt = screen.getByRole("dialog", { name: "离开前处理草稿" });
    if (scenario === "rejected formal save")
      expect(within(prompt).getByText(/拒绝了保存请求/)).toBeTruthy();
    expect(screen.queryByText("记录页已打开")).toBeNull();
    expect(input.value).toBe(scenario === "edit after sync" ? "暂存后的新编辑" : "仍需保护的复核");
  },
);

it.each([201, 403, 409, 500])(
  "ordinary page navigation after save returns %s",
  async (saveStatus) => {
    const mock = vi.fn((path: string, options?: RequestInit) => {
      if (options?.method === "POST")
        return saveStatus === 201
          ? reply(
              {
                outcome: "created",
                revision: { id: "v1", number: 1, saved_at: "now" },
                initial_check: { status: "queued" },
              },
              201,
            )
          : reply(
              {
                code: saveStatus === 409 ? "stale_base" : "error",
                detail: "save rejected",
              },
              saveStatus,
            );
      if (path.endsWith("/revision-head"))
        return reply({ latest: null, content: null, source_digest: base });
      if (path.endsWith("/draft")) return reply({ base, draft: null });
      return reply({
        stages: [{ name: "explanation", result: { items: originals } }],
      });
    });
    vi.stubGlobal("fetch", mock);
    mountEditor();
    fireEvent.change(await openLungReviewEditor(), {
      target: { value: "待保存" },
    });
    fireEvent.click(screen.getByRole("link", { name: "离开工作区" }));
    await waitFor(() =>
      expect(
        (
          screen.getByRole("button", {
            name: "保存后继续",
          }) as HTMLButtonElement
        ).disabled,
      ).toBe(false),
    );
    fireEvent.click(screen.getByRole("button", { name: "保存后继续" }));
    if (saveStatus === 201)
      expect(await screen.findByText("记录页已打开")).toBeTruthy();
    else {
      await waitFor(() =>
        expect(
          mock.mock.calls.some(([, options]) => options?.method === "POST"),
        ).toBe(true),
      );
      await within(screen.getByRole("dialog", { name: "离开前处理草稿" })).findByText(
        saveStatus === 403 ? /拒绝了保存请求（403）/ : saveStatus === 409 ? /正式版本已变化/ : /保存结果未知/,
      );
      expect(screen.queryByText("记录页已打开")).toBeNull();
      expect(
        (await openLungReviewEditor() as HTMLTextAreaElement)
          .value,
      ).toBe("待保存");
    }
    if (saveStatus === 403) {
      expect(sessionStorage.getItem("vision-save-pending:run-a")).toBeNull();
      fireEvent.click(screen.getByRole("button", { name: "放弃草稿并继续" }));
      expect(screen.queryByText("记录页已打开")).toBeNull();
      fireEvent.click(screen.getByRole("button", { name: "确认放弃并继续" }));
      expect(await screen.findByText("记录页已打开")).toBeTruthy();
    }
  },
);

it("opens the requested page when the automatic lookup confirms a lost save receipt", async () => {
  const response = { outcome: "created", revision: { id: "v1", number: 1, saved_at: "now" } };
  const mock = vi.fn((path: string, options?: RequestInit) => {
    if (path.endsWith("/revisions") && options?.method === "POST") return Promise.reject(new Error("connection lost"));
    if (path.includes("/revision-operations/")) return reply({ lookup: "resolved", receipt: response });
    if (path.endsWith("/revision-head")) return reply({ latest: null, content: null, source_digest: base });
    if (path.endsWith("/draft")) return reply({ base, draft: null });
    return reply({ stages: [{ name: "explanation", result: { items: originals } }] });
  });
  vi.stubGlobal("fetch", mock);
  mountEditor();
  fireEvent.change(await openLungReviewEditor(), { target: { value: "已提交的草稿" } });
  await waitFor(() => expect((screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement).disabled).toBe(false));
  fireEvent.click(screen.getByRole("link", { name: "离开工作区" }));
  fireEvent.click(screen.getByRole("button", { name: "保存后继续" }));
  expect(await screen.findByText("记录页已打开")).toBeTruthy();
  expect(mock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(1);
  expect(mock.mock.calls.filter(([path]) => path.includes("/revision-operations/"))).toHaveLength(1);
});

it.each(["取消", "保存后继续", "放弃草稿并继续"])(
  "handles browser back with a draft: %s",
  async (choice) => {
    vi.stubGlobal("fetch", vi.fn((path: string, options?: RequestInit) => {
      if (path.endsWith("/revisions") && options?.method === "POST") return reply({ outcome: "created", revision: { id: "v1", number: 1, saved_at: "now" }, initial_check: { status: "queued" } }, 201);
      if (path.endsWith("/revision-head")) return reply({ latest: null, content: null, source_digest: base });
      if (path.endsWith("/draft")) return reply({ base, draft: null });
      return reply({ stages: [{ name: "explanation", result: { items: originals } }] });
    }));
    const router = createMemoryRouter([{ path: "*", element: <DraftMemoryProvider><HistoryNavigationGuard /><Routes><Route path={workspacePath} element={<Editor />} /><Route path="/records" element={<p>记录页已打开</p>} /></Routes></DraftMemoryProvider> }], { initialEntries: ["/records", workspacePath], initialIndex: 1 });
    render(<RouterProvider router={router} />);
    const input = await openLungReviewEditor() as HTMLTextAreaElement;
    fireEvent.change(input, { target: { value: "浏览器后退草稿" } });
    await act(async () => { await router.navigate(-1); });
    expect(screen.getByRole("dialog", { name: "离开前处理草稿" })).toBeTruthy();
    if (choice === "保存后继续") await waitFor(() => expect((screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: choice === "取消" ? /取\s*消/ : choice }));
    if (choice.startsWith("放弃"))
      fireEvent.click(screen.getByRole("button", { name: "确认放弃并继续" }));
    if (choice === "取消") {
      expect(router.state.location.pathname).toBe(workspacePath);
      expect(input.value).toBe("浏览器后退草稿");
    } else {
      await waitFor(() => expect(router.state.location.pathname).toBe("/records"));
      expect(router.state.historyAction).toBe("POP");
    }
  },
);

it("explains why save-and-open-history cannot silently skip a stale formal base", async () => {
  const draft = blank();
  draft.note = "已同步的旧基准草稿";
  const headContent: DraftContent = {items:Object.fromEntries(originals.map(o=>[o.reference,{text:o.text,opinion:"未复核",reason:""}])),note:"最新正式版本"};
  const mock=vi.fn((path:string,options?:RequestInit) => {
    if (path.endsWith("/revisions") && options?.method === "POST") return reply({outcome:"unchanged",revision:{id:"v2",number:2,saved_at:"now"}});
    if (path.endsWith("/revision-head")) return reply({latest:{id:"v2",number:2,saved_at:"now"},source_digest:base,content:headContent});
    if (path.endsWith("/draft")) return reply({base,draft:{base_token:base,base_revision_id:"v1",revision:1,content:draft}});
    return reply({stages:[{name:"explanation",result:{items:originals}}]});
  });
  vi.stubGlobal("fetch",mock);
  mountEditor();
  await screen.findByText("草稿已同步。");
  await screen.findByText(/当前草稿基于较早版本/);
  fireEvent.click(screen.getByRole("button",{name:"查看正式版本历史"}));
  fireEvent.click(await screen.findByRole("button",{name:"保存后查看历史"}));
  expect(await screen.findByText(/请先核对最新正式版本/)).toBeTruthy();
  expect(screen.getByRole("dialog",{name:"切换历史前处理草稿"})).toBeTruthy();
  expect(mock.mock.calls.filter(([,options])=>options?.method==="POST")).toHaveLength(0);
  fireEvent.click(screen.getByRole("button",{name:/取\s*消/}));
  fireEvent.click(screen.getByRole("button",{name:"基于最新正式版本继续（保留当前输入）"}));
  fireEvent.click(screen.getByRole("link",{name:"离开工作区"}));
  fireEvent.click(screen.getByRole("button",{name:"保存后继续"}));
  expect(await screen.findByText("记录页已打开")).toBeTruthy();
});

it.each(["saved", "remote update", "late local edit"])(
  "checks the synchronized draft before leaving: %s",
  async scenario => {
    const content = blank();
    content.items.E3 = { text: null, opinion: "存疑", reason: "核对原标注" };
    const draft = { base_token: base, base_revision_id: null, revision: 2, content };
    const coverage = deferred<Response>();
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.includes("include_saved_coverage")) return coverage.promise;
      if (path.endsWith("/draft")) return reply({ base, draft });
      if (path.endsWith("/revision-head")) return reply({ latest: null, source_digest: base });
      return reply({ stages: [{ name: "explanation", result: { items: originals } }] });
    }));
    mountEditor();
    const reason = await screen.findByLabelText(/积液的理由/);
    fireEvent.click(screen.getByRole("button", { name: "查看正式版本历史" }));
    if (scenario === "late local edit")
      fireEvent.change(reason, { target: { value: "离开前的新输入" } });
    coverage.resolve(new Response(JSON.stringify({
      base, covered_revision_id: "v1", draft: { ...draft, revision: scenario === "remote update" ? 3 : 2 },
    })));
    if (scenario === "saved") {
      expect(await screen.findByText("历史已打开")).toBeTruthy();
      return;
    }
    expect(await screen.findByRole("dialog", { name: "切换历史前处理草稿" })).toBeTruthy();
    expect(screen.queryByText("历史已打开")).toBeNull();
    if (scenario === "late local edit") expect((reason as HTMLTextAreaElement).value).toBe("离开前的新输入");
  },
);

it("allows history after an exact confirmed formal save without synchronizing a draft", async () => {
  const revision = { id: "v1", number: 1, saved_at: "now" };
  let saved: DraftContent | null = null;
  const mock = vi.fn((path: string, options?: RequestInit) => {
    if (path.endsWith("/revisions") && options?.method === "POST") {
      saved = JSON.parse(String(options.body));
      return reply({ outcome: "created", revision, initial_check: { status: "queued" } }, 201);
    }
    if (path.includes("include_saved_coverage"))
      return reply({ base, draft: null, formal_head_id: saved && revision.id });
    if (path.endsWith("/draft")) return reply({ base, draft: null });
    if (path.endsWith("/revision-head"))
      return reply({ latest: saved && revision, content: saved, source_digest: base });
    return reply({ stages: [{ name: "explanation", result: { items: originals } }] });
  });
  vi.stubGlobal("fetch", mock);
  const { container } = mountEditor();
  const reason = await screen.findByLabelText(/积液的理由/);
  fireEvent.click(container.querySelector('input[name="opinion-E3"][value="存疑"]')!);
  fireEvent.change(reason, { target: { value: "直接保存的 E3 理由" } });
  await waitFor(() => expect(screen.getByRole<HTMLButtonElement>("button", { name: "保存版本" }).disabled).toBe(false));
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  await screen.findByText("人工 v1 已保存。");
  fireEvent.click(screen.getByRole("button", { name: "查看正式版本历史" }));
  expect(await screen.findByText("历史已打开")).toBeTruthy();
  expect(mock.mock.calls.some(([path, options]) => path.endsWith("/draft") && options?.method === "PUT")).toBe(false);
});
