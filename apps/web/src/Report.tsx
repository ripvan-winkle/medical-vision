import { ReportDetail } from "./report/ReportDetail";
import { hasReviewOpinion, reviewPassage } from "./Review";
import { SavedReading, SavedReviewBinding } from "./report/SavedReading";
import { SummaryList, summaryItemLabel } from "./SummaryList";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import {
  exportSnapshot, fullPresentation, presentationKey, reportSections,
  type ReportPresentation, type ReportSection,
} from "./report/reportPresentation";
import "./report/print.css";
import { useLocation, useNavigate, useParams } from "react-router";
import { Checkbox, Modal, Select } from "antd";
import { useDraftMemory, blocksRevisionRead } from "./DraftMemory";
import { request } from "./identity";
import { RouteButton } from "./RouteButton";
import type { RevisionList } from "./RevisionHistory";
import { carryRecordList } from "./recordQuery";
import { ResultOverviewCard } from "./ResultOverview";
import {
  createReportSnapshot,
  type ReportInput,
  type ReportSnapshot,
} from "./report/reportSnapshot";
import {
  Alert,
  Button,
  DialogActions,
  Disclosure,
  PageFrame,
  SurfaceCard,
} from "./ui-contract/components";

type Attempt = {
  id: string;
  attempt: number;
  status: string;
  ruleVersion: string;
  createdAt: string;
};
const status: Record<string, string> = {
  queued: "等待",
  running: "运行中",
  completed: "已完成",
  failed: "失败",
  interrupted: "中断",
};
const show = (value: string | null) => (value === null ? "未知" : value);

export function Report({
  onIdentityFailure,
}: {
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const { id: runId, revisionId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const runPath = `/runs/${runId}`;
  const versionPath = `${runPath}/history/${revisionId}`;
  const returnToVersion = carryRecordList(versionPath, location.search);
  const returnToRun = carryRecordList(runPath, location.search);
  const from = location.state?.reportFrom;
  const canGoBack = [returnToRun, carryRecordList(`${runPath}/history`, location.search), returnToVersion].includes(from);
  return (
    <ReportView
      key={`${runId}:${revisionId}`}
      runId={runId!}
      revisionId={revisionId!}
      returnToVersion={returnToVersion}
      returnToRun={returnToRun}
      checkId={new URLSearchParams(location.search).get("check")}
      onSelectCheck={id => {
        const params = new URLSearchParams(location.search);
        params.set("check", id);
        void navigate({ pathname: location.pathname, search: params.toString() }, {
          replace: true, state: location.state,
        });
      }}
      onIdentityFailure={onIdentityFailure}
      onClose={() => {
        if (canGoBack) void navigate(-1);
        else void navigate(returnToVersion, { replace: true });
      }}
    />
  );
}
function ReportView({
  runId,
  revisionId,
  returnToVersion,
  returnToRun,
  checkId,
  onSelectCheck,
  onIdentityFailure,
  onClose,
}: {
  runId: string;
  revisionId: string;
  returnToVersion: string;
  returnToRun: string;
  checkId: string | null;
  onSelectCheck: (id: string) => void;
  onIdentityFailure: (reason: "401" | "503") => void;
  onClose: () => void;
}) {
  const memory = useDraftMemory()!;
  const { owner, epoch, active, track } = memory;
  const blocked = blocksRevisionRead(memory, runId);
  const [attempts, setAttempts] = useState<Attempt[] | null>(null);
  const [attemptScope, setAttemptScope] = useState("");
  const [formalNumber, setFormalNumber] = useState<number>();
  const [attemptPickerOpen, setAttemptPickerOpen] = useState(false);
  const [report, setReport] = useState<{
    owner: string;
    data: ReportSnapshot;
    reviewedPassages: ReadonlyMap<string, string>;
  } | null>(null);
  const [presentation, setPresentation] = useState<{key: string; data: ReportPresentation} | null>(null);
  const [paperPreview, setPaperPreview] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [versions, setVersions] = useState<{owner: string; epoch: number; items: RevisionList["items"] | null}>();
  const [versionsRetry, setVersionsRetry] = useState(0);
  const { search } = useLocation();
  const paper = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (report) paper.current?.scrollIntoView?.({ block: "start" });
  }, [paperPreview, report]);
  const presentationRef = useRef(presentation);
  presentationRef.current = presentation;
  const [message, setMessage] = useState("");
  const [reload, setReload] = useState(0);
  const [snapshotRetry, setSnapshotRetry] = useState(0);
  const [snapshotFailed, setSnapshotFailed] = useState(false);
  const [imageRetry, setImageRetry] = useState(0);
  const [busy, setBusy] = useState(false);
  const [image, setImage] = useState<{
    report: NonNullable<typeof report>;
    epoch: number;
    state: "loading" | "decoding" | "ready" | "unavailable";
    url?: string;
  } | null>(null);
  const life = useRef<AbortController | null>(null);
  const generation = useRef(0);
  const inFlight = useRef<number | null>(null);
  const reportRef = useRef<typeof report>(null);
  const reportOwner = useRef<string | null>(owner);
  reportRef.current = report;
  const root = `/api/research-runs/${runId}/revisions/${revisionId}/report`;
  useEffect(() => {
    if (!settingsOpen || !active || !owner || blocked) return;
    const controller = new AbortController();
    const untrack = track(controller);
    void request<RevisionList>(`/api/research-runs/${runId}/revisions`, { signal: controller.signal })
      .then(({ items }) => {
        if (!controller.signal.aborted) setVersions({ owner, epoch, items: Array.isArray(items) ? items : null });
      })
      .catch(error => {
        if (controller.signal.aborted) return;
        if (error instanceof Error && error.message === "401") onIdentityFailure("401");
        else setVersions({ owner, epoch, items: null });
      });
    return () => {
      controller.abort();
      untrack();
    };
  }, [settingsOpen, active, owner, epoch, blocked, runId, track, versionsRetry, onIdentityFailure]);
  useEffect(() => {
    setAttempts(null);
    if (reportOwner.current !== owner) {
      setReport(null);
    }
    reportOwner.current = owner;
    setMessage("");
    setBusy(false);
    if (!active || !owner || blocked) return;
    const controller = new AbortController();
    life.current = controller;
    const untrack = track(controller);
    request<{ items: Attempt[]; revisionNumber?: number }>(`${root}/attempts`, {
      signal: controller.signal,
    })
      .then((value) => {
        if (
          !value ||
          !Array.isArray(value.items) ||
          !value.items.every(
            (item) =>
              item &&
              typeof item.id === "string" &&
              Number.isSafeInteger(item.attempt) &&
              typeof item.status === "string" &&
              typeof item.ruleVersion === "string" &&
              typeof item.createdAt === "string",
          )
        )
          throw new Error("invalid attempts");
        if (!controller.signal.aborted) {
          setAttempts(value.items);
          setFormalNumber(value.revisionNumber);
          setAttemptScope(JSON.stringify([owner, epoch]));
        }
      })
      .catch((error) => {
        if (!controller.signal.aborted) {
          if (error instanceof Error && error.message === "401")
            onIdentityFailure("401");
          else if (
            error instanceof Error &&
            (error.message === "403" || error.message === "404")
          ) {
            setReport(null);
            setMessage("访问权限已变化，请返回历史重新核对。");
          } else setMessage("检查尝试读取失败，请重试。");
        }
      });
    return () => {
      controller.abort();
      untrack();
      life.current = null;
      generation.current++;
      inFlight.current = null;
    };
  }, [active, owner, epoch, blocked, root, reload, track, onIdentityFailure]);
  useEffect(() => {
    if (!active || !owner || blocked || !report || report.owner !== owner)
      return;
    const frozen = report;
    const controller = new AbortController();
    const untrack = track(controller);
    let url: string | undefined;
    setImage({ report: frozen, epoch, state: "loading" });
    void (async () => {
      try {
        const response = await fetch(
          `${root}/attempts/${encodeURIComponent(frozen.data.binding.attemptId!)}/image`,
          {
            signal: controller.signal,
            credentials: "same-origin",
            cache: "no-store",
          },
        );
        if (!response.ok) throw new Error(String(response.status));
        const blob = await response.blob();
        if (blob.type !== "image/png" || !blob.size) throw new Error("image");
        if (controller.signal.aborted || reportRef.current !== frozen) return;
        url = URL.createObjectURL(blob);
        setImage({ report: frozen, epoch, state: "decoding", url });
      } catch (error) {
        if (controller.signal.aborted || reportRef.current !== frozen) return;
        if (error instanceof Error && error.message === "401")
          onIdentityFailure("401");
        else if (
          error instanceof Error &&
          (error.message === "403" || error.message === "404")
        ) {
          setReport(null);
          setMessage("访问权限已变化，请返回历史重新核对。");
        } else setImage({ report: frozen, epoch, state: "unavailable" });
      }
    })();
    return () => {
      controller.abort();
      untrack();
      if (url) URL.revokeObjectURL(url);
    };
  }, [
    active,
    owner,
    epoch,
    blocked,
    report,
    root,
    track,
    onIdentityFailure,
    imageRetry,
  ]);
  const scopedAttempts =
    attemptScope === JSON.stringify([owner, epoch]) ? attempts : null;
  const defaultAttempt = scopedAttempts?.length === 1 && scopedAttempts[0].status === "completed"
    ? scopedAttempts[0] : undefined;
  const selectedAttempt = checkId !== null
    ? scopedAttempts?.find(attempt => attempt.id === checkId)
    : defaultAttempt;
  const selectedId = selectedAttempt?.id;
  const openReport = useEffectEvent(async (selected: string, signal: AbortSignal) => {
    if (signal.aborted || !owner) return;
    if (report?.owner === owner && report.data.binding.attemptId === selected && !snapshotFailed) return;
    const n = ++generation.current;
    inFlight.current = n;
    setReport(null);
    setAttemptPickerOpen(false);
    setBusy(true);
    setMessage("");
    setSnapshotFailed(false);
    try {
      const input = await request<ReportInput>(
        `${root}/attempts/${encodeURIComponent(selected)}/snapshot`,
        { signal },
      );
      if (signal.aborted || generation.current !== n) return;
      if (
        input.selection.runId !== runId ||
        input.selection.revisionId !== revisionId ||
        input.selection.attemptId !== selected
      )
        throw new Error("binding");
      const data = createReportSnapshot(input);
      const key = presentationKey(owner,data);
      setPresentation({key,data:fullPresentation(data)});
      setPaperPreview(false);
      setSettingsOpen(false);
      const reviewedPassages = new Map(
        (input.revision.source.explanation?.items ?? []).flatMap(({ reference, text }) =>
          text ? [[reference, reviewPassage(text, input.revision.source.result_reading?.common_original_limitation)] as const] : []),
      );
      setReport({ owner, data, reviewedPassages });
      if (checkId === null) onSelectCheck(selected);
    } catch (e) {
      if (!signal.aborted && generation.current === n) {
        if (e instanceof Error && e.message === "401") onIdentityFailure("401");
        else if (
          e instanceof Error &&
          (e.message === "403" || e.message === "404")
        ) {
          setReport(null);
          setMessage("访问权限已变化，请返回历史重新核对。");
        } else {
          setMessage("报告读取失败，请重试。");
          setSnapshotFailed(true);
        }
      }
    } finally {
      if (inFlight.current === n) inFlight.current = null;
      if (!signal.aborted && generation.current === n) setBusy(false);
    }
  });
  useEffect(() => {
    if (!active || !owner || blocked || !selectedId) {
      setBusy(false);
      return;
    }
    const controller = new AbortController();
    const untrack = track(controller);
    void openReport(selectedId, controller.signal);
    return () => {
      controller.abort();
      untrack();
    };
  }, [active, owner, epoch, blocked, selectedId, snapshotRetry, track]);
  async function exportReport(action: "json" | "print") {
    const signal = life.current?.signal,
      frozen = reportRef.current,
      layout = presentationRef.current;
    if (
      !signal ||
      signal.aborted ||
      !frozen ||
      frozen.owner !== owner ||
      !layout || layout.key !== presentationKey(frozen.owner,frozen.data) ||
      (action === "print" && showSection("image") && imagePending) ||
      inFlight.current !== null
    )
      return;
    const n = ++generation.current;
    inFlight.current = n;
    setBusy(true);
    setMessage("");
    try {
      const access = await request<{ authorized: boolean; userId: string }>(
        `${root}/attempts/${encodeURIComponent(frozen.data.binding.attemptId!)}/access`,
        { signal },
      );
      if (
        signal.aborted ||
        generation.current !== n ||
        reportRef.current !== frozen || presentationRef.current !== layout
      )
        return;
      if (!access.authorized || access.userId !== owner)
        throw new Error("access");
      if (action === "print") {
        window.print();
      } else {
        const blob = new Blob([JSON.stringify(exportSnapshot(frozen.data,layout.data), null, 2)], {
          type: "application/json;charset=utf-8",
        });
        const url = URL.createObjectURL(blob);
        try {
          const link = document.createElement("a");
          link.href = url;
          link.download = `medical-vision-report-v${frozen.data.revision.number}.json`;
          document.body.append(link);
          try {
            link.click();
          } finally {
            link.remove();
          }
        } finally {
          window.setTimeout(() => URL.revokeObjectURL(url), 1000);
        }
      }
    } catch (e) {
      if (!signal.aborted && generation.current === n) {
        if (e instanceof Error && e.message === "401") onIdentityFailure("401");
        else if (
          e instanceof Error &&
          (e.message === "403" || e.message === "404" || e.message === "access")
        ) {
          setReport(null);
          setMessage("访问权限已变化，请返回历史重新核对。");
        } else
          setMessage(
            action === "print"
              ? "无法打开打印对话框，请重试。"
              : "下载未完成，请检查访问权限后重试。",
          );
      }
    } finally {
      if (inFlight.current === n) inFlight.current = null;
      if (!signal.aborted && generation.current === n) setBusy(false);
    }
  }
  const visible =
    active && !blocked && owner && !snapshotFailed && selectedId && report?.owner === owner &&
        report.data.binding.attemptId === selectedId
      ? report.data
      : null;
  const visibleImage =
    visible && image?.report === report && image.epoch === epoch ? image : null;
  const imagePending =
    !visibleImage ||
    visibleImage.state === "loading" ||
    visibleImage.state === "decoding";
  const layout = visible && owner && presentation?.key === presentationKey(owner,visible) ? presentation : null;
  const shown = visible && layout ? exportSnapshot(visible,layout.data) : null;
  const scopedVersions = versions?.owner === owner && versions?.epoch === epoch ? versions : undefined;
  function showSection(section: ReportSection) {
    return layout?.data.sections.includes(section) ?? false;
  }
  function selectLayout(data: ReportPresentation) {
    if (!layout || busy || inFlight.current !== null) return;
    const next = { key:layout.key, data };
    presentationRef.current = next;
    setPresentation(next);
  }
  const shownSummary = visible?.summary?.filter(item => shown?.presentation.summaryItemIds.includes(item.id));
  const reviewedItems = visible?.items.filter(item => hasReviewOpinion(item.opinion, item.reason)) ?? [];
  const otherItems = visible?.items.filter(item => !hasReviewOpinion(item.opinion, item.reason)) ?? [];
  const showReportItems = showSection("evidence") || showSection("explanation") || showSection("opinions");
  function renderItem(item: ReportSnapshot["items"][number], reviewed: boolean) {
    const matchedPassage = report?.reviewedPassages.get(item.reference);
    const score = <p>模型原分：{item.score.state === "present"
      ? String(item.score.value) : item.score.state === "missing" ? "缺失" : "未知"}</p>;
    return (
      <SurfaceCard
        key={item.reference}
        title={`${show(item.label)}（${item.reference}）`}
      >
        {showSection("evidence") && (reviewed
          ? <ReportDetail label={`查看 ${item.reference} 完整数值`} paper={paperPreview}>{score}</ReportDetail>
          : score)}
        {showSection("explanation") && (item.reviewBinding ? <SavedReviewBinding value={item.reviewBinding} /> : item.reading ? <>
          <SavedReading value={item.reading} />
          {reviewed && !item.reading.machineOriginal && matchedPassage && <p className="report-review-passage">
            <strong>对应机器原句：</strong>{matchedPassage}
          </p>}
        </> : <>
        <p style={{ whiteSpace: "pre-wrap" }}>
          机器原稿：{show(item.originalText)}
        </p>
        <p style={{ whiteSpace: "pre-wrap" }}>
          人工解释：{show(item.humanText)}
        </p>
        </>)}
        {showSection("opinions") && (item.reviewBinding || item.reading ? <>
          <p>{item.opinion === "未复核" ? "未复核" : `本人意见：${show(item.opinion)}`}</p>
          {item.reason && <p style={{whiteSpace: "pre-wrap"}}>本人理由：{item.reason}</p>}
        </> : <p>意见：{show(item.opinion)}；原因：{show(item.reason)}</p>)}
      </SurfaceCard>
    );
  }


  const footer = visible && !blocked && (
    <DialogActions cancel={<Button onClick={onClose}>关闭</Button>}>
      <Button disabled={busy} aria-pressed={paperPreview} onClick={() => {
        setAttemptPickerOpen(false);
        if (paperPreview) setSettingsOpen(true);
        setPaperPreview(value => !value);
      }}>
        {paperPreview ? "返回栏目设置" : "查看纸张预览"}
      </Button>
      <Button
        type="primary"
        disabled={busy}
        onClick={() => void exportReport("json")}
      >
        下载 JSON
      </Button>
      <Button
        disabled={busy || (showSection("image") && imagePending)}
        onClick={() => void exportReport("print")}
      >
        打印 / 另存 PDF
      </Button>
    </DialogActions>
  );
  return (
    <Modal
      open
      title="报告预览"
      onCancel={onClose}
      mask={{ closable: false }}
      footer={footer || null}
      width="min(70rem, calc(100vw - 24px))"
      getContainer={false}
      className="vision-report-dialog"
      wrapClassName="vision-report-dialog-wrap"
    >
      {blocked ? (
        <PageFrame kind="workspace">
          <Alert
            type="warning"
            showIcon
            title="当前草稿或保存操作尚未处理，请返回复核页面。"
          />
          <RouteButton to={returnToRun}>返回复核草稿</RouteButton>
        </PageFrame>
      ) : !active || !owner ? (
        <p role="status">正在验证会话…</p>
      ) : (
        <div
          className={paperPreview && visible ? "report-layout is-paper-preview" : "report-layout"}
          style={{
            width: "100%",
            maxWidth: "100%",
            minWidth: 0,
            overflowWrap: "anywhere",
          }}
        >
          <PageFrame kind="workspace">
            {message && (
              <div className="report-screen-feedback">
                <Alert type="error" showIcon title={message} />
                {snapshotFailed && <Button onClick={() => setSnapshotRetry(value => value + 1)}>重试读取报告</Button>}
              </div>
            )}
            {busy && !report && <p role="status">正在读取报告正文…</p>}
            <div className={visible && layout && shown ? "report-print-content" : undefined} ref={paper}
              aria-label={visible && layout && shown ? paperPreview ? "A4 纸张预览" : "报告内容" : undefined}>
              {visible && layout && shown && <SurfaceCard title={`固定报告 · 人工 v${visible.revision.number}`}>
                <div className="report-reading-toolbar">
                  <div>
                    <p>Check {visible.check?.attempt ?? "—"} · {status[visible.check?.status ?? ""] ?? "未知"}</p>
                    {showReportItems && <p className="report-reviewed-count">已复核 {reviewedItems.length}/{visible.items.length}</p>}
                  </div>
                  <Button size="small" className="report-controls" aria-expanded={settingsOpen}
                    aria-controls="report-settings" onClick={() => {
                      setAttemptPickerOpen(false);
                      setSettingsOpen(value => !value);
                    }}>报告设置</Button>
                </div>
              </SurfaceCard>}
              <div id="report-settings" className="report-controls" hidden={Boolean(visible && (!settingsOpen || paperPreview))}>
            <div className="report-controls report-route-actions">
              <p>
                报告只包含所选已保存版本及明确选定的一次检查。当前草稿不会纳入报告。
              </p>
              <RouteButton to={returnToVersion} replace>
                返回历史版本
              </RouteButton>
            </div>
            <SurfaceCard title="选择版本检查" className="report-controls">
              {settingsOpen && <div className="report-route-actions">
                <span>报告版本</span>
                {!scopedVersions ? <span role="status">正在读取已保存版本…</span>
                  : scopedVersions.items === null ? <Button onClick={() => {
                    setVersions(undefined);
                    setVersionsRetry(value => value + 1);
                  }}>重试读取版本</Button>
                  : scopedVersions.items.map(item => item.id === revisionId
                    ? <span key={item.id} aria-current="true">人工 v{item.number}（当前）</span>
                    : <RouteButton key={item.id} to={carryRecordList(
                      `/runs/${runId}/history/${item.id}/report`, search
                    )}>人工 v{item.number}</RouteButton>)}
              </div>}
              {!scopedAttempts ? (
                <>
                  <p role="status">
                    {message ? "检查尝试暂不可用。" : "正在读取检查尝试…"}
                  </p>
                  {message && (
                    <Button onClick={() => setReload((n) => n + 1)}>
                      重试读取
                    </Button>
                  )}
                </>
              ) : scopedAttempts.length === 0 ? (
                <div className="report-attempt-controls">
                  <p role="status">此版本没有可用的检查尝试。工程核对就绪后可重新读取。</p>
                  <Button onClick={() => setReload((n) => n + 1)}>重新读取检查</Button>
                </div>
              ) : (
                <>
                  <div className="report-attempt-controls">
                    <label htmlFor="report-attempt">检查尝试</label>
                    <Select
                      id="report-attempt"
                      className="report-attempt-select"
                      classNames={{ popup: { root: "report-attempt-popup" } }}
                      aria-label="检查尝试"
                      placeholder="请选择检查尝试"
                      value={selectedAttempt?.id}
                      open={attemptPickerOpen && !paperPreview && !busy}
                      onOpenChange={setAttemptPickerOpen}
                      onChange={value => {
                        onSelectCheck(value);
                        setAttemptPickerOpen(false);
                      }}
                      disabled={busy}
                      virtual={false}
                      options={scopedAttempts.map((attempt) => ({
                        value: attempt.id,
                        label: `尝试 ${attempt.attempt} · ${status[attempt.status] ?? "未知"}`,
                        title: `创建时间 ${attempt.createdAt}`,
                      }))}
                    />
                    <Button disabled={busy} onClick={() => setReload((n) => n + 1)}>重新读取检查</Button>
                  </div>
                  {scopedAttempts.length === 1 && ["queued", "running"].includes(scopedAttempts[0].status) && (
                    <p role="status">Check {scopedAttempts[0].attempt} · {status[scopedAttempts[0].status]}。完成后可重新读取检查。</p>
                  )}
                  {checkId !== null && !selectedAttempt && <p role="status">之前选择的检查已不可用，请重新选择。</p>}
                  {checkId === null && !selectedAttempt && scopedAttempts.length > 1 &&
                    <p role="status">此版本有多次检查，请选择一次检查以打开报告。</p>}
                  {selectedAttempt && (
                    <p>{checkId !== null ? "所选" : "已预选"}{formalNumber ? `人工 v${formalNumber}` : `正式版本 ${revisionId}`}
                      {" · "}Check {selectedAttempt.attempt} · {status[selectedAttempt.status] ?? "未知"}</p>
                  )}
                  {selectedAttempt && (
                    <ReportDetail label="检查尝试标识与时间" paper={false}>
                      <p>Check ID：{selectedAttempt.id} · {selectedAttempt.createdAt}</p>
                    </ReportDetail>
                  )}
                </>
              )}
            </SurfaceCard>
            {visible && layout && shown && (
              <SurfaceCard title="选择预览和 PDF 的内容" className="report-controls">
                <fieldset className="report-choices">
                  <legend>展示栏目</legend>
                  {Object.entries(reportSections).map(([id,label]) => (
                    <Checkbox key={id} checked={showSection(id as ReportSection)} disabled={busy}
                        onChange={event=>selectLayout({...layout.data,sections:event.target.checked
                          ? [...layout.data.sections,id as ReportSection] : layout.data.sections.filter(section=>section!==id)})}>
                      {label}
                    </Checkbox>
                  ))}
                </fieldset>
                {!!visible.summary?.length && <fieldset className="report-choices report-summary-choices" disabled={!showSection("summary") || busy}>
                  <legend>摘要条目</legend>
                  {visible.summary.map((item,index) => <Checkbox key={item.id}
                      disabled={!showSection("summary") || busy} checked={layout.data.summaryItemIds.includes(item.id)}
                      onChange={event=>selectLayout({...layout.data,summaryItemIds:event.target.checked
                        ? [...layout.data.summaryItemIds,item.id] : layout.data.summaryItemIds.filter(id=>id!==item.id)})}>
                    <span>{index+1}. {summaryItemLabel(item)} · {item.text}</span>
                  </Checkbox>)}
                </fieldset>}
                <p>JSON 始终包含完整快照，并附本次展示选择。</p>
                <Button disabled={busy} onClick={()=>selectLayout(fullPresentation(visible))}>恢复完整展示</Button>
              </SurfaceCard>
              )}
              </div>
              {visible && layout && shown && <>
                {showReportItems && reviewedItems.map(item => renderItem(item, true))}
                <SurfaceCard title="影像与来源">
                  <ReportDetail label="运行与版本详情" paper={paperPreview}>
                  <p>
                    保存于：{visible.revision.savedAt}；报告绑定检查尝试{" "}
                    {visible.check?.attempt}（{visible.check?.id}）。
                  </p>
                  <p>Check 状态 {status[visible.check?.status ?? ""] ?? "未知"} · 规则 {show(visible.check?.ruleVersion ?? null)}。</p>
                  <p>
                    记录：{visible.binding.recordId}；运行：
                    {visible.binding.runId}
                    ；版本 ID：{visible.binding.revisionId}。
                  </p>
                  {visible.revision.continuationSource && visible.revision.parent && <p>
                    续编来源：v{visible.revision.continuationSource.number}（{visible.revision.continuationSource.id}）。
                    保存父版本：v{visible.revision.parent.number}（{visible.revision.parent.id}）。
                  </p>}
                  <p>
                    正文摘要：{visible.binding.contentDigest}；来源摘要：
                    {visible.binding.sourceDigest}。
                  </p>
                  <p>展示栏目：{shown.presentation.sections.map(id=>reportSections[id]).join("、") || "基本绑定与使用限制"}。
                  已选摘要 {shown.presentation.summaryItemIds.length} 条。</p>
                  </ReportDetail>
                  {showSection("image") && <>
                  {imagePending && <p role="status">正在读取报告影像…</p>}
                  {visibleImage?.state === "unavailable" && (
                    <>
                      <p role="status">
                        报告影像不可用；打印件也会显示此状态。
                      </p>
                      <div className="report-controls">
                        <Button
                          disabled={busy}
                          onClick={() => setImageRetry((n) => n + 1)}
                        >
                          重试报告影像
                        </Button>
                      </div>
                    </>
                  )}
                  {visibleImage?.url && (
                    <img
                      className="report-image"
                      src={visibleImage.url}
                      alt="所选报告的保存影像"
                      onLoad={() =>
                        setImage((current) =>
                          current && current.url === visibleImage.url
                            ? { ...current, state: "ready" }
                            : current,
                        )
                      }
                      onError={() =>
                        setImage((current) =>
                          current && current.url === visibleImage.url
                            ? {
                                ...current,
                                state: "unavailable",
                                url: undefined,
                              }
                            : current,
                        )
                      }
                    />
                  )}
                  </>}
                  <p>
                    来源：{show(visible.source.label)}（
                    {show(visible.source.kind)}
                    ）；视位：{show(visible.source.viewEvidence)}；模型：
                    {show(visible.source.modelVersion)}；预处理：
                    {show(visible.source.preprocessingVersion)}。
                  </p>
                  <ReportDetail label="影像技术详情" paper={paperPreview}>
                  <p>
                    输入摘要：{show(visible.source.inputSha256)}；保存摘要：
                    {show(visible.source.savedSha256)}；尺寸：
                    {visible.source.width ?? "未知"} ×{" "}
                    {visible.source.height ?? "未知"}；合成数据：
                    {visible.source.isSynthetic === null
                      ? "未知"
                      : visible.source.isSynthetic
                        ? "是"
                        : "否"}
                    。
                  </p>
                  </ReportDetail>
                  <Disclosure
                    key={visible.binding.attemptId}
                    className="report-json-preview"
                    label="查看 JSON"
                  >
                    <pre>{JSON.stringify(shown, null, 2)}</pre>
                  </Disclosure>
                </SurfaceCard>
                {showSection("evidence") && <ResultOverviewCard overview={visible.result_overview} hideReadingLimitation={Boolean(visible.reading_version)} />}
                {showReportItems && otherItems.length > 0 && (
                  <ReportDetail label={`其他项目（${otherItems.length}）`} paper={paperPreview}>
                    {otherItems.map(item => renderItem(item, false))}
                  </ReportDetail>
                )}
                {showSection("note") && <SurfaceCard title="总体备注">
                  <p style={{ whiteSpace: "pre-wrap" }}>{show(visible.note)}</p>
                </SurfaceCard>}
                {showSection("summary") && !!shownSummary?.length && <SurfaceCard title="本版本研究摘要"><SummaryList items={shownSummary} /></SurfaceCard>}
                {showSection("check") && <ReportDetail label="所选工程核对" paper={paperPreview}>
                  <SurfaceCard title="所选工程核对">
                  <p>
                    尝试 {visible.check?.attempt}；状态：
                    {status[visible.check?.status ?? ""] ?? "未知"}；规则：
                    {show(visible.check?.ruleVersion ?? null)}。
                  </p>
                  <p>
                    创建时间：{show(visible.check?.createdAt ?? null)}
                    ；结束时间：
                    {show(visible.check?.finishedAt ?? null)}
                    {visible.check?.errorCode && `；错误：${visible.check.errorCode}`}。
                  </p>
                  <p>{visible.check?.coverage ?? "规则覆盖范围未知。"}</p>
                  {visible.check?.issues === null ? (
                    <p>无可用检查结果。</p>
                  ) : visible.check?.issues?.length === 0 ? (
                    <p>未发现已定义冲突。</p>
                  ) : (
                    visible.check?.issues?.map((issue, i) => (
                      <p key={`${issue.reference}:${issue.code}:${i}`}>
                        {issue.reference}：{issue.code}
                      </p>
                    ))
                  )}
                  </SurfaceCard>
                </ReportDetail>}
                <SurfaceCard title="使用限制">
                  {visible.limitations.map((item) => (
                    <p key={item}>{item}</p>
                  ))}
                </SurfaceCard>
              </>}
            </div>
          </PageFrame>
        </div>
      )}
    </Modal>
  );
}
