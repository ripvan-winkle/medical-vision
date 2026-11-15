import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

export type DraftItem = {
  text: string | null;
  opinion: "未复核" | "认可" | "存疑" | "不同意";
  reason: string;
};
export type DraftContent = { items: Record<string, DraftItem>; note: string };
export type FrozenWrite = {
  key: string;
  body: {
    base: string;
    expected_revision: number;
    adopt_base: boolean;
  } & DraftContent;
};
export type MemoryDraft = {
  owner: string;
  base: string;
  revision: number;
  content: DraftContent;
  dirty: boolean;
  adoptBase?: boolean;
  pending?: FrozenWrite;
};
export type Marker = { owner: string; key: string };
type Memory = {
  owner: string | null;
  active: boolean;
  epoch: number;
  drafts: Map<string, MemoryDraft>;
  suspend: () => void;
  authorize: (owner: string) => void;
  clear: () => void;
  track: (controller: AbortController) => () => void;
};
const Context = createContext<Memory | null>(null);
const PREFIX = "vision-review-pending:";
export function readMarker(run: string): Marker | null {
  try {
    const raw = sessionStorage.getItem(PREFIX + run);
    if (!raw) return null;
    const value = JSON.parse(raw) as Marker;
    return typeof value.owner === "string" && typeof value.key === "string"
      ? value
      : null;
  } catch {
    return null;
  }
}
export function writeMarker(run: string, value: Marker | null) {
  try {
    if (value) sessionStorage.setItem(PREFIX + run, JSON.stringify(value));
    else sessionStorage.removeItem(PREFIX + run);
    return true;
  } catch {
    return false;
  }
}
function clearMarkers() {
  try {
    for (let index = sessionStorage.length - 1; index >= 0; index--) {
      const key = sessionStorage.key(index);
      if (key?.startsWith(PREFIX)) sessionStorage.removeItem(key);
    }
  } catch {
    /* No plaintext is stored here. */
  }
}
function clearForeignMarkers(owner: string) {
  try {
    for (let index = sessionStorage.length - 1; index >= 0; index--) {
      const key = sessionStorage.key(index);
      if (!key?.startsWith(PREFIX)) continue;
      const raw = sessionStorage.getItem(key);
      try {
        if (!raw || JSON.parse(raw).owner !== owner)
          sessionStorage.removeItem(key);
      } catch {
        sessionStorage.removeItem(key);
      }
    }
  } catch {
    /* No plaintext is stored here. */
  }
}
export function DraftMemoryProvider({ children }: { children: ReactNode }) {
  const drafts = useRef(new Map<string, MemoryDraft>());
  const ownerRef = useRef<string | null>(null);
  const controllers = useRef(new Set<AbortController>());
  const [state, setState] = useState({
    owner: null as string | null,
    active: false,
    epoch: 0,
  });
  const suspend = useCallback(() => {
    for (const controller of controllers.current) controller.abort();
    controllers.current.clear();
    setState((old) => ({ ...old, active: false, epoch: old.epoch + 1 }));
  }, []);
  const clear = useCallback(() => {
    for (const controller of controllers.current) controller.abort();
    controllers.current.clear();
    drafts.current.clear();
    clearMarkers();
    ownerRef.current = null;
    setState((old) => ({ owner: null, active: false, epoch: old.epoch + 1 }));
  }, []);
  const authorize = useCallback((owner: string) => {
    if (ownerRef.current !== null && ownerRef.current !== owner) {
      drafts.current.clear();
      clearMarkers();
    }
    clearForeignMarkers(owner);
    ownerRef.current = owner;
    setState((old) => ({ owner, active: true, epoch: old.epoch + 1 }));
  }, []);
  const track = useCallback((controller: AbortController) => {
    controllers.current.add(controller);
    return () => controllers.current.delete(controller);
  }, []);
  const value = useMemo(
    () => ({
      ...state,
      drafts: drafts.current,
      suspend,
      authorize,
      clear,
      track,
    }),
    [state, suspend, authorize, clear, track],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
export function useDraftMemory() {
  return useContext(Context);
}
