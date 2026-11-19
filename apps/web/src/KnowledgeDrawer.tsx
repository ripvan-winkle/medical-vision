import { useEffect, useState } from "react";
import { Drawer } from "antd";
import { Alert, Button, Disclosure, StatusTag } from "./ui-contract/components";
import { useDraftMemory } from "./DraftMemory";
import { SummaryButton } from "./SummaryButton";
import { KnowledgeConversation } from "./KnowledgeConversation";

type Entry = {
  reference: string;
  display_sha256?: string;
  label: string;
  concept: string;
  limitation: string;
  excerpt: string;
  title: string;
  organization: string;
  version: string;
  location: string;
  url: string;
};
type State = {
  runId: string;
  reference: string;
  scope: string;
  catalogSha: string | null;
  status:
    | "loading"
    | "ready"
    | "not_configured"
    | "not_found"
    | "read_failed"
    | "version_changed";
  entry?: Entry;
};

export function KnowledgeDrawer({
  runId,
  reference,
  catalogSha,
  onClose,
  onEvidence,
  onLibrary,
  onIdentityFailure,
  initialConversationId,
}: {
  runId: string;
  reference: string | null;
  catalogSha?: string | null;
  onClose: () => void;
  onEvidence?: (reference: string) => void;
  onLibrary?: (reference: string) => void;
  onIdentityFailure: (reason: "401" | "503") => void;
  initialConversationId?: string;
}) {
  const [state, setState] = useState<State | null>(null);
  const [retry, setRetry] = useState(0);
  const memory = useDraftMemory();
  const active = memory ? memory.active && !!memory.owner : true;
  const scope = memory ? `${memory.owner}:${memory.epoch}` : "standalone";
  useEffect(() => {
    if (!reference || !active) return;
    const controller = new AbortController();
    setState({
      runId,
      reference,
      scope,
      catalogSha: catalogSha || null,
      status: "loading",
    });
    void (async () => {
      try {
        const response = await fetch(
          catalogSha
            ? `/api/research-runs/${runId}/v10-local-knowledge/${reference}?catalog_sha256=${encodeURIComponent(catalogSha)}`
            : `/api/research-runs/${runId}/knowledge/${reference}`,
          {
            credentials: "same-origin",
            cache: "no-store",
            signal: controller.signal,
          },
        );
        if (response.status === 401) {
          if (!controller.signal.aborted) onIdentityFailure("401");
          return;
        }
        const data = await response.json();
        if (controller.signal.aborted) return;
        if (!response.ok) {
          const code = data?.detail?.code;
          setState({
            runId,
            reference,
            scope,
            catalogSha: catalogSha || null,
            status:
              code === "not_configured" ||
              code === "not_found" ||
              code === "version_changed"
                ? code
                : "read_failed",
          });
        } else if (data.reference === reference)
          setState({
            runId,
            reference,
            scope,
            catalogSha: catalogSha || null,
            status: "ready",
            entry: data,
          });
        else
          setState({
            runId,
            reference,
            scope,
            catalogSha: catalogSha || null,
            status: "read_failed",
          });
      } catch {
        if (!controller.signal.aborted)
          setState({
            runId,
            reference,
            scope,
            catalogSha: catalogSha || null,
            status: "read_failed",
          });
      }
    })();
    return () => controller.abort();
  }, [runId, reference, catalogSha, retry, onIdentityFailure, active, scope]);
  const current =
    state?.runId === runId && state.reference === reference &&
    state.scope === scope &&
    state.catalogSha === (catalogSha || null) &&
    active
      ? state
      : null;
  const entry = current?.status === "ready" ? current.entry : undefined;
  const draftBase = memory?.drafts.get(runId)?.base;
  return (
    <Drawer
      title={<div className="research-drawer-title">通用知识{entry && <StatusTag status="info">{entry.label}</StatusTag>}</div>}
      className="research-detail-drawer"
      footer={<div className="knowledge-drawer-actions">
        {entry?.display_sha256 && draftBase && (
          <SummaryButton runId={runId} base="machine" bodyKey={`machine:${draftBase}`} kind="knowledge" reference={entry.reference} displaySha={entry.display_sha256} knowledgeMode={catalogSha ? "local" : "catalog"} onIdentityFailure={onIdentityFailure} />
        )}
        {onLibrary && reference && <Button onClick={() => onLibrary(reference)}>在知识库阅读</Button>}
        <Button type="primary" onClick={onClose}>关闭</Button>
      </div>}
      placement="right"
      open={reference !== null && active}
      onClose={onClose}
      size="min(480px, 100vw)"
      motion={{ motionAppear: false, motionEnter: false, motionLeave: false }}
    >
      <div className="evidence-details research-drawer-body">
        <Alert type="info" showIcon title="通用知识" description="通用知识与当前影像证据分开；不能据此推断本图的发现、位置、侧别或诊断。" />
        {!current || current.status === "loading" ? (
          <p role="status">正在读取知识…</p>
        ) : null}
        {current?.status === "not_configured" && (
          <Alert type="info" showIcon title="知识内容尚未配置。" />
        )}
        {current?.status === "not_found" && (
          <Alert type="info" showIcon title="该知识条目暂缺。" />
        )}
        {current?.status === "version_changed" && (
          <Alert
            type="warning"
            showIcon
            title="知识版本已变更，请重新读取本地解释。"
          />
        )}
        {current?.status === "read_failed" && (
          <>
            <Alert type="warning" showIcon title="知识读取失败。" />
            <Button onClick={() => setRetry((value) => value + 1)}>
              重试读取
            </Button>
          </>
        )}
        {reference && active && (entry?.display_sha256 || initialConversationId) && (
          <KnowledgeConversation
            key={JSON.stringify([scope,runId,reference,initialConversationId || entry?.display_sha256])}
            runId={runId} initialId={initialConversationId} onIdentityFailure={onIdentityFailure}
            start={entry?.display_sha256 ? {knowledge_id:reference,version:entry.display_sha256,
              ...(catalogSha ? {catalog_sha: catalogSha} : {})} : undefined}
          />
        )}
        {entry && (
          <>
            <h3 className="detail-section-title">概念说明</h3>
            <p>{entry.concept}</p>
            <h3 className="detail-section-title">适用范围</h3>
            <p>{entry.limitation}</p>
            <h3 className="detail-section-title">知识来源</h3>
            <StatusTag status="neutral">{entry.organization}</StatusTag>
            <Disclosure label="查看来源详情">
              <blockquote>{entry.excerpt}</blockquote>
              <p>{entry.organization} · {entry.version}</p>
              <p>{entry.location}</p>
              <a href={entry.url} target="_blank" rel="noopener noreferrer">查看原文：{entry.title}</a>
            </Disclosure>
            {onEvidence && reference && (
              <>
                <h3 className="detail-section-title">本张影像的模型依据</h3>
                <p>本次运行的影像证据与上述通用知识分开展示。</p>
                <Button onClick={() => onEvidence(reference)}>查看该项依据</Button>
              </>
            )}
          </>
        )}
      </div>
    </Drawer>
  );
}
