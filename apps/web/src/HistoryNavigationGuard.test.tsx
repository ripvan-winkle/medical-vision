// @vitest-environment jsdom
import { useEffect, useState } from "react";
import { afterEach, expect, it } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider, useLocation } from "react-router";
import { DraftMemoryProvider, useDraftMemory, type NavigationTarget } from "./DraftMemory";
import { HistoryNavigationGuard } from "./HistoryNavigationGuard";

afterEach(cleanup);
function Harness() {
  const memory = useDraftMemory()!;
  const [target, setTarget] = useState<NavigationTarget | null>(null);
  const location = useLocation();
  useEffect(() => { memory.authorize("owner"); }, [memory.authorize]);
  useEffect(() => memory.registerNavigationGuard((next) => { setTarget(next); return true; }), [memory.registerNavigationGuard]);
  return <><HistoryNavigationGuard /><p data-testid="location">{location.pathname}:{JSON.stringify(location.state)}</p>{target && <><p data-testid="target">{target.to}</p><button onClick={() => { target.cancel?.(); setTarget(null); }}>cancel</button><button onClick={() => { target.resume?.(); setTarget(null); }}>proceed</button></>}</>;
}
function mount() {
  const router = createMemoryRouter([{ path: "*", element: <DraftMemoryProvider><Harness /></DraftMemoryProvider> }], { initialEntries: [{ pathname: "/report", state: { reportFrom: "/version" } }, "/version", "/review"], initialIndex: 2 });
  render(<RouterProvider router={router} />);
  return router;
}
it("cancels and then proceeds to the original history entry", async () => {
  const router = mount();
  await act(async () => { await router.navigate(-1); });
  expect(screen.getByTestId("location").textContent).toContain("/review");
  expect(screen.getByTestId("target").textContent).toBe("/version");
  fireEvent.click(screen.getByText("cancel"));
  expect(router.state.location.pathname).toBe("/review");
  await act(async () => { await router.navigate(-2); });
  await waitFor(() => expect(screen.getByTestId("target").textContent).toBe("/report"));
  fireEvent.click(screen.getByText("proceed"));
  await waitFor(() => expect(router.state.location.pathname).toBe("/report"));
  expect(router.state.location.state).toEqual({ reportFrom: "/version" });
  expect(router.state.historyAction).toBe("POP");
});
it("retains the first destination when repeated history navigation is blocked", async () => {
  const router = mount();
  await act(async () => { await router.navigate(-1); });
  await act(async () => { await router.navigate(-2); });
  expect(screen.getByTestId("target").textContent).toBe("/version");
  fireEvent.click(screen.getByText("proceed"));
  await waitFor(() => expect(router.state.location.pathname).toBe("/version"));
});

it("releases a temporary loading refusal so a later POP can prompt normally", async () => {
  function LoadingHarness() {
    const memory = useDraftMemory()!;
    const [ready, setReady] = useState(false);
    const [target, setTarget] = useState<NavigationTarget | null>(null);
    useEffect(() => { memory.authorize("owner"); }, [memory.authorize]);
    useEffect(() => memory.registerNavigationGuard((next) => {
      if (!ready) next.rejectWithoutPrompt?.();
      else setTarget(next);
      return true;
    }), [memory.registerNavigationGuard, ready]);
    return <><HistoryNavigationGuard /><button onClick={() => setReady(true)}>ready</button>{target && <button onClick={() => target.resume?.()}>continue</button>}</>;
  }
  const router = createMemoryRouter([{ path: "*", element: <DraftMemoryProvider><LoadingHarness /></DraftMemoryProvider> }], { initialEntries: ["/previous", "/review"], initialIndex: 1 });
  render(<RouterProvider router={router} />);
  await act(async () => { await router.navigate(-1); });
  expect(router.state.location.pathname).toBe("/review");
  expect(screen.queryByText("continue")).toBeNull();
  fireEvent.click(screen.getByText("ready"));
  await act(async () => { await router.navigate(-1); });
  expect(screen.getByText("continue")).toBeTruthy();
  fireEvent.click(screen.getByText("continue"));
  await waitFor(() => expect(router.state.location.pathname).toBe("/previous"));
});
