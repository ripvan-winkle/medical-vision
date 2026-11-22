import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import type { NavigateOptions } from "react-router";

export type DraftItem = {
  text: string | null;
  opinion: "未复核" | "认可" | "存疑" | "不同意";
  reason: string;
};
export type SummarySource = {
  id: string;
  kind: "answer" | "knowledge";
  run_id: string;
  body_key: string;
  body_label: string;
  turn_id?: string;
  text: string;
  references: string[];
  evidence: { reference: string; label: string; score: number | null }[];
  knowledge_refs: {
    reference: string;
    corpus_version: string;
    catalog_sha256: string;
    entry: {
      excerpt: { text: string };
      source: {
        title: string;
        organization: string;
        version: string;
        location: string;
        url: string;
      };
      license: { name: string; url: string };
    };
  }[];
};
export type PersonalRecord = {
  id: string;
  kind: "personal";
  run_id: string;
  author: "reviewer";
  text: string;
};
export type SummaryItem = SummarySource | PersonalRecord;
export type DraftContent = {
  items: Record<string, DraftItem>;
  note: string;
  summary?: SummaryItem[];
};
export type FrozenWrite = {
  key: string;
  body: {
    base: string;
    expected_revision: number;
    adopt_base: boolean;
    base_revision_id: string | null;
    adopt_revision: boolean;
    continuation_source_id?:string;
  } & DraftContent;
};
export type MemoryDraft = {
  owner: string;
  base: string;
  revision: number;
  content: DraftContent;
  dirty: boolean;
  formalBase: string | null;
  continuation?:{sourceId:string;sourceNumber:number;baseNumber?:number};
  persistedBase?: string;
  persistedFormalBase?: string | null;
  savedDraftRevision?: string;
  adoptRevision?: boolean;
  adoptBase?: boolean;
  pending?: FrozenWrite;
};
export type Marker = { owner: string; key: string };
export type ReanalysisDisposition = {label:string; saveOperationId?:string};
export const continuationPrefix = "vision-continuation-pending:";
export const reanalysisPrefix = "vision-reanalysis-pending:";

export type NavigationTarget = {
  kind?: "reanalyze";
  to: string;
  options?: Pick<NavigateOptions, "state" | "replace">;
  resume?: (disposition?: ReanalysisDisposition) => void;
  cancel?: () => void;
  rejectWithoutPrompt?: () => void;
};
type Memory = {
  owner: string | null;
  active: boolean;
  epoch: number;
  drafts: Map<string, MemoryDraft>;
  saves: Map<string, { owner: string; frozen: FrozenSave }>;
  historyGrants: Map<
    string,
    { owner: string; content: string; revision: number }
  >;
  suspend: () => void;
  authorize: (owner: string) => void;
  clear: () => void;
  track: (controller: AbortController) => () => void;
  registerNavigationGuard: (
    guard: (target: NavigationTarget) => boolean,
  ) => () => void;
  guardNavigation: (target: NavigationTarget) => boolean;
};
const Context = createContext<Memory | null>(null);
const PREFIX = "vision-review-pending:";
const SAVE_PREFIX = "vision-save-pending:";
const CHECK_PREFIX = "vision-check-pending:";
export type FrozenSave = {
  key: string;
  proof?: {
    instance: symbol;
    generation: number;
    operation: number;
    sourceGeneration: number;
    owner: string;
    epoch: number;
    snapshot: string;
  };
  body: {
    base_revision_id: string | null;
    source_digest: string;
    reading_digest?: string;
    reanalysis_draft_revision?: number;
    covered_draft_revision?: number;
    continuation_source_id?:string;
    continuation_draft_revision?:number;
  } & DraftContent;
  localContent: DraftContent;
};
export function readSaveMarker(run: string): Marker | null {
  try {
    const raw = sessionStorage.getItem(SAVE_PREFIX + run);
    if (!raw) return null;
    const value = JSON.parse(raw) as Marker;
    return typeof value.owner === "string" && typeof value.key === "string"
      ? value
      : null;
  } catch {
    return null;
  }
}
export function writeSaveMarker(run: string, value: Marker | null) {
  try {
    if (value) sessionStorage.setItem(SAVE_PREFIX + run, JSON.stringify(value));
    else sessionStorage.removeItem(SAVE_PREFIX + run);
    return true;
  } catch {
    return false;
  }
}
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
      if (
        key?.startsWith(PREFIX) ||
        key?.startsWith(SAVE_PREFIX) ||
        key?.startsWith(CHECK_PREFIX) ||
        key?.startsWith(reanalysisPrefix) ||
        key?.startsWith(continuationPrefix) ||
        key?.startsWith("vision-followup:") ||
        key?.startsWith("vision-followup-base:")
      )
        sessionStorage.removeItem(key);
    }
  } catch {
    /* No plaintext is stored here. */
  }
}
function clearForeignMarkers(owner: string) {
  try {
    for (let index = sessionStorage.length - 1; index >= 0; index--) {
      const key = sessionStorage.key(index);
      if (key?.startsWith("vision-followup:") || key?.startsWith("vision-followup-base:")) {
        if (key.split(":")[1] !== owner) sessionStorage.removeItem(key);
        continue;
      }
      if (
        !key?.startsWith(PREFIX) &&
        !key?.startsWith(SAVE_PREFIX) &&
        !key?.startsWith(CHECK_PREFIX) &&
        !key?.startsWith(reanalysisPrefix) &&
        !key?.startsWith(continuationPrefix)
      )
        continue;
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
  const saves = useRef(
    new Map<string, { owner: string; frozen: FrozenSave }>(),
  );
  const historyGrants = useRef(
    new Map<string, { owner: string; content: string; revision: number }>(),
  );
  const ownerRef = useRef<string | null>(null);
  const navigationGuard = useRef<
    ((target: NavigationTarget) => boolean) | null
  >(null);
  const registerNavigationGuard = useCallback(
    (guard: (target: NavigationTarget) => boolean) => {
      navigationGuard.current = guard;
      return () => {
        if (navigationGuard.current === guard) navigationGuard.current = null;
      };
    },
    [],
  );
  const guardNavigation = useCallback(
    (target: NavigationTarget) => navigationGuard.current?.(target) ?? false,
    [],
  );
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
    saves.current.clear();
    historyGrants.current.clear();
    clearMarkers();
    ownerRef.current = null;
    setState((old) => ({ owner: null, active: false, epoch: old.epoch + 1 }));
  }, []);
  const authorize = useCallback((owner: string) => {
    if (ownerRef.current !== null && ownerRef.current !== owner) {
      drafts.current.clear();
      saves.current.clear();
      historyGrants.current.clear();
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
      saves: saves.current,
      historyGrants: historyGrants.current,
      suspend,
      authorize,
      clear,
      track,
      registerNavigationGuard,
      guardNavigation,
    }),
    [
      state,
      suspend,
      authorize,
      clear,
      track,
      registerNavigationGuard,
      guardNavigation,
    ],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
export function useDraftMemory() {
  return useContext(Context);
}

export function blocksRevisionRead(memory: Memory, runId: string): boolean {
  const draft = memory.drafts.get(runId);
  if (readMarker(runId) || readSaveMarker(runId) || draft?.pending) return true;
  if (!draft) return false;
  if (draft.owner !== memory.owner) return true;
  // A confirmed formal save can cover an earlier synchronized draft. Its
  // revision number remains available when the records list reopens history.
  const covered = Boolean(draft.savedDraftRevision && draft.savedDraftRevision === draft.formalBase);
  if (!draft.dirty && (!draft.revision || covered)) return false;
  const grant = memory.historyGrants.get(runId);
  return !(grant && grant.owner === memory.owner && grant.revision === draft.revision
    && grant.content === JSON.stringify(draft.content));
}
