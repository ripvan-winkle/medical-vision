import { useEffect, useRef, useState } from "react";
import { useDraftMemory } from "./DraftMemory";
import { Alert, Button, SurfaceCard } from "./ui-contract/components";

type Item = {
  focus: string;
  label: string;
  display_score: string;
  evidence_text: string;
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
              typeof item.evidence_text === "string" &&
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
      title="本地替身解释"
      description="仅用于本地研究流程验证，不是外部模型结果；不会改写已保存的机器原稿或报告。"
    >
      {!current || current.status === "loading" ? (
        <p role="status">正在读取本地替身解释…</p>
      ) : null}
      {current?.status === "failed" && (
        <Alert
          type="warning"
          showIcon
          title="本地替身解释读取失败，已有证据仍可查看。"
        />
      )}
      {current?.status === "ready" &&
        current.items?.map((item) => (
          <div key={item.focus}>
            <p>
              <strong>
                {item.label}（{item.focus}）
              </strong>{" "}
              · 本图证据：{item.evidence_text}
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
