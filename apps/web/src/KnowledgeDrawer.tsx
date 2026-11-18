import { useEffect, useState } from "react";
import { Drawer } from "antd";
import { Alert, Button } from "./ui-contract/components";
import { useDraftMemory } from "./DraftMemory";
import { SummaryButton } from "./SummaryButton";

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
  onIdentityFailure,
}: {
  runId: string;
  reference: string | null;
  catalogSha?: string | null;
  onClose: () => void;
  onIdentityFailure: (reason: "401" | "503") => void;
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
            reference,
            scope,
            catalogSha: catalogSha || null,
            status: "ready",
            entry: data,
          });
        else
          setState({
            reference,
            scope,
            catalogSha: catalogSha || null,
            status: "read_failed",
          });
      } catch {
        if (!controller.signal.aborted)
          setState({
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
    state?.reference === reference &&
    state.scope === scope &&
    state.catalogSha === (catalogSha || null) &&
    active
      ? state
      : null;
  return (
    <Drawer
      title="通用知识（非本图证据）"
      placement="right"
      open={reference !== null && active}
      onClose={onClose}
      size="min(480px, 100vw)"
      motion={{ motionAppear: false, motionEnter: false, motionLeave: false }}
    >
      <div className="evidence-details">
        <p>
          通用知识与当前影像证据分开；不能据此推断本图的发现、位置、侧别或诊断。
        </p>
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
        {current?.status === "ready" && current.entry && (
          <>
            <h3>{current.entry.label}</h3>
            {current.entry.display_sha256 && memory?.drafts.get(runId)?.base && <SummaryButton runId={runId} base="machine" bodyKey={`machine:${memory.drafts.get(runId)!.base}`} kind="knowledge" reference={current.entry.reference} displaySha={current.entry.display_sha256} knowledgeMode={catalogSha ? "local" : "catalog"} onIdentityFailure={onIdentityFailure} />}
            <p>{current.entry.concept}</p>
            <p>{current.entry.limitation}</p>
            <h4>原文短片段</h4>
            <blockquote>{current.entry.excerpt}</blockquote>
            <p>
              {current.entry.organization} · {current.entry.version}
            </p>
            <p>{current.entry.location}</p>
            <a
              href={current.entry.url}
              target="_blank"
              rel="noopener noreferrer"
            >
              查看原文：{current.entry.title}
            </a>
          </>
        )}
      </div>
    </Drawer>
  );
}
