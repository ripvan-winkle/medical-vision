import { useCallback, useEffect, useRef } from "react";
import { useBlocker, type Blocker, type BlockerFunction } from "react-router";
import { useDraftMemory } from "./DraftMemory";

// Let the router restore the current history entry before showing the existing
// draft prompt. Its proceed callback replays the original POP, including state.
export function HistoryNavigationGuard() {
  const { guardNavigation, active, epoch } = useDraftMemory()!;
  const pending = useRef(false);
  const firstBlocker = useRef<Blocker | null>(null);
  const latestBlocker = useRef<Blocker | null>(null);
  const check = useCallback<BlockerFunction>(
    ({ historyAction, currentLocation, nextLocation }) => {
      if (historyAction !== "POP") return false;
      if (pending.current) return true;
      if (
        currentLocation.pathname === nextLocation.pathname &&
        currentLocation.search === nextLocation.search &&
        currentLocation.hash === nextLocation.hash
      ) return false;
      let temporary = false;
      const blocked = guardNavigation({
        to: nextLocation.pathname + nextLocation.search + nextLocation.hash,
        options: { state: nextLocation.state },
        rejectWithoutPrompt: () => { temporary = true; },
        resume: () => {
          const blocker = firstBlocker.current ?? latestBlocker.current;
          pending.current = false;
          firstBlocker.current = null;
          if (blocker?.state === "blocked") blocker.proceed();
        },
        cancel: () => {
          pending.current = false;
          firstBlocker.current = null;
          const blocker = latestBlocker.current;
          if (blocker?.state === "blocked") blocker.reset();
        },
      });
      if (blocked && !temporary) pending.current = true;
      return blocked;
    },
    [guardNavigation],
  );
  const blocker = useBlocker(check);
  useEffect(() => {
    latestBlocker.current = blocker;
    if (pending.current && blocker.state === "blocked" && !firstBlocker.current)
      firstBlocker.current = blocker;
    else if (!pending.current && blocker.state === "blocked") blocker.reset();
  }, [blocker]);
  useEffect(() => {
    if (!active && pending.current) {
      pending.current = false;
      firstBlocker.current = null;
      if (latestBlocker.current?.state === "blocked") latestBlocker.current.reset();
    }
  }, [active, epoch]);
  return null;
}
