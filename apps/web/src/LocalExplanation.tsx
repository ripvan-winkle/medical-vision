import { useEffect, useRef, useState } from "react";
import { useDraftMemory } from "./DraftMemory";
import { Alert, Button, SurfaceCard } from "./ui-contract/components";

type Item = {
  focus: string;
  label: string;
  score: number | null;
  display_score: string;
  knowledge_text: string;
  knowledge_status: "matched" | "no_match" | "read_failed";
  knowledge_refs: { knowledge_id: string; catalog_sha256: string }[];
};
type State = {
  scope: string;
  runId: string;
  status: "loading" | "ready" | "failed";
  items?: Item[];
};

export function LocalExplanation({
  runId,
  onOpenKnowledge,
  onIdentityFailure,
}: {
  runId: string;
  onOpenKnowledge: (reference: string, catalogSha: string) => void;
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const memory = useDraftMemory();
  const active = memory ? memory.active && !!memory.owner : true;
  const scope = memory ? `${memory.owner}:${memory.epoch}` : "standalone";
  const [state, setState] = useState<State | null>(null);
  const [attempt, setAttempt] = useState(0);
  const pending = useRef(false);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    pending.current = true;
    setState({ scope, runId, status: "loading" });
    void (async () => {
      try {
        const response = await fetch(
          `/api/research-runs/${runId}/v10-local-explanation`,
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
        if (!response.ok) throw new Error("local explanation failed");
        const body = await response.json();
        if (controller.signal.aborted) return;
        if (
          body.run_id !== runId ||
          body.source !== "v10_local_stub" ||
          !Array.isArray(body.items) ||
          body.items.length !== 5 ||
          !body.items.every(
            (item: Item, index: number) =>
              item &&
              item.focus === `E${index + 1}` &&
              typeof item.label === "string" &&
              (item.score === null ? item.display_score === "缺失"
                : typeof item.score === "number" && Number.isFinite(item.score) &&
                  item.score >= 0 && item.score <= 1 &&
                  typeof item.display_score === "string" && /^\d\.\d{4}$/.test(item.display_score)) &&
              typeof item.knowledge_text === "string" &&
              ["matched", "no_match", "read_failed"].includes(
                item.knowledge_status,
              ) &&
              Array.isArray(item.knowledge_refs) &&
              item.knowledge_refs.every(
                (ref) =>
                  typeof ref.knowledge_id === "string" &&
                  typeof ref.catalog_sha256 === "string",
              ),
          )
        )
          throw new Error("invalid response");
        setState({ scope, runId, status: "ready", items: body.items });
      } catch {
        if (!controller.signal.aborted)
          setState({ scope, runId, status: "failed" });
      } finally {
        if (!controller.signal.aborted) pending.current = false;
      }
    })();
    return () => {
      controller.abort();
      pending.current = false;
    };
  }, [runId, scope, active, attempt, onIdentityFailure]);

  const current =
    active && state?.scope === scope && state.runId === runId ? state : null;
  const retry = () => {
    if (pending.current) return;
    pending.current = true;
    setAttempt((n) => n + 1);
  };
  return (
    <SurfaceCard
      className="research-local-reading"
      title={<h2 className="research-reading-heading">逐项本地说明</h2>}
      description="用本地规则阅读各项分数，另附可查的通用知识。"
      bodyStyle={{ padding: "var(--space-4)" }}
    >
      {!current || current.status === "loading" ? (
        <p role="status">正在读取逐项说明…</p>
      ) : null}
      {current?.status === "failed" && (
        <Alert
          type="warning"
          showIcon
          title="逐项说明暂时无法读取，仍可查看已记录的证据。"
        />
      )}
      {current?.status === "ready" &&
        current.items?.map((item) => (
          <div className="research-local-item" key={item.focus}>
            <p>
              <strong>
                {item.label}（{item.focus}）
              </strong>{" "}
              {item.score === null ? "这次没有给出分数。"
                : item.score === 0 ? `这次给出的分数是 ${item.display_score}，为数值零。`
                : `这次给出的分数是 ${item.display_score}。`}
            </p>
            <p>
              {item.knowledge_text}{" "}
              {item.knowledge_status === "matched" &&
                item.knowledge_refs
                  .filter((ref) => /^[a-f0-9]{64}$/.test(ref.catalog_sha256))
                  .map((ref) => (
                    <Button
                      key={ref.knowledge_id}
                      type="link"
                      onClick={() =>
                        onOpenKnowledge(item.focus, ref.catalog_sha256)
                      }
                      aria-label={`查看${item.label}的${ref.knowledge_id}原文`}
                    >
                      {ref.knowledge_id} · 查看原文
                    </Button>
                  ))}
            </p>
          </div>
        ))}
      {(current?.status === "failed" ||
        current?.items?.some(
          (item) => item.knowledge_status === "read_failed",
        )) && <Button onClick={retry}>重试本地解释</Button>}
      {current?.status === "ready" &&
        !current.items?.some(
          (item) => item.knowledge_status === "read_failed",
        ) && <Button onClick={retry}>重新读取本地解释</Button>}
    </SurfaceCard>
  );
}
