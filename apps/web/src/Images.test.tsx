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
import { Link, MemoryRouter, Route, Routes } from "react-router";
import { useEffect } from "react";
import { DraftMemoryProvider, useDraftMemory } from "./DraftMemory";
import { Confirm, RecordDetail, Records, Workspace } from "./Images";
import { ResultOverviewCard } from "./ResultOverview";
import type { SampleLearning } from "./SampleLearning";

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  vi.stubGlobal("matchMedia", (media: string) => ({
    media, matches: false,
    addEventListener() {}, removeEventListener() {},
    addListener() {}, removeListener() {},
  }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
it("stages a dropped image once and opens its confirmation preview", async () => {
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (path === "/api/samples") return Promise.resolve(new Response("[]"));
    expect(path).toBe("/api/image-inputs");
    expect((options?.body as FormData).get("file")).toBeInstanceOf(File);
    return Promise.resolve(new Response(JSON.stringify({ id: "dropped" })));
  });
  vi.stubGlobal("fetch", fetchMock);
  const { container } = render(
    <MemoryRouter><Routes>
      <Route path="/" element={<Workspace onIdentityFailure={() => {}} />} />
      <Route path="/confirm/:id" element={<div>确认预览页面</div>} />
    </Routes></MemoryRouter>,
  );
  const file = new File(["image"], "image.png", { type: "image/png" });
  fireEvent.drop(container.querySelector(".ui-upload-zone")!, { dataTransfer: { files: [file] } });
  expect(await screen.findByText("确认预览页面")).toBeTruthy();
  expect(fetchMock.mock.calls.filter(([path]) => path === "/api/image-inputs")).toHaveLength(1);
});
it("opens confirmation directly when an available sample card is selected", async () => {
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (path === "/api/samples") return Promise.resolve(new Response(JSON.stringify([{ id: "s1", label: "示例一", available: true }])));
    expect((options?.body as FormData).get("sample_id")).toBe("s1");
    return Promise.resolve(new Response(JSON.stringify({ id: "staged" })));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<MemoryRouter><Routes>
    <Route path="/" element={<Workspace onIdentityFailure={() => {}} />} />
    <Route path="/confirm/:id" element={<div>确认预览页面</div>} />
  </Routes></MemoryRouter>);
  fireEvent.click(await screen.findByRole("button", { name: "选择示例一" }));
  expect(await screen.findByText("确认预览页面")).toBeTruthy();
  expect(fetchMock.mock.calls.filter(([path]) => path === "/api/image-inputs")).toHaveLength(1);
});
const detail = (label: string) =>
  new Response(
    JSON.stringify({
      source_label: label,
      source_kind: "sample",
      view_evidence: "PA",
      width: 2,
      height: 2,
      input_sha256: "x",
      saved_sha256: "y",
    }),
  );
it("starts the confirmed record directly and can recover a lost start response", async () => {
  const startPath = "/api/image-records/record-a/run";
  let starts = 0;
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (!options?.method) return Promise.resolve(detail("sample"));
    if (path === "/api/image-inputs/a/confirm") {
      return Promise.resolve(Response.json({ id: "record-a" }));
    }
    expect(path).toBe(startPath);
    return Promise.resolve(++starts === 1 ? new Response(null, { status: 503 }) : Response.json({ id: "run-a" }));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MemoryRouter initialEntries={["/confirm/a"]}>
      <Routes>
        <Route path="/confirm/:id" element={<Confirm onIdentityFailure={() => {}} />} />
        <Route path="/runs/run-a" element={<div>运行页</div>} />
      </Routes>
    </MemoryRouter>,
  );
  expect(screen.getByRole("heading", { name: "确认研究影像" })).toBeTruthy();
  fireEvent.load(await screen.findByAltText("已选择的影像预览"));
  fireEvent.click(screen.getByRole("checkbox"));
  const start = screen.getByRole("button", { name: "开始分析" });
  fireEvent.click(start);
  expect(await screen.findByText(/未能取得运行结果/)).toBeTruthy();
  fireEvent.click(start);
  expect(await screen.findByText("运行页")).toBeTruthy();
  expect(fetchMock.mock.calls.filter(([, options]) => options?.method === "POST").map(([path]) => path)).toEqual([
    "/api/image-inputs/a/confirm", startPath, "/api/image-inputs/a/confirm", startPath,
  ]);
});
it.each(["confirm", "run"])("lets the user replace an old 16-bit image rejected at %s", async (endpoint) => {
  const fetchMock = vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === "DELETE") return Promise.resolve(Response.json({ deleted: true }));
    if (!options?.method) return Promise.resolve(detail("old input"));
    if (path.endsWith(`/${endpoint}`)) return Promise.resolve(new Response(null, { status: 415 }));
    return Promise.resolve(Response.json({ id: "record-a" }));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<MemoryRouter initialEntries={["/confirm/a"]}><Routes>
    <Route path="/confirm/:id" element={<Confirm onIdentityFailure={() => {}} />} />
    <Route path="/" element={<div>选择新图片</div>} />
  </Routes></MemoryRouter>);
  fireEvent.load(await screen.findByAltText("已选择的影像预览"));
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(screen.getByRole("button", { name: "开始分析" }));
  expect(await screen.findByText("暂不支持分析 16 位 PNG，请更换 8 位 PNG、JPEG 或选择内置示例。")).toBeTruthy();
  expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(endpoint === "confirm" ? 1 : 2);
  fireEvent.click(screen.getByRole("button", { name: "更换图片" }));
  expect(await screen.findByText("选择新图片")).toBeTruthy();
});
it("restores file picker focus after an asynchronous upload error without stealing moved focus", async () => {
  const hasFocus = vi.spyOn(document, "hasFocus").mockReturnValue(true);
  let finishUpload!: (response: Response) => void;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path === "/api/samples"
        ? Promise.resolve(new Response("[]"))
        : new Promise<Response>((resolve) => {
            finishUpload = resolve;
          }),
    ),
  );
  const { container } = render(
    <MemoryRouter>
      <Workspace onIdentityFailure={() => {}} />
    </MemoryRouter>,
  );
  const input = container.querySelector('input[type="file"]')!;
  const picker = screen.getByRole("button", { name: "选择影像文件" });
  const selectFile = () =>
    fireEvent.change(input, {
      target: { files: [new File(["bad"], "bad.png", { type: "image/png" })] },
    });
  const rejectUpload = () =>
    finishUpload(
      new Response(JSON.stringify({ detail: "图片损坏或超过像素限制" }), {
        status: 400,
      }),
    );

  selectFile();
  rejectUpload();
  await screen.findByText("图片损坏或超过像素限制");
  await waitFor(() => expect(document.activeElement).toBe(picker));

  selectFile();
  const other = screen.getByRole("link", { name: "NIH 下载入口" });
  other.focus();
  rejectUpload();
  await screen.findByText("图片损坏或超过像素限制");
  expect(document.activeElement).toBe(other);
  hasFocus.mockRestore();
});
it("switching input immediately discards previous source and confirmation", async () => {
  let resolveB!: (value: Response) => void;
  const fetchMock = vi.fn((path: string) =>
    path.endsWith("/a")
      ? Promise.resolve(detail("source A"))
      : new Promise<Response>((r) => {
          resolveB = r;
        }),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MemoryRouter initialEntries={["/confirm/a"]}>
      <Link to="/confirm/b">switch</Link>
      <Routes>
        <Route
          path="/confirm/:id"
          element={<Confirm onIdentityFailure={() => {}} />}
        />
      </Routes>
    </MemoryRouter>,
  );
  expect(await screen.findByText("source A · 2 × 2")).toBeTruthy();
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(screen.getByText("switch"));
  expect(screen.queryByText("source A · 2 × 2")).toBeNull();
  expect(screen.queryByRole("checkbox")).toBeNull();
  resolveB(detail("source B"));
  expect(await screen.findByText("source B · 2 × 2")).toBeTruthy();
  expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(
    false,
  );
  expect(
    fetchMock.mock.calls.filter(([path]) => path.endsWith("/confirm")),
  ).toHaveLength(0);
});
it("switching record clears old detail and ignores delayed response", async () => {
  let resolveB!: (value: Response) => void;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path.endsWith("/a")
        ? Promise.resolve(detail("record A"))
        : new Promise<Response>((r) => {
            resolveB = r;
          }),
    ),
  );
  render(
    <MemoryRouter initialEntries={["/records/a"]}>
      <Link to="/records/b">switch</Link>
      <Routes>
        <Route
          path="/records/:id"
          element={<RecordDetail onIdentityFailure={() => {}} />}
        />
      </Routes>
    </MemoryRouter>,
  );
  expect(await screen.findAllByText("record A", { selector: "dd" })).not.toHaveLength(0);
  fireEvent.click(screen.getByText("switch"));
  expect(screen.queryAllByText("record A", { selector: "dd" })).toHaveLength(0);
  resolveB(detail("record B"));
  await waitFor(() => expect(screen.getAllByText("record B", { selector: "dd" })).not.toHaveLength(0));
});
it("confirmation requires a successfully loaded preview and can retry a failed preview", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(detail("sample"))),
  );
  render(
    <MemoryRouter initialEntries={["/confirm/a"]}>
      <Routes>
        <Route
          path="/confirm/:id"
          element={<Confirm onIdentityFailure={() => {}} />}
        />
      </Routes>
    </MemoryRouter>,
  );
  expect(await screen.findByText("sample · 2 × 2")).toBeTruthy();
  const check = screen.getByRole("checkbox");
  fireEvent.click(check);
  expect(
    (
      screen.getByRole("button", {
        name: "开始分析",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
  fireEvent.error(screen.getByAltText("已选择的影像预览"));
  expect(screen.getByText("图片加载失败，请重试或重新选择。")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重试图片" }));
  fireEvent.load(screen.getByAltText("已选择的影像预览"));
  expect(
    (
      screen.getByRole("button", {
        name: "开始分析",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(false);
});
it("ignores late details for the previous input after navigation", async () => {
  let resolveA!: (value: Response) => void;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      path.endsWith("/a")
        ? new Promise<Response>((r) => {
            resolveA = r;
          })
        : Promise.resolve(detail("new B")),
    ),
  );
  render(
    <MemoryRouter initialEntries={["/confirm/a"]}>
      <Link to="/confirm/b">switch</Link>
      <Routes>
        <Route
          path="/confirm/:id"
          element={<Confirm onIdentityFailure={() => {}} />}
        />
      </Routes>
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByText("switch"));
  expect(await screen.findByText("new B · 2 × 2")).toBeTruthy();
  resolveA(detail("late A"));
  await waitFor(() => expect(screen.queryByText("late A · 2 × 2")).toBeNull());
  expect(screen.getByText("new B · 2 × 2")).toBeTruthy();
});
it("resets viewer zoom when its visible area changes size", async () => {
  let notify!: (w: number, h: number) => void;
  class Observer {
    constructor(callback: ResizeObserverCallback) {
      notify = (w, h) =>
        callback(
          [{ contentRect: { width: w, height: h } } as ResizeObserverEntry],
          this as unknown as ResizeObserver,
        );
    }
    observe() {}
    disconnect() {}
  }
  vi.stubGlobal("ResizeObserver", Observer);
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(detail("sample"))),
  );
  render(
    <MemoryRouter initialEntries={["/confirm/a"]}>
      <Routes>
        <Route
          path="/confirm/:id"
          element={<Confirm onIdentityFailure={() => {}} />}
        />
      </Routes>
    </MemoryRouter>,
  );
  await screen.findByText("sample · 2 × 2");
  const { act } = await import("@testing-library/react");
  act(() => notify(768, 520));
  fireEvent.click(screen.getByRole("button", { name: "放大" }));
  expect(screen.getByAltText("已选择的影像预览").style.transform).toContain(
    "scale(1.25)",
  );
  act(() => notify(358, 360));
  expect(screen.getByAltText("已选择的影像预览").style.transform).toContain(
    "scale(1)",
  );
});

it("ignores records responses after the account shell is replaced", async () => {
  let resolveOld!: (value: Response) => void;
  let count = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      ++count === 1
        ? new Promise<Response>((resolve) => {
            resolveOld = resolve;
          })
        : Promise.resolve(
            new Response(JSON.stringify({ items: [], next_cursor: null })),
          ),
    ),
  );
  const failure = () => {};
  const view = render(
    <MemoryRouter>
      <Records key="owner-a" onIdentityFailure={failure} />
    </MemoryRouter>,
  );
  view.rerender(
    <MemoryRouter>
      <Records key="owner-b" onIdentityFailure={failure} />
    </MemoryRouter>,
  );
  expect(await screen.findByText("暂无记录，请先选择影像。")).toBeTruthy();
  resolveOld(
    new Response(
      JSON.stringify({
        items: [
          {
            id: "old",
            source_label: "旧账号来源",
            run_status: null,
            latest_revision: null,
            updated_at: "2026-01-01T00:00:00Z",
          },
        ],
        next_cursor: null,
      }),
    ),
  );
  await waitFor(() => expect(screen.queryByText("旧账号来源")).toBeNull());
});

it.each([false, true])("keeps record actions reachable with the correct links (narrow viewport: %s)", async (narrow) => {
  vi.stubGlobal("matchMedia", (media: string) => ({
    media,
    matches: narrow && media === "(max-width: 768px)",
    addListener() {},
    removeListener() {},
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
  const longName = "影像研究".repeat(20);
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            items: [
              {
                id: "record-a",
                source_label: "来源甲",
                display_name: longName,
                source_kind: "upload",
                run_status: "succeeded",
                run_id: "run-current",
                run_number: 3,
                latest_saved_revision: {
                  id: "v1",
                  number: 1,
                  saved_at: "2026-01-01T00:00:00Z",
                  run_id: "run-older",
                  run_number: 1,
                },
                updated_at: "2026-01-01T00:00:00Z",
              },
              {
                id: "record-b",
                source_label: "来源乙",
                source_kind: "upload",
                run_status: null,
                latest_revision: null,
                updated_at: "2026-01-01T00:00:00Z",
              },
            ],
            next_cursor: null,
          }),
        ),
      ),
    ),
  );
  const { container } = render(
    <MemoryRouter>
      <Records onIdentityFailure={() => {}} />
    </MemoryRouter>,
  );
  await screen.findByText(longName);
  expect(screen.getByRole("columnheader", { name: "操作" })).toBeTruthy();
  const rows = screen.getAllByRole("row");
  for (const [source, target] of [
    ["来源甲", "/runs/run-older/history/v1?records="],
    ["来源乙", "/records/record-b"],
  ]) {
    const row = rows.find((candidate) => within(candidate).queryAllByText(source).length > 0);
    expect(row).toBeTruthy();
    if (source === "来源甲") {
      fireEvent.click(within(row!).getByRole("button", { name: "更多" }));
      const menu = await screen.findByRole("menu");
      expect(within(menu).getAllByRole("menuitem").map(item => item.textContent)).toEqual(["查看", "继续研究", "记录详情", "重命名", "归档"]);
    } else {
      expect(within(row!).getByRole("link", { name: "查看" }).getAttribute("href")).toBe(target);
    }
    const thumbnail = within(row!).getByRole("link", { name: /的缩略图/ });
    expect(thumbnail.getAttribute("href")).toBe(target);
    expect(thumbnail.querySelector("img")?.getAttribute("src")).toBe(
      `/api/image-records/${source === "来源甲" ? "record-a" : "record-b"}/thumbnail`,
    );
  }
  const broken = container.querySelector('img[src$="record-b/thumbnail"]')!;
  fireEvent.error(broken);
  expect(screen.getByTitle("缩略图不可用")).toBeTruthy();
  expect(container.querySelector('img[src$="record-a/thumbnail"]')).toBeTruthy();
  expect(screen.getByRole("link", { name: /来源乙 的缩略图/ }).getAttribute("href")).toBe("/records/record-b");
  expect(screen.getByText("第 1 次 · 人工 v1")).toBeTruthy();
});

it("applies keywords with filters, resets pagination and discards delayed search results", async () => {
  let release!: (value: Response) => void;
  const row = (name: string) => ({ id: `id-${name}`, display_name: name, source_label: "影像来源", source_kind: "upload",
    run_status: null, run_id: null, latest_saved_revision: null, updated_at: "2026-01-01T00:00:00Z" });
  const fetchMock = vi.fn((value: string) => {
    const params = new URL(value, "http://localhost").searchParams;
    const keyword = params.get("q");
    if (keyword === "迟到") return new Promise<Response>(resolve => { release = resolve; });
    if (keyword === "新 %_" && params.get("cursor") === "next")
      return Promise.resolve(Response.json({ detail: "gone" }, { status: 409 }));
    return Promise.resolve(Response.json({
      items: [row(keyword ?? "初始条目")], snapshot_cursor: "next",
      counts: { active: 43, archived: 2 }, matched_count: keyword ? 41 : 43,
    }));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<MemoryRouter initialEntries={["/records?source=upload"]}><Records onIdentityFailure={() => {}} /></MemoryRouter>);
  await screen.findByText("初始条目");
  const keyword = screen.getByLabelText("名称或记录编号");
  const apply = screen.getByRole("button", { name: /^确\s*定$/ });
  fireEvent.change(keyword, { target: { value: "迟到" } });
  expect(fetchMock).toHaveBeenCalledTimes(1);
  fireEvent.click(apply);
  await waitFor(() => expect(release).toBeDefined());
  fireEvent.change(keyword, { target: { value: "  新 %_  " } });
  fireEvent.click(apply);
  await screen.findByText("新 %_");
  const applied = new URL(fetchMock.mock.calls.at(-1)![0], "http://localhost").searchParams;
  expect(applied.get("source")).toBe("upload");
  expect(applied.get("q")).toBe("新 %_");
  release(Response.json({ items: [row("旧搜索结果")], next_cursor: null }));
  expect(screen.queryByText("旧搜索结果")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "下一页" }));
  await screen.findByText("记录已变化，请返回第一页。");
  fireEvent.click(screen.getByRole("button", { name: "返回第一页" }));
  await screen.findByText("新 %_");
  fireEvent.change(keyword, { target: { value: "" } });
  fireEvent.click(apply);
  await screen.findByText("初始条目");
  expect(new URL(fetchMock.mock.calls.at(-1)![0], "http://localhost").searchParams.get("source")).toBe("upload");
  fireEvent.click(screen.getByRole("button", { name: /^重\s*置$/ }));
  await waitFor(() => expect(new URL(fetchMock.mock.calls.at(-1)![0], "http://localhost").searchParams.has("source")).toBe(false));
});

it("opens sample provenance and read-only preview without staging or starting a run", async () => {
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
  const fetchMock = vi.fn<(path: string, options?: RequestInit) => Promise<Response>>(() =>
    Promise.resolve(
      new Response(
        JSON.stringify([
          {
            id: "sample-1",
            label: "合成样例 1",
            available: true,
            view_evidence: "未知（合成）",
            sha256: "a".repeat(64),
            input_sha256: "b".repeat(64),
            processing: "未记录",
          },
        ]),
      ),
    ),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MemoryRouter>
      <Workspace onIdentityFailure={() => {}} />
    </MemoryRouter>,
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "查看合成样例 1来源" }),
  );
  expect(await screen.findByText("未知（合成）")).toBeTruthy();
  expect(screen.getByText(/^a{64}$/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Close" }));
  fireEvent.click(screen.getByRole("button", { name: "放大合成样例 1" }));
  const image = await screen.findByAltText("合成样例 1只读预览");
  fireEvent.error(image);
  expect(
    await screen.findByText("样例预览不可用，请重试或关闭。"),
  ).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重试样例预览" }));
  expect(image.getAttribute("src")).toContain("attempt=1");
  expect(fetchMock.mock.calls.filter(([path]) => String(path) === "/api/samples")).toHaveLength(1);
  expect(fetchMock.mock.calls.every(([, options]) => !options || !options.method || options.method === "GET")).toBe(true);
});

it.each([
  ["candidate", /v0.15-five-label-cnn-v2/],
  ["missing", "模型配置缺失"],
  ["invalid", "模型配置无效"],
  ["legacy", "拟用模型及预处理未能确认"],
])(
  "shows %s configuration and keeps the preview and confirmation gate",
  async (status, model) => {
    const fetchMock = vi.fn((path: string) => {
      if (!path.startsWith("/api/image-inputs/"))
        throw new Error("Unexpected request");
      return Promise.resolve(
        new Response(
          JSON.stringify({
            source_label: "合成输入",
            source_kind: "upload",
            view_evidence: "未知",
            width: 2,
            height: 2,
            research_settings:
              status === "legacy"
                ? { cv_configured: true }
                : {
                    cv_configured: status === "candidate",
                    cv_status: status,
                    cv_model_version:
                      status === "candidate" ? "v0.15-five-label-cnn-v2" : null,
                    cv_preprocessing_version:
                      status === "candidate"
                        ? "grayscale-bilinear-224-div255-v1"
                        : null,
                    explanation_source: "local_rules",
                  },
          }),
        ),
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    render(
      <MemoryRouter initialEntries={["/confirm/a"]}>
        <Routes>
          <Route
            path="/confirm/:id"
            element={<Confirm onIdentityFailure={() => {}} />}
          />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByRole("heading", { name: "基本信息" })).toBeTruthy();
    expect(screen.getByText("本机上传 · 2 × 2")).toBeTruthy();
    expect(screen.getByText("待人工确认")).toBeTruthy();
    expect(screen.getByText("肺不张、心影增大、积液、气胸、肿块")).toBeTruthy();
    expect(screen.getByText(/创建本人影像记录并启动研究分析/)).toBeTruthy();
    expect(screen.queryByText("grayscale-bilinear-224-div255-v1")).toBeNull();
    const start = screen.getByRole<HTMLButtonElement>("button", { name: "开始分析" });
    const accepted = screen.getByRole("checkbox", { name: "我确认这是用于研究的正位胸片" });
    const destination = screen.getByRole("button", { name: "模型与数据去向" });
    expect(start.compareDocumentPosition(destination) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(start.disabled).toBe(true);
    fireEvent.load(screen.getByRole("img", { name: "已选择的影像预览" }));
    expect(start.disabled).toBe(true);
    fireEvent.click(accepted);
    expect(start.disabled).toBe(false);
    fireEvent.click(destination);
    const panel = within(await screen.findByRole("dialog", { name: "模型与数据去向" }));
    expect(panel.getByText(model)).toBeTruthy();
    expect(panel.getByText(status === "candidate" ? "grayscale-bilinear-224-div255-v1" : "未能确认")).toBeTruthy();
    expect(panel.getByText(status === "legacy" ? /解释配置未读取。外发须另行授权/ : /当前配置不向外部解释服务发送资料/)).toBeTruthy();
    fireEvent.click(panel.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(document.activeElement).toBe(destination));
    expect(
      fetchMock.mock.calls.every(([path]) => !String(path).includes("/runs")),
    ).toBe(true);
  },
);

it("displays sample view and distinguishes external configuration from authorization", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({
    source_kind: "sample", source_label: "NIH Clinical Center · 研究样例 1",
    view_evidence: "PA（本地 NIH 清单记录）", width: 1024, height: 1024,
    input_sha256: "original-digest", saved_sha256: "private-digest",
    research_settings: {
      cv_status: "candidate", cv_model_version: "planned-cv", cv_preprocessing_version: "planned-preprocessing",
      explanation_source: "external", explanation_provider: "test-provider", explanation_model: "test-model",
    },
  })));
  render(
    <MemoryRouter initialEntries={["/confirm/a"]}>
      <Routes><Route path="/confirm/:id" element={<Confirm onIdentityFailure={() => {}} />} /></Routes>
    </MemoryRouter>,
  );
  expect(await screen.findByText("NIH Clinical Center · 研究样例 1 · 1024 × 1024")).toBeTruthy();
  expect(screen.getByText("PA（本地 NIH 清单记录）")).toBeTruthy();
  expect(screen.queryByText(/test-provider|planned-cv/)).toBeNull();
  const sample = screen.getByRole("button", { name: "样例来源与原标注" });
  fireEvent.click(sample);
  const source = within(await screen.findByRole("dialog", { name: "样例来源与原标注" }));
  expect(source.getByText("输入摘要 original-digest")).toBeTruthy();
  fireEvent.click(source.getByRole("button", { name: "Close" }));
  await waitFor(() => expect(document.activeElement).toBe(sample));
  fireEvent.click(screen.getByRole("button", { name: "模型与数据去向" }));
  const model = within(await screen.findByRole("dialog", { name: "模型与数据去向" }));
  expect(model.getByText("test-provider / test-model")).toBeTruthy();
  expect(model.getByText(/配置与本次确认均不会授予外发权限/)).toBeTruthy();
  expect(model.getByText(/原始分数（缺失保留为空）/)).toBeTruthy();
});

it("keeps list rename input across the same account revalidation", async () => {
  vi.stubGlobal("matchMedia", (media:string)=>({media,matches:false,addListener(){},removeListener(){},addEventListener(){},removeEventListener(){}}));
  vi.stubGlobal("ResizeObserver",class {observe(){} unobserve(){} disconnect(){}});
  const row={id:"rec-a",display_name:"初始名称",source_label:"合成来源",source_kind:"upload",archived:false,metadata_version:0,run_status:null,latest_revision:null,updated_at:"2026-01-01T00:00:00Z"};
  const fetchMock = vi.fn<(path: string, options?: RequestInit) => Promise<Response>>(async () =>
    Response.json({items:[row],next_cursor:null,counts:{active:1,archived:0}}));
  vi.stubGlobal("fetch",fetchMock);
  function Host(){const m=useDraftMemory()!;useEffect(()=>m.authorize("a"),[m.authorize]);return <><button onClick={()=>m.suspend()}>暂停验证</button><button onClick={()=>m.authorize("a")}>恢复验证</button><Records onIdentityFailure={()=>{}}/></>;}
  render(<MemoryRouter><DraftMemoryProvider><Host/></DraftMemoryProvider></MemoryRouter>);
  fireEvent.click(await screen.findByRole("button",{name:"重命名"}));
  const name = screen.getByLabelText("记录名称");
  fireEvent.change(name, {target: {value: " "}});
  fireEvent.click(screen.getByRole("button", {name: "确认保存"}));
  expect(await screen.findByText("名称须为 1–80 个字符。")).toBeTruthy();
  expect(name.getAttribute("aria-invalid")).toBe("true");
  expect(fetchMock.mock.calls.some(([, options]) => options?.method === "PUT")).toBe(false);
  fireEvent.change(name, {target:{value:"持续输入"}});
  expect(name.getAttribute("aria-invalid")).toBe("false");
  fireEvent.click(screen.getByRole("button",{name:"暂停验证"}));fireEvent.click(screen.getByRole("button",{name:"恢复验证"}));
  expect((screen.getByLabelText("记录名称") as HTMLInputElement).value).toBe("持续输入");
});

it("hides old-page actions while the next page loads or fails", async () => {
  vi.stubGlobal("matchMedia",(media:string)=>({media,matches:false,addListener(){},removeListener(){},addEventListener(){},removeEventListener(){}}));
  vi.stubGlobal("ResizeObserver",class{observe(){} unobserve(){} disconnect(){}});
  let rejectPage!:(reason:Error)=>void;
  const record={id:"first-page",display_name:"第一页唯一名称",source_label:"第一来源",source_kind:"upload",archived:false,metadata_version:0,run_status:null,latest_revision:null,updated_at:"2026-01-01T00:00:00Z"};
  vi.stubGlobal("fetch",vi.fn((path:string)=>path.includes("cursor=next") ? new Promise<Response>((_,reject)=>{rejectPage=reject;}) : Promise.resolve(new Response(JSON.stringify({items:[record],snapshot_cursor:"next",matched_count:21,counts:{active:21,archived:0}})))));
  render(<MemoryRouter><Records onIdentityFailure={()=>{}}/></MemoryRouter>);
  expect(await screen.findByText("第一页唯一名称")).toBeTruthy();fireEvent.click(screen.getByRole("button",{name:"下一页"}));
  expect(screen.getByText("加载中…")).toBeTruthy();expect(screen.queryByText("第一页唯一名称")).toBeNull();expect(screen.queryByRole("button",{name:"重命名"})).toBeNull();
  rejectPage(Error("network"));await screen.findByText(/network/);expect(screen.queryByText("第一页唯一名称")).toBeNull();expect(screen.queryByRole("button",{name:"重命名"})).toBeNull();
});

it("ignores a delayed prior-mode listing after switching to archived", async () => {
  vi.stubGlobal("matchMedia",(media:string)=>({media,matches:false,addListener(){},removeListener(){},addEventListener(){},removeEventListener(){}}));
  vi.stubGlobal("ResizeObserver",class{observe(){} unobserve(){} disconnect(){}});
  let release!:(value:Response)=>void;
  const make=(name:string)=>({id:`id-${name}`,display_name:name,source_label:"合成来源",source_kind:"upload",archived:false,metadata_version:0,run_status:null,latest_revision:null,updated_at:"2026-01-01T00:00:00Z"});
  vi.stubGlobal("fetch",vi.fn((path:string)=>path.includes("mode=archived") ? Promise.resolve(new Response(JSON.stringify({items:[make("归档条目")],next_cursor:null,counts:{active:1,archived:1}}))) : new Promise<Response>(resolve=>{release=resolve;})));
  render(<MemoryRouter><Records onIdentityFailure={()=>{}}/></MemoryRouter>);
  fireEvent.click(screen.getByRole("button",{name:/已归档/}));expect(await screen.findByText("归档条目")).toBeTruthy();
  release(new Response(JSON.stringify({items:[make("旧模式条目")],next_cursor:null,counts:{active:1,archived:1}})));
  await waitFor(()=>expect(screen.queryByText("旧模式条目")).toBeNull());expect(screen.getByText("归档条目")).toBeTruthy();
});

it("keeps image selection available when recent studies fail and allows a separate retry", async () => {
  let recent=0;
  vi.stubGlobal("fetch",vi.fn((path:string)=>{
    if(path==="/api/samples") return Promise.resolve(new Response(JSON.stringify([])));
    if(path==="/api/image-records-recent") { recent++; return Promise.resolve(recent===1 ? new Response("{}",{status:503}) : new Response(JSON.stringify({items:[]}))); }
    throw Error("unexpected request");
  }));
  render(<MemoryRouter><Workspace onIdentityFailure={()=>{}}/></MemoryRouter>);
  expect(await screen.findByText("最近研究读取失败。")).toBeTruthy();
  expect((screen.getByRole("button",{name:"选择影像文件"}) as HTMLButtonElement).disabled).toBe(false);
  fireEvent.click(screen.getByRole("button",{name:"重试最近研究"}));
  expect(await screen.findByText("暂无可继续的研究。")).toBeTruthy();expect(recent).toBe(2);
});

it("keeps unapplied edits across sort and mode, aborts an old query, and restores an invalidated page", async () => {
  let release!: (response: Response) => void;
  let oldSignal: AbortSignal | null | undefined;
  const first = (count: number, next: string | null = null) =>
    Response.json({items:[],snapshot_cursor:next,matched_count:count,counts:{active:60,archived:60}});
  const fetchMock = vi.fn((path:string, options?:RequestInit) => {
    const q = new URL(path,"http://local").searchParams;
    if (q.get("cursor")) return Promise.resolve(new Response("{}",{status:409}));
    if (q.get("analysis") === "unrun") return Promise.resolve(first(24,"page-two"));
    if (q.has("sort") && !q.has("mode")) {
      oldSignal=options?.signal;
      return new Promise<Response>(resolve=>{release=resolve;});
    }
    return Promise.resolve(first(60));
  });
  vi.stubGlobal("fetch",fetchMock);
  render(<MemoryRouter><Records onIdentityFailure={()=>{}}/></MemoryRouter>);
  await screen.findByText("没有符合条件的记录。");
  const analysis=screen.getByRole("combobox", {name:"分析状态"});
  fireEvent.mouseDown(analysis);
  fireEvent.click(await screen.findByRole("option", {name:"未运行"}));
  expect(fetchMock).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("columnheader", { name: "更新时间" }));
  await waitFor(() => expect(oldSignal).toBeDefined());
  fireEvent.click(screen.getByRole("button",{name:/已归档/}));
  await screen.findByText("没有符合条件的记录。");
  expect(oldSignal?.aborted).toBe(true);
  expect(analysis.closest(".ant-select")?.querySelector(".ant-select-content")?.textContent).toContain("未运行");
  fireEvent.click(screen.getByRole("button",{name:/^确\s*定$/}));
  await waitFor(() => expect(new URL(fetchMock.mock.calls.at(-1)![0], "http://local").searchParams.get("analysis")).toBe("unrun"));
  await screen.findByText("没有符合条件的记录。");
  release(first(99));
  fireEvent.click(screen.getByRole("button",{name:"下一页"}));
  await screen.findByText("记录已变化，请返回第一页。");
  expect(screen.queryByRole("listitem", {name:"5"})).toBeNull();
  fireEvent.click(screen.getByRole("button",{name:"返回第一页"}));
  await screen.findByText("没有符合条件的记录。");
  const lastQuery = new URL(fetchMock.mock.calls.at(-1)![0], "http://local").searchParams;
  expect(lastQuery.get("analysis")).toBe("unrun");
  expect(lastQuery.get("sort")).toBe("updated_desc");
  expect(lastQuery.get("page")).toBe("1");
});


const teachingSamples = Array.from({ length: 5 }, (_, index) => {
  const number = index + 1;
  const lesson: SampleLearning = {
    version: "fixture-learning",
    sample_id: `sample-${number}`,
    source_entry: `fixture-${number}.png`,
    source_name: "登记来源",
    source_url: "https://example.test",
    source_metadata_sha256: "fixture-hash",
    source_view: "PA",
    source_labels: [],
    training_model: "fixture-model",
    training_split: "absent",
    question: `样例 ${number} 的登记教学问题是什么？`,
    comparison: "核对本次依据。",
  };
  return { id: lesson.sample_id, label: `样例 ${number}`, available: true, sample_learning: lesson };
});

it.each([...teachingSamples, null])("shows the bound learning question along the single-image flow (%o)", async sample => {
  const lesson = sample?.sample_learning ?? null;
  const fetchMock = vi.fn(async (path: string, options?: RequestInit) => {
    if (path === "/api/samples") return Response.json(teachingSamples);
    if (path === "/api/image-inputs") {
      expect((options?.body as FormData).get("sample_id")).toBe(sample?.id ?? null);
      if (!sample) expect((options?.body as FormData).get("file")).toBeInstanceOf(File);
      return Response.json({ id: "staging" });
    }
    if (path === "/api/image-inputs/staging") return Response.json({
      source_kind: sample ? "sample" : "upload", source_label: sample?.label ?? "上传",
      width: 1024, height: 1024, view_evidence: "PA", sample_learning: lesson,
    });
    if (path === "/api/image-inputs/staging/confirm") return Response.json({ id: "confirmed" });
    if (path === "/api/image-records/confirmed/run") return Response.json({ id: "run-a" });
    return Response.json({}, { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  const { container } = render(<MemoryRouter><Routes>
    <Route path="/" element={<Workspace onIdentityFailure={() => {}} />} />
    <Route path="/confirm/:id" element={<Confirm onIdentityFailure={() => {}} />} />
    <Route path="/runs/:id" element={<ResultOverviewCard reading overview={{
      version: "run-result-overview-v1", run_id: "run-a", basis: "local_evidence",
      available: 5, total: 5, model_version: "fixture",
      sample: lesson, limitation: "研究边界。",
      sentences: [{ id: "next", text: lesson?.question ?? "查看本图依据。" }],
    }} />} />
  </Routes></MemoryRouter>);

  await screen.findByRole("button", { name: "选择样例 1" });
  for (const item of teachingSamples) {
    const select = screen.getByRole("button", { name: `选择${item.label}` });
    expect(document.getElementById(select.getAttribute("aria-describedby")!)?.textContent)
      .toContain(item.sample_learning.question);
  }
  if (sample) fireEvent.click(screen.getByRole("button", { name: `选择${sample.label}` }));
  else fireEvent.drop(container.querySelector(".ui-upload-zone")!, {
    dataTransfer: { files: [new File(["fixture"], "upload.png", { type: "image/png" })] },
  });

  fireEvent.load(await screen.findByAltText("已选择的影像预览"));
  if (lesson) expect(screen.getAllByText(lesson.question, { exact: false })).toHaveLength(1);
  else expect(container.querySelector(".sample-learning-question")).toBeNull();
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(screen.getByRole("button", { name: "开始分析" }));
  await screen.findByRole("heading", { name: "本次结果说明" });
  if (lesson) expect(screen.getAllByText(lesson.question, { exact: false })).toHaveLength(1);
  else {
    fireEvent.click(screen.getByRole("button", { name: "查看整图模型说明" }));
    expect(screen.getByText("查看本图依据。")).toBeTruthy();
    expect(container.querySelector(".sample-learning-question")).toBeNull();
  }
  expect(fetchMock.mock.calls.filter(([path]) => path === "/api/image-inputs")).toHaveLength(1);
  expect(fetchMock.mock.calls.filter(([path]) => path === "/api/image-records/confirmed/run")).toHaveLength(1);
});
