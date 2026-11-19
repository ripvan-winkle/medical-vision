// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { useEffect } from "react";
import { MemoryRouter } from "react-router";
import {
  DraftMemoryProvider,
  useDraftMemory,
  writeMarker,
  type DraftContent,
} from "./DraftMemory";
import { ConnectedReview } from "./ConnectedReview";

const originals = ["肺不张", "心影增大", "积液", "气胸", "肿块"].map(
  (label, i) => ({
    reference: `E${i + 1}`,
    label,
    score: 0.1,
    text: `原稿${i}`,
  }),
);
const base = "a".repeat(64);
function Host() {
  const memory = useDraftMemory()!;
  useEffect(() => memory.authorize("owner-a"), [memory.authorize]);
  return (
    <>
      <button onClick={() => memory.suspend()}>暂停身份</button>
      <button onClick={() => memory.authorize("owner-a")}>同号重验</button>
      <button onClick={() => memory.authorize("owner-b")}>异号重验</button>
      <button onClick={() => memory.guardNavigation({ to: "/other" })}>离开测试入口</button>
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
function mount() {
  return render(
    <MemoryRouter>
      <DraftMemoryProvider>
        <Host />
      </DraftMemoryProvider>
    </MemoryRouter>,
  );
}
function source() {
  return response({
    stages: [{ name: "explanation", result: { items: originals } }],
  });
}
function response(value: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(value), { status }));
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

it("persists only the delta and restores a synchronized draft after remount", async () => {
  let stored: DraftContent | null = null;
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "PUT") {
      const body = JSON.parse(String(options.body));
      stored = { items: body.items, note: body.note };
      return response({ outcome: "applied", revision: 1 });
    }
    if (path.endsWith("/run-a")) return source();
    if (path.endsWith("/draft"))
      return response({
        base,
        draft: stored
          ? { base_token: base, revision: 1, content: stored }
          : null,
      });
    return response({}, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  const first = mount();
  fireEvent.change(await screen.findByLabelText("肺不张的人工解释"), {
    target: { value: "人工修改" },
  });
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText("草稿已同步。");
  expect((stored as unknown as DraftContent).items.E1.text).toBe("人工修改");
  expect((stored as unknown as DraftContent).items.E2.text).toBeNull();
  first.unmount();
  mount();
  expect(
    ((await screen.findByLabelText("肺不张的人工解释")) as HTMLTextAreaElement)
      .value,
  ).toBe("人工修改");
});

it("keeps an unapplied sentence on navigation cancel and preserves other draft changes", async () => {
  const fetchMock = vi.fn((path: string) => {
    if (path.endsWith("/draft")) return response({ base, draft: null });
    if (path.endsWith("/revision-head")) return response({ source_digest: base, latest: null });
    if (path.endsWith("/run-a")) return source();
    return response({}, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  const open = await screen.findByRole("button", { name: "按句对照并编辑气胸" });
  fireEvent.click(open);
  fireEvent.click(screen.getByRole("button", { name: "选择第 1 句" }));
  const input = screen.getByLabelText("当前句子") as HTMLTextAreaElement;
  fireEvent.change(input, { target: { value: "改" + input.value } });
  expect((screen.getByRole("button", { name: "按句对照并编辑肺不张" }) as HTMLButtonElement).disabled).toBe(true);
  expect((screen.getByRole("button", { name: "保存版本" }) as HTMLButtonElement).disabled).toBe(true);
  const unload = new Event("beforeunload", { cancelable: true });
  expect(window.dispatchEvent(unload)).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "离开测试入口" }));
  const dialog = screen.getByRole("dialog", { name: "离开前处理草稿" });
  expect((within(dialog).getByRole("button", { name: "保存后继续" }) as HTMLButtonElement).disabled).toBe(true);
  expect(within(dialog).getByRole("button", { name: "放弃草稿并继续" })).toBeTruthy();
  fireEvent.click(within(dialog).getByRole("button", { name: /取\s*消/ }));
  expect(input.value).toBe("改原稿3");
  const reason = screen.getByLabelText(/肺不张的理由/) as HTMLTextAreaElement;
  fireEvent.change(reason, { target: { value: "须继续保留的独立改动" } });
  fireEvent.click(screen.getByRole("button", { name: "取消句子编辑" }));
  expect(reason.value).toBe("须继续保留的独立改动");
  expect(screen.getByRole("button", { name: "同步草稿" })).toBeTruthy();
  expect((screen.getByRole("button", { name: "按句对照并编辑肺不张" }) as HTMLButtonElement).disabled).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "选择第 1 句" }));
  expect((screen.getByLabelText("当前句子") as HTMLTextAreaElement).value).toBe("原稿3");
});

it("keeps the original key and frozen payload after an unknown response", async () => {
  let writes = 0;
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "PUT") {
      writes++;
      return writes === 1
        ? Promise.reject(new Error("lost"))
        : response({ outcome: "applied", revision: 1 });
    }
    if (path.includes("/draft-operations/")) return response({}, 404);
    if (path.endsWith("/run-a")) return source();
    return response({ base, draft: null });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.change(await screen.findByLabelText("肺不张的人工解释"), {
    target: { value: "本地内容" },
  });
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText(/同步结果未知/);
  fireEvent.click(screen.getByRole("button", { name: "查询原操作" }));
  await screen.findByText(/同步结果未知/);
  fireEvent.click(screen.getByRole("button", { name: "重放原操作" }));
  await screen.findByText("草稿已同步。");
  const calls = fetchMock.mock.calls.filter(
    ([, options]) => options?.method === "PUT",
  );
  expect(calls).toHaveLength(2);
  expect(calls[0][1]?.headers).toEqual(calls[1][1]?.headers);
  expect(calls[0][1]?.body).toEqual(calls[1][1]?.body);
});

it("retains local text on conflict and requires an explicit rebase", async () => {
  let revision = 0;
  let writes = 0;
  let server: DraftContent | null = null;
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "PUT") {
      writes++;
      const data = JSON.parse(String(options.body));
      if (writes === 1) {
        revision = 1;
        server = { items: data.items, note: "另一标签内容" };
        return response({ outcome: "conflict", revision: 1 }, 409);
      }
      expect(data.expected_revision).toBe(1);
      return response({ outcome: "applied", revision: 2 });
    }
    if (path.endsWith("/run-a")) return source();
    return response({
      base,
      draft: server ? { base_token: base, revision, content: server } : null,
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.change(await screen.findByLabelText("肺不张的人工解释"), {
    target: { value: "本标签输入" },
  });
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText(/本标签输入仍保留/);
  expect(
    (screen.getByLabelText("肺不张的人工解释") as HTMLTextAreaElement).value,
  ).toBe("本标签输入");
  expect(screen.getByText(/另一标签内容/)).toBeTruthy();
  expect(writes).toBe(1);
  fireEvent.click(screen.getByRole("button", { name: "基于最新草稿继续编辑" }));
  expect(writes).toBe(1);
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText("草稿已同步。");
  expect(writes).toBe(2);
});

it("keeps unsynced edits for same identity and clears them before another identity renders", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path.endsWith("/run-a") ? source() : response({ base, draft: null }),
    ),
  );
  mount();
  fireEvent.change(await screen.findByLabelText("肺不张的人工解释"), {
    target: { value: "账号A未同步" },
  });
  fireEvent.click(screen.getByRole("button", { name: "暂停身份" }));
  expect(screen.queryByDisplayValue("账号A未同步")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "同号重验" }));
  expect(
    ((await screen.findByLabelText("肺不张的人工解释")) as HTMLTextAreaElement)
      .value,
  ).toBe("账号A未同步");
  fireEvent.click(screen.getByRole("button", { name: "暂停身份" }));
  fireEvent.click(screen.getByRole("button", { name: "异号重验" }));
  expect(screen.queryByDisplayValue("账号A未同步")).toBeNull();
  await waitFor(() =>
    expect(
      (screen.getByLabelText("肺不张的人工解释") as HTMLTextAreaElement).value,
    ).toBe("原稿0"),
  );
});

it("does not send a write when the operation marker cannot be retained", async () => {
  const fetchMock = vi.fn((path: string, options?: RequestInit) =>
    options?.method === "PUT"
      ? response({ outcome: "applied", revision: 1 })
      : path.endsWith("/run-a")
        ? source()
        : response({ base, draft: null }),
  );
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.change(await screen.findByLabelText("肺不张的人工解释"), {
    target: { value: "仍在本页" },
  });
  const storage = vi
    .spyOn(Storage.prototype, "setItem")
    .mockImplementation(() => {
      throw new Error("blocked");
    });
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText(/无法准备同步操作/);
  expect(
    fetchMock.mock.calls.filter(([, options]) => options?.method === "PUT"),
  ).toHaveLength(0);
  expect(screen.queryByLabelText("肺不张的人工解释")).toBeNull();
  storage.mockRestore();
  fireEvent.click(screen.getByRole("button", { name: "重新查询草稿" }));
  expect(
    ((await screen.findByLabelText("肺不张的人工解释")) as HTMLTextAreaElement)
      .value,
  ).toBe("仍在本页");
});

it("keeps the result shell available when the draft schema returns 503", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path.endsWith("/draft")
        ? response({ detail: "草稿服务暂不可用" }, 503)
        : source(),
    ),
  );
  mount();
  expect(await screen.findByText(/草稿服务暂不可用，已暂停编辑/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "重新查询草稿" })).toBeTruthy();
  expect(screen.queryByText("正在核对草稿和身份…")).toBeNull();
});

it("requires explicit adoption when an existing draft has an older original base", async () => {
  const newBase = "b".repeat(64);
  const contents: DraftContent = {
    items: Object.fromEntries(
      originals.map((x) => [
        x.reference,
        { text: null, opinion: "未复核", reason: "" },
      ]),
    ),
    note: "保留",
  };
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "PUT") {
      const payload = JSON.parse(String(options.body));
      expect(payload.base).toBe(newBase);
      expect(payload.adopt_base).toBe(true);
      expect(payload.expected_revision).toBe(1);
      return response({ outcome: "applied", revision: 2 });
    }
    return path.endsWith("/run-a")
      ? source()
      : response({
          base: newBase,
          draft: { base_token: base, revision: 1, content: contents },
        });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  await screen.findByText(/本标签输入仍保留/);
  expect(
    fetchMock.mock.calls.filter(([, o]) => o?.method === "PUT"),
  ).toHaveLength(0);
  fireEvent.click(screen.getByRole("button", { name: "基于最新草稿继续编辑" }));
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText("草稿已同步。");
});

it.each([false, true])(
  "handles navigation on initial draft 503 with unresolved marker=%s",
  async (unknownMarker) => {
    if (unknownMarker)
      writeMarker("run-a", { owner: "owner-a", key: "unknown-operation" });
    const { App } = await import("./App");
    const { MemoryRouter, useLocation } = await import("react-router");
    function LocationProbe() {
      const location = useLocation();
      return <output data-testid="location">{location.pathname}</output>;
    }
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
          error_code: null,
          result: { items: originals, source: "synthetic_stub" },
        },
      ],
    };
    vi.stubGlobal(
      "fetch",
      vi.fn((path: string) => {
        if (path === "/api/auth/me")
          return response({
            id: "owner-a",
            username: "user",
            role: "user",
            expires_at: new Date(Date.now() + 3600000).toISOString(),
          });
        if (path.endsWith("/draft"))
          return response({ detail: "草稿服务暂不可用" }, 503);
        return response(run);
      }),
    );
    render(
      <MemoryRouter initialEntries={["/runs/run-a"]}>
        <App />
        <LocationProbe />
      </MemoryRouter>,
    );
    fireEvent.click(
      await screen.findByRole("tab", { name: "人工复核" }),
    );
    expect(
      await screen.findByText(/草稿服务暂不可用，已暂停编辑/),
    ).toBeTruthy();
    expect(screen.getByText("研究运行结果")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "返回上一级" }));
    if (unknownMarker) {
      expect(
        screen.queryByRole("dialog", { name: "草稿服务不可用时离开" }),
      ).toBeNull();
      expect(screen.getByTestId("location").textContent).toBe("/runs/run-a");
      return;
    }
    expect(
      screen.getByRole("dialog", { name: "草稿服务不可用时离开" }),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "留在此处" }));
    expect(screen.getByTestId("location").textContent).toBe("/runs/run-a");
    fireEvent.click(screen.getByRole("button", { name: "返回上一级" }));
    fireEvent.click(screen.getByRole("button", { name: "确认离开" }));
    await waitFor(() =>
      expect(screen.getByTestId("location").textContent).toBe(
        "/records/record-a",
      ),
    );
    expect(screen.queryByText("身份服务暂不可用。")).toBeNull();
  },
);

it.each([401, 503])(
  "retains the original operation across %s and same-account revalidation",
  async (status) => {
    let writes = 0;
    const fetchMock = vi.fn((path: string, options?: RequestInit) => {
      if (options?.method === "PUT") {
        writes++;
        return writes === 1
          ? response({ detail: "服务暂不可用" }, status)
          : response({ outcome: "applied", revision: 3 });
      }
      if (path.includes("/draft-operations/")) return response({}, 404);
      return path.endsWith("/run-a")
        ? source()
        : response({ base, draft: null });
    });
    vi.stubGlobal("fetch", fetchMock);
    mount();
    fireEvent.change(await screen.findByLabelText("肺不张的人工解释"), {
      target: { value: "过期待恢复" },
    });
    fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
    await waitFor(() =>
      expect(screen.queryByDisplayValue("过期待恢复")).toBeNull(),
    );
    fireEvent.click(screen.getByRole("button", { name: "同号重验" }));
    await screen.findByText(/同步结果未知/);
    expect(
      (screen.getByLabelText("肺不张的人工解释") as HTMLTextAreaElement).value,
    ).toBe("过期待恢复");
    fireEvent.click(screen.getByRole("button", { name: "重放原操作" }));
    await screen.findByText("草稿已同步。");
    const calls = fetchMock.mock.calls.filter(([, o]) => o?.method === "PUT");
    expect(calls).toHaveLength(2);
    expect(calls[0][1]?.headers).toEqual(calls[1][1]?.headers);
    expect(calls[0][1]?.body).toEqual(calls[1][1]?.body);
  },
);

it("can send a new explicit sync after suspend and same-owner authorization", async () => {
  let writes = 0;
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "PUT") {
      writes++;
      return response({ outcome: "applied", revision: 5 });
    }
    return path.endsWith("/run-a") ? source() : response({ base, draft: null });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.change(await screen.findByLabelText("肺不张的人工解释"), {
    target: { value: "重验后的输入" },
  });
  fireEvent.click(screen.getByRole("button", { name: "暂停身份" }));
  fireEvent.click(screen.getByRole("button", { name: "同号重验" }));
  await screen.findByDisplayValue("重验后的输入");
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText("草稿已同步。");
  expect(writes).toBe(1);
});

it("shows a recoverable preparation error without sending when cloning fails", async () => {
  const fetchMock = vi.fn((path: string, options?: RequestInit) =>
    options?.method === "PUT"
      ? response({ outcome: "applied", revision: 1 })
      : path.endsWith("/run-a")
        ? source()
        : response({ base, draft: null }),
  );
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.change(await screen.findByLabelText("肺不张的人工解释"), {
    target: { value: "未发送内容" },
  });
  vi.stubGlobal("structuredClone", () => {
    throw new Error("clone failed");
  });
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText(/无法准备同步操作/);
  expect(
    fetchMock.mock.calls.filter(([, o]) => o?.method === "PUT"),
  ).toHaveLength(0);
  fireEvent.click(screen.getByRole("button", { name: "重新查询草稿" }));
  expect(
    ((await screen.findByLabelText("肺不张的人工解释")) as HTMLTextAreaElement)
      .value,
  ).toBe("未发送内容");
});

it("does not call later edits synchronized when the earlier frozen write completes", async () => {
  let resolveWrite: (value: Response) => void = () => {};
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "PUT")
      return new Promise<Response>((resolve) => {
        resolveWrite = resolve;
      });
    return path.endsWith("/run-a") ? source() : response({ base, draft: null });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  const field = await screen.findByLabelText("肺不张的人工解释");
  fireEvent.change(field, { target: { value: "第一份" } });
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  fireEvent.change(field, { target: { value: "写入期间的新内容" } });
  resolveWrite(
    new Response(JSON.stringify({ outcome: "applied", revision: 7 })),
  );
  await screen.findByText(/有未同步内容/);
  expect((field as HTMLTextAreaElement).value).toBe("写入期间的新内容");
  const sent = fetchMock.mock.calls.find(([, o]) => o?.method === "PUT");
  expect(JSON.parse(String(sent?.[1]?.body)).items.E1.text).toBe("第一份");
});

it("after refresh does not invent a new operation when the original receipt is absent", async () => {
  let writes = 0;
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "PUT") {
      writes++;
      return Promise.reject(new Error("lost"));
    }
    if (path.includes("/draft-operations/")) return response({}, 404);
    return path.endsWith("/run-a") ? source() : response({ base, draft: null });
  });
  vi.stubGlobal("fetch", fetchMock);
  const first = mount();
  fireEvent.change(await screen.findByLabelText("肺不张的人工解释"), {
    target: { value: "刷新前未确认" },
  });
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText(/同步结果未知/);
  first.unmount();
  mount();
  await screen.findByText(/同步结果未知/);
  expect(screen.queryByRole("button", { name: "重放原操作" })).toBeNull();
  expect(screen.queryByRole("button", { name: "同步草稿" })).toBeNull();
  expect(writes).toBe(1);
});

it("masks local content on draft 503 while retaining the unknown original operation", async () => {
  let writes = 0;
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "PUT") {
      writes++;
      return response({ detail: "草稿服务暂不可用" }, 503);
    }
    if (path.includes("/draft-operations/")) return response({}, 404);
    return path.endsWith("/run-a") ? source() : response({ base, draft: null });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.change(await screen.findByLabelText("肺不张的人工解释"), {
    target: { value: "待核实的文字" },
  });
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText(/同步结果未知，草稿服务暂不可用/);
  expect(screen.queryByDisplayValue("待核实的文字")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "查询原操作" }));
  await screen.findByText(/同步结果未知；先查询原操作/);
  expect(
    (screen.getByLabelText("肺不张的人工解释") as HTMLTextAreaElement).value,
  ).toBe("待核实的文字");
  expect(writes).toBe(1);
});

it("treats a definite validation rejection as failed without losing input", async () => {
  let writes = 0;
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "PUT") {
      writes++;
      return writes === 1
        ? response({ detail: "invalid" }, 422)
        : response({ outcome: "applied", revision: 11 });
    }
    return path.endsWith("/run-a") ? source() : response({ base, draft: null });
  });
  vi.stubGlobal("fetch", fetchMock);
  mount();
  fireEvent.change(await screen.findByLabelText("肺不张的人工解释"), {
    target: { value: "需要保留" },
  });
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText(/同步请求被拒绝/);
  expect(
    (screen.getByLabelText("肺不张的人工解释") as HTMLTextAreaElement).value,
  ).toBe("需要保留");
  fireEvent.click(screen.getByRole("button", { name: "同步草稿" }));
  await screen.findByText("草稿已同步。");
  expect(writes).toBe(2);
});

it("synchronizes a selected summary even when restored content has reordered fields", async () => {
  let written: DraftContent | undefined;
  const item = {
    id: "source-one", kind: "answer", run_id: "run-a", body_key: "machine:base", body_label: "机器原稿", turn_id: "turn-a",
    text: "合成回答", references: ["E3"], evidence: [{reference:"E3", label:"积液", score:null}], knowledge_refs: [],
  };
  const restored = {note:"旧备注", items:Object.fromEntries(originals.map(o=>[o.reference,{reason:"",opinion:"未复核",text:null}]))};
  vi.stubGlobal("fetch", vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "PUT") {
      const body = JSON.parse(String(options.body));
      written = {items:body.items,note:body.note,summary:body.summary};
      return response({outcome:"applied",revision:2});
    }
    if (path.endsWith("/run-a")) return source();
    if (path.endsWith("/draft")) return response({base,draft:{base_token:base,revision:1,content:restored}});
    return response({},404);
  }));
  mount();
  await screen.findByText("草稿已同步。");
  const detail = {owner:"owner-a",runId:"run-a",item,action:"add",handled:false};
  fireEvent(window, new CustomEvent("vision-summary-change", {detail}));
  expect(detail.handled).toBe(true);
  expect(await screen.findByText("合成回答")).toBeTruthy();
  fireEvent.click(screen.getByRole("button",{name:"同步草稿"}));
  await screen.findByText("草稿已同步。");
  expect(written?.summary).toEqual([item]);
});
