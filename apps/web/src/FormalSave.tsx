import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { Alert, Button } from "./ui-contract/components";
import { RevisionCheck } from "./RevisionCheck";
import type { ReviewOriginal } from "./Review";
import {
  readSaveMarker,
  useDraftMemory,
  writeSaveMarker,
  type DraftContent,
  type FrozenSave,
  type MemoryDraft,
} from "./DraftMemory";

type Revision = { id: string; number: number; saved_at: string };
type Head = {
  latest: Revision | null;
  content: DraftContent | null;
  source_digest: string;
  check_status?: string | null;
};
type Receipt = {
  outcome: "created" | "unchanged";
  revision: Revision | null;
  initial_check?: { status: string };
};
type Props = {
  header?: ReactNode;
  historyAction?: ReactNode;
  draftAction?: ReactNode;
  draftStatus?: { type: "info" | "warning"; title: string };
  runId: string;
  entry: MemoryDraft;
  originals: ReviewOriginal[];
  readingDigest?: string;
  onIdentityFailure: (reason: "401" | "503") => void;
  onAdopt: (id: string) => void;
  onInitialize: (id: string, content: DraftContent) => void;
  onRefreshOriginal: () => void;
  onCurrentRunChanged: () => void;
  draftBusy: boolean;
  sentencePending?: boolean;
  sourceVerified: boolean;
  onHistorySaved: (content: DraftContent, operationId: string) => void;
  onStatusChange?: (status: string) => void;
  onHistorySaveStatus?: (status: FormalSaveStatus) => void;
  onFormalWriteChange: (unconfirmed: boolean) => void;
  captureSaveProof: () => FrozenSave["proof"];
  onConfirmedSave: (
    frozen: FrozenSave,
    revision: Revision,
    sourceDigest: string,
  ) => void;
};

export type FormalSaveHandle = {
  saveForHistory: (reanalyze?:boolean) => string | null;
  cancelHistory: () => void;
  query: () => Promise<void>;
  replay: () => void;
  refresh: () => void;
};
export type FormalSaveStatus = {
  phase: "loading" | "ready" | "sending" | "checking" | "unknown" | "conflict" | "unavailable";
  message: string;
  canReplay: boolean;
};

function focusReviewField(id: string) {
  const field = document.getElementById(id);
  (field ?? document.getElementById(id.replace("review-edit-", "review-open-editor-")))?.focus();
}
export const FormalSave = forwardRef<FormalSaveHandle, Props>(
  function FormalSave(
    {
      header,
      historyAction,
      draftAction,
      draftStatus,
      runId,
      entry,
      originals,
      readingDigest,
      onIdentityFailure,
      onAdopt,
      onInitialize,
      onRefreshOriginal,
      onCurrentRunChanged,
      draftBusy,
      sentencePending,
      sourceVerified,
      onHistorySaved,
      onStatusChange,
      onHistorySaveStatus,
      onFormalWriteChange,
      captureSaveProof,
      onConfirmedSave,
    },
    ref,
  ) {
    const { owner, active, epoch, track, saves } = useDraftMemory()!;
    const [head, setHead] = useState<Head | null>(null);
    const [state, setState] = useState<FormalSaveStatus["phase"]>("loading");
    const [message, setMessage] = useState("");
    const [queried, setQueried] = useState(false);
    const life = useRef<AbortController | null>(null);
    const current = useRef(entry);
    current.current = entry;
    const verified = useRef(sourceVerified);
    verified.current = sourceVerified;
    const callbacks = useRef({ onAdopt, onInitialize, onIdentityFailure, onRefreshOriginal });
    callbacks.current = { onAdopt, onInitialize, onIdentityFailure, onRefreshOriginal };
    const sequence = useRef(0);
    const inFlight = useRef(false);
    const historyIntent = useRef<string | null>(null);
    const historyCallback = useRef(onHistorySaved);
    historyCallback.current = onHistorySaved;
    const confirmedCallback = useRef(onConfirmedSave);
    confirmedCallback.current = onConfirmedSave;
    const root = `/api/research-runs/${runId}`;
    const pending = saves.get(runId);
    const canReplay = queried && pending?.owner === owner && pending?.frozen.key === readSaveMarker(runId)?.key;
    useEffect(() => {
      const label =
        state === "ready" && head
          ? head.latest
            ? `正式版本 v${head.latest.number} 已保存`
            : "尚无正式版本"
          : state === "sending" || state === "checking"
            ? "正式版本保存中"
            : state === "unknown"
              ? "正式保存结果未知"
              : state === "conflict"
                ? "正式版本存在冲突"
                : state === "unavailable"
                  ? "正式版本状态不可用"
                  : "正式版本状态核对中";
      onStatusChange?.(label);
    }, [state, head, onStatusChange]);
    useEffect(() => {
      onHistorySaveStatus?.({ phase: state, message, canReplay });
    }, [state, message, canReplay, onHistorySaveStatus]);

    async function request(
      path: string,
      signal: AbortSignal,
      options: RequestInit = {},
    ) {
      const response = await fetch(root + path, {
        ...options,
        signal,
        credentials: "same-origin",
        cache: "no-store",
        headers: { "Content-Type": "application/json", ...options.headers },
      });
      if (signal.aborted) throw new Error("aborted");
      if (response.status === 401) {
        callbacks.current.onIdentityFailure("401");
        throw new Error("identity");
      }
      return response;
    }
    async function refresh(signal: AbortSignal, initialize = false) {
      const seq = ++sequence.current;
      const response = await request("/revision-head", AbortSignal.any([signal, AbortSignal.timeout(10_000)]));
      if (!response.ok) throw new Error("head");
      const next = (await response.json()) as Head;
      if (signal.aborted || seq !== sequence.current) return;
      setHead(next);
      if (
        initialize &&
        verified.current &&
        next.source_digest === current.current.base &&
        next.latest &&
        next.content &&
        !readSaveMarker(runId)
      ) {
        const content = structuredClone(next.content);
        for (const original of originals) {
          if (content.items[original.reference]?.text === original.text)
            content.items[original.reference].text = null;
        }
        callbacks.current.onInitialize(next.latest.id, content);
      }
      return next;
    }
    useEffect(() => {
      if (!active || !owner) return;
      const controller = new AbortController();
      life.current = controller;
      const untrack = track(controller);
      setHead(null);
      setState("loading");
      setMessage("");
      setQueried(false);
      const marker = readSaveMarker(runId);
      if (marker && marker.owner !== owner) writeSaveMarker(runId, null);
      void refresh(controller.signal, true)
        .then(() => {
          if (!controller.signal.aborted)
            setState(
              readSaveMarker(runId)?.owner === owner ? "unknown" : "ready",
            );
        })
        .catch(() => {
          if (!controller.signal.aborted) setState("unavailable");
        });
      return () => {
        controller.abort();
        untrack();
        life.current = null;
        sequence.current++;
      };
      // One identity/Run lifecycle owns all requests and ignores stale results.
    }, [active, owner, epoch, runId, track]);

    function finish(key: string) {
      if (readSaveMarker(runId)?.key !== key || !writeSaveMarker(runId, null))
        return false;
      if (saves.get(runId)?.frozen.key === key) saves.delete(runId);
      return true;
    }
    async function resolved(
      receipt: Receipt,
      key: string,
      signal: AbortSignal,
    ) {
      const frozen = saves.get(runId)?.frozen;
      if (!finish(key)) {
        setState("unknown");
        return;
      }
      const changed =
        frozen &&
        JSON.stringify(frozen.localContent) !==
          JSON.stringify(current.current.content);
      const savedMessage = receipt.outcome === "created" && receipt.revision
          ? `人工 v${receipt.revision.number} 已保存。${changed ? "当前仍有修改。" : ""}`
          : receipt.revision
            ? `内容未变化，仍为人工 v${receipt.revision.number}。`
            : "与机器原稿一致，没有生成正式版本。";
      setQueried(false);
      let headRefreshed = false;
      try {
        const refreshed = await refresh(signal);
        headRefreshed = true;
        if (
          !signal.aborted &&
          refreshed &&
          (refreshed.latest?.id ?? null) === (receipt.revision?.id ?? null) &&
          (!frozen || refreshed.source_digest === frozen.body.source_digest)
        ) {
          onFormalWriteChange(false);
          if (frozen?.key === key && frozen.proof && receipt.revision)
            confirmedCallback.current(frozen, receipt.revision, refreshed.source_digest);
        }
        if (signal.aborted) return;
        setState("ready");
        setMessage(savedMessage);
      } catch {
        if (!signal.aborted) setState("unavailable");
      }
      if (!signal.aborted && historyIntent.current === key && frozen && !changed &&
          (headRefreshed || frozen.body.reanalysis_draft_revision === undefined)) {
        historyIntent.current = null;
        historyCallback.current(frozen.localContent, frozen.key);
      }
    }
    async function send(frozen: FrozenSave) {
      const signal = life.current?.signal;
      if (!signal || signal.aborted || !owner || inFlight.current) return;
      inFlight.current = true;
      setState("sending");
      let reconcile = false;
      try {
        const response = await request("/revisions", AbortSignal.any([signal, AbortSignal.timeout(10_000)]), {
          method: "POST",
          headers: { "Idempotency-Key": frozen.key },
          body: JSON.stringify(frozen.body),
        });
        if (response.status === 403 || response.status === 400) {
          if (!finish(frozen.key)) {
            setState("unknown");
            return;
          }
          setMessage(response.status === 403
            ? "服务拒绝了保存请求（403）。请确认正在使用影像工作台的正式入口后重试，草稿已保留。"
            : "服务拒绝了保存请求（400），草稿已保留。");
          setState("ready");
          return;
        }
        const result = await response.json();
        if (signal.aborted) return;
        if (
          (response.status === 200 || response.status === 201) &&
          ["created", "unchanged"].includes(result.outcome)
        ) {
          await resolved(result as Receipt, frozen.key, signal);
          return;
        }
        if (response.status === 422) {
          if (!finish(frozen.key)) {
            setState("unknown");
            return;
          }
          setMessage("保存失败，请检查正文和必填理由，输入已保留。");
          setState("ready");
          const path = result.fields?.[0]?.path as string | undefined;
          const match = path?.match(/^items\.(E[1-5])\.(reason|text)$/);
          if (match)
            focusReviewField(`review-${match[2] === "reason" ? "reason" : "edit"}-${match[1]}`);
          return;
        }
        if (response.status === 409 && result.code === "stale_run") {
          if (!finish(frozen.key)) { setState("unknown"); return; }
          setMessage("已有更新的 Run，当前输入已保留。");
          setState("conflict");
          onCurrentRunChanged();
          return;
        }
        if (response.status === 409 && result.code === "stale_continuation") {
          if (!finish(frozen.key)) {setState("unknown");return;}
          setMessage("续编来源、当前运行或草稿已变化。输入已保留，请核对当前草稿。");
          setState("ready");
          return;
        }
        if (response.status === 409 && result.code === "stale_reading") {
          if (!finish(frozen.key)) { setState("unknown"); return; }
          setState("ready");
          setMessage("结果说明已更新，请核对后重新保存。当前输入已保留。");
          callbacks.current.onRefreshOriginal();
          return;
        }
        if (response.status === 409 && result.code === "stale_base") {
          if (!finish(frozen.key)) {
            setState("unknown");
            return;
          }
          setMessage("正式版本已变化，当前输入已保留，请核对最新版本。");
          setState("conflict");
          try {
            await refresh(signal);
          } catch {
            if (!signal.aborted) setState("unavailable");
          }
          return;
        }
        setState("unknown");
        setQueried(false);
        reconcile = historyIntent.current === frozen.key;
      } catch {
        if (!signal.aborted) {
          setState("unknown");
          setQueried(false);
          reconcile = historyIntent.current === frozen.key;
        }
      } finally {
        inFlight.current = false;
        if (reconcile) void query();
      }
    }
    function save(forHistory = false, reanalyze = false): string | null {
      if (sentencePending) return "请先应用或取消正在编辑的句子。";
      if (!owner || !active || !head || state !== "ready" || readSaveMarker(runId) || inFlight.current)
        return "正式保存尚未就绪，请先处理正在进行或结果未知的操作。";
      if (!verified.current || !/^[a-f0-9]{64}$/.test(current.current.base) || head.source_digest !== current.current.base)
        return "机器原稿或证据已变化，请返回复核区重新核对。";
      if (current.current.formalBase !== (head.latest?.id ?? null))
        return "请先核对最新正式版本，取消此对话框后选择基于最新正式版本继续。";
      let frozen: FrozenSave;
      try {
        const items = structuredClone(current.current.content.items);
        for (const original of originals) {
          const item = items[original.reference];
          if (item.text === null) item.text = original.text;
          if (
            !item.text.trim() ||
            ((item.opinion === "存疑" || item.opinion === "不同意") &&
              !item.reason.trim())
          ) {
            setMessage("请填写正文及存疑或不同意的理由，输入已保留。");
            focusReviewField(`review-${!item.text.trim() ? "edit" : "reason"}-${original.reference}`);
            return "请填写正文及存疑或不同意的理由，输入已保留。";
          }
        }
        frozen = {
          key: crypto.randomUUID(),
          proof: captureSaveProof(),
          body: {
            base_revision_id: current.current.formalBase,
            source_digest: head.source_digest,
            ...(readingDigest ? { reading_digest: readingDigest } : {}),
            ...(current.current.continuation ? {
              continuation_source_id:current.current.continuation.sourceId,
              continuation_draft_revision:current.current.revision,
            } : {}),
            ...(reanalyze ? {reanalysis_draft_revision:current.current.revision} : {}),
            ...(current.current.revision > 0 ? {covered_draft_revision:current.current.revision} : {}),
            items,
            note: current.current.content.note,
            ...(current.current.content.summary !== undefined ? { summary: structuredClone(current.current.content.summary) } : {}),
          },
          localContent: structuredClone(current.current.content),
        };
      } catch {
        setMessage("无法准备保存操作，输入已保留，未发送请求。");
        return "无法准备保存操作，输入已保留，未发送请求。";
      }
      onFormalWriteChange(true);
      if (!writeSaveMarker(runId, { owner, key: frozen.key })) {
        setMessage("无法记录保存操作，未发送请求。");
        return "无法记录保存操作，未发送请求。";
      }
      saves.set(runId, { owner, frozen });
      historyIntent.current = forHistory ? frozen.key : null;
      setMessage("");
      void send(frozen);
      return null;
    }
    useImperativeHandle(ref, () => ({
      saveForHistory: (reanalyze) => save(true,reanalyze),
      cancelHistory: () => {
        historyIntent.current = null;
      },
      query,
      replay,
      refresh: reloadHead,
    }));
    async function query() {
      const signal = life.current?.signal,
        marker = readSaveMarker(runId);
      if (
        !signal ||
        signal.aborted ||
        !owner ||
        !marker ||
        marker.owner !== owner ||
        inFlight.current
      )
        return;
      inFlight.current = true;
      onFormalWriteChange(true);
      setState("checking");
      try {
        const response = await request(
          `/revision-operations/${marker.key}`,
          AbortSignal.any([signal, AbortSignal.timeout(10_000)]),
        );
        if (!response.ok) throw new Error("lookup");
        const data = await response.json();
        if (signal.aborted) return;
        if (
          data.lookup === "resolved" &&
          ["created", "unchanged"].includes(data.receipt?.outcome)
        )
          await resolved(data.receipt as Receipt, marker.key, signal);
        else if (data.lookup === "resolved" && data.receipt?.code === "stale_reading") {
          if (!finish(marker.key)) return;
          setState("ready");
          setMessage("结果说明已更新，请核对后重新保存。当前输入已保留。");
          callbacks.current.onRefreshOriginal();
        }
        else if (
          data.lookup === "resolved" &&
          data.receipt?.code === "stale_base"
        ) {
          if (!finish(marker.key)) return;
          setMessage("正式版本已变化，当前输入已保留，请核对最新版本。");
          setState("conflict");
          await refresh(signal);
        } else {
          setQueried(data.lookup === "unknown");
          setMessage(data.lookup === "unknown" ? "尚未查到这次保存的回执。" : "未能确认这次保存的回执。");
          setState("unknown");
        }
      } catch {
        if (!signal.aborted) {
          setMessage("暂时无法查询保存回执，请重试。");
          setState("unknown");
        }
      } finally {
        inFlight.current = false;
      }
    }
    function replay() {
      if (canReplay && pending) void send(pending.frozen);
    }
    function reloadHead() {
      const signal = life.current?.signal;
      if (!signal) return;
      setState("loading");
      setMessage("");
      void refresh(AbortSignal.any([signal, AbortSignal.timeout(10_000)]))
        .then(() => setState(readSaveMarker(runId) ? "unknown" : "ready"))
        .catch(() => { if (!signal.aborted) setState("unavailable"); });
    }
    const sourceReady = Boolean(
      head &&
      sourceVerified &&
      /^[a-f0-9]{64}$/.test(entry.base) &&
      head.source_digest === entry.base,
    );
    const needsAdoption =
      head?.latest && current.current.formalBase !== head.latest.id;
    const formalWarning = state === "unknown" || state === "conflict" || state === "unavailable";
    const showDraftStatus = !formalWarning && (draftStatus?.type === "warning" ||
      (state === "ready" && !message && draftStatus));
    const hideSavedStatus = state === "ready" && entry.savedDraftRevision && !needsAdoption && !draftStatus && !message;
    return (
      <div aria-label="正式保存">
        <div className="review-summary-header">
          {header}
          <div className="review-summary-actions">
            {historyAction}
            {draftAction}
            <Button
              type="primary"
              disabled={sentencePending || state !== "ready" || Boolean(needsAdoption) || !sourceReady}
              onClick={() => save()}
            >
              保存版本
            </Button>
            {entry.continuation && <p>
              续编来源：v{entry.continuation.sourceNumber} · 当前保存基准：
              {head?.latest?.id===entry.formalBase ? `v${head.latest?.number}` :
                entry.continuation.baseNumber ? `v${entry.continuation.baseNumber}（请核对最新版本）` : "待核对"}
            </p>}
          </div>
        </div>
        {(!hideSavedStatus || sentencePending) && <div className="review-summary-status">
          {!hideSavedStatus && (showDraftStatus && draftStatus ? (
            <Alert type={draftStatus.type} title={draftStatus.title} showIcon />
          ) : <Alert
            type={formalWarning ? "warning" : "info"}
            showIcon
            description={state === "ready" && message && head?.latest &&
              !message.includes(`人工 v${head.latest.number} `) &&
              !message.includes(`人工 v${head.latest.number}。`)
              ? `最新正式版本：人工 v${head.latest.number}。` : undefined}
            title={
              state === "loading"
                ? "正在核对正式版本…"
                : state === "sending"
                  ? "正在保存版本…"
                  : state === "checking"
                    ? "正在查询保存回执…"
                  : state === "unknown"
                    ? "保存结果未知，请先查询原保存结果。"
                    : state === "unavailable"
                      ? "正式版本服务暂不可用，输入仍保留。"
                      : message ||
                        (head?.latest
                          ? `最新正式版本：人工 v${head.latest.number}。`
                          : "尚无已保存版本。")
            }
          />)}
          {!showDraftStatus && draftStatus?.type === "info" && <p className="review-save-receipt" role="status">{draftStatus.title}</p>}
          {showDraftStatus && state === "ready" && message && <p className="review-save-receipt" role="status">{message}</p>}
          {sentencePending && <p role="status">请先应用或取消正在编辑的句子，再同步或正式保存。</p>}
        </div>}
        {state === "unavailable" && message && <p role="status">{message}</p>}
        {head?.latest && (
          <RevisionCheck
            key={head.latest.id}
            runId={runId}
            revisionId={head.latest.id}
            revisionNumber={head.latest.number}
            onIdentityFailure={onIdentityFailure}
          />
        )}
        {head && !sourceReady && (
          <>
            <p role="alert">
              机器原稿或证据已变化，当前输入已保留；请重新核对后再保存。
            </p>
            <Button disabled={sentencePending} onClick={onRefreshOriginal}>重新核对机器原稿</Button>
          </>
        )}
        {needsAdoption && (
          <>
            <p>当前草稿基于较早版本，请核对最新版本：</p>
            {originals.map((original) => {
              const item = head?.content?.items[original.reference];
              return item ? (
                <p key={original.reference}>
                  {original.label}：{item.text}；意见：{item.opinion}；理由：
                  {item.reason || "无"}
                </p>
              ) : null;
            })}
            <p>总体备注：{head?.content?.note || "无"}</p>
            <Button
              disabled={
                sentencePending || !sourceReady ||
                draftBusy ||
                !["ready", "conflict"].includes(state)
              }
              onClick={() => {
                if (
                  !verified.current ||
                  head?.source_digest !== current.current.base
                )
                  return;
                onAdopt(head!.latest!.id);
                setState("ready");
              }}
            >
              基于最新正式版本继续（保留当前输入）
            </Button>
          </>
        )}
        {state === "conflict" && sourceReady && !needsAdoption && (
          <Button disabled={sentencePending} onClick={onRefreshOriginal}>重新核对机器原稿</Button>
        )}
        {state === "unknown" && (
          <>
            <Button onClick={() => void query()}>查询原保存结果</Button>
            {canReplay && (
                <Button onClick={replay}>
                  用原操作重发
                </Button>
              )}
          </>
        )}
        {state === "unavailable" && (
          <Button onClick={reloadHead}>
            重新查询正式版本
          </Button>
        )}
      </div>
    );
  },
);
