import { Modal, Space } from "antd";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { carryRecordList } from "./recordQuery";
import { Alert, Button, DialogActions, Input } from "./ui-contract/components";
import { request } from "./identity";
import { Review, type ReviewOriginal } from "./Review";
import { SummaryList } from "./SummaryList";
import { FormalSave, type FormalSaveHandle, type FormalSaveStatus } from "./FormalSave";
import type { ReviewBinding } from "./report/reading";
import type { SummaryEvent } from "./SummaryButton";
import {
  readMarker,
  readSaveMarker,
  writeMarker,
  writeSaveMarker,
  useDraftMemory,
  type DraftContent,
  type FrozenWrite,
  type MemoryDraft,
  type NavigationTarget,
  type SummaryItem,
  type PersonalRecord,
} from "./DraftMemory";

type Props = {
  runId: string;
  originals: ReviewOriginal[];
  readingDigest?: string;
  commonOriginalLimitation?: string | null;
  openResearchRecords?: boolean;
  onReturnToConversation?: () => void;
  onSkipReview?: () => void;
  onLocate: (reference: string) => void;
  onIdentityFailure: (reason: "401" | "503") => void;
  onRefreshOriginal: () => void;
  onRequestAttention?: () => void;
  onDraftStatusChange?: (status: string) => void;
  onFormalStatusChange?: (status: string) => void;
  onTentativeChange?: (changed: boolean) => void;
};
type ServerDraft = {
  base_token: string;
  base_revision_id?: string | null;
  continuation_source_id?:string;
  continuation_source_number?:number;
  base_revision_number?:number;
  revision: number;
  content: DraftContent;
  expires_at: string;
};
function continuationOf(draft:ServerDraft|null) {
  return draft?.continuation_source_id && draft.continuation_source_number ?
    {sourceId:draft.continuation_source_id,sourceNumber:draft.continuation_source_number,baseNumber:draft.base_revision_number} : undefined;
}
type Snapshot = {
  base: string;
  draft: ServerDraft | null;
  is_current_run?: boolean;
  covered_revision_id?: string | null;
  formal_head_id?: string | null;
  saved_draft?: { id: string; content: DraftContent };
};
type ComparisonVersion = { revision: { id: string; number: number }; source_digest: string;
  content: DraftContent & { review_bindings?: Record<string, ReviewBinding> } };
type Receipt = {
  outcome: "applied" | "unchanged" | "conflict";
  revision: number;
};
type Mode =
  | "loading"
  | "clean"
  | "dirty"
  | "rejected"
  | "saving"
  | "unknown"
  | "unknown_suspended"
  | "conflict"
  | "preparation_error"
  | "unavailable";
const blank = (originals: ReviewOriginal[]): DraftContent => ({
  items: Object.fromEntries(
    originals.map((item) => [
      item.reference,
      { text: null, opinion: "未复核", reason: "" },
    ]),
  ),
  note: "",
});
const canonicalValue = (value: unknown): unknown => {
  if (Array.isArray(value)) return value.map(canonicalValue);
  if (value && typeof value === "object")
    return Object.fromEntries(Object.entries(value).sort(([a], [b]) => a.localeCompare(b)).map(([key, item]) => [key, canonicalValue(item)]));
  return value;
};
const same = (a: unknown, b: unknown) =>
  JSON.stringify(canonicalValue(a)) === JSON.stringify(canonicalValue(b));

export function ConnectedReview(props: Props) {
  const memory = useDraftMemory();
  if (!memory)
    return <Review originals={props.originals} onLocate={props.onLocate}
      commonOriginalLimitation={props.commonOriginalLimitation} onSkipReview={props.onSkipReview} />;
  return <DraftReview {...props} />;
}

function DraftReview({
  runId,
  originals,
  readingDigest,
  commonOriginalLimitation,
  openResearchRecords,
  onReturnToConversation,
  onSkipReview,
  onLocate,
  onIdentityFailure,
  onRefreshOriginal,
  onRequestAttention,
  onDraftStatusChange,
  onFormalStatusChange,
  onTentativeChange,
}: Props) {
  const memory = useDraftMemory()!;
  const [tentative, setTentative] = useState(false);
  const tentativeRef = useRef(false);
  const reportTentative = useCallback((changed: boolean) => {
    tentativeRef.current = changed;
    setTentative(changed);
    onTentativeChange?.(changed);
  }, [onTentativeChange]);
  const sourceKey = JSON.stringify(originals);
  const stableOriginals = useMemo(
    () => JSON.parse(sourceKey) as ReviewOriginal[],
    [sourceKey],
  );
  const { owner, active, epoch, drafts, saves, track, historyGrants } = memory;
  const [entry, setEntry] = useState<MemoryDraft | null>(null);
  const [mode, setMode] = useState<Mode>("loading");
  const [summaryOpen, setSummaryOpen] = useState(false);
  const recordsSection = useRef<HTMLDetailsElement>(null);
  const [personalEditor, setPersonalEditor] = useState<{ id?: string; text: string } | null>(null);
  const [removedSummary, setRemovedSummary] = useState<{ item: SummaryItem; index: number } | null>(null);
  useEffect(() => {
    setSummaryOpen(false);
    setPersonalEditor(null);
    setRemovedSummary(null);
  }, [active, owner, runId, epoch]);
  const [latest, setLatest] = useState<Snapshot | null>(null);
  const recordsReady = Boolean(active && owner && entry?.owner === owner && mode !== "loading");
  useEffect(() => {
    if (!openResearchRecords || !recordsReady) return;
    setSummaryOpen(true);
    const frame = requestAnimationFrame(() => {
      recordsSection.current?.querySelector("summary")?.focus({ preventScroll: true });
      recordsSection.current?.scrollIntoView?.({ block: "start" });
    });
    return () => cancelAnimationFrame(frame);
  }, [openResearchRecords, recordsReady]);
  const [comparison, setComparison] = useState<{
    scope: string; value: { label: string; texts: Record<string, string> } | null;
  } | null>(null);
  const [originalsCurrent, setOriginalsCurrent] = useState(false);
  const [resetKey, setResetKey] = useState(0);
  const [historyPrompt, setHistoryPrompt] = useState(false);
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const [emptyExit, setEmptyExit] = useState(false);
  const [historyBusy, setHistoryBusy] = useState(false);
  const [discardStatus,setDiscardStatus] = useState<"unknown"|"missing"|null>(null);
  const pendingDiscard = useRef<{key:string; frozen:MemoryDraft; generation:number}|null>(null);
  const [historyError, setHistoryError] = useState("");
  const [formalStatus, setFormalStatus] = useState<FormalSaveStatus | null>(null);
  const [validateHistorySave, setValidateHistorySave] = useState(false);
  const saveRef = useRef<FormalSaveHandle>(null);
  const destination = useRef<NavigationTarget>({
    to: `/runs/${runId}/history`,
  });
  const navigationHandler = useRef<(target: NavigationTarget) => boolean>(
    () => false,
  );
  const generation = useRef(0);
  const saveOperation = useRef(0);
  const sourceGeneration = useRef({
    value: JSON.stringify(originals),
    number: 0,
  });
  const sourceValue = JSON.stringify(originals);
  if (sourceGeneration.current.value !== sourceValue) {
    sourceGeneration.current = {
      value: sourceValue,
      number: sourceGeneration.current.number + 1,
    };
  }
  const saveInstance = useRef(Symbol("draft-review"));
  const unconfirmedFormalWrite = useRef<string | null>(null);
  const writeScope = JSON.stringify([owner, runId]);
  const trackFormalWrite = useCallback((unconfirmed: boolean) => {
    if (unconfirmed || unconfirmedFormalWrite.current === writeScope)
      unconfirmedFormalWrite.current = unconfirmed ? writeScope : null;
  }, [writeScope]);
  const historySaveGeneration = useRef<number | null>(null);
  const historySaveOperation = useRef<number | null>(null);
  const historySourceGeneration = useRef<number | null>(null);
  const navigate = useNavigate();
  const { search } = useLocation();
  const life = useRef<AbortController | null>(null);
  const busy = useRef(false);
  const entryRef = useRef<MemoryDraft | null>(null);
  const baseUrl = `/api/research-runs/${runId}`;
  const setCurrent = useCallback(
    (value: MemoryDraft) => {
      entryRef.current = value;
      drafts.set(runId, value);
      setEntry(value);
      queueMicrotask(() => window.dispatchEvent(new Event("vision-summary-updated")));
    },
    [drafts, runId],
  );
  const fetchJson = useCallback(
    async (url: string, options: RequestInit = {}) => {
      const response = await fetch(url, {
        ...options,
        credentials: "same-origin",
        cache: "no-store",
        headers: { "Content-Type": "application/json", ...options.headers },
      });
      if (options.signal?.aborted) throw new Error("aborted");
      if (response.status === 401) {
        onIdentityFailure("401");
        throw new Error("identity");
      }
      if (response.status === 503) {
        let detail: unknown;
        try {
          detail = (await response.clone().json()).detail;
        } catch {
          /* Unknown proxy failure fails closed. */
        }
        if (detail === "草稿服务暂不可用") throw new Error("draft_unavailable");
        onIdentityFailure("503");
        throw new Error("identity");
      }
      return response;
    },
    [onIdentityFailure],
  );
  const reload = useCallback(
    async (signal: AbortSignal, forceConflict = false) => {
      if (!owner) return;
      setMode("loading");
      try {
        const previous = drafts.get(runId);
        let marker =
          readMarker(runId) ??
          (previous?.pending
            ? { owner: previous.owner, key: previous.pending.key }
            : null);
        if (marker && marker.owner !== owner) {
          writeMarker(runId, null);
          marker = null;
        }
        let receipt: Receipt | null = null;
        if (marker) {
          const result = await fetchJson(
            `${baseUrl}/draft-operations/${marker.key}`,
            { signal },
          );
          if (result.status !== 404 && !result.ok) throw new Error("load");
          if (result.ok) receipt = (await result.json()) as Receipt;
        }
        const response = await fetchJson(`${baseUrl}/draft`, { signal });
        if (!response.ok) throw new Error("load");
        const server = (await response.json()) as Snapshot;
        const runResponse = await fetchJson(baseUrl, { signal });
        if (!runResponse.ok) throw new Error("load");
        const runSnapshot = (await runResponse.json()) as {
          stages: {
            name: string;
            result: { items?: ReviewOriginal[] } | null;
          }[];
        };
        const sourceItems = runSnapshot.stages.find(
          (stage) => stage.name === "explanation",
        )?.result?.items;
        const normalize = (items: ReviewOriginal[]) =>
          items
            .map(({ reference, label, score, text }) => ({
              reference,
              label,
              score,
              text,
            }))
            .sort((a, b) => a.reference.localeCompare(b.reference));
        const originalMatches =
          Array.isArray(sourceItems) &&
          same(normalize(sourceItems), normalize(stableOriginals));
        if (signal.aborted) return;
        setLatest(server);
        setOriginalsCurrent(originalMatches);
        const current = previous?.owner === owner ? previous : undefined;
        const frozen = current?.pending;
        if (marker && !receipt) {
          setCurrent(
            current ?? {
              owner,
              base: server.base,
              revision: server.draft?.revision ?? 0,
              formalBase: server.draft?.base_revision_id ?? null,
              continuation:continuationOf(server.draft),
              persistedBase: server.draft?.base_token,
              persistedFormalBase: server.draft?.base_revision_id ?? null,
              content: server.draft?.content ?? blank(stableOriginals),
              dirty: false,
            },
          );
          setMode("unknown");
          return;
        }
        if (receipt && marker) {
          if (!writeMarker(runId, null)) {
            if (current) setCurrent(current);
            setMode("unknown");
            return;
          }
          if (current?.pending) delete current.pending;
        }
        if (current?.dirty) {
          setCurrent(current);
          if (
            receipt?.outcome === "applied" ||
            receipt?.outcome === "unchanged"
          ) {
            if (
              server.base !== current.base ||
              (server.draft &&
                (server.draft.base_revision_id ?? null) !==
                  current.formalBase) ||
              (server.draft?.revision ?? 0) !== receipt.revision
            )
              setMode("conflict");
            else {
              current.revision = receipt.revision;
              current.persistedBase = server.draft?.base_token;
              current.persistedFormalBase =
                server.draft?.base_revision_id ?? null;
              const changed =
                !frozen ||
                !same(current.content, {
                  items: frozen.body.items,
                  note: frozen.body.note,
                  ...(frozen.body.summary !== undefined ? { summary: frozen.body.summary } : {}),
                });
              setCurrent({ ...current, dirty: changed });
              setMode(changed ? "dirty" : "clean");
              trackFormalWrite(false);
            }
          } else if (
            forceConflict ||
            receipt?.outcome === "conflict" ||
            current.base !== server.base ||
            (server.draft &&
              current.formalBase !== (server.draft.base_revision_id ?? null)) ||
            current.revision !== (server.draft?.revision ?? 0)
          )
            setMode("conflict");
          else setMode("dirty");
        } else {
          const saved = !readSaveMarker(runId) ? server.saved_draft : undefined;
          const content = saved ? structuredClone(saved.content) : server.draft?.content ?? blank(stableOriginals);
          if (saved) {
            for (const original of stableOriginals) {
              if (content.items[original.reference]?.text === original.text)
                content.items[original.reference].text = null;
            }
          }
          setCurrent({
            owner,
            base: server.draft?.base_token ?? server.base,
            revision: server.draft?.revision ?? 0,
            formalBase: saved?.id ?? server.draft?.base_revision_id ?? null,
            savedDraftRevision: saved?.id,
            adoptRevision: Boolean(saved && server.draft?.base_revision_id !== saved.id),
              continuation:continuationOf(server.draft),
            persistedBase: server.draft?.base_token,
            persistedFormalBase: server.draft?.base_revision_id ?? null,
            content,
            dirty: false,
          });
          setMode(
            receipt?.outcome === "conflict" ||
              (server.draft && server.draft.base_token !== server.base)
              ? "conflict"
              : "clean",
          );
          setResetKey((n) => n + 1);
        }
      } catch (error) {
        if (
          !signal.aborted &&
          !(error instanceof Error && error.message === "identity")
        )
          setMode("unavailable");
      }
    },
    [baseUrl, drafts, fetchJson, stableOriginals, owner, runId, setCurrent, trackFormalWrite],
  );
  useEffect(() => {
    if (!active || !owner) return;
    const controller = new AbortController();
    life.current = controller;
    const untrack = track(controller);
    void reload(controller.signal);
    return () => {
      controller.abort();
      untrack();
      life.current = null;
    };
    // An identity epoch revalidates owner, Run, original base and any uncertain operation.
  }, [active, owner, epoch, runId, track, reload]);
  async function send(frozen: FrozenWrite) {
    const signal = life.current?.signal;
    if (!signal || signal.aborted || busy.current || !owner) return;
    busy.current = true;
    setMode("saving");
    try {
      const response = await fetchJson(`${baseUrl}/draft`, {
        method: "PUT",
        signal,
        headers: { "Idempotency-Key": frozen.key },
        body: JSON.stringify(frozen.body),
      });
      if ([400, 403, 422].includes(response.status)) {
        if (!writeMarker(runId, null)) {
          setMode("unknown");
          return;
        }
        const current = entryRef.current;
        if (current) {
          delete current.pending;
          setCurrent({ ...current, dirty: true });
        }
        setMode("rejected");
        return;
      }
      if (response.status !== 409 && !response.ok) throw new Error("unknown");
      const receipt = (await response.json()) as Receipt;
      if (signal.aborted) return;
      if (!["applied", "unchanged", "conflict"].includes(receipt.outcome))
        throw new Error("unknown");
      if (!writeMarker(runId, null)) {
        setMode("unknown");
        return;
      }
      const current = entryRef.current;
      if (!current) return;
      delete current.pending;
      if (receipt.outcome === "conflict") {
        setCurrent({ ...current, dirty: true });
        await reload(signal, true);
      } else {
        const changed = !same(current.content, {
          items: frozen.body.items,
          note: frozen.body.note,
          ...(frozen.body.summary !== undefined ? { summary: frozen.body.summary } : {}),
        });
        setCurrent({
          ...current,
          revision: receipt.revision,
          persistedBase: frozen.body.base,
          persistedFormalBase: frozen.body.base_revision_id,
          dirty: changed,
          adoptBase: false,
          adoptRevision: false,
          savedDraftRevision: undefined,
        });
        setMode(changed ? "dirty" : "clean");
        trackFormalWrite(false);
      }
    } catch (error) {
      if (
        !signal.aborted &&
        !(error instanceof Error && error.message === "identity")
      )
        setMode(
          error instanceof Error && error.message === "draft_unavailable"
            ? "unknown_suspended"
            : "unknown",
        );
    } finally {
      busy.current = false;
    }
  }
  function sync() {
    const current = entryRef.current;
    if (
      !active ||
      historyBusy ||
      !owner ||
      !current ||
      current.pending ||
      busy.current ||
      readMarker(runId) ||
      readSaveMarker(runId)
    )
      return;
    let frozen: FrozenWrite;
    try {
      frozen = {
        key: crypto.randomUUID(),
        body: {
          base: current.base,
          expected_revision: current.revision,
          adopt_base: current.adoptBase ?? false,
          base_revision_id: current.formalBase,
          ...(current.continuation ? {continuation_source_id:current.continuation.sourceId} : {}),
          adopt_revision: current.adoptRevision ?? false,
          ...structuredClone(current.content),
        },
      };
    } catch {
      setMode("preparation_error");
      return;
    }
    if (!writeMarker(runId, { owner, key: frozen.key })) {
      setMode("preparation_error");
      return;
    }
    generation.current++;
    current.pending = frozen;
    setCurrent({ ...current });
    void send(frozen);
  }
  function changed(content: DraftContent) {
    const current = entryRef.current;
    if (!active || !current) return;
    generation.current++;
    historyGrants.delete(runId);
    setCurrent({ ...current, content: {...content, ...(current.content.summary ? {summary:current.content.summary} : {})}, dirty: true, savedDraftRevision: undefined });
    if (mode === "clean" || mode === "dirty" || mode === "rejected")
      setMode("dirty");
  }
  const changeSummaryItems = useCallback((update: (items: SummaryItem[]) => SummaryItem[]) => {
    const current = entryRef.current;
    if (!active || !owner || !current || current.owner !== owner || busy.current || current.pending ||
        readSaveMarker(runId) || !["clean", "dirty", "rejected"].includes(mode)) return false;
    const items = current.content.summary ?? [];
    const next = update(items);
    if (next === items) return true;
    generation.current++;
    historyGrants.delete(runId);
    setCurrent({ ...current, content: { ...current.content, summary: next }, dirty: true, savedDraftRevision: undefined });
    setMode("dirty");
    return true;
  }, [active, owner, runId, historyGrants, setCurrent, mode]);
  const removeSummary = useCallback((item: SummaryItem) => changeSummaryItems(items => {
    const index = items.findIndex(entry => entry.id === item.id);
    if (index < 0) return items;
    setRemovedSummary({ item: items[index], index });
    return items.filter(entry => entry.id !== item.id);
  }), [changeSummaryItems]);
  useEffect(() => {
    function changeSummary(event: Event) {
      const detail = (event as CustomEvent<SummaryEvent>).detail;
      if (detail.owner !== owner || detail.runId !== runId) return;
      detail.handled = detail.action === "remove" ? removeSummary(detail.item) :
        changeSummaryItems(items => items.some(item => item.id === detail.item.id) ? items : [...items, detail.item]);
    }
    window.addEventListener("vision-summary-change", changeSummary);
    return () => window.removeEventListener("vision-summary-change", changeSummary);
  }, [owner, runId, changeSummaryItems, removeSummary]);
  function savePersonalRecord() {
    if (!personalEditor?.text.trim()) return;
    const { id, text } = personalEditor;
    const record: PersonalRecord = {
      id: id ?? crypto.randomUUID(), kind: "personal", run_id: runId, author: "reviewer", text: text.trim(),
    };
    if (changeSummaryItems(items => id
      ? items.map(item => item.id === id && item.kind === "personal" ? record : item)
      : [...items, record])) setPersonalEditor(null);
  }
  function undoRemoval() {
    if (!removedSummary) return;
    if (changeSummaryItems(items => {
      if (items.some(item => item.id === removedSummary.item.id)) return items;
      const next = [...items];
      next.splice(removedSummary.index, 0, removedSummary.item);
      return next;
    })) setRemovedSummary(null);
  }
  useEffect(() => {
    const status =
      mode === "loading"
        ? "草稿状态核对中"
        : mode === "clean" && entry
          ? entry.savedDraftRevision
            ? "草稿内容已保存为正式版本"
            : entry.revision
              ? "草稿已同步，未代表正式保存"
              : "无已同步草稿"
          : mode === "dirty" || mode === "rejected"
            ? "人工草稿未同步"
            : mode === "saving"
              ? "草稿同步中"
              : mode === "conflict"
                ? "草稿存在冲突"
                : "草稿状态待处理";
    onDraftStatusChange?.(status);
  }, [mode, entry, onDraftStatusChange]);
  const verifyingNavigation = useRef(false);
  navigationHandler.current = (target: NavigationTarget) => {
    if (historyPrompt || emptyExit || verifyingNavigation.current) {
      target.rejectWithoutPrompt?.();
      return true;
    }
    const current = entryRef.current;
    if (!current || !active || !owner) {
      const retained = drafts.get(runId);
      if (
        active &&
        owner &&
        mode === "unavailable" &&
        !current &&
        !retained &&
        !readMarker(runId) &&
        !readSaveMarker(runId)
      ) {
        destination.current = target;
        setEmptyExit(true);
      } else {
        target.rejectWithoutPrompt?.();
        onRequestAttention?.();
      }
      return true;
    }
    const unsettled = () => tentativeRef.current || busy.current ||
      unconfirmedFormalWrite.current === writeScope || readMarker(runId) || readSaveMarker(runId);
    const showProtection = () => {
      destination.current = target;
      setHistoryError("");
      setValidateHistorySave(false);
      setConfirmDiscard(false);
      setHistoryPrompt(true);
    };
    const signal = life.current?.signal;
    const historyPath = `/runs/${runId}/history`;
    const opensHistory = !target.kind &&
      (target.to.split("?")[0] === historyPath || target.to.startsWith(historyPath + "/"));
    if (opensHistory && (current.revision > 0 || current.formalBase) && mode === "clean" &&
        !current.dirty && !current.pending && !unsettled() && signal && !signal.aborted) {
      const frozen = JSON.stringify(current);
      const navigationGeneration = generation.current;
      verifyingNavigation.current = true;
      historyGrants.delete(runId);
      void request<Snapshot>(`/api/research-runs/${runId}/draft?include_saved_coverage=true`, { signal })
        .then(server => {
          if (signal.aborted) return;
          const draft = server.draft;
          const covered = current.revision === 0
            ? !draft && server.formal_head_id === current.formalBase
            : Boolean(server.covered_revision_id && draft &&
                draft.revision === current.revision && draft.base_token === current.persistedBase &&
                (draft.base_revision_id ?? null) === (current.persistedFormalBase ?? null) &&
                (draft.continuation_source_id ?? null) === (current.continuation?.sourceId ?? null) &&
                (same(draft.content, current.content) ||
                  (server.saved_draft && server.saved_draft.id === current.savedDraftRevision)));
          if (!covered || unsettled() || server.base !== current.base ||
              navigationGeneration !== generation.current || frozen !== JSON.stringify(entryRef.current)) {
            showProtection();
            return;
          }
          historyGrants.set(runId, {
            owner: current.owner, content: JSON.stringify(current.content), revision: current.revision,
          });
          destination.current = target;
          resumeNavigation();
        })
        .catch(error => {
          if (signal.aborted) return;
          if (error instanceof Error && error.message === "401") onIdentityFailure("401");
          else showProtection();
        })
        .finally(() => { verifyingNavigation.current = false; });
      return true;
    }
    // Ordinary navigation preserves a synchronized draft. History and reanalysis
    // still require their own verification before changing the working context.
    const needsDraftDecision = current.revision > 0 &&
      (opensHistory || target.kind === "reanalyze" || mode !== "clean");
    if (unsettled() || current.dirty || needsDraftDecision || current.pending) {
      showProtection();
      return true;
    }
    return false;
  };
  useEffect(() => {
    if (!active && !pendingDiscard.current) {
      destination.current.cancel?.();
      setHistoryPrompt(false);
      setEmptyExit(false);
    }
  }, [active, epoch]);
  useEffect(
    () =>
      memory.registerNavigationGuard((target) =>
        navigationHandler.current(target),
      ),
    [memory.registerNavigationGuard],
  );
  function openHistory() {
    const path = carryRecordList(`/runs/${runId}/history`, search);
    if (!navigationHandler.current({ to: path })) navigate(path);
  }
  function resumeNavigation() {
    const { to, options, resume } = destination.current;
    if (resume) resume();
    else navigate(to, options);
  }
  function historySaved(content: DraftContent, operationId:string) {
    const current = entryRef.current;
    if (
      !active ||
      historySaveGeneration.current !== generation.current ||
      historySaveOperation.current !== saveOperation.current ||
      historySourceGeneration.current !== sourceGeneration.current.number ||
      !current ||
      current.owner !== owner ||
      !same(current.content, content) ||
      tentativeRef.current ||
      current.pending ||
      busy.current ||
      readMarker(runId)
    ) {
      setValidateHistorySave(true);
      setHistoryError("保存后草稿又有变化或仍在同步；输入已保留，请重新选择。");
      return;
    }
    historyGrants.set(runId, {
      owner: current.owner,
      content: JSON.stringify(current.content),
      revision: current.revision,
    });
    setHistoryPrompt(false);
    if (destination.current.kind === "reanalyze") {
      destination.current.resume?.({label:"原运行的保存结果已确认。",saveOperationId:operationId});
    } else resumeNavigation();
  }
  function captureSaveProof() {
    saveOperation.current++;
    const current = entryRef.current;
    if (
      !active ||
      !owner ||
      !current ||
      current.owner !== owner ||
      !originalsCurrent ||
      tentativeRef.current ||
      latest?.base !== current.base ||
      busy.current ||
      current.pending ||
      readMarker(runId)
    )
      return undefined;
    return {
      instance: saveInstance.current,
      generation: generation.current,
      operation: saveOperation.current,
      sourceGeneration: sourceGeneration.current.number,
      owner,
      epoch,
      snapshot: JSON.stringify(current),
    };
  }
  function confirmedSave(
    frozen: import("./DraftMemory").FrozenSave,
    revision: { id: string },
    sourceDigest: string,
  ) {
    const current = entryRef.current,
      proof = frozen.proof;
    if (
      !proof ||
      !current ||
      !active ||
      !owner ||
      proof.instance !== saveInstance.current ||
      proof.owner !== owner ||
      proof.epoch !== epoch ||
      current.owner !== owner ||
      proof.generation !== generation.current ||
      proof.operation !== saveOperation.current ||
      proof.sourceGeneration !== sourceGeneration.current.number ||
      proof.snapshot !== JSON.stringify(current) ||
      !originalsCurrent ||
      latest?.base !== current.base ||
      current.base !== sourceDigest ||
      frozen.body.source_digest !== sourceDigest ||
      frozen.body.base_revision_id !== current.formalBase ||
      busy.current ||
      current.pending ||
      readMarker(runId) ||
      readSaveMarker(runId)
    )
      return;
    setCurrent({
      ...current,
      formalBase: revision.id,
      dirty: false,
      savedDraftRevision: current.revision > 0 ? revision.id : undefined,
      adoptRevision:
        current.adoptRevision ||
        (current.revision > 0 &&
          (current.persistedFormalBase ?? null) !== revision.id),
    });
    setMode("clean");
  }
  async function discardForHistory(lookup = false) {
    const current = entryRef.current, signal = life.current?.signal;
    const exact = destination.current.kind === "reanalyze";
    const abandonedSave = readSaveMarker(runId);
    if (!current || !signal || signal.aborted || !owner || busy.current || current.pending ||
        readMarker(runId) || (exact && abandonedSave) || historyBusy) {
      setHistoryError("草稿有待确认的写入。请在此查询操作结果，草稿已保留。");
      setConfirmDiscard(false);
      return;
    }
    const retained = pendingDiscard.current;
    if (retained && !lookup && !same(current,retained.frozen)) {
      setHistoryError("输入已变化，请重新核对。");
      return;
    }
    const frozen = retained?.frozen ?? structuredClone(current);
    const frozenGeneration = retained?.generation ?? generation.current;
    const key = retained?.key ?? crypto.randomUUID();
    const interrupted=()=>{
      if (pendingDiscard.current) setDiscardStatus("unknown");
      setHistoryBusy(false);
    };
    setHistoryBusy(true);
    setHistoryError("");
    signal.addEventListener("abort",interrupted,{once:true});
    try {
      const operationSignal = AbortSignal.any([signal, AbortSignal.timeout(10_000)]);
      if (abandonedSave) {
        const receipt = await fetch(`${baseUrl}/revision-operations/${abandonedSave.key}`, {
          signal: operationSignal, cache: "no-store", credentials: "same-origin",
        });
        if (receipt.status === 401) {
          onIdentityFailure("401");
          return;
        }
        if (!receipt.ok) {
          setHistoryError("暂时无法核对上次保存的回执，草稿已保留。请重试放弃。");
          return;
        }
      }
      if (frozen.revision > 0) {
        pendingDiscard.current={key,frozen,generation:frozenGeneration};
        if (lookup) {
          const receipt=await fetchJson(`${baseUrl}/draft-operations/${key}`,{signal:operationSignal});
          if (receipt.status===404) {setDiscardStatus("missing");return;}
          if (!receipt.ok || (await receipt.json()).outcome!=="applied") throw new Error("discard_lookup");
        } else {
          const response = await fetchJson(`${baseUrl}/draft/discard`, {
            method: "POST",
            signal: operationSignal,
            headers: {"Idempotency-Key":key},
            body: JSON.stringify({
              base: frozen.persistedBase ?? frozen.base,
              base_revision_id: frozen.persistedFormalBase ?? null,
              expected_revision: frozen.revision,
              ...(frozen.continuation ? {continuation_source_id:frozen.continuation.sourceId} : {}),
            }),
          });
          if (!response.ok) {
            if (response.status>=500) throw new Error("discard");
            pendingDiscard.current=null;
            setDiscardStatus(null);
            setHistoryError(response.status === 403
              ? "无法确认放弃草稿（403）。请使用影像工作台的正式入口重试。"
              : "无法确认放弃草稿。服务端草稿可能已变化，当前输入已保留。");
            return;
          }
        }
      }
      if (signal.aborted) return;
      pendingDiscard.current=null;
      setDiscardStatus(null);
      const now = entryRef.current;
      if (!now || (!lookup && generation.current !== frozenGeneration) || now.owner !== owner ||
          !same(now.content, frozen.content) || now.pending || busy.current ||
          readMarker(runId) || readSaveMarker(runId)?.key !== abandonedSave?.key) {
        if (now && frozen.revision > 0 && now.revision === frozen.revision)
          setCurrent({...now,revision:0,persistedBase:undefined,persistedFormalBase:null,dirty:true});
        setHistoryError("放弃期间草稿有新变化；新输入仍保留，未发起运行。");
        return;
      }
      if (abandonedSave && !writeSaveMarker(runId, null)) {
        setHistoryError("无法清除本标签的保存状态，请重试。");
        return;
      }
      if (abandonedSave) saves.delete(runId);
      trackFormalWrite(false);
      drafts.delete(runId);
      setHistoryPrompt(false);
      setConfirmDiscard(false);
      if (exact) {
        generation.current++;
        setCurrent({...now,content:blank(stableOriginals),revision:0,dirty:false,continuation:undefined,
          persistedBase:undefined,persistedFormalBase:null});
        setMode("clean");
        setResetKey(key=>key+1);
        destination.current.resume?.({label:"原运行草稿已放弃。",saveOperationId:undefined});
      } else resumeNavigation();
    } catch {
      if (!signal.aborted) {
        if (pendingDiscard.current) setDiscardStatus("unknown");
        setHistoryError("无法确认放弃草稿，输入已保留；请先核对操作结果。");
      }
    } finally {
      signal.removeEventListener("abort",interrupted);
      if (!signal.aborted) {
        setHistoryBusy(false);
        setConfirmDiscard(false);
      }
    }
  }
  function adoptFormalBase(id: string) {
    const current = entryRef.current;
    if (
      !current ||
      tentativeRef.current ||
      !active ||
      busy.current ||
      !originalsCurrent ||
      latest?.base !== current.base
    )
      return;
    generation.current++;
    setCurrent({
      ...current,
      formalBase: id,
      adoptRevision: true,
      dirty: true,
    });
    if (mode === "clean" || mode === "dirty" || mode === "rejected")
      setMode("dirty");
  }
  function initializeLatest(id: string, content: DraftContent) {
    const current = entryRef.current;
    if (
      !current ||
      tentativeRef.current ||
      !originalsCurrent ||
      latest?.base !== current.base ||
      current.dirty ||
      current.revision ||
      current.pending ||
      current.formalBase
    )
      return;
    setCurrent({ ...current, formalBase: id, content });
    setResetKey((n) => n + 1);
  }
  function queryAgain() {
    if (!tentativeRef.current && life.current && !life.current.signal.aborted)
      void reload(life.current.signal);
  }
  function rebase() {
    const current = entryRef.current;
    if (!current || !latest || !originalsCurrent || !active || tentativeRef.current ||
        (current.continuation && (current.base!==latest.base ||
          current.continuation.sourceId!==latest.draft?.continuation_source_id))) return;
    generation.current++;
    setCurrent({
      ...current,
      base: latest.base,
      revision: latest.draft?.revision ?? 0,
      dirty: true,
      adoptBase: true,
    });
    setMode("dirty");
  }
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      const current = drafts.get(runId);
      if (tentativeRef.current || current?.dirty || readMarker(runId) || readSaveMarker(runId)) {
        event.preventDefault();
        event.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [drafts, runId]);
  const comparisonId = entry?.continuation?.sourceId ?? entry?.formalBase;
  const copyBasis = entry?.base;
  const comparisonScope = JSON.stringify([owner, epoch, runId, copyBasis, comparisonId]);
  useEffect(() => {
    if (!active || !owner || !comparisonId || !copyBasis || latest?.is_current_run === false) return;
    const controller = new AbortController();
    const untrack = track(controller);
    void request<ComparisonVersion>(`/api/research-runs/${runId}/revisions/${comparisonId}`, { signal: controller.signal })
      .then(version => {
        if (controller.signal.aborted) return;
        if (version.revision.id !== comparisonId || version.source_digest !== copyBasis)
          throw new Error("comparison mismatch");
        setComparison({
          scope: comparisonScope,
          value: {
            label: `正式版本 v${version.revision.number}`,
            texts: Object.fromEntries(Object.entries(version.content.items).flatMap(
              ([reference, item]) => {
                const text = version.content.review_bindings?.[reference]?.text ?? item.text;
                return typeof text === "string" ? [[reference, text]] : [];
              },
            )),
          },
        });
      }).catch(error => {
        if (controller.signal.aborted) return;
        if (error instanceof Error && error.message === "401") onIdentityFailure("401");
        else setComparison({ scope: comparisonScope, value: null });
      });
    return () => { controller.abort(); untrack(); };
  }, [active, owner, runId, comparisonId, copyBasis, comparisonScope, latest?.is_current_run, onIdentityFailure, track]);
  function cancelHistory() {
    if (historyBusy) return;
    if (pendingDiscard.current) {
      setHistoryError("请先查询放弃结果，避免误清除草稿。");
      return;
    }
    saveRef.current?.cancelHistory();
    historySaveGeneration.current = null;
    historySaveOperation.current = null;
    historySourceGeneration.current = null;
    destination.current.cancel?.();
    setHistoryPrompt(false);
  }

  function saveAndContinue() {
    setValidateHistorySave(true);
    historySaveGeneration.current = generation.current;
    historySourceGeneration.current = sourceGeneration.current.number;
    const error = saveRef.current
      ? saveRef.current.saveForHistory(destination.current.kind === "reanalyze")
      : "正式版本服务暂不可用。请先查询草稿状态。";
    setHistoryError(error ?? "");
    historySaveOperation.current = saveOperation.current;
  }

  const opensHistory = destination.current.to.includes(`/runs/${runId}/history`);
  const savingVersion = formalStatus?.phase === "sending" || formalStatus?.phase === "checking";
  const checkingDraft = busy.current || mode === "loading";
  const pendingDraft = Boolean(entry?.pending || readMarker(runId));
  const draftUnavailable = ["unavailable", "unknown_suspended", "preparation_error"].includes(mode);
  const missingReasons = validateHistorySave && entry ? originals.filter(({ reference }) => {
    const item = entry.content.items[reference];
    return item && (item.opinion === "存疑" || item.opinion === "不同意") && !item.reason.trim();
  }) : [];
  const returnToReview = () => {
    cancelHistory();
    onRequestAttention?.();
  };
  const navigationPrompt = <Modal
    open={active && historyPrompt}
    title={confirmDiscard ? "确认放弃本次草稿" : opensHistory ? "切换历史前处理草稿" : "离开前处理草稿"}
    onCancel={confirmDiscard ? () => { if (!historyBusy) setConfirmDiscard(false); } : cancelHistory}
    mask={{ closable: false }}
    closable={!historyBusy}
    footer={confirmDiscard ? (
      <DialogActions key="confirm-discard" cancel={<Button autoFocus disabled={historyBusy} onClick={() => setConfirmDiscard(false)}>返回</Button>}>
        <Button danger type="primary" loading={historyBusy} onClick={() => void discardForHistory()}>确认放弃并继续</Button>
      </DialogActions>
    ) : (
      <DialogActions key="draft-actions" cancel={<Button disabled={historyBusy} onClick={cancelHistory}>取消</Button>}>
        <Button danger disabled={historyBusy || savingVersion || checkingDraft || discardStatus === "unknown"}
          onClick={() => { setHistoryError(""); setConfirmDiscard(true); }}>
          {opensHistory ? "放弃草稿并查看历史" : "放弃草稿并继续"}
        </Button>
        <Button type="primary"
          loading={savingVersion}
          disabled={tentative || historyBusy || Boolean(discardStatus) || checkingDraft || pendingDraft || Boolean(readSaveMarker(runId))}
          onClick={saveAndContinue}>
          {opensHistory ? "保存后查看历史" : "保存后继续"}
        </Button>
      </DialogActions>
    )}
  >
    {confirmDiscard ? (
      <p>这会清除本次运行的复核草稿，包括未应用的句子、复核意见、理由、备注和草稿摘要。已保存的正式版本会保留。此操作无法撤销。</p>
    ) : <>
      {destination.current.kind === "reanalyze" && <p>正在处理原运行的草稿。处理成功后可确认发起重新分析。</p>}
      <p>可以保存本次复核为正式版本后继续，或放弃本次草稿。</p>
      {historyError && <p role="alert">{historyError}</p>}
      {savingVersion && <p role="status">{formalStatus.phase === "checking" ? "正在查询原保存回执…" : "正在保存版本，确认后将自动继续。"}</p>}
      {checkingDraft && <p role="status">正在核对草稿状态…</p>}
      {tentative && <p>还有未应用的句子修改，请返回人工复核处理。</p>}
      {!!missingReasons.length && <ul>{missingReasons.map(item => <li key={item.reference}>{item.label}（{item.reference}）需要填写复核理由。</li>)}</ul>}
      {formalStatus?.phase === "unknown" && <p role="alert">保存结果未知。{formalStatus.message}</p>}
      {formalStatus?.phase === "unavailable" && <p role="alert">正式版本服务暂不可用，草稿已保留。</p>}
      {formalStatus?.phase === "conflict" && <p role="alert">{formalStatus.message || "正式版本已变化，请返回人工复核核对最新版本。"}</p>}
      {(validateHistorySave || unconfirmedFormalWrite.current === writeScope) &&
        formalStatus?.phase === "ready" && formalStatus.message && formalStatus.message !== historyError &&
        <p role="alert">{formalStatus.message}</p>}
      <Space wrap>
        {formalStatus?.phase === "unknown" && <Button onClick={() => void saveRef.current?.query()}>查询原保存结果</Button>}
        {formalStatus?.phase === "unknown" && formalStatus.canReplay &&
          <Button onClick={() => saveRef.current?.replay()}>用原操作重发</Button>}
        {formalStatus?.phase === "unavailable" && <Button onClick={() => saveRef.current?.refresh()}>重新查询正式版本</Button>}
        {(pendingDraft || draftUnavailable) && <Button disabled={checkingDraft} onClick={queryAgain}>查询草稿状态</Button>}
        {pendingDraft && mode === "unknown" && entry?.pending &&
          <Button disabled={checkingDraft} onClick={() => void send(entry.pending!)}>重放原草稿操作</Button>}
        {discardStatus === "unknown" && <Button disabled={historyBusy} onClick={() => void discardForHistory(true)}>查询放弃结果</Button>}
        {(tentative || historyError || validateHistorySave || formalStatus?.phase === "conflict") &&
          <Button disabled={historyBusy || savingVersion || Boolean(pendingDiscard.current)} onClick={returnToReview}>返回人工复核</Button>}
      </Space>
      {discardStatus === "missing" && <p>原放弃请求尚未查到，再次确认后会使用原操作标识重试。</p>}
    </>}
  </Modal>;
  function cancelEmptyExit() {
    destination.current.cancel?.();
    setEmptyExit(false);
  }
  if (
    active &&
    owner &&
    (mode === "unavailable" ||
      mode === "preparation_error" ||
      mode === "unknown_suspended")
  )
    return (
      <div className="draft-status">
        <Alert
          type="warning"
          showIcon
          title={
            mode === "unavailable"
              ? "草稿服务暂不可用，已暂停编辑；本标签未同步内容仍在内存，刷新或关闭会丢失。"
              : mode === "unknown_suspended"
                ? "同步结果未知，草稿服务暂不可用；已暂停编辑和新同步，请查询原操作。"
                : "无法准备同步操作，已暂停编辑；本标签未同步内容仍在内存，刷新或关闭会丢失。"
          }
        />
        <Button onClick={queryAgain}>
          {mode === "unknown_suspended" ? "查询原操作" : "重新查询草稿"}
        </Button>
        {navigationPrompt}
        <Modal
          open={emptyExit}
          title="草稿服务不可用时离开"
          onCancel={cancelEmptyExit}
          mask={{ closable: false }}
          cancelText="留在此处"
          okText="确认离开"
          onOk={() => {
            setEmptyExit(false);
            resumeNavigation();
          }}
        >
          <p>尚未读取到草稿，本页没有本地输入或待确认操作。可以离开，或留在此处重试。服务端是否存在草稿尚未确认。</p>
        </Modal>
      </div>
    );
  if (
    !active ||
    !owner ||
    !entry ||
    entry.owner !== owner ||
    mode === "loading"
  )
    return <>{navigationPrompt}<p role="status">正在核对草稿和身份…</p></>;
  if (latest?.is_current_run === false) {
    return <Review originals={originals} initial={entry.content} onLocate={onLocate} readOnly
      commonOriginalLimitation={commonOriginalLimitation}
      onSkipReview={onSkipReview}
      syncPanel={heading => <>{heading}<Alert type="info" showIcon
        title="此运行已有更新的 Run。可查看本页已有输入和历史版本。"/>
        <details ref={recordsSection} className="ui-native-disclosure review-research-records" open={summaryOpen}
          onToggle={event => setSummaryOpen(event.currentTarget.open)}>
          <summary>研究摘要与个人记录</summary>
          {onReturnToConversation && <Button type="link" onClick={onReturnToConversation}>返回当前对话</Button>}
          <SummaryList items={entry.content.summary ?? []} />
        </details>
      </>} />;
  }
  return (
    <>
    {navigationPrompt}
    <Review
      key={`${runId}:${resetKey}:${latest?.base ?? ""}`}
      originals={originals}
      initial={entry.content}
      onSkipReview={onSkipReview}
      commonOriginalLimitation={commonOriginalLimitation}
      sentenceBasis={comparisonId ? (comparison?.scope === comparisonScope ? comparison.value : null) : undefined}
      onChange={changed}
      onTentativeChange={reportTentative}
      onLocate={onLocate}
      syncPanel={heading =>
        <div className="draft-status">
          <FormalSave
            header={heading}
            historyAction={
              <Button id="history-open" onClick={openHistory}>
                查看正式版本历史
              </Button>
            }
            draftAction={
              <Button disabled={(mode !== "dirty" && mode !== "rejected") || historyBusy || tentative}
                onClick={sync}>暂存草稿</Button>
            }
            draftStatus={mode !== "clean" || (entry.revision && !entry.savedDraftRevision) ? {
              type: mode === "clean" ? "info" : "warning",
              title: mode === "clean"
                ? "草稿已同步。"
                    : mode === "dirty"
                      ? "有未同步内容；刷新或关闭可能丢失。"
                      : mode === "rejected"
                        ? "同步请求被拒绝，输入仍在本页；请检查字段后重试。"
                        : mode === "saving"
                          ? "正在同步草稿；请勿关闭页面。"
                          : mode === "unknown"
                            ? "同步结果未知；先查询原操作，未确认前不要开始新同步。"
                            : mode === "conflict"
                              ? "草稿或基准已变化；本标签输入仍保留。"
                              : "草稿服务暂不可用，本标签输入可能因刷新丢失。"
            } : undefined}
            ref={saveRef}
            runId={runId}
            entry={entry}
            originals={originals}
            readingDigest={readingDigest}
            onIdentityFailure={onIdentityFailure}
            onAdopt={adoptFormalBase}
            onInitialize={initializeLatest}
            onRefreshOriginal={onRefreshOriginal}
            onCurrentRunChanged={queryAgain}
            draftBusy={busy.current}
            sentencePending={tentative}
            sourceVerified={originalsCurrent && latest?.base === entry.base}
            onHistorySaved={historySaved}
            onHistorySaveStatus={setFormalStatus}
            onFormalWriteChange={trackFormalWrite}
            captureSaveProof={captureSaveProof}
            onConfirmedSave={confirmedSave}
            onStatusChange={onFormalStatusChange}
          />
          <details ref={recordsSection} id="review-research-records" className="ui-native-disclosure review-research-records" open={summaryOpen}
            onToggle={event => setSummaryOpen(event.currentTarget.open)}>
            <summary>研究摘要与个人记录</summary>
            {onReturnToConversation && <Button type="link" onClick={onReturnToConversation}>返回当前对话</Button>}
            <SummaryList items={entry.content.summary ?? []}
              onRemove={removeSummary}
              onEdit={item => setPersonalEditor({ id: item.id, text: item.text })} />
            {removedSummary && <Button htmlType="button" onClick={undoRemoval}>撤销移除摘要</Button>}
            {personalEditor ? <>
              <Input.TextArea aria-label="本人记录" placeholder="写下本人的研究记录"
                value={personalEditor.text} maxLength={8192} autoSize={{ minRows: 2 }}
                onChange={event => setPersonalEditor({ ...personalEditor, text: event.target.value })} />
              <Space wrap>
                <Button htmlType="button" disabled={!personalEditor.text.trim()} onClick={savePersonalRecord}>应用本人记录</Button>
                <Button htmlType="button" onClick={() => setPersonalEditor(null)}>取消编辑记录</Button>
              </Space>
            </> : <Button htmlType="button" onClick={() => setPersonalEditor({ text: "" })}>补写本人记录</Button>}
          </details>
          {mode === "unknown" && (
            <>
              <Button onClick={queryAgain}>查询原操作</Button>
              {entry.pending && (
                <Button onClick={() => void send(entry.pending!)}>
                  重放原操作
                </Button>
              )}
            </>
          )}
          {mode === "unavailable" && (
            <Button onClick={queryAgain}>重新查询草稿</Button>
          )}
          {mode === "conflict" && latest && (
            <>
              <p>
                最新服务端草稿：
                {latest.draft
                  ? JSON.stringify(latest.draft.content)
                  : "无已同步内容"}
              </p>
              {originalsCurrent ? (
                <Button onClick={rebase}>基于最新草稿继续编辑</Button>
              ) : (
                <>
                  <p>机器原稿已变化，请保留当前输入并重新核对原稿。</p>
                  <Button onClick={onRefreshOriginal}>
                    重新核对最新机器原稿
                  </Button>
                </>
              )}
            </>
          )}
        </div>
      }
    />
    </>
  );
}
