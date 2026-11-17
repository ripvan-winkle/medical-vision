// @vitest-environment jsdom
import { useEffect } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { DraftMemoryProvider, useDraftMemory } from "./DraftMemory";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { TrialExplanations } from "./TrialExplanations";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const evidence = [
  { reference: "E1", label: "肺不张", score: 0.124857 },
  { reference: "E2", label: "心影增大", score: 0.348719 },
];
const trial = {
  focus: "E2",
  knowledge_id: "K2",
  corpus_sha256: "a".repeat(64),
  status: "approved",
  result_origin: "synthetic_mock",
  output_text: "通用知识解释",
  source_snapshot: {
    excerpt: "实际发送的片段",
    attribution: "Belde",
    url: "https://example.org/source",
    license: "CC BY 4.0",
    license_url: "https://creativecommons.org/licenses/by/4.0/",
    location: "Introduction",
    scope_version: "20261118",
  },
};
const props = {
  runId: "run",
  evidence,
  onEvidence: vi.fn(),
  onIdentityFailure: vi.fn(),
};

it("shows local evidence and the exact stored source after choosing the focus", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(
        new Response(
          JSON.stringify({ run_id: "run", items: [trial], can_submit: false }),
        ),
      ),
  );
  render(<TrialExplanations {...props} />);
  await screen.findByText("该焦点暂无联调解释。");
  fireEvent.change(screen.getByLabelText("选择证据"), {
    target: { value: "E2" },
  });
  expect(screen.getByText(/0.3487/)).toBeTruthy();
  expect(screen.getByText("实际发送的片段")).toBeTruthy();
  expect(screen.getByText(/未经校准/)).toBeTruthy();
  expect(vi.mocked(fetch)).toHaveBeenCalledTimes(1);
});

it("only submits the bound focus on explicit action", async () => {
  const request = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          run_id: "run",
          items: [],
          can_submit: true,
          submit_focus: "E2",
        }),
      ),
    )
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ status: "pending_review" })),
    )
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({ run_id: "run", items: [trial], can_submit: false }),
      ),
    );
  vi.stubGlobal("fetch", request);
  render(<TrialExplanations {...props} />);
  await screen.findByText("该焦点暂无联调解释。");
  expect(screen.queryByText("显式发起合成联调")).toBeNull();
  fireEvent.change(screen.getByLabelText("选择证据"), {
    target: { value: "E2" },
  });
  fireEvent.click(screen.getByText("显式发起合成联调"));
  await waitFor(() => expect(screen.getByText("通用知识解释")).toBeTruthy());
  expect(request.mock.calls[1][1].method).toBe("POST");
  expect(request).toHaveBeenCalledTimes(3);
});

it("clears the busy state on Run change and ignores an old response", async () => {
  let release!: (r: Response) => void;
  const request = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          run_id: "old",
          items: [],
          can_submit: true,
          submit_focus: "E2",
        }),
      ),
    )
    .mockImplementationOnce(
      () =>
        new Promise<Response>((resolve) => {
          release = resolve;
        }),
    )
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          run_id: "new",
          items: [],
          can_submit: true,
          submit_focus: "E2",
        }),
      ),
    );
  vi.stubGlobal("fetch", request);
  const view = render(<TrialExplanations {...props} runId="old" />);
  await screen.findByText("该焦点暂无联调解释。");
  fireEvent.change(screen.getByLabelText("选择证据"), {
    target: { value: "E2" },
  });
  fireEvent.click(screen.getByText("显式发起合成联调"));
  expect(screen.getByText("正在提交…")).toBeTruthy();
  view.rerender(<TrialExplanations {...props} runId="new" />);
  const button = await screen.findByRole("button", {
    name: "显式发起合成联调",
  });
  expect((button as HTMLButtonElement).disabled).toBe(false);
  release(new Response(JSON.stringify({ status: "pending_review" })));
  await waitFor(() => expect(request).toHaveBeenCalledTimes(3));
  expect(screen.queryByText("通用知识解释")).toBeNull();
  request
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ status: "pending_review" })),
    )
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({ run_id: "new", items: [trial], can_submit: false }),
      ),
    );
  fireEvent.click(button);
  await screen.findByText("通用知识解释");
  expect(request.mock.calls[3][1].method).toBe("POST");
});

it("does not show the previous account response after identity changes", async () => {
  let release!: (r: Response) => void;
  const request = vi
    .fn()
    .mockImplementationOnce(
      () =>
        new Promise<Response>((resolve) => {
          release = resolve;
        }),
    )
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({ run_id: "run", items: [], can_submit: false }),
      ),
    );
  vi.stubGlobal("fetch", request);
  function Harness() {
    const memory = useDraftMemory()!;
    useEffect(() => memory.authorize("first"), [memory.authorize]);
    return (
      <>
        <button onClick={() => memory.authorize("second")}>切换身份</button>
        <TrialExplanations {...props} />
      </>
    );
  }
  render(
    <DraftMemoryProvider>
      <Harness />
    </DraftMemoryProvider>,
  );
  await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
  fireEvent.click(screen.getByText("切换身份"));
  await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
  release(
    new Response(
      JSON.stringify({ run_id: "run", items: [trial], can_submit: false }),
    ),
  );
  await waitFor(() => expect(screen.queryByText("通用知识解释")).toBeNull());
});

it("hides the trial card for ordinary Runs without bindings or results", async () => {
  const request = vi
    .fn()
    .mockResolvedValue(
      new Response(
        JSON.stringify({ run_id: "run", items: [], can_submit: false }),
      ),
    );
  vi.stubGlobal("fetch", request);
  render(<TrialExplanations {...props} />);
  await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
  await waitFor(() =>
    expect(screen.queryByText("本次运行的联调解释")).toBeNull(),
  );
  expect(screen.queryByText(/本地 Evidence/)).toBeNull();
});

it("offers read retry on failure without duplicating Evidence", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response("", { status: 503 })),
  );
  render(<TrialExplanations {...props} />);
  await screen.findByText("解释记录读取失败，已有证据仍可查看。");
  expect(screen.queryByText(/本地 Evidence/)).toBeNull();
  expect(screen.getByRole("button", { name: "重新读取解释记录" })).toBeTruthy();
});

it("shows pending and legacy statuses without publishing unreviewed text", async () => {
  const pending = { ...trial, status: "pending_review", output_text: null };
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(
        new Response(
          JSON.stringify({
            run_id: "run",
            items: [pending],
            can_submit: false,
          }),
        ),
      ),
  );
  render(<TrialExplanations {...props} />);
  await screen.findByText("该焦点暂无联调解释。");
  fireEvent.change(screen.getByLabelText("选择证据"), {
    target: { value: "E2" },
  });
  expect(
    screen.getByText("通用知识解释等待材料审核，暂不展示正文。"),
  ).toBeTruthy();
  expect(screen.queryByText("通用知识解释")).toBeNull();
});
