import { SavedReading, SavedReviewBinding } from "./report/SavedReading";
import { attributedReading, savedReadingLimitations, type ResultReading, type ReviewBinding } from "./report/reading";
import { useEffect, useState } from "react";
import type { SummaryItem } from "./DraftMemory";
import { SummaryList } from "./SummaryList";
import { Outlet, useLocation, useMatch, useParams } from "react-router";
import { request } from "./identity";
import { ContinueRevision } from "./ContinueRevision";
import { RunGroups } from "./RunGroups";
import { RouteButton } from "./RouteButton";
import { BackIconButton } from "./BackIconButton";
import { carryRecordList, recordListPath } from "./recordQuery";
import { canonicalLabels, ScoreExplanation } from "./Review";
import { readMarker, readSaveMarker, useDraftMemory } from "./DraftMemory";
import { Viewer } from "./Images";
import {
  Alert,
  Button,
  PageFrame,
  PageHeader,
  SurfaceCard,
} from "./ui-contract/components";

import { SentenceDifferences } from "./SentenceReview";
import { ResultOverviewCard, type ResultOverview } from "./ResultOverview";

type Item = { id: string; number: number; saved_at: string };
export type RevisionList = { items: Item[]; next_cursor: string | null; record_id?:string; run_number?:number };
type Snapshot = {
  can_continue?:boolean;
  comparison_uses_revision?: boolean;
  comparison?: { id: string; number: number; texts: Record<string, string> } | null;
  revision: Item & { is_latest: boolean; continuation_source?:{id:string;number:number}; parent?:{id:string;number:number} };
  content: {
    items?: Record<
      string,
      { text: string; opinion: string; reason: string }
    > | null;
    note?: string | null;
    summary?: SummaryItem[];
    review_bindings?: Record<string, ReviewBinding>;
  };
  source: {
    result_overview?: ResultOverview;
    result_reading?: ResultReading;
    input_id?: string | null;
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
  const reportOpen = Boolean(useMatch("/runs/:id/history/:revisionId/report"));
  return (
    <>
      <div className="history-route-content" inert={reportOpen || undefined}>
        <HistoryView
          key={id}
          runId={id!}
          revisionId={revisionId}
          onIdentityFailure={onIdentityFailure}
        />
      </div>
      <Outlet />
    </>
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
  const { search } = useLocation();
  const returnPath = recordListPath(search);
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
  const [list, setList] = useState<RevisionList | null>(null);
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
    const untrack = memory.track(controller);
    void request<Snapshot | RevisionList>(url, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) {
          if (revisionId) {
            const snapshot = data as Snapshot;
            if (
              snapshot?.revision?.id !== revisionId ||
              !snapshot.source ||
              !snapshot.content
            )
              throw new Error("invalid revision");
            setDetail(snapshot);
          } else {
            const revisions = data as RevisionList;
            if (!Array.isArray(revisions?.items))
              throw new Error("invalid history list");
            setList(revisions);
          }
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
    return () => {
      controller.abort();
      untrack();
    };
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
    memory.track,
    viewKey,
  ]);
  if (blocked)
    return (
      <PageFrame kind="workspace">
        <PageHeader title="正式版本历史" leading={returnPath && <BackIconButton to={returnPath} label="返回影像记录" />} />
        <Alert
          type="warning"
          showIcon
          title="当前草稿或保存操作尚未处理，请返回复核页面选择保存、放弃或取消。"
        />
        <RouteButton to={carryRecordList(`/runs/${runId}`, search)}>返回复核草稿</RouteButton>
      </PageFrame>
    );
  if (!memory.active || !memory.owner || loadedKey !== viewKey)
    return (
      <PageFrame kind="workspace">
        <PageHeader title="正式版本历史" leading={returnPath && <BackIconButton to={returnPath} label="返回影像记录" />} />
        <p role="status">正在读取历史…</p>
      </PageFrame>
    );
  const historyPath = `/runs/${runId}/history`;
  const versionPath = `${historyPath}/${revisionId}`;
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
          leading={returnPath && <BackIconButton to={returnPath} label="返回影像记录" />}
          title={
            detail
              ? `历史版本 · 人工 v${detail.revision.number}`
              : list?.run_number ? `正式版本历史 · 第 ${list.run_number} 次` : "正式版本历史"
          }
          description="仅本人可见；历史版本只读，不重新运行模型。"
          actions={
            <>
              {detail?.can_continue && <ContinueRevision key={`${runId}:${detail.revision.id}:${memory.owner}`} runId={runId}
                sourceId={detail.revision.id} sourceNumber={detail.revision.number} onIdentityFailure={onIdentityFailure}/>}
              {detail && (
                <RouteButton
                  to={carryRecordList(`${versionPath}/report`, search)}
                  state={{ reportFrom: carryRecordList(versionPath, search) }}
                >
                  选择检查并预览报告
                </RouteButton>
              )}
              <RouteButton to={carryRecordList(`/runs/${runId}`, search)}>返回最新继续复核</RouteButton>
            </>
          }
        />
        {detail?.revision.continuation_source && detail.revision.parent && <p>
          续编来源：<RouteButton to={carryRecordList(`${historyPath}/${detail.revision.continuation_source.id}`, search)}>v{detail.revision.continuation_source.number}</RouteButton>
          保存父版本：<RouteButton to={carryRecordList(`${historyPath}/${detail.revision.parent.id}`, search)}>v{detail.revision.parent.number}</RouteButton>
        </p>}
        {!revisionId && list?.record_id && <RunGroups key={`${runId}:${memory.owner}`} selectedRun={runId} recordId={list.record_id} historyOnly onIdentityFailure={onIdentityFailure}/>}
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
                  <RouteButton to={carryRecordList(`${historyPath}/${item.id}`, search)}>
                    人工 v{item.number}
                  </RouteButton>
                  {new Date(item.saved_at).toLocaleString()}
                  <RouteButton
                    to={carryRecordList(`${historyPath}/${item.id}/report`, search)}
                    state={{ reportFrom: carryRecordList(historyPath, search) }}
                  >
                    预览 v{item.number} 报告
                  </RouteButton>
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
            <ResultOverviewCard overview={detail.source.result_overview?.run_id === runId
              ? detail.source.result_overview : undefined} hideReadingLimitation={Boolean(detail.source.result_reading)} />
            <SurfaceCard title="版本来源">
              <p>
                只读快照；保存于{" "}
                {new Date(detail.revision.saved_at).toLocaleString()}。
              </p>
              {!detail.source.result_reading && <ScoreExplanation />}
              <p>
                来源：{detail.source.source_label ?? "未知"}（
                {detail.source.source_kind ?? "未知"}
                ）；视位依据：{detail.source.view_evidence ?? "未知"}。
              </p>
              <p>
                模型：{detail.source.model_version ?? "未知"}；预处理：
                {detail.source.preprocessing_version ?? "未知"}。
              </p>
              <RouteButton to={carryRecordList(historyPath, search)}>返回版本列表</RouteButton>
            </SurfaceCard>
            <div className="confirm-layout research-main">
              {detail.source.input_id ? (
                <Viewer
                  key={versionPath}
                  src={`/api/image-inputs/${encodeURIComponent(detail.source.input_id)}/image`}
                />
              ) : (
                <SurfaceCard title="保存影像">
                  <p>历史影像不可用。</p>
                </SurfaceCard>
              )}
              <section className="research-five" aria-label="历史固定五项证据">
                <h2>固定五项结果</h2>
                {Object.entries(canonicalLabels).map(([reference, label]) => {
                  const score = detail.source.evidence?.find(
                    (ev) => ev.reference === reference,
                  )?.score;
                  return (
                    <div className="research-evidence" key={reference}>
                      <strong>{label}</strong>
                      <span>
                        {reference} ·{" "}
                        {typeof score === "number"
                          ? score.toFixed(4)
                          : score === null
                            ? "缺失"
                            : "未知"}
                      </span>
                    </div>
                  );
                })}
                {!detail.source.evidence?.length && (
                  <p>历史 Evidence 不可用。</p>
                )}
              </section>
            </div>
            {detail.source.evidence?.map((ev) => {
              const item = detail.content.items?.[ev.reference];
              const original = detail.source.explanation?.items?.find(
                (x) => x.reference === ev.reference,
              );
              const binding = detail.content.review_bindings?.[ev.reference];
              const comparisonText = detail.comparison_uses_revision
                ? detail.comparison?.texts[ev.reference]
                : binding?.origin === "reviewer" ? binding.basis.text : original?.text;
              const currentText = binding?.text ?? item?.text;
              const reading = detail.source.result_reading;
              const attributed = !binding && reading?.version === "run-result-reading-v1"
                ? attributedReading(reading, ev.reference, original?.text ?? null, item?.text ?? null)
                : null;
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
                  {binding ? <SavedReviewBinding value={binding} /> : attributed ? <SavedReading value={attributed} /> : <>
                  <details className="ui-native-disclosure">
                    <summary>初始解释</summary>
                    <p style={{ whiteSpace: "pre-wrap" }}>机器原稿：{original?.text || "未知"}</p>
                  </details>
                  <p style={{ whiteSpace: "pre-wrap" }}>
                    人工解释：{item?.text ?? "未知"}
                  </p>
                  </>}
                  {(binding ? binding.origin === "reviewer" && currentText !== comparisonText : !attributed || attributed.changed) &&
                    typeof currentText === "string" && typeof comparisonText === "string" && (
                    <details className="ui-native-disclosure">
                      <summary>查看句级差异</summary>
                      <SentenceDifferences
                        before={comparisonText}
                        after={currentText}
                        basis={detail.comparison ? `正式版本 v${detail.comparison.number}`
                          : binding?.origin === "reviewer" && binding.basis.origin === "item_reading" ? "本次逐项解读" : "机器原稿"}
                      />
                    </details>
                  )}
                  {detail.comparison_uses_revision && typeof comparisonText !== "string" && (
                    <p>对照版本此项正文暂不可读，已保存正文仍可查看。</p>
                  )}
                  {binding || attributed ? <>
                    <p>{item?.opinion === "未复核" ? "未复核" : `本人意见：${item?.opinion ?? "未知"}`}</p>
                    {item?.reason && <p style={{whiteSpace: "pre-wrap"}}>本人理由：{item.reason}</p>}
                  </> : <p>意见：{item?.opinion ?? "未知"}；理由：{item?.reason ?? "未知"}</p>}
                </SurfaceCard>
              );
            })}
            {detail.source.result_reading && <SurfaceCard title="使用限制">
              {savedReadingLimitations(detail.source.result_reading).map(limit => <p key={limit}>{limit}</p>)}
            </SurfaceCard>}
            <SurfaceCard title="总体备注">
              <p style={{ whiteSpace: "pre-wrap" }}>
                {detail.content.note || "无"}
              </p>
            </SurfaceCard>
            {detail.content.summary && <SurfaceCard title="本版本研究摘要"><SummaryList items={detail.content.summary} /></SurfaceCard>}
            <SurfaceCard title="本版本工程核对">
              {!detail.source.result_reading && <p>工程核对不代表医学正确。</p>}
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
