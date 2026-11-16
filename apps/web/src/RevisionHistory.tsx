import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { request } from "./identity";
import { RouteButton } from "./RouteButton";
import { ScoreExplanation } from "./Review";
import { readMarker, readSaveMarker, useDraftMemory } from "./DraftMemory";
import {
  Alert,
  Button,
  PageFrame,
  PageHeader,
  SurfaceCard,
} from "./ui-contract/components";

type Item = { id: string; number: number; saved_at: string };
type List = { items: Item[]; next_cursor: string | null };
type Snapshot = {
  revision: Item & { is_latest: boolean };
  content: {
    items?: Record<
      string,
      { text: string; opinion: string; reason: string }
    > | null;
    note?: string | null;
  };
  source: {
    source_label?: string | null;
    source_kind?: string | null;
    view_evidence?: string | null;
    model_version?: string | null;
    preprocessing_version?: string | null;
    evidence?:
      | { reference: string; label?: string | null; score?: number | null }[]
      | null;
    explanation?: {
      items?: { reference: string; text: string }[] | null;
    } | null;
  };
  check: {
    status: string;
    rule_version: string;
    finished_at: string | null;
    result: { issues: { reference: string; code: string }[] } | null;
  } | null;
};

export function RevisionHistory({
  onIdentityFailure,
}: {
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const { id, revisionId } = useParams();
  return (
    <HistoryView
      key={id}
      runId={id!}
      revisionId={revisionId}
      onIdentityFailure={onIdentityFailure}
    />
  );
}
function HistoryView({
  runId,
  revisionId,
  onIdentityFailure,
}: {
  runId: string;
  revisionId: string | undefined;
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const memory = useDraftMemory()!;
  const draft = memory.drafts.get(runId);
  const grant = memory.historyGrants.get(runId);
  const granted = Boolean(
    draft &&
    grant &&
    grant.owner === memory.owner &&
    grant.revision === draft.revision &&
    grant.content === JSON.stringify(draft.content),
  );
  const blocked = Boolean(
    readMarker(runId) ||
    readSaveMarker(runId) ||
    (draft && (draft.dirty || draft.revision || draft.pending) && !granted),
  );
  const [cursors, setCursors] = useState<string[]>([""]);
  const [list, setList] = useState<List | null>(null);
  const [detail, setDetail] = useState<Snapshot | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [loadedKey, setLoadedKey] = useState("");
  const viewKey = JSON.stringify([
    memory.owner,
    memory.epoch,
    runId,
    revisionId,
    cursors[cursors.length - 1],
    retry,
  ]);
  useEffect(() => {
    if (blocked || !memory.active || !memory.owner) return;
    const controller = new AbortController();
    setList(null);
    setDetail(null);
    setError("");
    const url = revisionId
      ? `/api/research-runs/${runId}/revisions/${revisionId}`
      : `/api/research-runs/${runId}/revisions?cursor=${encodeURIComponent(cursors[cursors.length - 1])}`;
    void request<Snapshot | List>(url, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) {
          if (revisionId) setDetail(data as Snapshot);
          else setList(data as List);
          setLoadedKey(viewKey);
        }
      })
      .catch((e) => {
        if (!controller.signal.aborted) {
          if (e instanceof Error && e.message === "401")
            onIdentityFailure("401");
          else {
            setError(
              e instanceof Error && e.message === "400" && !revisionId
                ? "分页已失效，请刷新第一页。"
                : "历史读取失败，请重试。",
            );
            setLoadedKey(viewKey);
          }
        }
      });
    return () => controller.abort();
  }, [
    runId,
    revisionId,
    cursors,
    retry,
    onIdentityFailure,
    blocked,
    memory.active,
    memory.owner,
    memory.epoch,
    viewKey,
  ]);
  if (blocked)
    return (
      <PageFrame kind="workspace">
        <PageHeader title="正式版本历史" />
        <Alert
          type="warning"
          showIcon
          title="当前草稿或保存操作尚未处理，请返回复核页面选择保存、放弃或取消。"
        />
        <RouteButton to={`/runs/${runId}`}>返回复核草稿</RouteButton>
      </PageFrame>
    );
  if (!memory.active || !memory.owner || loadedKey !== viewKey)
    return (
      <PageFrame kind="workspace">
        <PageHeader title="正式版本历史" />
        <p role="status">正在读取历史…</p>
      </PageFrame>
    );
  return (
    <div
      className="report-history-layout"
      style={{
        width: "100%",
        maxWidth: "100%",
        minWidth: 0,
        overflowWrap: "anywhere",
      }}
    >
      <PageFrame kind="workspace">
        <PageHeader
          title="正式版本历史"
          description="仅本人可见；历史版本只读，不重新运行模型。"
          actions={
            <RouteButton to={`/runs/${runId}`}>返回最新继续复核</RouteButton>
          }
        />
        {error && (
          <>
            <Alert type="error" showIcon title={error} />
            <Button onClick={() => setRetry((n) => n + 1)}>重试历史读取</Button>
            {!revisionId && (
              <Button
                onClick={() => {
                  setCursors([""]);
                  setRetry((n) => n + 1);
                }}
              >
                刷新第一页
              </Button>
            )}
          </>
        )}
        {!error && !detail && !list && <p role="status">正在读取历史…</p>}
        {list && (
          <SurfaceCard title="已保存版本">
            {list.items.length === 0 ? (
              <p>尚无已保存版本。</p>
            ) : (
              list.items.map((item) => (
                <p key={item.id}>
                  <RouteButton to={`/runs/${runId}/history/${item.id}`}>
                    人工 v{item.number}
                  </RouteButton>
                  {new Date(item.saved_at).toLocaleString()}
                </p>
              ))
            )}
            <Button
              disabled={cursors.length === 1}
              onClick={() => setCursors((v) => v.slice(0, -1))}
            >
              上一页
            </Button>{" "}
            <span>第 {cursors.length} 页</span>{" "}
            <Button
              disabled={!list.next_cursor}
              onClick={() => {
                if (list.next_cursor)
                  setCursors((v) => [...v, list.next_cursor!]);
              }}
            >
              下一页
            </Button>{" "}
            <Button
              onClick={() => {
                setCursors([""]);
                setRetry((n) => n + 1);
              }}
            >
              刷新历史
            </Button>
          </SurfaceCard>
        )}
        {detail && (
          <>
            <SurfaceCard title={`历史版本 · 人工 v${detail.revision.number}`}>
              <p>
                只读快照；保存于{" "}
                {new Date(detail.revision.saved_at).toLocaleString()}。
              </p>
              <ScoreExplanation />
              <p>
                来源：{detail.source.source_label ?? "未知"}（
                {detail.source.source_kind ?? "未知"}
                ）；视位依据：{detail.source.view_evidence ?? "未知"}。
              </p>
              <p>
                模型：{detail.source.model_version ?? "未知"}；预处理：
                {detail.source.preprocessing_version ?? "未知"}。
              </p>
              <RouteButton to={`/runs/${runId}/history/${revisionId}/report`}>
                选择检查并预览报告
              </RouteButton>
              <RouteButton to={`/runs/${runId}/history`}>
                返回版本列表
              </RouteButton>
            </SurfaceCard>
            {!detail.source.evidence?.length && <p>历史 Evidence 不可用。</p>}
            {detail.source.evidence?.map((ev) => {
              const item = detail.content.items?.[ev.reference];
              const original = detail.source.explanation?.items?.find(
                (x) => x.reference === ev.reference,
              );
              return (
                <SurfaceCard
                  key={ev.reference}
                  title={`${ev.label ?? "未知"}（${ev.reference}）`}
                >
                  <p>
                    模型分数（未经校准）：
                    {ev.score === undefined
                      ? "未知"
                      : ev.score === null
                        ? "缺失"
                        : String(ev.score)}
                  </p>
                  <p style={{ whiteSpace: "pre-wrap" }}>
                    机器原稿：{original?.text || "未知"}
                  </p>
                  <p style={{ whiteSpace: "pre-wrap" }}>
                    人工解释：{item?.text ?? "未知"}
                  </p>
                  <p>
                    意见：{item?.opinion ?? "未知"}；理由：
                    {item?.reason ?? "未知"}
                  </p>
                </SurfaceCard>
              );
            })}
            <SurfaceCard title="总体备注">
              <p style={{ whiteSpace: "pre-wrap" }}>
                {detail.content.note || "无"}
              </p>
            </SurfaceCard>
            <SurfaceCard title="本版本工程核对">
              <p>工程核对不代表医学正确。</p>
              {detail.check ? (
                <>
                  <p>
                    状态：
                    {(
                      {
                        queued: "等待",
                        running: "检查中",
                        completed: "已完成",
                        failed: "失败",
                        interrupted: "中断",
                      } as Record<string, string>
                    )[detail.check.status] || "未知"}
                    ；规则：{detail.check.rule_version}。
                  </p>
                  {detail.check.result?.issues.map((issue, index) => (
                    <p key={`${issue.reference}-${index}`}>
                      {issue.reference}：
                      {issue.code === "numeric_text_review"
                        ? "正文含数字，请人工核对"
                        : issue.code}
                    </p>
                  ))}
                  {detail.check.status === "completed" &&
                    detail.check.result?.issues.length === 0 && (
                      <p>未发现已定义冲突。</p>
                    )}
                </>
              ) : (
                <p>检查状态不可用。</p>
              )}
            </SurfaceCard>
          </>
        )}
      </PageFrame>
    </div>
  );
}
