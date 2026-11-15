import { useCallback, useEffect, useRef, useState } from "react";
import { Alert, Button } from "./ui-contract/components";
import { Review, type ReviewOriginal } from "./Review";
import {
  readMarker,
  writeMarker,
  useDraftMemory,
  type DraftContent,
  type FrozenWrite,
  type MemoryDraft,
} from "./DraftMemory";

type Props = {
  runId: string;
  originals: ReviewOriginal[];
  onLocate: (reference: string) => void;
  onIdentityFailure: (reason: "401" | "503") => void;
  onRefreshOriginal: () => void;
};
type ServerDraft = {
  base_token: string;
  revision: number;
  content: DraftContent;
  expires_at: string;
};
type Snapshot = { base: string; draft: ServerDraft | null };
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
const same = (a: unknown, b: unknown) =>
  JSON.stringify(a) === JSON.stringify(b);

export function ConnectedReview(props: Props) {
  const memory = useDraftMemory();
  if (!memory)
    return <Review originals={props.originals} onLocate={props.onLocate} />;
  return <DraftReview {...props} />;
}

function DraftReview({
  runId,
  originals,
  onLocate,
  onIdentityFailure,
  onRefreshOriginal,
}: Props) {
  const memory = useDraftMemory()!;
  const { owner, active, epoch, drafts, track } = memory;
  const [entry, setEntry] = useState<MemoryDraft | null>(null);
  const [mode, setMode] = useState<Mode>("loading");
  const [latest, setLatest] = useState<Snapshot | null>(null);
  const [originalsCurrent, setOriginalsCurrent] = useState(false);
  const [resetKey, setResetKey] = useState(0);
  const life = useRef<AbortController | null>(null);
  const busy = useRef(false);
  const entryRef = useRef<MemoryDraft | null>(null);
  const baseUrl = `/api/research-runs/${runId}`;
  const setCurrent = useCallback(
    (value: MemoryDraft) => {
      entryRef.current = value;
      drafts.set(runId, value);
      setEntry(value);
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
          same(normalize(sourceItems), normalize(originals));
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
              content: server.draft?.content ?? blank(originals),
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
              (server.draft?.revision ?? 0) !== receipt.revision
            )
              setMode("conflict");
            else {
              current.revision = receipt.revision;
              const changed =
                !frozen ||
                !same(current.content, {
                  items: frozen.body.items,
                  note: frozen.body.note,
                });
              setCurrent({ ...current, dirty: changed });
              setMode(changed ? "dirty" : "clean");
            }
          } else if (
            forceConflict ||
            receipt?.outcome === "conflict" ||
            current.base !== server.base ||
            current.revision !== (server.draft?.revision ?? 0)
          )
            setMode("conflict");
          else setMode("dirty");
        } else {
          setCurrent({
            owner,
            base: server.draft?.base_token ?? server.base,
            revision: server.draft?.revision ?? 0,
            content: server.draft?.content ?? blank(originals),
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
    [baseUrl, drafts, fetchJson, originals, owner, runId, setCurrent],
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
        });
        setCurrent({
          ...current,
          revision: receipt.revision,
          dirty: changed,
          adoptBase: false,
        });
        setMode(changed ? "dirty" : "clean");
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
      !owner ||
      !current ||
      current.pending ||
      busy.current ||
      readMarker(runId)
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
    current.pending = frozen;
    setCurrent({ ...current });
    void send(frozen);
  }
  function changed(content: DraftContent) {
    const current = entryRef.current;
    if (!active || !current) return;
    setCurrent({ ...current, content, dirty: true });
    if (mode === "clean" || mode === "dirty" || mode === "rejected")
      setMode("dirty");
  }
  function queryAgain() {
    if (life.current && !life.current.signal.aborted)
      void reload(life.current.signal);
  }
  function rebase() {
    const current = entryRef.current;
    if (!current || !latest || !originalsCurrent || !active) return;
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
      if (current?.dirty || readMarker(runId)) {
        event.preventDefault();
        event.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [drafts, runId]);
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
      </div>
    );
  if (
    !active ||
    !owner ||
    !entry ||
    entry.owner !== owner ||
    mode === "loading"
  )
    return <p role="status">正在核对草稿和身份…</p>;
  return (
    <Review
      key={`${runId}:${resetKey}:${latest?.base ?? ""}`}
      originals={originals}
      initial={entry.content}
      onChange={changed}
      onLocate={onLocate}
      syncPanel={
        <div className="draft-status">
          <Alert
            type={mode === "clean" ? "info" : "warning"}
            showIcon
            title={
              mode === "clean"
                ? entry.revision
                  ? "草稿已同步。"
                  : "尚无已同步草稿。"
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
            }
          />
          {(mode === "dirty" || mode === "rejected") && (
            <Button onClick={sync}>同步草稿</Button>
          )}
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
  );
}
