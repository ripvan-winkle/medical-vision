// @vitest-environment jsdom
import { useEffect } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { DraftMemoryProvider, useDraftMemory } from "./DraftMemory";
import { LocalExplanation } from "./LocalExplanation";

beforeEach(() => {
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
  vi.unstubAllGlobals();
});
const response = (run: string, text: string) =>
  new Response(
    JSON.stringify({
      run_id: run,
      source: "v10_local_stub",
      items: Array.from({ length: 5 }, (_, i) => ({
        focus: `E${i + 1}`,
        label: `标签${i + 1}`,
        score: 0.1234,
        display_score: "0.1234",
        evidence_text: "本 Run 内部原始说明",
        knowledge_text: text,
        knowledge_status: "matched",
        knowledge_refs: [
          { knowledge_id: `K${i + 1}`, catalog_sha256: "a".repeat(64) },
        ],
      })),
    }),
  );
const identityFailure = vi.fn();
const open = vi.fn();

it("does not allow an earlier Run response to replace a new Run", async () => {
  let release!: (value: Response) => void;
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise<Response>((r) => {
            release = r;
          }),
      )
      .mockResolvedValue(response("new", "NEW")),
  );
  const view = render(
    <LocalExplanation
      runId="old"
      onOpenKnowledge={open}
      onIdentityFailure={identityFailure}
    />,
  );
  expect(screen.getByText("正在读取逐项说明…")).toBeTruthy();
  view.rerender(
    <LocalExplanation
      runId="new"
      onOpenKnowledge={open}
      onIdentityFailure={identityFailure}
    />,
  );
  expect((await screen.findAllByText(/NEW/)).length).toBe(5);
  release(response("old", "OLD"));
  await waitFor(() => expect(screen.queryByText(/OLD/)).toBeNull());
  fireEvent.click(screen.getByLabelText("查看标签1的K1原文"));
  expect(open).toHaveBeenCalledWith("E1", "a".repeat(64));
});

it("rejects stale responses when account identity changes", async () => {
  let release!: (value: Response) => void;
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise<Response>((r) => {
            release = r;
          }),
      )
      .mockResolvedValue(response("same", "SECOND")),
  );
  function Harness() {
    const m = useDraftMemory()!;
    useEffect(() => m.authorize("first"), [m.authorize]);
    return (
      <>
        <button onClick={() => m.authorize("second")}>切换</button>
        <LocalExplanation
          runId="same"
          onOpenKnowledge={open}
          onIdentityFailure={identityFailure}
        />
      </>
    );
  }
  render(
    <DraftMemoryProvider>
      <Harness />
    </DraftMemoryProvider>,
  );
  expect(screen.getByText("正在读取逐项说明…")).toBeTruthy();
  fireEvent.click(screen.getByText("切换"));
  expect((await screen.findAllByText(/SECOND/)).length).toBe(5);
  release(response("same", "FIRST"));
  await waitFor(() => expect(screen.queryByText(/FIRST/)).toBeNull());
});

it("coalesces repeated retry while a request is pending", async () => {
  let release!: (value: Response) => void;
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(new Response("error", { status: 503 }))
    .mockImplementationOnce(
      () =>
        new Promise<Response>((r) => {
          release = r;
        }),
    );
  vi.stubGlobal("fetch", fetcher);
  render(
    <LocalExplanation
      runId="run"
      onOpenKnowledge={open}
      onIdentityFailure={identityFailure}
    />,
  );
  const button = await screen.findByText("重试本地解释");
  fireEvent.click(button);
  fireEvent.click(button);
  expect(fetcher).toHaveBeenCalledTimes(2);
  release(response("run", "RESTORED"));
  expect((await screen.findAllByText(/RESTORED/)).length).toBe(5);
});

it("shows knowledge absence and read failure while keeping evidence", async () => {
  const data = await response("run", "EVIDENCE").json();
  data.items[0].knowledge_status = "no_match";
  data.items[0].knowledge_text = "通用知识集没有与此标签匹配的资料。";
  data.items[0].knowledge_refs = [];
  data.items[0].score = null;
  data.items[0].display_score = "缺失";
  data.items[1].knowledge_status = "read_failed";
  data.items[1].knowledge_text = "通用知识读取失败，暂时无法提供来源。";
  data.items[1].knowledge_refs = [];
  data.items[1].score = 0;
  data.items[1].display_score = "0.0000";
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response(JSON.stringify(data))),
  );
  render(
    <LocalExplanation
      runId="run"
      onOpenKnowledge={open}
      onIdentityFailure={identityFailure}
    />,
  );
  expect(await screen.findByText(/没有与此标签匹配/)).toBeTruthy();
  expect(screen.getByText(/通用知识读取失败/)).toBeTruthy();
  expect(screen.getByText(/这次没有给出分数/)).toBeTruthy();
  expect(screen.getByText(/0\.0000，为数值零/)).toBeTruthy();
  expect(screen.getAllByText(/这次给出的分数是 0\.1234/)).toHaveLength(3);
  expect(screen.queryByText(/本 Run/)).toBeNull();
  expect(screen.getByText("重试本地解释")).toBeTruthy();
});
