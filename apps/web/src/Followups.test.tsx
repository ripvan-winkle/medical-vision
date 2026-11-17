// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { Followups } from "./Followups";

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
  fireEvent.click(screen.getByRole("button", { name: "E1 的来源是什么？" }));
  expect(posts).toBe(0);
  fireEvent.change(screen.getByLabelText("输入问题"), {
    target: { value: "E1 来源？" },
  });
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await screen.findByText("未经校准");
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
  await screen.findByRole("option", { name: "已保存版本 v1" });
  fireEvent.change(screen.getByLabelText("正文依据"), {
    target: { value: "v1" },
  });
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
        label: base === "v1" ? "已保存版本 v1" : "机器原稿",
        items: [],
      });
    }),
  );
  const view = render(<Followups {...props} />);
  await screen.findByRole("option", { name: "已保存版本 v1" });
  fireEvent.change(screen.getByLabelText("正文依据"), {
    target: { value: "v1" },
  });
  await screen.findByText(/当前依据：已保存版本 v1/);
  view.unmount();
  render(<Followups {...props} />);
  await screen.findByText(/当前依据：已保存版本 v1/);
  expect((screen.getByLabelText("正文依据") as HTMLSelectElement).value).toBe(
    "v1",
  );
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
  fireEvent.click(screen.getByRole("button", { name: "发送问题" }));
  await screen.findByText("本地回答");
  expect(keys).toEqual(["same-operation", "same-operation"]);
});
