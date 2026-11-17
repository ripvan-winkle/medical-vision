// @vitest-environment jsdom
import { useEffect, useState } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { KnowledgeDrawer } from "./KnowledgeDrawer";
import { DraftMemoryProvider, useDraftMemory } from "./DraftMemory";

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
const entry = (reference: string, label: string) => ({
  reference,
  label,
  concept: `${label}通用概念`,
  limitation: "非当前图诊断",
  excerpt: "short excerpt",
  title: "Official source",
  organization: "NCI",
  version: "2026",
  location: "entry",
  url: "https://www.cancer.gov/",
});
function Harness() {
  const [reference, setReference] = useState<string | null>("E1");
  return (
    <>
      <button onClick={() => setReference("E2")}>switch</button>
      <KnowledgeDrawer
        runId="run"
        reference={reference}
        onClose={() => setReference(null)}
        onIdentityFailure={() => {}}
      />
    </>
  );
}
it("does not display an earlier response after switching entries", async () => {
  let resolveFirst!: (value: Response) => void;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path.endsWith("E1")
        ? new Promise<Response>((resolve) => {
            resolveFirst = resolve;
          })
        : Promise.resolve(
            new Response(JSON.stringify(entry("E2", "心影增大"))),
          ),
    ),
  );
  render(<Harness />);
  expect(screen.getByText("正在读取知识…")).toBeTruthy();
  fireEvent.click(screen.getByText("switch"));
  expect(await screen.findByText("心影增大通用概念")).toBeTruthy();
  resolveFirst(new Response(JSON.stringify(entry("E1", "肺不张"))));
  await waitFor(() =>
    expect(screen.getByText("心影增大通用概念")).toBeTruthy(),
  );
  expect(screen.queryByText("肺不张通用概念")).toBeNull();
});
it.each([
  ["not_configured", "知识内容尚未配置。"],
  ["not_found", "该知识条目暂缺。"],
])("distinguishes %s", async (code, message) => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify({ detail: { code } }), {
          status: code === "not_found" ? 404 : 503,
        }),
      ),
    ),
  );
  render(<Harness />);
  expect(await screen.findByText(message)).toBeTruthy();
});
it("allows a failed entry to be explicitly retried", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: { code: "read_failed" } }), {
          status: 503,
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(entry("E1", "肺不张"))),
      ),
  );
  render(<Harness />);
  fireEvent.click(await screen.findByText("重试读取"));
  expect(await screen.findByText("肺不张通用概念")).toBeTruthy();
});

it("hides an earlier owner's delayed knowledge response after an identity change", async () => {
  let resolveFirst!: (value: Response) => void;
  const fetchMock = vi
    .fn()
    .mockImplementationOnce(
      () =>
        new Promise<Response>((resolve) => {
          resolveFirst = resolve;
        }),
    )
    .mockResolvedValue(
      new Response(JSON.stringify({ detail: { code: "not_found" } }), {
        status: 404,
      }),
    );
  vi.stubGlobal("fetch", fetchMock);
  function IdentityHarness() {
    const memory = useDraftMemory()!;
    useEffect(() => {
      memory.authorize("owner-a");
    }, [memory.authorize]);
    return (
      <>
        <button onClick={() => memory.authorize("owner-b")}>
          switch identity
        </button>
        <KnowledgeDrawer
          runId="run"
          reference="E1"
          onClose={() => {}}
          onIdentityFailure={() => {}}
        />
      </>
    );
  }
  render(
    <DraftMemoryProvider>
      <IdentityHarness />
    </DraftMemoryProvider>,
  );
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
  fireEvent.click(screen.getByText("switch identity"));
  expect(await screen.findByText("该知识条目暂缺。")).toBeTruthy();
  resolveFirst(new Response(JSON.stringify(entry("E1", "肺不张"))));
  await waitFor(() => expect(screen.queryByText("肺不张通用概念")).toBeNull());
});

it("binds the local source request to the catalog version", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValue(
      new Response(JSON.stringify({ detail: { code: "version_changed" } }), {
        status: 409,
      }),
    );
  vi.stubGlobal("fetch", fetcher);
  render(
    <KnowledgeDrawer
      runId="run"
      reference="E1"
      catalogSha={"a".repeat(64)}
      onClose={() => {}}
      onIdentityFailure={() => {}}
    />,
  );
  expect(
    await screen.findByText("知识版本已变更，请重新读取本地解释。"),
  ).toBeTruthy();
  expect(String(fetcher.mock.calls[0][0])).toContain(
    `/v10-local-knowledge/E1?catalog_sha256=${"a".repeat(64)}`,
  );
});
