// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { FollowupSources } from "./FollowupSources";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const identity = vi.fn();
const data = (base = "machine", score: number | null = 0) => ({
  run_id: "run", base, body_key: base + ":key", label: base, reference: "E1",
  evidence: { reference: "E1", label: "肺不张", score, model_version: "fixture" },
  sample: { status: "unavailable", data: null },
  knowledge: { status: "no_match", entries: [] },
});
function ControlledSources({ base }: { base: string }) {
  const [reference, setReference] = useState<string | null>("E1");
  return <FollowupSources runId="run" base={base} bodyKey={base + ":key"}
    reference={reference} onReferenceChange={setReference} onIdentityFailure={identity} />;
}
const view = (base = "machine") => <ControlledSources base={base} />;
it("keeps zero, unknown sample and no knowledge distinct with only GET", async () => {
  const fetcher = vi.fn(() => Promise.resolve(new Response(JSON.stringify(data()))));
  vi.stubGlobal("fetch", fetcher);
  render(view());
  expect(await screen.findByText("原始分数：0")).toBeTruthy();
  expect(screen.getByText(/本正文没有可核对的登记样例资料/)).toBeTruthy();
  expect(screen.getByText("当前知识集没有与本项匹配的资料。")).toBeTruthy();
  expect(fetcher.mock.calls).toHaveLength(1);
});
it("keeps read failure separate and supports explicit read-only retry", async () => {
  const value = data(); value.knowledge.status = "read_failed";
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify(value)))));
  render(view());
  expect(await screen.findByText(/知识目录读取失败/)).toBeTruthy();
  fireEvent.click(screen.getByText("重试读取依据"));
  expect(await screen.findByText("原始分数：0")).toBeTruthy();
});
it("ignores a late previous body and renders the selected revision evidence", async () => {
  let resolveOld!: (r: Response) => void;
  vi.stubGlobal("fetch", vi.fn((url: string) => url.includes("base=machine") ? new Promise<Response>(resolve => { resolveOld = resolve; }) : Promise.resolve(new Response(JSON.stringify(data("revision", null))))));
  const page = render(view()); page.rerender(view("revision"));
  expect(await screen.findByText("原始分数：缺失")).toBeTruthy();
  resolveOld(new Response(JSON.stringify(data())));
  await waitFor(() => expect(screen.queryByText("原始分数：0")).toBeNull());
});
it("rejects a mismatched response identity", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify({ ...data(), run_id: "other" })))));
  render(view());
  expect(await screen.findByText(/本项依据读取失败/)).toBeTruthy();
  expect(screen.queryByText("原始分数：0")).toBeNull();
});
it("shows the model and sample sources inline and keeps access to the current knowledge license", async () => {
  const value = {
    ...data(),
    sample: { status: "matched", data: {
      version: "sample-v1", sample_id: "sample-1", source_entry: "registered.png",
      source_name: "NIH", source_url: "https://example.test/source", source_metadata_sha256: "metadata",
      source_view: "PA", source_labels: [{ name: "Pleural_Thickening", meaning: "胸膜增厚", reference: null }],
      training_model: "named-training-model", training_split: "absent", question: "对照问题", comparison: "对照操作",
    } },
    knowledge: { status: "matched", corpus_version: "corpus-v1", catalog_sha256: "catalog-digest", entries: [{
      knowledge_id: "K1", label: "肺不张", excerpt: { text: "准确原文" }, concept: { text: "通用概念" }, limitation: "不是本图发现",
      source: { title: "定义", organization: "NCI", version: "source-v1", location: "首段", url: "https://example.test/knowledge" },
      license: { name: "Text reuse", url: "https://example.test/license" },
    }] },
  };
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify(value)))));
  render(view());
  expect(await screen.findByText("原始分数：0")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "本图模型数值（E）" })).toBeTruthy();
  expect(screen.getByRole("heading", { name: "样例原标注（数据集来源）" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: /本图模型数值|样例原标注（数据集来源）/ })).toBeNull();
  expect(screen.getByText(/胸膜增厚/)).toBeTruthy();
  expect(screen.getByText("准确原文")).toBeTruthy();
  expect(screen.getByText(/语料：corpus-v1/)).toBeTruthy();
  fireEvent.click(screen.getByText("当前检索的通用知识（K）"));
  expect((await screen.findByRole("link", { name: "Text reuse" })).getAttribute("href")).toBe("https://example.test/license");
});
it("uses the chosen item and clears old evidence while a different item loads", async () => {
  const fetcher = vi.fn((url: string) => {
    if (url.includes("/E2?")) return new Promise<Response>(() => {});
    return Promise.resolve(new Response(JSON.stringify(data())));
  });
  vi.stubGlobal("fetch", fetcher);
  render(view());
  expect(await screen.findByText("原始分数：0")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("查看依据项"), { target: { value: "E2" } });
  expect(screen.queryByText("原始分数：0")).toBeNull();
  expect(screen.getByText("正在读取本项依据…")).toBeTruthy();
  expect(fetcher.mock.calls[1][0]).toContain("/followup-sources/E2?");
});
