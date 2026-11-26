// @vitest-environment jsdom
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { Followups } from "./Followups";
import { useEffect } from "react";
import { DraftMemoryProvider, useDraftMemory } from "./DraftMemory";

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", class {
    observe() {}
    unobserve() {}
    disconnect() {}
  });
});
async function chooseSavedVersion() {
  fireEvent.mouseDown(screen.getByRole("combobox", { name: "正文依据" }));
  fireEvent.click(await screen.findByRole("option", { name: "已保存版本 v1" }));
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});
const props = {
  runId: "run-1",
  ready: true,
  onEvidence: vi.fn(),
  onIdentityFailure: vi.fn(),
};
const json = (value: unknown) =>
  new Response(JSON.stringify(value), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

it.each(["qwen", "knowledge"] as const)("acknowledges a slow %s send before the server returns", async mode => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const question = "E1 的肺不张是什么意思？";
  let reply!: (response: Response) => void;
  const post = new Promise<Response>(resolve => { reply = resolve; });
  let operation: string | null = null;
  let postedMode: string | undefined;
  let status: "pending" | "succeeded" | undefined;
  const mock = vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith("/followup-modes")) return json({
      run_id: "run-1", composer: "five-label-v1", vision_knowledge: true,
      modes: { qwen: "ready", knowledge: "ready" },
    });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    if (options?.method === "POST") {
      operation = new Headers(options.headers).get("Idempotency-Key");
      postedMode = JSON.parse(String(options.body)).mode;
      return post;
    }
    const items = status ? [{
      ...binding, id: "turn", operation_id: operation, question, status, requested_mode: mode,
      ...(status === "succeeded" ? { executed_mode: mode, answer: { text: "已完成的示例回答", references: [] } } : {}),
    }] : [];
    return url.endsWith("/record-followups") ? json({ record_id: "record", next_cursor: null, items })
      : json({ ...binding, items });
  });
  vi.stubGlobal("fetch", mock);
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  await screen.findByText("知识增强可用");
  if (mode === "knowledge") fireEvent.click(screen.getByRole("button", { name: "知识增强" }));
  fireEvent.change(screen.getByLabelText("输入问题"), { target: { value: question } });
  const send = screen.getByRole<HTMLButtonElement>("button", { name: "发送问题" });
  fireEvent.click(send);
  expect(await screen.findByText("正在提交问题…")).toBeTruthy();
  expect(send.disabled).toBe(true);
  fireEvent.click(send);
  expect(postedMode).toBe(mode);
  expect(mock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(1);
  status = "pending";
  await act(async () => reply(json({ id: "turn", created: true })));
  await screen.findByText(mode === "qwen" ? "Qwen 正在处理，问题已保存…" : "知识增强正在处理，问题已保存…");
  expect(screen.queryByText("正在提交问题…")).toBeNull();
  status = "succeeded";
  await screen.findByText("已完成的示例回答", {}, { timeout: 4000 });
  expect(screen.queryByText(/正在处理，问题已保存/)).toBeNull();
  expect(mock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(1);
});

it("renders new knowledge previews while the record timeline is behind the current body", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const question = "什么是胸腔积液？什么是气胸？";
  const listeners: TestEvents[] = [];
  let status: "idle" | "pending" | "succeeded" = "idle";
  let recordHasTurn = false;
  let operation: string | null = null;
  class TestEvents {
    onmessage: ((message: { data: string }) => void) | null = null;
    close = vi.fn();
    constructor(public url: string) { listeners.push(this); }
    event(eventStatus: string, preview = "") {
      this.onmessage?.({ data: JSON.stringify({ operation_id: operation, status: eventStatus, preview }) });
    }
  }
  vi.stubGlobal("EventSource", TestEvents);
  const mock = vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith("/followup-modes")) return json({
      run_id: "run-1", composer: "five-label-v1", vision_knowledge: true, followup_events: true,
      modes: { qwen: "ready", knowledge: "ready" },
    });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    if (options?.method === "POST") {
      operation = new Headers(options.headers).get("Idempotency-Key");
      status = "pending";
      return json({ id: "turn", created: true });
    }
    const items = status === "idle" ? [] : [{
      ...binding, id: "turn", operation_id: operation, question, requested_mode: "knowledge",
      vision_knowledge: true, status: status === "pending" ? "awaiting_receipt" : status,
      ...(status === "succeeded" ? { executed_mode: "knowledge", answer: { text: "已核对终态", references: [] } } : {}),
    }];
    return url.endsWith("/record-followups")
      ? json({ record_id: "record", next_cursor: null, items: recordHasTurn ? items.map(turn => ({
        ...turn, status: status === "pending" ? "pending" : turn.status,
      })) : [] })
      : json({ ...binding, items });
  });
  vi.stubGlobal("fetch", mock);
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  await screen.findByText("知识增强可用");
  fireEvent.click(screen.getByRole("button", { name: "知识增强" }));
  fireEvent.change(screen.getByLabelText("输入问题"), { target: { value: question } });
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await waitFor(() => expect(listeners).toHaveLength(1));
  await act(async () => {});
  act(() => listeners[0].event("pending", "第一段知识正文"));
  expect((await screen.findByLabelText("正在生成的回答")).textContent).toBe("第一段知识正文");
  recordHasTurn = true;
  act(() => window.dispatchEvent(new Event("focus")));
  await screen.findByText("知识增强正在处理，问题已保存…");
  expect(within(screen.getByLabelText("影像对话消息")).getAllByText(question)).toHaveLength(1);
  expect(screen.getByLabelText("正在生成的回答").textContent).toBe("第一段知识正文");
  act(() => listeners[0].event("pending", "第一段知识正文\n\n第二段知识正文"));
  expect((await screen.findByLabelText("正在生成的回答")).textContent).toContain("第二段知识正文");
  status = "succeeded";
  act(() => listeners[0].event("succeeded"));
  expect(await screen.findByText("已核对终态")).toBeTruthy();
  expect(screen.queryByLabelText("正在生成的回答")).toBeNull();
  expect(mock.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(1);
});

it.each(["qwen", "knowledge_503", "knowledge_busy"] as const)("refreshes in-progress %s without posting", async scenario => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const operation = "8f76349b-bbd4-4ab1-8e70-42a123a51427";
  const mode = scenario === "qwen" ? "qwen" : "knowledge";
  let receiptCalls = 0;
  let complete = false;
  let finishReceipt!: (response: Response) => void;
  const outstandingReceipt = new Promise<Response>(resolve => { finishReceipt = resolve; });
  const listeners: TestEvents[] = [];
  class TestEvents {
    onmessage: ((message: { data: string }) => void) | null = null;
    close = vi.fn();
    constructor(public url: string) { listeners.push(this); }
    content(text: string) {
      this.onmessage?.({ data: JSON.stringify({ operation_id: operation, status: "pending", preview: text }) });
    }
  }
  vi.stubGlobal("EventSource", TestEvents);
  const mock = vi.fn(async (url: string, options?: RequestInit) => {
    if (options?.method === "POST") throw Error("Unexpected submission");
    if (url.endsWith("/followup-modes")) return json({
      run_id: "run-1", composer: "five-label-v1", followup_events: true,
      modes: { qwen: "ready", knowledge: "ready" },
    });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    const awaiting = { ...binding, id: "turn", operation_id: operation, question: "术语是什么？",
      requested_mode: mode, status: mode === "knowledge" ? "awaiting_receipt" : "pending",
      vision_knowledge: mode === "knowledge" };
    const finished = { ...awaiting, status: "succeeded", answer: { text: "已核对终态", references: [] } };
    if (url.includes(`/followup-receipts/${operation}?`)) {
      receiptCalls++;
      if (receiptCalls === 1 && scenario === "knowledge_busy") return outstandingReceipt;
      if (receiptCalls === 1) return new Response(null, { status: 503 });
      complete = true;
      return json({ operation_id: operation, status: "succeeded", turn: finished });
    }
    const items = [complete ? finished : awaiting];
    return url.endsWith("/record-followups") ? json({ record_id: "record", next_cursor: null, items })
      : json({ ...binding, items });
  });
  vi.stubGlobal("fetch", mock);
  const page = () => <MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>;
  const first = render(page());
  await waitFor(() => expect(listeners).toHaveLength(1));
  act(() => listeners[0].content("第一段"));
  expect(await screen.findByText("第一段")).toBeTruthy();
  first.unmount();
  expect(listeners[0].close).toHaveBeenCalled();
  render(page());
  await waitFor(() => expect(listeners).toHaveLength(2));
  expect(listeners[1].url).toBe(listeners[0].url);
  expect(listeners[1].url).toContain(`/followup-events/${operation}?`);
  act(() => listeners[1].content("第一段\n\n第二段"));
  expect(await screen.findByText("第一段 第二段")).toBeTruthy();
  if (mode === "knowledge") {
    if (scenario === "knowledge_busy") {
      fireEvent.click(screen.getByRole("button", { name: "查看原操作回执" }));
      await waitFor(() => expect(receiptCalls).toBe(1));
    }
    act(() => listeners[1].onmessage?.({ data: JSON.stringify({ operation_id: operation, status: "receipt_ready" }) }));
    if (scenario === "knowledge_busy") {
      await act(async () => finishReceipt(json({
        operation_id: operation, status: "awaiting_receipt",
        turn: { ...binding, id: "turn", operation_id: operation, status: "awaiting_receipt",
          question: "术语是什么？", requested_mode: mode, vision_knowledge: true },
      })));
    }
    await screen.findByText("已核对终态");
    expect(receiptCalls).toBe(2);
  }
  expect(mock.mock.calls.some(([, options]) => options?.method === "POST")).toBe(false);
});

it("suggestion is editable, explicit submission creates one local turn", async () => {
  let posts = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, options?: RequestInit) => {
      const path = String(input);
      if (path.endsWith("/revisions"))
        return json({ items: [], next_cursor: null });
      if (options?.method === "POST") {
        posts++;
        return json({ id: "turn", created: true });
      }
      return json({
        run_id: "run-1",
        base: "machine",
        body_key: "machine:test",
        label: "机器原稿",
        items: posts
          ? [
              {
                id: "turn",
                operation_id: op,
                question: "E1 来源？",
                status: "succeeded",
                answer: { text: "未经校准", references: ["E1"] },
              },
            ]
          : [],
      });
    }),
  );
  const op = "id-fixed";
  vi.stubGlobal("crypto", { randomUUID: () => op });
  render(<Followups {...props} />);
  await screen.findByText("当前正文还没有追问。");
  fireEvent.click(screen.getByText("快捷提问"));
  fireEvent.click(screen.getByRole("button", { name: "问 E1 分数" }));
  expect(posts).toBe(0);
  fireEvent.change(screen.getByLabelText("输入问题"), {
    target: { value: "E1 来源？" },
  });
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await screen.findByText("未经校准");
  expect(screen.queryByRole("button", { name: "复制回答" })).toBeNull();
  expect(posts).toBe(1);
  fireEvent.click(screen.getByRole("button", { name: "查看 E1 依据" }));
  expect(props.onEvidence).toHaveBeenCalledWith("E1");
});

it("switches saved versions without reusing the earlier conversation", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input);
      if (path.endsWith("/revisions"))
        return json({ items: [{ id: "v1", number: 1 }], next_cursor: null });
      const base = path.includes("base=v1") ? "v1" : "machine";
      return json({
        run_id: "run-1",
        base,
        label: base === "v1" ? "已保存版本 v1" : "机器原稿",
        items:
          base === "v1"
            ? []
            : [
                {
                  id: "t",
                  operation_id: "o",
                  question: "机器问题",
                  status: "succeeded",
                  answer: { text: "机器回答", references: ["E1"] },
                },
              ],
      });
    }),
  );
  render(<Followups {...props} />);
  await screen.findByText("机器回答");
  await chooseSavedVersion();
  await screen.findByText("当前正文还没有追问。");
  expect(screen.queryByText("机器回答")).toBeNull();
});

it("restores the selected saved version after remount", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input);
      if (path.endsWith("/revisions"))
        return json({ items: [{ id: "v1", number: 1 }], next_cursor: null });
      const base = path.includes("base=v1") ? "v1" : "machine";
      return json({
        run_id: "run-1",
        base,
        body_key: `${base}:test`,
        label: base === "v1" ? "已保存版本 v1" : "机器原稿",
        items: [],
      });
    }),
  );
  const view = render(<Followups {...props} />);
  await chooseSavedVersion();
  await screen.findByText(/当前依据：已保存版本 v1/);
  view.unmount();
  render(<Followups {...props} />);
  await screen.findByText(/当前依据：已保存版本 v1/);
  expect(within(screen.getByRole("combobox", { name: "正文依据" }).closest(".ant-select")!).getByTitle("已保存版本 v1")).toBeTruthy();
});

it("keeps the same operation identity when an acknowledgement is lost", async () => {
  const keys: string[] = [];
  let accepted = false;
  vi.stubGlobal("crypto", { randomUUID: () => "same-operation" });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, options?: RequestInit) => {
      const path = String(input);
      if (path.endsWith("/revisions"))
        return json({ items: [], next_cursor: null });
      if (options?.method === "POST") {
        keys.push(
          (options.headers as Record<string, string>)["Idempotency-Key"],
        );
        if (keys.length === 1) throw Error("network lost");
        accepted = true;
        return json({ id: "t", created: true });
      }
      return json({
        run_id: "run-1",
        base: "machine",
        body_key: "machine:test",
        label: "机器原稿",
        items: accepted
          ? [
              {
                id: "t",
                operation_id: "same-operation",
                question: "E1 来源",
                status: "succeeded",
                answer: { text: "本地回答", references: ["E1"] },
              },
            ]
          : [],
      });
    }),
  );
  const view = render(<Followups {...props} />);
  await screen.findByText("当前正文还没有追问。");
  fireEvent.change(screen.getByLabelText("输入问题"), {
    target: { value: "E1 来源" },
  });
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await screen.findByText(/上次操作回执未确认/);
  view.unmount();
  render(<Followups {...props} />);
  await screen.findByText(/上次操作回执未确认/);
  fireEvent.click(screen.getByRole("button", { name: "恢复上次未确认的问题" }));
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await screen.findByText("本地回答");
  expect(keys).toEqual(["same-operation", "same-operation"]);
});

it("keeps unsent text across shared entry changes and opens the conversation on send", async () => {
  const sent = vi.fn();
  vi.stubGlobal("crypto", { randomUUID: () => "shared-operation" });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, options?: RequestInit) => {
      if (String(input).endsWith("/revisions"))
        return json({ items: [], next_cursor: null });
      if (options?.method === "POST") return json({ id: "new", created: true });
      return json({
        run_id: "run-1",
        base: "machine",
        body_key: "machine:test",
        label: "机器原稿",
        items: [],
      });
    }),
  );
  const view = render(
    <Followups {...props} conversationOpen={false} onSent={sent} />,
  );
  await screen.findByLabelText("输入问题");
  fireEvent.change(screen.getByLabelText("输入问题"), {
    target: { value: "肺不张是什么意思？" },
  });
  view.rerender(<Followups {...props} conversationOpen={true} onSent={sent} />);
  expect((screen.getByLabelText("输入问题") as HTMLTextAreaElement).value).toBe(
    "肺不张是什么意思？",
  );
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  expect(sent).toHaveBeenCalledTimes(1);
});

it("retries the exact saved K snapshot after a read failure", async () => {
  vi.stubGlobal("matchMedia", (media: string) => ({
    media,
    matches: false,
    addEventListener() {},
    removeEventListener() {},
    addListener() {},
    removeListener() {},
    dispatchEvent() {
      return false;
    },
  }));
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  let reads = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input);
      if (path.endsWith("/revisions"))
        return json({ items: [], next_cursor: null });
      if (path.includes("/knowledge/K1")) {
        reads++;
        if (reads === 1) return new Response("", { status: 503 });
        return json({
          snapshot: {
            reference: "K1",
            corpus_version: "frozen-v1",
            catalog_sha256: "a".repeat(64),
            entry: {
              excerpt: { text: "保存的原句" },
              source: {
                title: "来源",
                organization: "机构",
                version: "版次",
                location: "定位",
                url: "https://example.org/source",
              },
              license: { name: "许可", url: "https://example.org/license" },
            },
          },
        });
      }
      return json({
        run_id: "run-1",
        base: "machine",
        label: "机器原稿",
        items: [
          {
            id: "turn",
            operation_id: "op",
            question: "概念",
            status: "succeeded",
            answer: { text: "通用知识", references: ["K1"] },
          },
        ],
      });
    }),
  );
  render(<Followups {...props} />);
  fireEvent.click(await screen.findByRole("button", { name: "查看 K1 原文" }));
  await screen.findByText("原文快照读取失败。");
  fireEvent.click(screen.getByRole("button", { name: "重查原文" }));
  await screen.findByText("保存的原句");
  expect(screen.getByText(/frozen-v1/)).toBeTruthy();
  expect(reads).toBe(2);
});

it("closes the source drawer immediately and ignores a late earlier reference", async () => {
  vi.stubGlobal("matchMedia", (media: string) => ({
    media,
    matches: false,
    addEventListener() {},
    removeEventListener() {},
    addListener() {},
    removeListener() {},
    dispatchEvent() {
      return false;
    },
  }));
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  let release!: (r: Response) => void;
  const snapshot = (reference: string, text: string) => ({
    snapshot: {
      reference,
      corpus_version: "v1",
      catalog_sha256: "a".repeat(64),
      entry: {
        excerpt: { text },
        source: {
          title: "来源",
          organization: "机构",
          version: "版次",
          location: "位置",
          url: "https://example.org/",
        },
        license: { name: "许可", url: "https://example.org/license" },
      },
    },
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input);
      if (path.endsWith("/revisions"))
        return json({ items: [], next_cursor: null });
      if (path.includes("/knowledge/K1"))
        return new Promise<Response>((r) => {
          release = r;
        });
      if (path.includes("/knowledge/K2"))
        return json(snapshot("K2", "第二条原文"));
      return json({
        run_id: "run-1",
        base: "machine",
        label: "机器原稿",
        items: [
          {
            id: "turn",
            operation_id: "op",
            question: "知识",
            status: "succeeded",
            answer: { text: "说明", references: ["K1", "K2"] },
          },
        ],
      });
    }),
  );
  render(<Followups {...props} />);
  fireEvent.click(await screen.findByRole("button", { name: "查看 K1 原文" }));
  fireEvent.click(
    screen.getByRole("button", { name: "查看 K2 原文", hidden: true }),
  );
  await screen.findByText("第二条原文");
  release(json(snapshot("K1", "迟到原文")));
  await screen.findByText("第二条原文");
  expect(screen.queryByText("迟到原文")).toBeNull();
  const close = document.querySelector<HTMLButtonElement>(".ant-drawer-close");
  expect(close).not.toBeNull();
  fireEvent.click(close!);
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

it("does not apply a late submission receipt after switching body identity", async () => {
  let release!: (value: Response) => void;
  vi.stubGlobal("crypto", { randomUUID: () => "late-operation" });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, options?: RequestInit) => {
      const path = String(input);
      if (path.endsWith("/revisions"))
        return json({ items: [{ id: "v1", number: 1 }], next_cursor: null });
      if (options?.method === "POST")
        return new Promise<Response>((resolve) => {
          release = resolve;
        });
      const base = path.includes("base=v1") ? "v1" : "machine";
      return json({
        run_id: "run-1",
        base,
        body_key: `${base}:test`,
        label: base === "v1" ? "已保存版本 v1" : "机器原稿",
        items: [],
      });
    }),
  );
  render(<Followups {...props} />);
  await screen.findByText("当前正文还没有追问。");
  fireEvent.change(screen.getByLabelText("输入问题"), {
    target: { value: "E1 的分数" },
  });
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await chooseSavedVersion();
  await screen.findByText(/当前依据：已保存版本 v1/);
  fireEvent.change(screen.getByLabelText("输入问题"), {
    target: { value: "新版本独立输入" },
  });
  release(json({ id: "old", created: true }));
  await waitFor(() =>
    expect(
      (screen.getByLabelText("输入问题") as HTMLTextAreaElement).value,
    ).toBe("新版本独立输入"),
  );
  expect(within(screen.getByRole("combobox", { name: "正文依据" }).closest(".ant-select")!).getByTitle("已保存版本 v1")).toBeTruthy();
});

it("pages an owned record conversation and opens a frozen quote from an earlier run", async () => {
  const { MemoryRouter } = await import("react-router");
  const quote = {
    run_id: "older-run", base: "machine", kind: "body" as const, reference: "E1",
    text: "原句", start: 1, end: 3, body_sha256: "0".repeat(64),
    record_id: "record", body_key: "machine:old", label: "机器原稿",
  };
  const earlier = {
    id: "earlier", run_id: "older-run", run_number: 1, label: "机器原稿", created_at: "2026-11-18",
    question: "更早的问题", status: "succeeded", answer: { text: "更早的回答", references: [] },
    quotes: [quote],
  };
  let pageReads = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url.endsWith("/quotes/0")) return json({ quote: { ...quote, body: "这原句可回访。" } });
    if (url.includes("record-followups?")) return json({ record_id: "record", items: [earlier], next_cursor: null });
    if (url.endsWith("record-followups")) {
      pageReads++;
      return json({ record_id: "record", items: [{
        ...earlier, id: "current", run_id: "run-1", run_number: 2, question: "当前问题", quotes: [], created_at: "2026-11-19",
      }], next_cursor: "page-2" });
    }
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    return json({ run_id: "run-1", base: "machine", label: "机器原稿", items: [] });
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  expect(await screen.findByText("当前问题")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "查看更早对话" }));
  expect(await screen.findByText("更早的问题")).toBeTruthy();
  expect(Array.from(document.querySelectorAll(".followup-thread time"), item => item.getAttribute("datetime")))
    .toEqual(["2026-11-18", "2026-11-19"]);
  expect(screen.getByRole("link", { name: "打开来源运行" }).getAttribute("href")).toBe("/runs/older-run");
  const input = screen.getByRole<HTMLTextAreaElement>("textbox", { name: "输入问题" });
  fireEvent.change(input, { target: { value: "尚未发送的草稿" } });
  fireEvent.click(screen.getByRole("button", { name: /回到原句/ }));
  await waitFor(() => expect(document.querySelector(".ant-drawer mark")?.textContent).toBe("原句"));
  fireEvent.click(document.querySelector(".ant-drawer-close")!);
  fireEvent.focus(window);
  await waitFor(() => expect(pageReads).toBeGreaterThan(1));
  expect(screen.getByRole("textbox", { name: "输入问题" })).toBe(input);
  expect(input.value).toBe("尚未发送的草稿");
  fireEvent.change(input, { target: { value: "继续输入" } });
  expect(input.value).toBe("继续输入");
});

it("keeps the same composer while an authenticated account is revalidated", async () => {
  const { MemoryRouter } = await import("react-router");
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url.endsWith("/record-followups")) return json({ record_id: "record", items: [], next_cursor: null });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    if (url.endsWith("/followup-bases")) return json({ run_id: "run-1", current: null, history: [] });
    return json({ run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿", items: [] });
  }));
  function Session() {
    const { authorize, suspend } = useDraftMemory()!;
    useEffect(() => authorize("reviewer"), [authorize]);
    return <>
      <button onClick={suspend}>暂时验证</button>
      <button onClick={() => authorize("reviewer")}>验证完成</button>
      <Followups {...props} recordId="record" />
    </>;
  }
  render(<MemoryRouter><DraftMemoryProvider><Session /></DraftMemoryProvider></MemoryRouter>);
  const input = await screen.findByRole<HTMLTextAreaElement>("textbox", { name: "输入问题" });
  fireEvent.change(input, { target: { value: "保留这条未发送问题" } });
  fireEvent.click(screen.getByRole("button", { name: "暂时验证" }));
  expect(screen.getByRole("textbox", { name: "输入问题" })).toBe(input);
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "发送问题" }).disabled).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "验证完成" }));
  await waitFor(() => expect(screen.getByRole<HTMLButtonElement>("button", { name: "发送问题" }).disabled).toBe(false));
  expect(screen.getByRole("textbox", { name: "输入问题" })).toBe(input);
  expect(input.value).toBe("保留这条未发送问题");
});

it("keeps local sending available when the knowledge mode is unconfigured and shows generated sources", async () => {
  const { MemoryRouter } = await import("react-router");
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith("/followup-modes")) return json({
      run_id: "run-1", modes: { qwen: "isolated", knowledge: "not_configured" },
    });
    if (url.endsWith("/record-followups")) return json({ record_id: "record", next_cursor: null, items: [{
      id: "previous", question: "以前的知识问题", run_id: "run-1",
      requested_mode: "knowledge", executed_mode: "knowledge", generation_origin: "isolated",
      status: "succeeded", answer: {
        text: "E4 是本次模型响应。[K1] 保留研究使用边界。", references: ["E4"],
        evidence: [{ reference: "E4", label: "气胸", score: 0.6 }],
        literature: [{ id: "K1", title: "研究资料", excerpt: "原始文献片段。", url: "https://example.org/test", version: "fixture" }],
      },
    }] });
    if (options?.method === "POST") {
      calls.push(JSON.parse(String(options.body)).mode ?? "local");
      return json({ id: "saved" });
    }
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    return json({ run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿", items: [] });
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  const literature = await screen.findByRole("button", { name: /研究资料/  });
  expect(screen.getByRole("region", { name: "本次 Evidence" })).toBeTruthy();
  expect(screen.queryByRole("region", { name: "获准文献" })).toBeNull();
  expect(screen.queryByText("原始文献片段。")).toBeNull();
  fireEvent.click(literature);
  const literatureDrawer = await screen.findByRole("dialog", { name: "知识增强原文" });
  expect(within(literatureDrawer).getByText("原始文献片段。")).toBeTruthy();
  fireEvent.click(within(literatureDrawer).getByRole("button", { name: /关闭|Close/ }));
  expect(await screen.findByText("当前为隔离测试服务。")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "知识增强" }));
  expect(screen.getByText("知识增强未启用")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "依据与检索详情" })).toBeNull();
  fireEvent.click(screen.getByText("本图资料"));
  fireEvent.click(await screen.findByRole("button", { name: "查看 E4 气胸的依据" }));
  fireEvent.change(screen.getByRole("textbox", { name: "输入问题" }), { target: { value: "核对 E4" } });
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await waitFor(() => expect(calls).toEqual(["qwen"]));
  expect(await screen.findByText("以前的知识问题")).toBeTruthy();
});

it.each([
  { sample: true, approved: true, denied: false },
  { sample: false, approved: true, denied: false },
  { sample: true, approved: false, denied: false },
  { sample: true, approved: true, denied: true },
])("scopes the E3 panel to a registered and approved run (%o)", async ({ sample, approved, denied }) => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const citation = {
    id: "C1", filename: "合成资料.pdf", page_start: 2, page_end: 2, section_label: "定义",
    assistant_message_id: 1, excerpt_sha256: "fixture",
    source_generation: "fixture", source_revision: 1,
  };
  const firstTurn = {
    ...binding, operation_id: "first", status: "completed", intent: "definition",
    evidence: { score: 0.4 }, answer: { text: "先前的固定知识回答", literature: [citation] },
  };
  const fetcher = vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith("/followup-modes")) return json({
      run_id: "run-1", modes: { qwen: "not_configured", knowledge: "not_configured" }, e3_pilot: approved,
    });
    if (url.endsWith("/record-followups")) return json({ record_id: "record", next_cursor: null,
      items: sample && approved && !denied ? [{ ...binding, id: "first", source: "e3", status: "completed",
        question: "第一次固定提问", e3: firstTurn }] : [] });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    if (url.includes("/e3-pilot?")) {
      if (denied) return new Response("{}", { status: 403 });
      return json({ ...binding, read_only: false, items: [firstTurn] });
    }
    if (url.endsWith("/e3-pilot/first/sources/C1")) return json({ citation, excerpt: "回读的合成 PDF 片段" });
    if (options?.method === "POST") return json({ id: "local-turn" });
    return json({ ...binding, trials_configured: false, items: [] });
  });
  vi.stubGlobal("fetch", fetcher);
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  await screen.findByRole("button", { name: "知识增强" });
  expect(screen.queryByText("E3 知识增强（固定问题）")).toBeNull();
  if (sample && approved && !denied) {
    expect(await screen.findByText("先前的固定知识回答")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /合成资料\.pdf/ }));
    expect(await screen.findByText("回读的合成 PDF 片段")).toBeTruthy();
  }
  expect(fetcher.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(0);

});

it("keeps basis, suggestions and submission aligned after switching E3 to E4", async () => {
  const sent: unknown[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
    if (options?.method === "POST") {
      sent.push(JSON.parse(String(options.body)));
      return json({ id: "turn" });
    }
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    return json({ run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿", items: [] });
  }));
  const { rerender } = render(<Followups {...props} questionTarget="E3" />);
  await screen.findByText("当前正文还没有追问。");
  fireEvent.click(screen.getByText("快捷提问"));
  fireEvent.click(screen.getByRole("button", { name: "问 E3 分数" }));
  rerender(<Followups {...props} questionTarget="E4" />);
  fireEvent.click(screen.getByRole("button", { name: "问 E4 分数" }));
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  expect(sent).toEqual([{ base: "machine", body_key: "machine:key", question: "本图 E4 的分数和模型来源是什么？" }]);

});

it("keeps ordinary Qwen usable and retains a draft when retrieval is unavailable", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const sent: { operation: string; payload: Record<string, unknown> }[] = [];
  const question = "E1、E3 和 E4 的研究分数该如何阅读？";
  vi.stubGlobal("fetch", vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith("/followup-modes")) return json({
      run_id: "run-1", composer: "five-label-v1", modes: { qwen: "isolated", knowledge: "not_configured" },
    });
    if (url.endsWith("/record-followups")) return json({
      record_id: "record", next_cursor: null,
      items: sent.map(({ operation }) => ({
        ...binding, id: "new", operation_id: operation, question, status: "succeeded",
        requested_mode: "qwen", executed_mode: "qwen", generation_contract: "five-label-v1",
        answer: { text: "隔离回答。", references: [], literature: [] },
      })),
    });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    if (options?.method === "POST") {
      sent.push({ operation: new Headers(options.headers).get("Idempotency-Key")!, payload: JSON.parse(String(options.body)) });
      return json({ id: "new", created: true });
    }
    return json({ ...binding, items: sent.map(({ operation }) => ({ id: "new", operation_id: operation, status: "succeeded" })) });
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  const toggle = await screen.findByRole("button", { name: "知识增强" });
  expect(toggle.getAttribute("aria-pressed")).toBe("false");
  expect(screen.queryByRole("button", { name: "使用生成服务" })).toBeNull();
  expect(screen.queryByText(/本次发送使用 Qwen/)).toBeNull();
  expect(screen.queryByRole("button", { name: "先用本机资料与规则" })).toBeNull();
  const input = screen.getByRole<HTMLTextAreaElement>("textbox", { name: "输入问题" });
  fireEvent.change(input, { target: { value: question } });
  fireEvent.click(toggle);
  expect(screen.getByText("知识增强未启用")).toBeTruthy();
  expect((toggle as HTMLButtonElement).disabled).toBe(true);
  expect(input.value).toBe(question);
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "发送问题" }).disabled).toBe(false);
  expect(sent).toHaveLength(0);
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await screen.findByText("隔离回答。");
  expect(sent).toHaveLength(1);
  expect(sent[0].operation).toBeTruthy();
  expect(sent[0].payload).toMatchObject({ question, mode: "qwen", generation_contract: "five-label-v1" });
  fireEvent.click(toggle);
  expect(screen.getByText("来源 · Qwen")).toBeTruthy();
  expect(screen.getByText("隔离回答。")).toBeTruthy();
  expect(sent).toHaveLength(1);
});

it("rechecks knowledge availability and keeps a selected question when authorization changes", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  let checks = 0;
  const mock = vi.fn((url: string, options?: RequestInit) => {
    if (options?.method === "POST") throw new Error("Unexpected submission");
    if (url.endsWith("/followup-modes")) {
      checks++;
      return checks === 1 ? Promise.resolve(new Response(null, { status: 503 })) : json({
        run_id: "run-1", composer: "five-label-v1",
        modes: { qwen: "ready", knowledge: checks === 2 ? "ready" : "approval_required" },
      });
    }
    if (url.endsWith("/record-followups")) return json({ record_id: "record", items: [], next_cursor: null });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    return json({ ...binding, items: [] });
  });
  vi.stubGlobal("fetch", mock);
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  await screen.findByText("暂时无法读取知识增强状态");
  const input = screen.getByRole<HTMLTextAreaElement>("textbox", { name: "输入问题" });
  fireEvent.change(input, { target: { value: "肺不张是什么意思？" } });
  fireEvent.click(screen.getByRole("button", { name: "重试核对" }));
  await screen.findByText("知识增强可用");
  fireEvent.click(screen.getByRole("button", { name: "知识增强" }));
  fireEvent(window, new Event("focus"));
  await screen.findByText("本次记录未获知识增强许可");
  expect(input.value).toBe("肺不张是什么意思？");
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "发送问题" }).disabled).toBe(true);
  expect(mock.mock.calls.some(([, options]) => options?.method === "POST")).toBe(false);
});

it("shows Qwen terminology separately from local image scores and keeps the term order", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const concepts = [
    { label: "气胸", text: "气体进入胸膜腔。" },
    { label: "积液", text: "胸膜腔内液体积聚。" },
  ];
  const turns = [false, true].map(mixed => ({
    ...binding, id: mixed ? "mixed" : "concepts", status: "succeeded",
    requested_mode: "qwen", executed_mode: "qwen", generation_contract: "five-label-v1",
    question: mixed ? "术语和这张图的分数" : "先讲气胸，再讲积液",
    answer: {
      text: "气胸：气体进入胸膜腔。\n积液：胸膜腔内液体积聚。",
      concepts, evidence: mixed ? [{ reference: "E4", label: "气胸", score: 0.7 }] : [], literature: [],
    },
  }));
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url.endsWith("/followup-modes")) return json({ run_id: "run-1", composer: "five-label-v1",
      modes: { qwen: "approval_required", knowledge: "not_configured" } });
    if (url.endsWith("/record-followups")) return json({ record_id: "record", items: turns, next_cursor: null });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    return json({ ...binding, items: [] });
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  await screen.findByRole("button", { name: "知识增强" });
  await screen.findByText("先讲气胸，再讲积液");
  const single = document.getElementById("followup-turn-concepts")!;
  const mixed = document.getElementById("followup-turn-mixed")!;
  expect(within(single).getByText("来源 · Qwen")).toBeTruthy();
  expect(within(single).getByText("通用术语")).toBeTruthy();
  expect(single.querySelector(".followup-message-answer")?.textContent)
    .toBe("气胸：气体进入胸膜腔。\n积液：胸膜腔内液体积聚。");
  expect(within(single).queryByRole("region", { name: "本图数值" })).toBeNull();
  expect(within(single).queryByRole("region", { name: "获准文献" })).toBeNull();
  expect(within(within(mixed).getByRole("region", { name: "本图数值" })).getByText(/0.7/)).toBeTruthy();
});

it("shows unavailable modes before input and submits current-image measurement locally without changing the switch", async () => {
  const { MemoryRouter } = await import("react-router");
  const base = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const posts: Record<string, unknown>[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
    if (url.endsWith("/followup-modes")) return json({
      run_id: base.run_id, composer: "five-label-v1", vision_knowledge: true,
      modes: { qwen: "approval_required", knowledge: "not_configured" },
    });
    if (url.endsWith("/record-followups")) return json({ record_id: "record", items: [], next_cursor: null });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    if (options?.method === "POST") {
      posts.push(JSON.parse(String(options.body)));
      return json({ id: "size", created: true });
    }
    return json({ ...base, items: [] });
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  const toggle = await screen.findByRole("button", { name: "知识增强" });
  expect(await screen.findByText(/本轮|当前模式尚无有效发送许可/, { selector: "p[role=status]" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "改用本机回答" })).toBeNull();
  fireEvent.click(toggle);
  expect(await screen.findByText("知识增强未启用")).toBeTruthy();
  const question = "那这张有多大？";
  fireEvent.change(screen.getByRole("textbox", { name: "输入问题" }), { target: { value: question } });
  expect(screen.getByText("本轮尺寸问题由本机资料与规则核对。")).toBeTruthy();
  expect(toggle.getAttribute("aria-pressed")).toBe("false");
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await waitFor(() => expect(posts).toEqual([{ question, base: "machine", body_key: "machine:key" }]));
});

it("labels a signed no-hit with a frozen K7 local answer separately from a failed Qwen turn", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const question = "我需要知道气胸的症状";
  const noHit = {
    ...binding, status: "succeeded", id: "empty", operation_id: "knowledge-op", question,
    requested_mode: "knowledge", executed_mode: "knowledge", vision_knowledge: true,
    knowledge_source: "milvus",
    answer: { text: "知识库未找到本轮的症状资料。以下来自 Vision 本机的 NHLBI 资料。",
      references: ["K7"], knowledge_refs: [{ reference: "K7" }], zero_hits: true },
  };
  const failed = { ...binding, status: "failed", id: "failed", operation_id: "qwen-op", question,
    requested_mode: "qwen", executed_mode: "qwen", error_code: "provider_error" };
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    if (url.endsWith("/followup-modes")) return json({
      run_id: binding.run_id, composer: "five-label-v1", invited_learning: true, vision_knowledge: true,
      modes: { qwen: "isolated", knowledge: "isolated" },
    });
    if (url.endsWith("/record-followups"))
      return json({ record_id: "record", items: [noHit, failed], next_cursor: null });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    return json({ ...binding, items: [] });
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  await screen.findByRole("button", { name: "知识增强" });
  expect(await screen.findByText(/未命中 · 回答来自 Vision 本机资料/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "查看症状原文" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "用本机资料继续" })).toBeNull();
});

it("sends independent knowledge questions and keeps old and new citations readable", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const paper = { display_id: "1", title: "合成气胸研究", version: "r1",
    location: "第 1 页 · Results", url: "https://example.com/paper" };
  const revokedPaper = { ...paper, id: "revoked-cite", display_id: "2", title: "已撤权资料", url: "https://example.com/revoked" };
  const partial = "表现：研究记录了胸痛、气短和咳嗽。 [来源1]\n\n原因：本轮资料缺少气短机制。";
  const provenance = "出处：合成作者《合成气胸研究》，第 1 页，Results（研究结果）段。 [来源1]";
  const original = { ...binding, status: "succeeded", id: "original", operation_id: "original-op",
    question: "气胸通常有什么表现，为什么可能气短？", requested_mode: "knowledge", executed_mode: "knowledge",
    generation_contract: "five-label-v1", can_continue: true, vision_knowledge: true,
    answer: { text: partial, zero_hits: false, literature: [{ ...paper, id: "first-cite" }] } };
  const sent: { key: string; body: Record<string, unknown> }[] = [];
  let complete = false;
  vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
    if (url.endsWith("/followup-modes")) return json({ run_id: binding.run_id, invited_learning: true,
      composer: "five-label-v1", vision_knowledge: true, modes: { qwen: "isolated", knowledge: "isolated" } });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    if (url.includes("/followups/0/literature/next-cite?")) return json({
      run_id: binding.run_id, turn_id: "0", body_key: binding.body_key,
      citation: { ...paper, id: "next-cite", excerpt: "This study recorded chest pain, dyspnea and cough." },
    });
    if (url.includes("/followups/0/literature/revoked-cite?"))
      return new Response(null, { status: 403 });
    if (options?.method === "POST") {
      sent.push({ key: new Headers(options.headers).get("Idempotency-Key")!, body: JSON.parse(String(options.body)) });
      return json({ created: true });
    }
    const next = sent.map(({ key, body }, index) => ({ ...binding, id: String(index), operation_id: key,
      question: body.question, status: complete ? "succeeded" : "pending", vision_knowledge: true, previous_source_turn: "original",
      generation_contract: "five-label-v1", requested_mode: "knowledge", executed_mode: "knowledge",
      answer: complete ? { text: provenance, zero_hits: false, literature: [{ ...paper, id: "next-cite" }, revokedPaper] } : null }));
    if (url.endsWith("/record-followups")) return json({ record_id: "record", items: [original, ...next], next_cursor: null });
    return json({ ...binding, items: [original, ...next] });
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  const answer = await screen.findByText(/表现：研究记录了胸痛、气短和咳嗽/);
  expect(answer.textContent).toBe(partial);
  expect(screen.queryByText("本轮没有可引用的文献。")).toBeNull();
  expect(screen.queryByRole("button", { name: "沿此轮续问" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "知识增强" }));
  const question = screen.getByRole("textbox", { name: "输入问题" });
  fireEvent.change(question, { target: { value: "这些症状的出处在哪？" } });
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await screen.findByText("知识增强正在处理，问题已保存…");
  expect(sent[0].body).not.toHaveProperty("parent_operation_id");
  expect(screen.queryByRole("button", { name: "移除续问轮次" })).toBeNull();
  complete = true;
  const sourcedAnswer = await screen.findByText(provenance, {}, { timeout: 5000 });
  expect(screen.getByLabelText("上条回答的文献")).toBeTruthy();
  expect(screen.queryByRole("region", { name: "获准文献" })).toBeNull();
  const sourceTurn = sourcedAnswer.closest<HTMLElement>(".followup-turn")!;
  const paperButtons = within(sourceTurn).getAllByRole("button", { name: /合成气胸研究/ });
  fireEvent.click(paperButtons.at(-1)!);
  const dialog = await screen.findByRole("dialog", { name: "知识增强原文" });
  await within(dialog).findByText("This study recorded chest pain, dyspnea and cough.");
  expect(within(dialog).getAllByRole("link", { name: "查看出处" })).toHaveLength(1);
  fireEvent.click(within(dialog).getByRole("button", { name: /关闭|Close/ }));
  fireEvent.click(within(sourceTurn).getByRole("button", { name: /已撤权资料/ }));
  expect((await within(dialog).findByRole("alert")).textContent).toContain("本轮原文暂不可用或已撤权。");
  fireEvent.click(within(dialog).getByRole("button", { name: /关闭|Close/ }));
  fireEvent.change(question, { target: { value: "胸腔积液和气胸在胸片上有何区别？" } });
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await waitFor(() => expect(sent).toHaveLength(2));
  expect(sent[1].body.mode).toBe("knowledge");
  expect(sent[1].body).not.toHaveProperty("parent_operation_id");
});

it("shows the verified local source for a rejected Qwen comparison and opens its frozen K2", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const question = "胸片上的心影增大，和心脏本身变大是一回事吗？";
  const generated = {
    ...binding, status: "succeeded", id: "generated", operation_id: "one", question,
    requested_mode: "qwen", executed_mode: "qwen", generation_origin: "external",
    answer: { text: "实际合格的 Qwen 正文。", references: ["K2"], knowledge_refs: [{ reference: "K2" }] },
  };
  const local = {
    ...generated, id: "local", operation_id: "two",
    local_fallback: { error_code: "invalid_output", rejection_detail: "teaching_facts" },
    answer: { ...generated.answer, text: "胸片上心影偏大，单凭这一点无法确认心脏本身变大。" },
  };
  let sourceReads = 0;
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    if (url.endsWith("/record-followups"))
      return json({ record_id: "record", items: [generated, local], next_cursor: null });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    if (url.includes("/followups/local/knowledge/K2")) {
      sourceReads++;
      return json({ snapshot: { reference: "K2", entry: {
        excerpt: { text: "冻结的 K2 投照方式与呼吸相位原文" },
        source: { title: "K2 来源", url: "https://example.org/k2", organization: "发布者", version: "版次", location: "原文段落" },
        license: { name: "CC BY 4.0", url: "https://creativecommons.org/licenses/by/4.0/" },
      } } });
    }
    return json({ ...binding, items: [] });
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  await screen.findByText("实际合格的 Qwen 正文。");
  const published = document.getElementById("followup-turn-generated")!;
  const fallback = document.getElementById("followup-turn-local")!;
  expect(within(published).getByText(/来源 · Qwen · Vision 附加出处/)).toBeTruthy();
  expect(within(fallback).getByText("来源 · Vision 本机资料 · Qwen 回答未通过核对")).toBeTruthy();
  expect(within(fallback).queryByRole("button", { name: "重试此问题" })).toBeNull();
  fireEvent.click(within(fallback).getByRole("button", { name: "查看 K2 原文" }));
  await screen.findByText("冻结的 K2 投照方式与呼吸相位原文");
  expect(sourceReads).toBe(1);
});

it("distinguishes an old rejected live Qwen turn and opens both verified local sources", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const question = "气胸通常有什么表现，为什么可能气短？";
  const failure = { ...binding, status: "failed", id: "failed", operation_id: "one", question,
    requested_mode: "qwen", executed_mode: "qwen", generation_origin: "external",
    generation_contract: "five-label-v1", error_code: "invalid_output", answer: null };
  const simulated = { ...failure, id: "isolated", operation_id: "two", generation_origin: "isolated" };
  const unavailable = { ...failure, id: "unavailable", operation_id: "three", executed_mode: null,
    generation_origin: null, error_code: "not_configured" };
  const pending = { ...failure, id: "pending", operation_id: "four", status: "awaiting_receipt",
    requested_mode: "knowledge", executed_mode: "knowledge", vision_knowledge: true, error_code: null };
  const localAnswer = {
    text: "常见表现（K7）：合成症状段。\n\n为什么可能气短（K8）：合成机制段。",
    references: ["K7", "K8"], knowledge_refs: [{ reference: "K7" }, { reference: "K8" }],
  };
  const fallback = { ...failure, id: "fallback", operation_id: "five", status: "succeeded", error_code: null,
    local_fallback: { error_code: "invalid_output", rejection_detail: "teaching_numeric" }, answer: localAnswer };
  const sent: Record<string, unknown>[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
    if (url.endsWith("/followup-modes")) return json({ run_id: binding.run_id, invited_learning: true,
      composer: "five-label-v1", vision_knowledge: true, modes: { qwen: "ready", knowledge: "ready" } });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    if (options?.method === "POST") {
      sent.push(JSON.parse(String(options.body)));
      return json({ created: true });
    }
    const ref = url.match(/\/followups\/fallback\/knowledge\/(K[78])\?/)?.[1];
    if (ref) return json({ snapshot: { reference: ref, entry: {
      excerpt: { text: `冻结的 ${ref} 原文` },
      source: { title: `${ref} 来源`, url: "https://example.org/", organization: "发布者", version: "版次", location: "原文段落" },
      license: { name: "Public domain", url: "https://example.org/license" },
    } } });
    const items = [failure, simulated, unavailable, pending, fallback];
    if (url.endsWith("/record-followups")) return json({ record_id: "record", items, next_cursor: null });
    return json({ ...binding, items });
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  await screen.findByText("已调用 Qwen，回复未通过核对，问题已保留。");
  const turn = (id: string) => within(document.getElementById(`followup-turn-${id}`)!);
  expect(turn("failed").getByText("请求 · Qwen")).toBeTruthy();
  expect(turn("isolated").getByText("生成正文或引用未通过核对，问题已保留。")).toBeTruthy();
  expect(turn("unavailable").getByText("所选服务尚未配置，问题已保留。")).toBeTruthy();
  expect(turn("pending").getByRole("button", { name: "查看原操作回执" })).toBeTruthy();
  expect(turn("fallback").getByText("来源 · Vision 本机资料 · Qwen 回答未通过核对")).toBeTruthy();
  for (const ref of ["K7", "K8"]) {
    fireEvent.click(turn("fallback").getByRole("button", { name: ref === "K7" ? "查看症状原文" : "查看气短机制原文" }));
    await screen.findByText(`冻结的 ${ref} 原文`);
    fireEvent.click(within(screen.getByRole("dialog", { name: "本次回答的知识原文" })).getByRole("button", { name: /close|关闭/i }));
  }
  expect(turn("failed").getByRole("button", { name: "重试" })).toBeTruthy();
  expect(turn("failed").queryByRole("button", { name: "用本机资料继续" })).toBeNull();
  expect(sent).toEqual([]);
});

it("rechecks the same uncertain receipt once without resubmitting the question", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const turn = {
    ...binding, id: "pending", operation_id: "original", question: "原问题", status: "awaiting_receipt",
    requested_mode: "knowledge", executed_mode: "knowledge", vision_knowledge: true, answer: null,
    receipt_recheck_at: "2026-11-25T10:00:30+00:00",
  };
  const receiptReads: string[] = [];
  const sends: string[] = [];
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  try {
    vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
      if (options?.method === "POST") sends.push(url);
      if (url.includes("/followup-receipts/")) {
        receiptReads.push(url);
        return json({ operation_id: turn.operation_id, status: turn.status, turn });
      }
      if (url.endsWith("/record-followups")) return json({ record_id: "record", items: [turn], next_cursor: null });
      if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
      return json({ ...binding, items: [turn] });
    }));
    await act(async () => { render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>); });
    expect(screen.getByRole("button", { name: "查看原操作回执" })).toBeTruthy();
    await act(async () => { await vi.advanceTimersByTimeAsync(30_999); });
    expect(receiptReads).toEqual([]);
    await act(async () => { await vi.advanceTimersByTimeAsync(1); });
    await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });
    expect(receiptReads).toEqual(["/api/research-runs/run-1/followup-receipts/original?base=machine&body_key=machine%3Akey"]);
    expect(sends).toEqual([]);
  } finally {
    vi.useRealTimers();
  }
});

it("defaults to Qwen when both production modes are available", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const send = vi.fn();
  vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
    if (options?.method === "POST") {
      send(JSON.parse(String(options.body)));
      return json({ ...binding, items: [] });
    }
    if (url.endsWith("/followup-modes")) return json({
      run_id: "run-1", composer: "five-label-v1", vision_knowledge: true,
      modes: { qwen: "ready", knowledge: "ready" },
    });
    if (url.endsWith("/record-followups")) return json({ record_id: "record", items: [], next_cursor: null });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    return json({ ...binding, items: [] });
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  await screen.findByText("知识增强可用");
  expect(screen.getByRole("button", { name: "知识增强" }).getAttribute("aria-pressed")).toBe("false");
  fireEvent.change(screen.getByRole("textbox", { name: "输入问题" }), { target: { value: "E1 肺不张是什么意思？" } });
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  expect(send).toHaveBeenCalledWith(expect.objectContaining({ mode: "qwen" }));
});

it("clears a settled knowledge marker and updates the receipt without reloading the conversation", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const original = {
    ...binding, id: "old-turn", operation_id: "old-operation", question: "原续问",
    status: "awaiting_receipt", requested_mode: "knowledge", vision_knowledge: true, answer: null,
  };
  const failed = { ...original, status: "failed", error_code: "receipt_not_found" };
  const storageKey = "vision-followup:standalone:run-1:machine";
  let conversationReads = 0;
  let posts = 0;
  vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
    if (options?.method === "POST") posts++;
    if (url.includes("/followup-receipts/old-operation?")) return json({
      operation_id: original.operation_id, status: failed.status, turn: failed,
    });
    if (url.endsWith("/followup-modes")) return json({
      run_id: "run-1", composer: "five-label-v1", vision_knowledge: true,
      modes: { qwen: "ready", knowledge: "ready" },
    });
    if (url.endsWith("/record-followups")) return json({ record_id: "record", items: [original], next_cursor: null });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    if (url.includes("/followups?")) conversationReads++;
    return json({ ...binding, items: [] });
  }));
  sessionStorage.setItem(storageKey, JSON.stringify({
    key: original.operation_id, question: original.question, mode: "knowledge", visionKnowledge: true,
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  await screen.findByText(original.question);
  await screen.findByRole("button", { name: "恢复上次未确认的问题" });
  const input = screen.getByRole<HTMLTextAreaElement>("textbox", { name: "输入问题" });
  fireEvent.change(input, { target: { value: "保留的新草稿" } });
  const readsBeforeCheck = conversationReads;
  fireEvent.click(screen.getAllByRole("button", { name: "查看原操作回执" }).at(-1)!);
  await waitFor(() => expect(screen.queryByRole("button", { name: "恢复上次未确认的问题" })).toBeNull());
  expect(sessionStorage.getItem(storageKey)).toBeNull();
  expect(input.value).toBe("保留的新草稿");
  expect(conversationReads).toBe(readsBeforeCheck);
  expect(posts).toBe(0);
});

it("preserves an unknown knowledge operation while a different draft starts a new operation", async () => {
  const { MemoryRouter } = await import("react-router");
  const binding = { run_id: "run-1", base: "machine", body_key: "machine:key", label: "机器原稿" };
  const calls: { method: string; target: string }[] = [];
  let oldOperation: string | undefined;
  vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
    if (url.endsWith("/followup-modes")) return json({
      run_id: "run-1", composer: "five-label-v1", vision_knowledge: true,
      modes: { qwen: "ready", knowledge: "ready" },
    });
    if (url.endsWith("/record-followups")) return json({ record_id: "record", items: [], next_cursor: null });
    if (url.endsWith("/revisions")) return json({ items: [], next_cursor: null });
    if (options?.method === "POST") {
      const key = new Headers(options.headers).get("Idempotency-Key")!;
      calls.push({ method: "POST", target: key });
      if (!oldOperation) {
        oldOperation = key;
        return Promise.reject(new TypeError("synthetic disconnect"));
      }
      return json({ created: true });
    }
    if (url.includes("/followup-receipts/")) {
      calls.push({ method: "GET", target: url.split("?")[0].split("/").at(-1)! });
      return new Response(null, { status: 404 });
    }
    return json({ ...binding, items: [] });
  }));
  render(<MemoryRouter><Followups {...props} recordId="record" /></MemoryRouter>);
  await screen.findByText("知识增强可用");
  fireEvent.click(screen.getByRole("button", { name: "知识增强" }));
  const input = screen.getByRole("textbox", { name: "输入问题" });
  const send = screen.getByRole("button", { name: "发送问题" });
  fireEvent.change(input, { target: { value: "积液是什么意思？" } });
  fireEvent.click(send);
  const recheck = await screen.findByRole("button", { name: "查看原操作回执" });
  await waitFor(() => expect((recheck as HTMLButtonElement).disabled).toBe(false));
  fireEvent.click(recheck);
  await waitFor(() => expect(calls.at(-1)).toEqual({ method: "GET", target: oldOperation }));
  await screen.findByText("暂未查到原操作回执，请稍后再查。");
  fireEvent.change(input, { target: { value: "气胸是什么意思？" } });
  fireEvent.click(send);
  await screen.findByText("回执未确认 · 积液是什么意思？");
  expect(calls.map(call => call.method)).toEqual(["POST", "GET", "POST"]);
  expect(calls[2].target).not.toBe(oldOperation);
});
