import { useEffect, useRef, useState } from "react";
import { useDraftMemory } from "./DraftMemory";
import { Alert, Button, SurfaceCard } from "./ui-contract/components";

type Evidence = { reference: string; label: string; score: number | null };
type Trial = {
  focus: string;
  knowledge_id: string;
  corpus_sha256: string;
  status: string;
  result_origin: "real_first_import" | "synthetic_mock" | "trial_provider";
  output_text: string | null;
  source_snapshot: {
    excerpt: string;
    attribution: string;
    url: string;
    license: string;
    license_url: string;
    location: string;
    scope_version: string;
  };
};
type State = {
  scope: string;
  runId: string;
  status: "loading" | "failed" | "ready";
  items?: Trial[];
  canSubmit?: boolean;
  submitFocus?: string;
};

export function TrialExplanations({
  runId,
  evidence,
  onEvidence,
  onIdentityFailure,
}: {
  runId: string;
  evidence: Evidence[];
  onEvidence: (ref: string) => void;
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const memory = useDraftMemory();
  const active = memory ? memory.active && !!memory.owner : true;
  const scope = memory ? `${memory.owner}:${memory.epoch}` : "standalone";
  const [state, setState] = useState<State | null>(null);
  const [focus, setFocus] = useState("E1");
  const [reload, setReload] = useState(0);
  const [sending, setSending] = useState<{
    scope: string;
    runId: string;
  } | null>(null);
  const action = useRef<AbortController | null>(null);
  useEffect(
    () => () => {
      action.current?.abort();
      action.current = null;
    },
    [scope, runId, active],
  );
  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    setState({ scope, runId, status: "loading" });
    void (async () => {
      try {
        const response = await fetch(
          `/api/research-runs/${runId}/v10-trial-explanations`,
          {
            credentials: "same-origin",
            cache: "no-store",
            signal: controller.signal,
          },
        );
        if (controller.signal.aborted) return;
        if (response.status === 401) {
          onIdentityFailure("401");
          return;
        }
        if (!response.ok) throw new Error("read failed");
        const body = await response.json();
        if (
          body.run_id !== runId ||
          !Array.isArray(body.items) ||
          !body.items.every(
            (x: Trial) =>
              /^E[1-5]$/.test(x.focus) &&
              x.knowledge_id === `K${x.focus.slice(1)}` &&
              /^[a-f0-9]{64}$/.test(x.corpus_sha256) &&
              [
                "inflight",
                "pending_review",
                "invalid_response",
                "provider_error",
                "unknown",
                "legacy_unapproved",
                "approved",
              ].includes(x.status) &&
              [
                "real_first_import",
                "synthetic_mock",
                "trial_provider",
              ].includes(x.result_origin) &&
              (x.status === "approved"
                ? typeof x.output_text === "string"
                : x.output_text === null) &&
              x.source_snapshot &&
              typeof x.source_snapshot.excerpt === "string" &&
              typeof x.source_snapshot.attribution === "string" &&
              typeof x.source_snapshot.license === "string" &&
              typeof x.source_snapshot.location === "string" &&
              typeof x.source_snapshot.scope_version === "string" &&
              /^https:\/\//.test(x.source_snapshot.license_url) &&
              /^https:\/\//.test(x.source_snapshot.url),
          )
        )
          throw new Error("invalid response");
        if (!controller.signal.aborted)
          setState({
            scope,
            runId,
            status: "ready",
            items: body.items,
            canSubmit: body.can_submit === true,
            submitFocus: body.submit_focus,
          });
      } catch {
        if (!controller.signal.aborted)
          setState({ scope, runId, status: "failed" });
      }
    })();
    return () => controller.abort();
  }, [runId, scope, active, reload, onIdentityFailure]);
  const current =
    active && state?.scope === scope && state.runId === runId ? state : null;
  const selected = evidence.find((x) => x.reference === focus);
  const trial = current?.items?.find((x) => x.focus === focus);
  const busy = sending?.scope === scope && sending.runId === runId && active;
  const hasTrial =
    current?.status === "ready" &&
    (!!current.items?.length || !!current.canSubmit);
  const submit = async () => {
    if (
      !active ||
      !current?.canSubmit ||
      current.submitFocus !== focus ||
      action.current
    )
      return;
    const controller = new AbortController();
    action.current = controller;
    setSending({ scope, runId });
    try {
      const response = await fetch(
        `/api/research-runs/${runId}/v10-trial-explanations`,
        {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json" },
          body: "{}",
          signal: controller.signal,
        },
      );
      if (controller.signal.aborted) return;
      if (response.status === 401) {
        onIdentityFailure("401");
        return;
      }
      if (!response.ok) throw new Error("submit failed");
      setReload((n) => n + 1);
    } catch {
      if (!controller.signal.aborted)
        setState({ scope, runId, status: "failed" });
    } finally {
      if (action.current === controller) {
        action.current = null;
        setSending(null);
      }
    }
  };
  if (
    !current ||
    current.status === "loading" ||
    (current.status === "ready" && !hasTrial)
  )
    return null;
  return (
    <SurfaceCard
      title="本次运行的联调解释"
      description="独立保存，不改写原稿或报告；正文与来源仍需人工核对。"
    >
      {hasTrial && (
        <>
          <label htmlFor="trial-focus">选择证据</label>{" "}
          <select
            id="trial-focus"
            value={focus}
            onChange={(e) => setFocus(e.target.value)}
          >
            {evidence.map((item) => (
              <option key={item.reference} value={item.reference}>
                {item.label}（{item.reference}）
              </option>
            ))}
          </select>
          {selected &&
            (trial || (current.canSubmit && current.submitFocus === focus)) && (
              <p>
                本地 Evidence：
                {selected.score === null
                  ? "分数缺失"
                  : selected.score.toFixed(4)}{" "}
                <Button onClick={() => onEvidence(focus)}>
                  查看 {focus} 依据
                </Button>
              </p>
            )}
          <p>模型分数未经校准，不能当成概率或诊断；低分也不能排除疾病。</p>
        </>
      )}
      {current?.status === "failed" && (
        <Alert
          type="warning"
          showIcon
          title="解释记录读取失败，已有证据仍可查看。"
        />
      )}
      {hasTrial && !trial && <p>该焦点暂无联调解释。</p>}
      {current?.canSubmit && current.submitFocus === focus && (
        <Button disabled={busy} onClick={() => void submit()}>
          {busy ? "正在提交…" : "显式发起合成联调"}
        </Button>
      )}
      {trial?.status === "inflight" && <p role="status">解释请求处理中。</p>}
      {trial?.status === "pending_review" && (
        <p role="status">通用知识解释等待材料审核，暂不展示正文。</p>
      )}
      {trial?.status === "legacy_unapproved" && (
        <p role="status">历史解释未通过当前发布审核，暂不展示正文。</p>
      )}
      {trial?.status === "unknown" && (
        <p role="status">请求结果未知，请联系联调负责人核查，勿重复发送。</p>
      )}
      {trial?.status === "provider_error" && (
        <p role="status">提供方返回失败，请联系联调负责人核查。</p>
      )}
      {trial?.status === "invalid_response" && (
        <p role="status">解释响应未通过结构校验，请联系联调负责人核查。</p>
      )}
      {trial?.status === "approved" && (
        <>
          <Alert
            type="warning"
            showIcon
            title="此通用知识已完成材料审核，不能作为诊断。"
          />
          <p>{trial.output_text}</p>
          <p>
            来源：
            {trial.result_origin === "real_first_import"
              ? "已留存的真实首笔（只读导入）"
              : trial.result_origin === "synthetic_mock"
                ? "本地合成替身"
                : "合成试验提供方结果"}
          </p>
          <details>
            <summary>查看 {trial.knowledge_id} 原文及出处</summary>
            <p>{trial.source_snapshot.excerpt}</p>
            <p>
              {trial.source_snapshot.attribution} ·{" "}
              {trial.source_snapshot.license}
            </p>
            <p>
              {trial.source_snapshot.location} · 资料版次：
              {trial.source_snapshot.scope_version}
            </p>
            <a
              href={trial.source_snapshot.license_url}
              target="_blank"
              rel="noreferrer"
            >
              查看许可
            </a>
            {" · "}
            <a
              href={trial.source_snapshot.url}
              target="_blank"
              rel="noreferrer"
            >
              查看原始来源
            </a>
          </details>
        </>
      )}
      {
        <Button onClick={() => setReload((n) => n + 1)}>
          重新读取解释记录
        </Button>
      }
    </SurfaceCard>
  );
}
