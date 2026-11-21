// @vitest-environment jsdom
import { openLungReviewEditor } from "./reviewTestActions";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { useEffect, useState } from "react";
import { MemoryRouter } from "react-router";
import { App } from "./App";
import {
  DraftMemoryProvider,
  useDraftMemory,
  type DraftContent,
} from "./DraftMemory";
import { ConnectedReview } from "./ConnectedReview";

const originals = ["肺不张", "心影增大", "积液", "气胸", "肿块"].map(
  (label, i) => ({
    reference: `E${i + 1}`,
    label,
    score: 0.1,
    text: `机器原稿${i}`,
  }),
);
const source = "a".repeat(64);
const blank = (): DraftContent => ({
  items: Object.fromEntries(
    originals.map((x) => [
      x.reference,
      { text: null, opinion: "未复核", reason: "" },
    ]),
  ),
  note: "",
});
const response = (v: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(v), { status }));
function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}
function Host() {
  const memory = useDraftMemory()!;
  const [run, setRun] = useState("run-a");
  useEffect(() => memory.authorize("owner-a"), [memory.authorize]);
  return (
    <>
      <button onClick={() => memory.authorize("owner-b")}>换账号</button>
      <button onClick={() => setRun("run-b")}>换运行</button>
      <ConnectedReview
        key={run}
        runId={run}
        originals={originals}
        onLocate={() => {}}
        onIdentityFailure={() => memory.suspend()}
        onRefreshOriginal={() => {}}
      />
    </>
  );
}
const mount = () =>
  render(
    <MemoryRouter>
      <DraftMemoryProvider>
        <Host />
      </DraftMemoryProvider>
    </MemoryRouter>,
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

it("hides the passive saved-draft notice while retaining the version check", async () => {
  const content = blank();
  vi.stubGlobal("fetch", vi.fn((path: string) => {
    if (path.endsWith("/revision-head")) return response({
      latest: { id: "v1", number: 1 }, source_digest: source, content,
    });
    if (path.endsWith("/draft")) return response({
      base: source, draft: { base_token: source, revision: 1, content }, saved_draft: { id: "v1", content },
    });
    return response({ stages: [{ name: "explanation", result: { items: originals } }] });
  }));
  mount();
  await screen.findByRole("region", { name: "版本工程检查" });
  expect(document.querySelector(".review-summary-status")).toBeNull();
});

it("keeps later edits when the frozen version is saved and reports queued Check separately", async () => {
  const pending = deferred<Response>();
  let head: unknown = { latest: null, source_digest: source, content: null };
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "POST") return pending.promise;
    if (path.endsWith("/revision-head")) return response(head);
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "冻结内容" },
  });
  expect(screen.getByRole("alert").textContent).toContain("有未同步内容");
  expect(screen.queryByText("尚无已保存版本。")).toBeNull();
  expect(Array.from(document.querySelectorAll(".review-summary-actions button"), button => button.textContent))
    .toEqual(["查看正式版本历史", "暂存草稿", "保存版本"]);
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "发送后的输入" },
  });
  head = {
    latest: { id: "v1", number: 1, saved_at: "now" },
    source_digest: source,
    content: blank(),
  };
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
  await screen.findByText(/人工 v1 已保存。当前仍有修改/);
  expect(
    (await openLungReviewEditor() as HTMLTextAreaElement).value,
  ).toBe("发送后的输入");
  expect(
    fetchMock.mock.calls.filter(([, o]) => o?.method === "PUT"),
  ).toHaveLength(0);
});

it("preserves edits while a draft sync and formal save overlap", async () => {
  const draftWrite = deferred<Response>();
  const formalWrite = deferred<Response>();
  let head: unknown = { latest: null, source_digest: source, content: null };
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "PUT") return draftWrite.promise;
    if (options?.method === "POST") return formalWrite.promise;
    if (path.endsWith("/revision-head")) return response(head);
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "同步中内容" },
  });
  fireEvent.click(screen.getByRole("button", { name: "暂存草稿" }));
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "后续编辑" },
  });
  head = {
    latest: { id: "v1", number: 1, saved_at: "now" },
    source_digest: source,
    content: blank(),
  };
  formalWrite.resolve(
    new Response(
      JSON.stringify({
        outcome: "created",
        revision: { id: "v1", number: 1, saved_at: "now" },
        initial_check: { status: "queued" },
      }),
      { status: 201 },
    ),
  );
  await screen.findByText(/人工 v1 已保存/);
  draftWrite.resolve(
    new Response(JSON.stringify({ outcome: "applied", revision: 1 }), {
      status: 200,
    }),
  );
  await screen.findByText(/有未同步内容/);
  expect(
    (await openLungReviewEditor() as HTMLTextAreaElement).value,
  ).toBe("后续编辑");
  expect(
    fetchMock.mock.calls.filter(([, options]) => options?.method === "PUT"),
  ).toHaveLength(1);
});

it("queries an unknown save before replaying the same frozen payload", async () => {
  let writes = 0;
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "POST") {
      writes++;
      return writes === 1
        ? response({}, 503)
        : response({ outcome: "unchanged", revision: null });
    }
    if (path.includes("/revision-operations/"))
      return response({ lookup: "unknown" });
    if (path.endsWith("/revision-head"))
      return response({ latest: null, source_digest: source, content: null });
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  await openLungReviewEditor();
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  await screen.findByText(/保存结果未知/);
  expect(screen.queryByRole("button", { name: "用原操作重发" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "查询原保存结果" }));
  fireEvent.click(await screen.findByRole("button", { name: "用原操作重发" }));
  await screen.findByText(/与机器原稿一致，没有生成正式版本/);
  const calls = fetchMock.mock.calls.filter(([, o]) => o?.method === "POST");
  expect(calls).toHaveLength(2);
  expect(calls[0][1]?.body).toBe(calls[1][1]?.body);
  expect(calls[0][1]?.headers).toEqual(calls[1][1]?.headers);
});

it("after reload can query the original key without retaining or replaying plaintext", async () => {
  let posts = 0;
  let head: unknown = { latest: null, content: null, source_digest: source };
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "POST") {
      posts++;
      return Promise.reject(new Error("lost"));
    }
    if (path.includes("/revision-operations/")) {
      head = {
        latest: { id: "v1", number: 1, saved_at: "now" },
        content: blank(),
        source_digest: source,
      };
      return response({
        lookup: "resolved",
        http_status: 201,
        receipt: {
          outcome: "created",
          revision: { id: "v1", number: 1, saved_at: "now" },
          initial_check: { status: "queued" },
        },
      });
    }
    if (path.endsWith("/revision-head")) return response(head);
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  const first = mount();
  await openLungReviewEditor();
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  await screen.findByText(/保存结果未知/);
  first.unmount();
  mount();
  fireEvent.click(
    await screen.findByRole("button", { name: "查询原保存结果" }),
  );
  await screen.findByText(/人工 v1 已保存/);
  await screen.findByText(/当前草稿基于较早版本/);
  expect(
    (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
  expect(posts).toBe(1);
  expect(screen.queryByRole("button", { name: "用原操作重发" })).toBeNull();
});

it("materializes machine text instead of inheriting modified latest text", async () => {
  const latest = blank();
  latest.items.E1.text = "最新人工正文";
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "POST")
      return response({
        outcome: "unchanged",
        revision: { id: "v1", number: 1, saved_at: "now" },
      });
    if (path.endsWith("/revision-head"))
      return response({
        latest: { id: "v1", number: 1, saved_at: "now" },
        content: latest,
        source_digest: source,
      });
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  await waitFor(async () =>
    expect(
      (await openLungReviewEditor() as HTMLTextAreaElement).value,
    ).toBe("最新人工正文"),
  );
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "机器原稿0" },
  });
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  await waitFor(() =>
    expect(fetchMock.mock.calls.some(([, o]) => o?.method === "POST")).toBe(
      true,
    ),
  );
  const call = fetchMock.mock.calls.find(([, o]) => o?.method === "POST")!;
  expect(JSON.parse(String(call[1]?.body)).items.E1.text).toBe("机器原稿0");
});

it("focuses the missing reason without sending a save", async () => {
  const fetchMock = vi.fn((path: string) =>
    path.endsWith("/revision-head")
      ? response({ latest: null, source_digest: source, content: null })
      : path.endsWith("/draft")
        ? response({ base: source, draft: null })
        : response({
            stages: [{ name: "explanation", result: { items: originals } }],
          }),
  );
  vi.stubGlobal("fetch", fetchMock);
  mount();
  await openLungReviewEditor();
  fireEvent.click(screen.getAllByRole("radio", { name: "存疑" })[0]);
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  expect(document.activeElement).toBe(screen.getByLabelText(/肺不张的理由/));
});

it("keeps the newer head visible when an older save receipt arrives", async () => {
  const pending = deferred<Response>();
  let head: unknown = { latest: null, content: null, source_digest: source };
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "POST") return pending.promise;
    if (path.endsWith("/revision-head")) return response(head);
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  await openLungReviewEditor();
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  head = {
    latest: { id: "v2", number: 2, saved_at: "later" },
    content: blank(),
    source_digest: source,
    check_status: "queued",
  };
  pending.resolve(
    new Response(
      JSON.stringify({
        outcome: "created",
        revision: { id: "v1", number: 1, saved_at: "earlier" },
        initial_check: { status: "queued" },
      }),
      { status: 201 },
    ),
  );
  await screen.findByText(/人工 v1 已保存/);
  expect(await screen.findByText(/最新正式版本：人工 v2/)).toBeTruthy();
});

it("focuses the field returned by a server validation error", async () => {
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "POST")
      return response(
        {
          code: "validation_failed",
          fields: [{ path: "items.E1.text", code: "invalid" }],
        },
        422,
      );
    if (path.endsWith("/revision-head"))
      return response({ latest: null, content: null, source_digest: source });
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  await openLungReviewEditor();
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  await screen.findByText(/保存失败，请检查正文/);
  expect(document.activeElement).toBe(screen.getByLabelText("肺不张的人工解释"));
});

it("does not silently rebase a synchronized old draft onto a newer version", async () => {
  const latest = blank();
  latest.items.E1.text = "正式版正文";
  const old = blank();
  old.items.E1.text = "旧草稿正文";
  const fetchMock = vi.fn((path: string) =>
    path.endsWith("/revision-head")
      ? response({
          latest: { id: "v1", number: 1, saved_at: "now" },
          source_digest: source,
          content: latest,
        })
      : path.endsWith("/draft")
        ? response({
            base: source,
            draft: {
              base_token: source,
              base_revision_id: null,
              revision: 2,
              content: old,
            },
          })
        : response({
            stages: [{ name: "explanation", result: { items: originals } }],
          }),
  );
  vi.stubGlobal("fetch", fetchMock);
  mount();
  await screen.findByRole("button", { name: /基于最新正式版本继续/ });
  expect(
    (await openLungReviewEditor() as HTMLTextAreaElement).value,
  ).toBe("旧草稿正文");
  expect(
    (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: /基于最新正式版本继续/ }));
  expect(
    (await openLungReviewEditor() as HTMLTextAreaElement).value,
  ).toBe("旧草稿正文");
  expect(
    (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
      .disabled,
  ).toBe(false);
});

it.each(["换账号", "换运行"])(
  "ignores a late save response after %s",
  async (button) => {
    const pending = deferred<Response>();
    const fetchMock = vi.fn((path: string, options?: RequestInit) => {
      if (options?.method === "POST") return pending.promise;
      if (path.endsWith("/revision-head"))
        return response({ latest: null, source_digest: source, content: null });
      if (path.endsWith("/draft"))
        return response({ base: source, draft: null });
      return response({
        stages: [{ name: "explanation", result: { items: originals } }],
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    mount();
    await openLungReviewEditor();
    await waitFor(() =>
      expect(
        (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
          .disabled,
      ).toBe(false),
    );
    fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
    fireEvent.click(screen.getByRole("button", { name: button }));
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
    await openLungReviewEditor();
    expect(screen.queryByText(/人工 v1 已保存/)).toBeNull();
  },
);

it("saves v1 then v2 directly through the authenticated Run page", async () => {
  const evidence = originals.map(({ reference, label, score }) => ({
    reference,
    label,
    score,
  }));
  const run = {
    id: "run-a",
    record_id: "record-a",
    status: "succeeded",
    evidence: {
      is_synthetic: true,
      model_version: "test",
      preprocessing_version: "test",
      items: evidence,
    },
    stages: [
      {
        name: "explanation",
        status: "succeeded",
        result: { items: originals },
      },
      { name: "check", status: "succeeded", result: { issues: [] } },
    ],
  };
  let head: unknown = { latest: null, content: null, source_digest: source };
  let sequence = 0;
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "POST" && path.endsWith("/revisions")) {
      const body = JSON.parse(String(options.body));
      const revision = {
        id: `v${++sequence}`,
        number: sequence,
        saved_at: "now",
      };
      head = {
        latest: revision,
        content: { items: body.items, note: body.note },
        source_digest: source,
      };
      return response(
        { outcome: "created", revision, initial_check: { status: "queued" } },
        201,
      );
    }
    if (path === "/api/auth/me")
      return response({
        id: "owner-a",
        username: "synthetic",
        role: "user",
        expires_at: "2099-01-01T00:00:00Z",
      });
    if (path.endsWith("/revision-head")) return response(head);
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    if (path.endsWith("/research-runs/run-a")) return response(run);
    return response({}, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MemoryRouter initialEntries={["/runs/run-a"]}>
      <App />
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByRole("tab", { name: "人工复核" }));
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "人工解释" },
  });
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  await screen.findByText(/人工 v1 已保存/);
  const saved = fetchMock.mock.calls.find(
    ([path, options]) =>
      path.endsWith("/revisions") && options?.method === "POST",
  );
  expect(JSON.parse(String(saved?.[1]?.body)).items.E1.text).toBe("人工解释");
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  expect(screen.queryByText(/当前草稿基于较早版本/)).toBeNull();
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "第二次输入" },
  });
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  await screen.findByText(/人工 v2 已保存/);
  const saves = fetchMock.mock.calls.filter(
    ([path, options]) =>
      path.endsWith("/revisions") && options?.method === "POST",
  );
  expect(saves).toHaveLength(2);
  expect(JSON.parse(String(saves[1][1]?.body)).base_revision_id).toBe("v1");
  expect(
    fetchMock.mock.calls.some(
      ([path, options]) => path.endsWith("/draft") && options?.method === "PUT",
    ),
  ).toBe(false);
});

it.each(["原稿不一致", "摘要不一致"])(
  "normal Run entry blocks save and latest adoption when %s",
  async (kind) => {
    const evidence = originals.map(({ reference, label, score }) => ({
      reference,
      label,
      score,
    }));
    const changedOriginals = originals.map((item, index) =>
      index === 0 ? { ...item, text: "服务端新原稿" } : item,
    );
    const run = (items: typeof originals) => ({
      id: "run-a",
      record_id: "record-a",
      status: "succeeded",
      evidence: {
        is_synthetic: true,
        model_version: "test",
        preprocessing_version: "test",
        items: evidence,
      },
      stages: [
        { name: "explanation", status: "succeeded", result: { items } },
        { name: "check", status: "succeeded", result: { issues: [] } },
      ],
    });
    const latest = blank();
    latest.items.E1.text = "较新的人工正文";
    const changedDigest = "b".repeat(64);
    let runReads = 0;
    const fetchMock = vi.fn((path: string, options?: RequestInit) => {
      if (options?.method === "POST") return response({}, 500);
      if (path === "/api/auth/me")
        return response({
          id: "owner-a",
          username: "synthetic",
          role: "user",
          expires_at: "2099-01-01T00:00:00Z",
        });
      if (path.endsWith("/revision-head"))
        return response({
          latest: { id: "v1", number: 1, saved_at: "now" },
          content: latest,
          source_digest: changedDigest,
        });
      if (path.endsWith("/draft"))
        return response({
          base: kind === "原稿不一致" ? changedDigest : source,
          draft: null,
        });
      if (path.endsWith("/research-runs/run-a")) {
        runReads++;
        return response(
          run(
            kind === "原稿不一致" && runReads > 1
              ? changedOriginals
              : originals,
          ),
        );
      }
      return response({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(
      <MemoryRouter initialEntries={["/runs/run-a"]}>
        <App />
      </MemoryRouter>,
    );
    fireEvent.click(
      await screen.findByRole("tab", { name: "人工复核" }),
    );
    const field = (await openLungReviewEditor()) as HTMLTextAreaElement;
    await screen.findByText(/机器原稿或证据已变化/);
    expect(field.value).toBe("机器原稿0");
    fireEvent.change(field, { target: { value: "保留的输入" } });
    const save = screen.getByRole("button", {
      name: "保存版本",
    }) as HTMLButtonElement;
    const adopt = screen.getByRole("button", {
      name: /基于最新正式版本继续/,
    }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    expect(adopt.disabled).toBe(true);
    fireEvent.click(save);
    fireEvent.click(adopt);
    expect(field.value).toBe("保留的输入");
    expect(
      fetchMock.mock.calls.filter(([, options]) => options?.method === "POST"),
    ).toHaveLength(0);
  },
);

it("queries a frozen operation even when the source has since changed", async () => {
  sessionStorage.setItem(
    "vision-save-pending:run-a",
    JSON.stringify({ owner: "owner-a", key: "original-key" }),
  );
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (path.includes("/revision-operations/"))
      return response({
        lookup: "resolved",
        http_status: 200,
        receipt: { outcome: "unchanged", revision: null },
      });
    if (path.endsWith("/revision-head"))
      return response({
        latest: null,
        content: null,
        source_digest: "b".repeat(64),
      });
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    if (options?.method === "POST") return response({}, 500);
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.click(
    await screen.findByRole("button", { name: "查询原保存结果" }),
  );
  await screen.findByText(/与机器原稿一致，没有生成正式版本/);
  expect(
    fetchMock.mock.calls.filter(([, options]) => options?.method === "POST"),
  ).toHaveLength(0);
});

it("replays only the original frozen payload after source verification fails", async () => {
  const frozen = {
    key: "original-key",
    body: { base_revision_id: null, source_digest: source, ...blank() },
    localContent: blank(),
  };
  function RecoveryHost() {
    const memory = useDraftMemory()!;
    useEffect(() => {
      memory.saves.set("run-a", { owner: "owner-a", frozen });
      sessionStorage.setItem(
        "vision-save-pending:run-a",
        JSON.stringify({ owner: "owner-a", key: frozen.key }),
      );
      memory.authorize("owner-a");
    }, [memory.authorize, memory.saves]);
    return (
      <ConnectedReview
        runId="run-a"
        originals={originals}
        onLocate={() => {}}
        onIdentityFailure={() => memory.suspend()}
        onRefreshOriginal={() => {}}
      />
    );
  }
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (path.includes("/revision-operations/"))
      return response({ lookup: "unknown" });
    if (options?.method === "POST")
      return response({ outcome: "unchanged", revision: null });
    if (path.endsWith("/revision-head"))
      return response({
        latest: null,
        content: null,
        source_digest: "b".repeat(64),
      });
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MemoryRouter>
      <DraftMemoryProvider>
        <RecoveryHost />
      </DraftMemoryProvider>
    </MemoryRouter>,
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "查询原保存结果" }),
  );
  fireEvent.click(await screen.findByRole("button", { name: "用原操作重发" }));
  await screen.findByText(/与机器原稿一致，没有生成正式版本/);
  const call = fetchMock.mock.calls.find(
    ([, options]) => options?.method === "POST",
  );
  expect(JSON.parse(String(call?.[1]?.body))).toEqual(frozen.body);
  expect(
    (call?.[1]?.headers as Record<string, string>)["Idempotency-Key"],
  ).toBe("original-key");
  expect(
    (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
});

it("does not send a save if freezing the operation fails", async () => {
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "POST") return response({}, 500);
    if (path.endsWith("/revision-head"))
      return response({ latest: null, content: null, source_digest: source });
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  await openLungReviewEditor();
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  const spy = vi.spyOn(crypto, "randomUUID").mockImplementation(() => {
    throw new Error("unavailable");
  });
  try {
    fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
    expect(screen.getByText(/无法准备保存操作/)).toBeTruthy();
    expect(
      fetchMock.mock.calls.filter(([, options]) => options?.method === "POST"),
    ).toHaveLength(0);
  } finally {
    spy.mockRestore();
  }
});

it.each([
  "edit then revert",
  "newer head",
  "head unavailable",
  "source changed",
])(
  "does not advance the local base when %s follows the send",
  async (scenario) => {
    const pending = deferred<Response>();
    let phase = "initial";
    const head1 = {
      latest: { id: "v1", number: 1, saved_at: "now" },
      content: blank(),
      source_digest: source,
    };
    const fetchMock = vi.fn((path: string, options?: RequestInit) => {
      if (path.endsWith("/revisions") && options?.method === "POST")
        return pending.promise;
      if (path.endsWith("/revision-head")) {
        if (phase === "initial")
          return response({
            latest: null,
            content: null,
            source_digest: source,
          });
        if (scenario === "head unavailable") return response({}, 503);
        if (scenario === "source changed")
          return response({ ...head1, source_digest: "b".repeat(64) });
        if (scenario === "newer head")
          return response({
            ...head1,
            latest: { id: "v2", number: 2, saved_at: "later" },
          });
        return response(head1);
      }
      if (path.endsWith("/draft"))
        return response({ base: source, draft: null });
      return response({
        stages: [{ name: "explanation", result: { items: originals } }],
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    mount();
    const input = await openLungReviewEditor();
    fireEvent.change(input, { target: { value: "原输入" } });
    await waitFor(() =>
      expect(
        (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
          .disabled,
      ).toBe(false),
    );
    fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
    if (scenario === "edit then revert") {
      fireEvent.change(input, { target: { value: "后续输入" } });
      fireEvent.change(input, { target: { value: "原输入" } });
    }
    phase = "after";
    pending.resolve(
      new Response(
        JSON.stringify({
          outcome: "created",
          revision: head1.latest,
          initial_check: { status: "queued" },
        }),
        { status: 201 },
      ),
    );
    if (scenario === "head unavailable")
      await screen.findByText(/正式版本服务暂不可用/);
    else await screen.findByText(/当前草稿基于较早版本/);
    expect((input as HTMLTextAreaElement).value).toBe("原输入");
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(true);
  },
);

it("keeps a synchronized draft revision and migrates its base only on explicit sync", async () => {
  const savedDraft = blank();
  savedDraft.items.E1.text = "同步内容";
  let head: unknown = { latest: null, content: null, source_digest: source };
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (path.endsWith("/revisions") && options?.method === "POST") {
      const body = JSON.parse(String(options.body));
      const revision = { id: "v1", number: 1, saved_at: "now" };
      head = {
        latest: revision,
        content: { items: body.items, note: body.note },
        source_digest: source,
      };
      return response({ outcome: "created", revision }, 201);
    }
    if (path.endsWith("/draft") && options?.method === "PUT")
      return response({ outcome: "applied", revision: 8 });
    if (path.endsWith("/revision-head")) return response(head);
    if (path.endsWith("/draft"))
      return response({
        base: source,
        draft: {
          base_token: source,
          base_revision_id: null,
          revision: 7,
          content: savedDraft,
        },
      });
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  expect(
    ((await openLungReviewEditor()) as HTMLTextAreaElement)
      .value,
  ).toBe("同步内容");
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  await screen.findByText(/人工 v1 已保存/);
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  expect(
    fetchMock.mock.calls.filter(
      ([path, options]) => path.endsWith("/draft") && options?.method === "PUT",
    ),
  ).toHaveLength(0);
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "随后修改" },
  });
  fireEvent.click(screen.getByRole("button", { name: "暂存草稿" }));
  await waitFor(() =>
    expect(
      fetchMock.mock.calls.filter(
        ([path, options]) =>
          path.endsWith("/draft") && options?.method === "PUT",
      ),
    ).toHaveLength(1),
  );
  const call = fetchMock.mock.calls.find(
    ([path, options]) => path.endsWith("/draft") && options?.method === "PUT",
  )!;
  const body = JSON.parse(String(call[1]?.body));
  expect(body.expected_revision).toBe(7);
  expect(body.base_revision_id).toBe("v1");
  expect(body.adopt_revision).toBe(true);
});

it("does not advance when an intervening draft sync completes before the save receipt", async () => {
  const pending = deferred<Response>();
  let head: unknown = { latest: null, content: null, source_digest: source };
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (path.endsWith("/revisions") && options?.method === "POST")
      return pending.promise;
    if (path.endsWith("/draft") && options?.method === "PUT")
      return response({ outcome: "applied", revision: 5 });
    if (path.endsWith("/draft")) return response({ base: source, draft: null });
    if (path.endsWith("/revision-head")) return response(head);
    return response({
      stages: [{ name: "explanation", result: { items: originals } }],
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.change(await openLungReviewEditor(), {
    target: { value: "输入" },
  });
  await waitFor(() =>
    expect(
      (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false),
  );
  fireEvent.click(screen.getByRole("button", { name: "暂存草稿" }));
  fireEvent.click(screen.getByRole("button", { name: "保存版本" }));
  await screen.findByText("草稿已同步。");
  const revision = { id: "v1", number: 1, saved_at: "now" };
  head = { latest: revision, content: blank(), source_digest: source };
  pending.resolve(
    new Response(JSON.stringify({ outcome: "created", revision }), {
      status: 201,
    }),
  );
  await screen.findByText(/当前草稿基于较早版本/);
  expect(
    (screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
});
