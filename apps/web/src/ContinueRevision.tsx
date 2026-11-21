import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { Modal } from "antd";
import {
  continuationPrefix,
  readMarker,
  readSaveMarker,
  useDraftMemory,
} from "./DraftMemory";
import { request } from "./identity";
import { Button, DialogActions } from "./ui-contract/components";

type Receipt = {
  revision: number;
  source_revision_id: string;
  source_number: number;
  base_revision_id: string;
  base_number: number;
};
type Body = {
  source_revision_id: string;
  expected_revision: number;
  replace: boolean;
};
type Pending = { owner: string; key: string; body: Body };
type Draft = { revision: number; continuation_source_id?: string };
function read(
  key: string,
  owner: string | null,
  source: string,
): Pending | null {
  try {
    const p = JSON.parse(
      sessionStorage.getItem(key) ?? "null",
    ) as Pending | null;
    return p?.owner === owner && p.body?.source_revision_id === source
      ? p
      : null;
  } catch {
    return null;
  }
}

export function ContinueRevision({
  runId,
  sourceId,
  sourceNumber,
  onIdentityFailure,
}: {
  runId: string;
  sourceId: string;
  sourceNumber: number;
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const memory = useDraftMemory()!;
  const { active, owner, epoch, track, drafts, historyGrants } = memory;
  const nav = useNavigate();
  const storageKey = `${continuationPrefix}${runId}:${sourceId}`;
  const root = `/api/research-runs/${runId}`;
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [phase, setPhase] = useState<
    | "loading"
    | "ready"
    | "sending"
    | "unknown"
    | "missing"
    | "rejected"
    | "created"
  >("loading");
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState<Pending | null>(() =>
    read(storageKey, owner, sourceId),
  );
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const life = useRef<AbortController | null>(null);
  const inFlight = useRef(false);
  useEffect(() => {
    if (!active || !owner) return;
    const controller = new AbortController(),
      untrack = track(controller);
    life.current = controller;
    return () => {
      controller.abort();
      untrack();
      life.current = null;
    };
  }, [active, owner, epoch, track, runId, sourceId]);

  function persist(value: Pending | null) {
    try {
      if (value) sessionStorage.setItem(storageKey, JSON.stringify(value));
      else sessionStorage.removeItem(storageKey);
      setPending(value);
      return true;
    } catch {
      return false;
    }
  }
  function handle(e: unknown) {
    if (e instanceof Error && e.message === "401") onIdentityFailure("401");
  }
  async function inspect() {
    const signal = life.current?.signal;
    setOpen(true);
    setMessage("");
    if (pending) {
      setPhase(receipt ? "created" : "unknown");
      return;
    }
    if (!signal || signal.aborted) return;
    if (
      drafts.get(runId)?.dirty ||
      readMarker(runId) ||
      readSaveMarker(runId)
    ) {
      setPhase("rejected");
      setMessage("请先返回原草稿，处理未同步输入或结果未知的操作。");
      return;
    }
    setPhase("loading");
    try {
      const reply = await request<{ draft: Draft | null }>(root + "/draft", {
        signal,
      });
      if (!signal.aborted) {
        setDraft(reply.draft);
        setPhase("ready");
      }
    } catch (e) {
      if (!signal.aborted) {
        handle(e);
        setMessage("无法读取原草稿，请重试。");
        setPhase("rejected");
      }
    }
  }
  async function openCreated(value: Receipt, signal: AbortSignal) {
    setReceipt(value);
    setPhase("created");
    const observed = await request<{ draft: Draft | null }>(root + "/draft", {
      signal,
    });
    if (signal.aborted) return;
    if (
      !observed.draft ||
      observed.draft.continuation_source_id !== sourceId ||
      observed.draft.revision !== value.revision
    ) {
      setMessage("原请求已完成，但当前草稿已被其他操作改变。请查看当前草稿。");
      persist(null);
      return;
    }
    if (
      drafts.get(runId)?.dirty ||
      readMarker(runId) ||
      readSaveMarker(runId)
    ) {
      setMessage("原请求已完成，本地输入也有变化。请先核对当前草稿。");
      return;
    }
    if (!persist(null)) return;
    drafts.delete(runId);
    historyGrants.delete(runId);
    nav(`/runs/${runId}`, { state: { openReview: true } });
  }
  async function execute(lookup = false) {
    const signal = life.current?.signal;
    if (!owner || !signal || signal.aborted || inFlight.current) return;
    const op = pending ?? {
      owner,
      key: crypto.randomUUID(),
      body: {
        source_revision_id: sourceId,
        expected_revision: draft?.revision ?? 0,
        replace: !!draft,
      },
    };
    if (!persist(op)) {
      setMessage("无法记录操作标识，未发送请求。");
      return;
    }
    inFlight.current = true;
    setPhase("sending");
    setMessage("");
    const abort = () => setPhase("unknown");
    signal.addEventListener("abort", abort, { once: true });
    let committed = Boolean(receipt);
    try {
      if (lookup) {
        const result = await request<{
          lookup: "missing" | "resolved";
          receipt?: Receipt;
        }>(root + `/continuation-operations/${op.key}`, { signal });
        if (signal.aborted) return;
        if (result.lookup === "missing") setPhase("missing");
        else if (result.receipt) {
          committed = true;
          await openCreated(result.receipt, signal);
        } else setPhase("unknown");
      } else {
        const result = await request<Receipt>(root + "/continuation-draft", {
          signal,
          method: "POST",
          headers: { "Idempotency-Key": op.key },
          body: JSON.stringify(op.body),
        });
        committed = true;
        if (!signal.aborted) await openCreated(result, signal);
      }
    } catch (e) {
      if (signal.aborted) return;
      handle(e);
      if (
        !lookup &&
        e instanceof Error &&
        /^(400|403|404|409|422)$/.test(e.message) &&
        !committed
      ) {
        persist(null);
        setPhase("rejected");
        setMessage("续编被拒绝。请重新核对草稿、证据或当前运行。");
      } else {
        setPhase("unknown");
        setMessage("请查询原操作结果，确认后再继续。");
      }
    } finally {
      signal.removeEventListener("abort", abort);
      inFlight.current = false;
    }
  }
  return (
    <>
      <Button onClick={() => void inspect()}>
        {pending ? "处理续编结果" : "从此版本续编"}
      </Button>
      <Modal
        title={`从旧版 v${sourceNumber} 续编`}
        open={open}
        footer={
          <DialogActions cancel={<Button disabled={phase === "sending"} onClick={() => setOpen(false)}>取消</Button>}>
            {phase === "missing" && (
              <Button onClick={() => void execute()}>重试原续编请求</Button>
            )}
            {(phase === "unknown" || (phase === "created" && pending)) && (
              <Button onClick={() => void execute(true)}>查询续编结果</Button>
            )}
            {phase === "rejected" && (
              <Button onClick={() => void inspect()}>重新核对</Button>
            )}
            <Button
              disabled={phase === "sending"}
              onClick={() => nav(`/runs/${runId}`, { state: { openReview: true } })}
            >
              返回当前草稿
            </Button>
            {phase === "ready" && (
              <Button type="primary" onClick={() => void execute()}>
                {draft ? "确认替换草稿" : "确认创建草稿"}
              </Button>
            )}
          </DialogActions>
        }
        onCancel={() => {
          if (phase !== "sending") setOpen(false);
        }}
      >
        <p>续编复制旧版的可编辑内容，正式保存仍以当前最新版本为基准。</p>
        {phase === "loading" && <p role="status">正在核对当前草稿…</p>}
        {phase === "sending" && <p role="status">正在处理续编请求…</p>}
        {phase === "ready" && draft && (
          <p>本运行已有草稿。确认替换会以所选旧版替换当前草稿。</p>
        )}
        {phase === "unknown" && <p>续编结果待核实。</p>}
        {phase === "missing" && <p>原操作尚未查到，可使用同一标识重试。</p>}
        {receipt && (
          <p>
            已从 v{receipt.source_number} 建立草稿，保存基准为 v
            {receipt.base_number}。
          </p>
        )}
        {message && <p role="alert">{message}</p>}
      </Modal>
    </>
  );
}
