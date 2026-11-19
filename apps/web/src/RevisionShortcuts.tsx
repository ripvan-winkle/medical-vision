import { useEffect, useState } from "react";
import { Popover } from "antd";
import { useDraftMemory } from "./DraftMemory";
import { request } from "./identity";
import { RouteButton } from "./RouteButton";
import { Button } from "./ui-contract/components";
import { useLocation } from "react-router";
import { carryRecordList } from "./recordQuery";
import type { RevisionList } from "./RevisionHistory";
import "./report/history.css";

export function RevisionShortcuts({
  runId,
  onIdentityFailure,
}: {
  runId: string;
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const memory = useDraftMemory();
  const { search } = useLocation();
  const { active, owner, epoch, track } = memory ?? {};
  const [open, setOpen] = useState<"history" | "report" | null>(null);
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<{
    scope: string;
    items: RevisionList["items"] | null;
  } | null>(null);
  const scope = JSON.stringify([owner, epoch, runId, open, retry]);
  const path = `/runs/${runId}`;
  useEffect(() => {
    if (!open || !active || !owner || !track) return;
    const controller = new AbortController();
    const untrack = track(controller);
    void request<RevisionList>(`/api/research-runs/${runId}/revisions`, {
      signal: controller.signal,
    })
      .then(({ items }) => {
        if (!controller.signal.aborted)
          setResult({ scope, items: Array.isArray(items) ? items : null });
      })
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (error instanceof Error && error.message === "401")
          onIdentityFailure("401");
        else setResult({ scope, items: null });
      });
    return () => {
      controller.abort();
      untrack();
    };
  }, [active, owner, open, runId, scope, track, onIdentityFailure]);

  const current = active && owner && result?.scope === scope ? result : null;
  return (
    <div className="revision-shortcut-actions">
      {(["history", "report"] as const).map((mode) => (
        <Popover
          key={mode}
          open={open === mode}
          onOpenChange={(visible) => {
            setOpen((previous) =>
              visible ? mode : previous === mode ? null : previous,
            );
            if (visible) setRetry((n) => n + 1);
          }}
          trigger="click"
          title={mode === "history" ? "已保存版本" : "选择报告版本"}
          content={
            open === mode && (
              <div className="revision-shortcuts">
                {!current ? (
                  <p role="status">正在读取已保存版本…</p>
                ) : current.items === null ? (
                  <>
                    <p role="alert">版本读取失败。</p>
                    <Button onClick={() => setRetry((n) => n + 1)}>重试</Button>
                  </>
                ) : current.items.length === 0 ? (
                  <p>
                    {mode === "report"
                      ? "请先保存正式版本，再打开报告。"
                      : "尚无已保存版本。"}
                  </p>
                ) : (
                  <ul>
                    {current.items.map((item) => (
                      <li key={item.id}>
                        <RouteButton
                          to={carryRecordList(`${path}/history/${item.id}${mode === "report" ? "/report" : ""}`, search)}
                          state={
                            mode === "report" ? { reportFrom: carryRecordList(path, search) } : undefined
                          }
                        >
                          人工 v{item.number}
                        </RouteButton>
                        <time dateTime={item.saved_at}>
                          {new Date(item.saved_at).toLocaleString()}
                        </time>
                      </li>
                    ))}
                  </ul>
                )}
                <RouteButton to={carryRecordList(`${path}/history`, search)}>完整版本列表</RouteButton>
              </div>
            )
          }
        >
          <Button
            aria-expanded={open === mode}
            aria-label={mode === "history" ? "历史" : undefined}
          >
            {mode === "history" ? "历史" : "查看报告"}
          </Button>
        </Popover>
      ))}
    </div>
  );
}
