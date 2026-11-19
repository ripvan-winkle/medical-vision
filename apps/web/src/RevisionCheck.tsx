import { useEffect, useRef, useState } from "react";
import { Alert, Button } from "./ui-contract/components";
import { useDraftMemory } from "./DraftMemory";

type Check = {
  id: string;
  status: "queued" | "running" | "completed" | "failed" | "interrupted";
  rule_version: string;
  finished_at: string | null;
  result: { issues: { code: string; reference: string }[] } | null;
};
type Marker = {
  owner: string;
  key: string;
  revision: string;
  expected: string;
};
type Props = {
  runId: string;
  revisionId: string;
  revisionNumber?: number;
  onIdentityFailure: (reason: "401" | "503") => void;
};
const markerKey = (run: string, revision: string) =>
  `vision-check-pending:${run}:${revision}`;
function read(run: string, revision: string): Marker | null {
  try {
    const raw = sessionStorage.getItem(markerKey(run, revision));
    if (!raw) return null;
    const value = JSON.parse(raw) as Marker;
    return [value.owner, value.key, value.revision, value.expected].every(
      (x) => typeof x === "string",
    )
      ? value
      : null;
  } catch {
    return null;
  }
}
function write(run: string, revision: string, marker: Marker | null) {
  try {
    if (marker)
      sessionStorage.setItem(markerKey(run, revision), JSON.stringify(marker));
    else sessionStorage.removeItem(markerKey(run, revision));
    return true;
  } catch {
    return false;
  }
}

export function RevisionCheck({ runId, revisionId, revisionNumber, onIdentityFailure }: Props) {
  const { owner, active, epoch, track } = useDraftMemory()!;
  const [check, setCheck] = useState<Check | null>(null);
  const [status, setStatus] = useState<
    "loading" | "ready" | "sending" | "unknown" | "unavailable"
  >("loading");
  const [queried, setQueried] = useState(false);
  const [message, setMessage] = useState("");
  const seq = useRef(0);
  const life = useRef<AbortController | null>(null);
  const busy = useRef(false);
  const identity = useRef(onIdentityFailure);
  identity.current = onIdentityFailure;
  const root = `/api/research-runs/${runId}`;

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
      identity.current("401");
      throw new Error("identity");
    }
    return response;
  }
  async function refresh(signal: AbortSignal) {
    const requestId = ++seq.current;
    const response = await request(`/revisions/${revisionId}/check`, signal);
    if (!response.ok) throw new Error("check");
    const data = (await response.json()) as { check: Check | null };
    if (
      !data.check ||
      !["queued", "running", "completed", "failed", "interrupted"].includes(
        data.check.status,
      ) ||
      typeof data.check.id !== "string"
    )
      throw new Error("check");
    if (signal.aborted || requestId !== seq.current) return;
    setCheck(data.check);
    return data.check;
  }
  useEffect(() => {
    if (!owner || !active) return;
    const controller = new AbortController();
    life.current = controller;
    busy.current = false;
    const untrack = track(controller);
    const existing = read(runId, revisionId);
    if (existing && existing.owner !== owner) write(runId, revisionId, null);
    setCheck(null);
    setStatus("loading");
    setMessage("");
    setQueried(false);
    void refresh(controller.signal)
      .then(() => {
        if (isCurrent(controller.signal))
          setStatus(
            read(runId, revisionId)?.owner === owner ? "unknown" : "ready",
          );
      })
      .catch(() => {
        if (isCurrent(controller.signal))
          setStatus(
            read(runId, revisionId)?.owner === owner
              ? "unknown"
              : "unavailable",
          );
      });
    return () => {
      controller.abort();
      untrack();
      life.current = null;
      seq.current++;
    };
  }, [runId, revisionId, owner, active, epoch, track]);
  useEffect(() => {
    if (
      status !== "ready" ||
      !check ||
      !["queued", "running"].includes(check.status)
    )
      return;
    const timer = window.setTimeout(() => {
      const signal = life.current?.signal;
      if (signal)
        void refresh(signal).catch(() => {
          if (!signal.aborted) setStatus("unavailable");
        });
    }, 2000);
    return () => window.clearTimeout(timer);
  }, [status, check]);

  function finish(marker: Marker) {
    const existing = read(runId, revisionId);
    return Boolean(
      existing &&
      existing.owner === marker.owner &&
      existing.key === marker.key &&
      write(runId, revisionId, null),
    );
  }
  function isCurrent(signal: AbortSignal) {
    return !signal.aborted && life.current?.signal === signal;
  }
  async function send(marker: Marker) {
    const signal = life.current?.signal;
    if (
      !signal ||
      signal.aborted ||
      busy.current ||
      marker.owner !== owner ||
      marker.revision !== revisionId
    )
      return;
    busy.current = true;
    setStatus("sending");
    let confirmed = false;
    try {
      const result = await request(
        `/revisions/${marker.revision}/check-attempts`,
        signal,
        {
          method: "POST",
          headers: { "Idempotency-Key": marker.key },
          body: JSON.stringify({ expected_attempt_id: marker.expected }),
        },
      );
      if (!isCurrent(signal)) return;
      if (result.status === 409) {
        const body = await result.json();
        if (!isCurrent(signal)) return;
        if (body.detail === "操作标识与内容不一致") {
          setStatus("unknown");
          setQueried(false);
          return;
        }
      }
      if (result.status === 202 || result.status === 409) {
        if (!finish(marker)) {
          setStatus("unknown");
          return;
        }
        confirmed = true;
        setMessage(
          result.status === 409
            ? "版本或检查状态已变化，请重新核对。"
            : "已提交工程检查重试。",
        );
        const fresh = await refresh(signal);
        if (!isCurrent(signal)) return;
        if (!fresh) {
          setStatus("unavailable");
          return;
        }
        setStatus("ready");
        setQueried(false);
      } else {
        setStatus("unknown");
        setQueried(false);
      }
    } catch {
      if (isCurrent(signal)) {
        setStatus(confirmed ? "unavailable" : "unknown");
        setQueried(false);
      }
    } finally {
      if (life.current?.signal === signal) busy.current = false;
    }
  }
  function retry() {
    if (
      !owner ||
      status !== "ready" ||
      !check ||
      !["failed", "interrupted"].includes(check.status) ||
      read(runId, revisionId) ||
      busy.current
    )
      return;
    try {
      const marker: Marker = {
        owner,
        key: crypto.randomUUID(),
        revision: revisionId,
        expected: check.id,
      };
      if (!write(runId, revisionId, marker)) {
        setMessage("无法记录检查操作，未发送请求。");
        return;
      }
      void send(marker);
    } catch {
      setMessage("无法准备检查操作，未发送请求。");
    }
  }
  async function query() {
    const signal = life.current?.signal,
      marker = read(runId, revisionId);
    if (
      !signal ||
      signal.aborted ||
      !marker ||
      marker.owner !== owner ||
      busy.current
    )
      return;
    busy.current = true;
    let confirmed = false;
    try {
      const result = await request(`/check-operations/${marker.key}`, signal);
      if (!result.ok) throw new Error("lookup");
      const data = await result.json();
      if (!isCurrent(signal)) return;
      if (data.lookup === "resolved" && data.revision_id === marker.revision) {
        if (!finish(marker)) {
          setStatus("unknown");
          return;
        }
        confirmed = true;
        setMessage("已确认工程检查重试。");
        const fresh = await refresh(signal);
        if (!isCurrent(signal)) return;
        if (!fresh) {
          setStatus("unavailable");
          return;
        }
        setStatus("ready");
        setQueried(false);
      } else {
        setQueried(data.lookup === "unknown");
        setStatus("unknown");
      }
    } catch {
      if (isCurrent(signal)) setStatus(confirmed ? "unavailable" : "unknown");
    } finally {
      if (life.current?.signal === signal) busy.current = false;
    }
  }
  const marker = read(runId, revisionId);
  const issues = Array.isArray(check?.result?.issues)
    ? check.result.issues
    : null;
  const label = !check
    ? "工程检查状态尚不可用。"
    : check.status === "queued"
      ? "已保存 · 等待工程检查。"
      : check.status === "running"
        ? "已保存 · 工程检查中。"
        : check.status === "failed"
          ? "版本已保存 · 工程检查失败。"
          : check.status === "interrupted"
            ? "版本已保存 · 工程检查已中断。"
            : !issues
              ? "工程检查结果暂不可用。"
              : issues.length
                ? `工程检查完成 · ${issues.length} 项待核对。`
                : "工程检查完成 · 未发现已定义冲突。";
  return (
    <section aria-label="版本工程检查">
      <Alert
        type={
          status === "unknown" ||
          status === "unavailable" ||
          check?.status === "failed" ||
          check?.status === "interrupted"
            ? "warning"
            : "info"
        }
        showIcon
        description={revisionNumber === undefined ? undefined : `核对对象：本次运行的正式版本 v${revisionNumber}。`}
        title={
          status === "loading"
            ? "正在读取版本工程检查…"
            : status === "sending"
              ? "正在提交工程检查重试…"
              : status === "unknown"
                ? "检查重试结果未知，请先查询原操作。"
                : status === "unavailable"
                  ? "版本工程检查暂不可用，已保存的版本不受影响。"
                  : label
        }
      />
      {message && <p role="status">{message}</p>}
      {check?.status === "completed" && issues && (
        <>
          <p>
            规则：{check.rule_version}；完成时间：{check.finished_at || "未知"}
            。工程核对不代表医学正确。
          </p>
          {issues.map((issue, index) => (
            <p key={`${issue.reference}-${issue.code}-${index}`}>
              {issue.reference}：
              {issue.code === "numeric_text_review"
                ? "正文含数字，请人工核对其含义与证据"
                : issue.code}
            </p>
          ))}
        </>
      )}
      {status === "ready" &&
        check &&
        ["failed", "interrupted"].includes(check.status) && (
          <Button onClick={retry}>重试工程检查</Button>
        )}
      {status === "unknown" && (
        <>
          <Button onClick={() => void query()}>查询检查重试结果</Button>
          {queried &&
            marker?.owner === owner &&
            marker.revision === revisionId && (
              <Button onClick={() => void send(marker)}>
                用原操作重发检查重试
              </Button>
            )}
        </>
      )}
      {status === "unavailable" && (
        <Button
          onClick={() => {
            const signal = life.current?.signal;
            if (signal)
              void refresh(signal)
                .then(() => {
                  if (isCurrent(signal))
                    setStatus(read(runId, revisionId) ? "unknown" : "ready");
                })
                .catch(() => {
                  if (!signal.aborted) setStatus("unavailable");
                });
          }}
        >
          重新读取工程检查
        </Button>
      )}
    </section>
  );
}
