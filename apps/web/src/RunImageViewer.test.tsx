// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { useEffect } from "react";
import { DraftMemoryProvider, useDraftMemory } from "./DraftMemory";
import { RunImageViewer } from "./RunImageViewer";

const dialogMethods = ["showModal", "close"] as const;
const originalMethods = dialogMethods.map(method =>
  Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, method));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  dialogMethods.forEach((method, index) => {
    const original = originalMethods[index];
    if (original) Object.defineProperty(HTMLDialogElement.prototype, method, original);
    else Reflect.deleteProperty(HTMLDialogElement.prototype, method);
  });
});

it("hides and reloads protected pixels on session revalidation while keeping the same owner's zoom", async () => {
  Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
    configurable: true,
    value(this: HTMLDialogElement) { this.open = true; },
  });
  Object.defineProperty(HTMLDialogElement.prototype, "close", {
    configurable: true,
    value(this: HTMLDialogElement) { this.open = false; },
  });
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  const revoke = vi.fn();
  const create = vi.fn().mockReturnValueOnce("blob:before").mockReturnValueOnce("blob:after");
  vi.stubGlobal("URL", class extends URL {
    static createObjectURL = create;
    static revokeObjectURL = revoke;
  });
  let requests = 0;
  let returnReload!: (response: Response) => void;
  const reload = new Promise<Response>(resolve => { returnReload = resolve; });
  const sha = "a".repeat(64);
  const response = () => new Response(new Uint8Array([137, 80, 78, 71]), {
    headers: {
      "content-type": "image/png", "X-Vision-Run": "run", "X-Vision-Record": "record",
      "X-Vision-Image-SHA256": sha,
    },
  });
  vi.stubGlobal("fetch", vi.fn((path: string) => path.endsWith("/original")
    ? (++requests === 1 ? Promise.resolve(response()) : reload)
    : Promise.resolve(Response.json({ run_id: "run", record_id: "record", catalog: null }))));

  const handleIdentity = vi.fn();
  const close = vi.fn();
  function Harness() {
    const { authorize, suspend } = useDraftMemory()!;
    useEffect(() => authorize("same-owner"), [authorize]);
    return <>
      <button onClick={suspend}>suspend</button>
      <button onClick={() => authorize("same-owner")}>resume</button>
      <RunImageViewer runId="run" recordId="record" savedSha={sha} selected="E1"
        onClose={close} onIdentityFailure={handleIdentity} />
    </>;
  }
  render(<DraftMemoryProvider><Harness /></DraftMemoryProvider>);
  function decode(image: HTMLElement) {
    Object.defineProperties(image, { naturalWidth: { value: 32 }, naturalHeight: { value: 24 } });
    fireEvent.load(image);
  }
  decode(await screen.findByAltText("当前运行的保存原图"));
  fireEvent.click(screen.getByRole("button", { name: "放大原图" }));
  expect(screen.getByText("125%")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "suspend" }));
  expect(screen.queryByAltText("当前运行的保存原图")).toBeNull();
  expect(revoke).toHaveBeenCalledWith("blob:before");
  fireEvent.click(screen.getByRole("button", { name: "resume" }));
  expect(screen.getByText("正在读取原图…")).toBeTruthy();
  await act(async () => returnReload(response()));
  const image = await screen.findByAltText("当前运行的保存原图");
  expect(image.getAttribute("src")).toBe("blob:after");
  decode(image);
  await waitFor(() => expect(screen.getByText("125%")).toBeTruthy());
  expect(requests).toBe(2);
  expect(handleIdentity).not.toHaveBeenCalled();
});
