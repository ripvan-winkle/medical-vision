import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router";
import { Drawer } from "antd";
import { LoadingOutlined } from "@ant-design/icons";
import { Check, Maximize } from "lucide-react";
import { BackIconButton } from "./BackIconButton";
import { KnowledgeDrawer } from "./KnowledgeDrawer";
import type { LibraryReturn } from "./KnowledgeLibrary";
import { SummaryButton } from "./SummaryButton";
import { LocalExplanation } from "./LocalExplanation";
import { Followups } from "./Followups";
import { TrialExplanations } from "./TrialExplanations";
import { request } from "./identity";
import { Viewer } from "./Images";
import { RunImageViewer } from "./RunImageViewer";
import { ResultOverviewCard, type OverviewQuestion, type ResultOverview } from "./ResultOverview";
import { RouteButton } from "./RouteButton";
import { canonicalLabels, ScoreExplanation, type ReviewOriginal } from "./Review";
import { RunGroups } from "./RunGroups";
import { RevisionShortcuts } from "./RevisionShortcuts";
import { ConnectedReview } from "./ConnectedReview";
import { useDraftMemory } from "./DraftMemory";
import { SampleLearningDetails, sourceLabelComparison, type SampleLearning } from "./SampleLearning";
import {
  Alert,
  Button,
  Disclosure,
  PageFrame,
  PageHeader,
  StatusTag,
  type StatusType,
  SurfaceCard,
  Typography,
} from "./ui-contract/components";

type Props = { onIdentityFailure: (reason: "401" | "503") => void };
type EvidenceItem = { reference: string; label: string; score: number | null };
type Explanation = EvidenceItem & { text: string };
type Stage = {
  name: string;
  status: string;
  error_code: string | null;
  result: Record<string, unknown> | null;
};
type Run = {
  run_number?: number;
  id: string;
  record_id: string;
  status: string;
  created_at?: string;
  sample_learning?: SampleLearning;
  result_overview?: ResultOverview;
  stages: Stage[];
  evidence: {
    is_synthetic: boolean;
    created_at?: string;
    input_sha256?: string;
    saved_sha256?: string;
    model_version: string;
    preprocessing_version: string;
    items: EvidenceItem[];
  } | null;
};
const concepts = [
  "肺组织部分或全部含气减少。",
  "心脏轮廓在影像上显得增大。",
  "胸膜腔内出现液体。",
  "胸膜腔内出现气体。",
  "肺部局灶性占位，性质需结合其他信息判断。",
];
const labels: Record<string, string> = {
  prepare: "输入检查",
  cv: "研究模型",
  evidence: "证据快照",
  explanation: "逐项解释",
  check: "工程核对",
};
const statuses: Record<string, string> = {
  queued: "等待",
  running: "处理中",
  succeeded: "完成",
  failed: "失败",
  interrupted: "中断",
};
function stageTone(status: string): StatusType {
  if (status === "succeeded") return "success";
  if (status === "running") return "info";
  if (status === "failed" || status === "interrupted") return "warning";
  return "neutral";
}
const errors: Record<string, string> = {
  cv_unavailable:
    "本机研究模型不可用或当前输入尚未获准，未生成分数；请核对配置与许可。",
  explanation_unavailable: "解释服务不可用，已完成的证据仍保留。",
  explanation_timeout: "解释服务超时，已完成的证据仍保留。",
  explanation_provider_json: "解释服务返回格式无效，证据已保留。",
  explanation_provider_envelope: "解释服务响应结构不完整，证据已保留。",
  explanation_incomplete_output: "解释输出未完成，证据已保留。",
  explanation_content_json: "解释内容不是有效 JSON，证据已保留。",
  explanation_content_structure: "解释内容结构不符合要求，证据已保留。",
  explanation_items_count: "解释项目数量不符合要求，证据已保留。",
  explanation_item_shape: "解释项目字段不符合要求，证据已保留。",
  explanation_content_unsafe: "解释内容超出研究范围，已完成的证据仍保留。",
  explanation_content_mismatch: "解释与原始证据不一致，已完成的证据仍保留。",
  image_unavailable: "输入图片不可用，请返回记录检查。",
  synthetic_test_failure: "合成测试阶段失败，可重试。",
  timeout: "处理超时，可重试。",
  interrupted: "执行中断，可重试。",
  stage_error: "阶段未完成，请重试。",
};
function handle(
  error: unknown,
  fn: Props["onIdentityFailure"],
  set: (s: string) => void,
) {
  if (error instanceof Error && error.message === "401") fn("401");
  else set("服务暂不可用，请重试。");
}

function savedRetryKey(id: string): string | null {
  try {
    return sessionStorage.getItem(`vision-retry:${id}`);
  } catch {
    return null;
  }
}

function saveRetryKey(id: string, value: string | null) {
  try {
    if (value) sessionStorage.setItem(`vision-retry:${id}`, value);
    else sessionStorage.removeItem(`vision-retry:${id}`);
  } catch {
    // In-memory reuse remains available if browser storage is disabled.
  }
}

export function startResearchRun(recordId: string, signal: AbortSignal) {
  return request<{ id: string }>(`/api/image-records/${recordId}/run`, {
    method: "POST",
    signal,
  });
}

export function RunEntry({
  recordId,
  onIdentityFailure,
}: Props & { recordId: string }) {
  return (
    <RunEntryForRecord
      key={recordId}
      recordId={recordId}
      onIdentityFailure={onIdentityFailure}
    />
  );
}
function RunEntryForRecord({
  recordId,
  onIdentityFailure,
}: Props & { recordId: string }) {
  const [id, setId] = useState<string | null>(null),
    [loading, setLoading] = useState(true),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [revision, setRevision] = useState(0);
  const life = useRef<AbortController | null>(null);
  const starting = useRef(false);
  const nav = useNavigate();
  useEffect(() => {
    const c = new AbortController();
    life.current = c;
    setLoading(true);
    setId(null);
    setError("");
    request<{ id: string | null }>(`/api/image-records/${recordId}/run`, {
      signal: c.signal,
    })
      .then((x) => {
        if (!c.signal.aborted) setId(x.id);
      })
      .catch((e) => {
        if (!c.signal.aborted) handle(e, onIdentityFailure, setError);
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => {
      c.abort();
      life.current = null;
    };
  }, [recordId, onIdentityFailure, revision]);
  async function start() {
    const signal = life.current?.signal;
    if (!signal || signal.aborted || starting.current) return;
    starting.current = true;
    setBusy(true);
    setError("");
    try {
      const r = await startResearchRun(recordId, signal);
      if (!signal.aborted)
        nav(`/runs/${r.id}`, { state: { showProgress: true } });
    } catch (e) {
      if (!signal.aborted) {
        if (e instanceof Error && e.message === "401") onIdentityFailure("401");
        else setError("启动结果未知，请先查询运行状态。");
      }
    } finally {
      starting.current = false;
      if (!signal.aborted) setBusy(false);
    }
  }
  return (
    <div className="research-entry">
      {error && <Alert type="error" showIcon title={error} />}
      {error && (
        <Button disabled={busy} onClick={() => setRevision((x) => x + 1)}>
          重新查询运行状态
        </Button>
      )}
      <Typography.Paragraph>
        研究运行需手动启动；图片不会发送给解释服务，外部请求须经单独授权。
      </Typography.Paragraph>
      {loading ? (
        <Typography.Text>查询运行状态…</Typography.Text>
      ) : id ? (
        <RouteButton to={`/runs/${id}`}>查看研究运行</RouteButton>
      ) : !error ? (
        <Button
          type="primary"
          disabled={busy || !!error}
          loading={busy}
          onClick={() => void start()}
        >
          启动研究运行
        </Button>
      ) : null}
    </div>
  );
}
export function RunResult(props: Props) {
  const { id } = useParams();
  return <RunResultForId key={id} id={id} {...props} />;
}
function RunResultForId({
  id,
  onIdentityFailure,
}: Props & { id: string | undefined }) {
  const memory = useDraftMemory();
  const location = useLocation();
  const navigate = useNavigate();
  const staged = location.state?.libraryReturn as LibraryReturn | undefined;
  const libraryReturn = memory?.active && staged?.owner === memory.owner && staged?.runId === id ? staged : undefined;
  const [showProgress, setShowProgress] = useState(
    () => location.state?.showProgress === true,
  );
  useEffect(() => {
    if (!showProgress || import.meta.env.DEV) return;
    const timer = setTimeout(() => setShowProgress(false), 3000);
    return () => clearTimeout(timer);
  }, [showProgress]);
  const [run, setRun] = useState<Run | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [revision, setRevision] = useState(0),
    [reviewOpen, setReviewOpen] = useState(()=>location.state?.openReview===true),
    [tab, setTab] = useState<"explanation" | "checks" | "review" | "followups">(
      location.state?.openReview===true ? "review" : "explanation",
    ),
    [selectedEvidence, setSelectedEvidence] = useState<string | null>(() =>
      libraryReturn?.reference && !libraryReturn.entry && !libraryReturn.conversationId && canonicalLabels[libraryReturn.reference] ? libraryReturn.reference : null,
    ),
    [originalOpen, setOriginalOpen] = useState(false),
    [sampleComparison, setSampleComparison] = useState<string | null>(null),
    [questionTarget, setQuestionTarget] = useState<string | null>(null),
    [overviewQuestion, setOverviewQuestion] = useState<OverviewQuestion | null>(null),
    [selectedKnowledge, setSelectedKnowledge] = useState<string | null>(() =>
      libraryReturn?.conversationId && libraryReturn.reference && canonicalLabels[libraryReturn.reference] ? libraryReturn.reference : null),
    [selectedKnowledgeCatalog, setSelectedKnowledgeCatalog] = useState<
      string | null
    >(null),
    [located, setLocated] = useState<string | null>(null),
    [draftStatus, setDraftStatus] = useState("草稿状态核对中"),
    [formalStatus, setFormalStatus] = useState("正式版本状态核对中");
  const life = useRef<AbortController | null>(null);
  const retryKey = useRef<string | null>(id ? savedRetryKey(id) : null);
  const retrying = useRef(false);
  const generation = useRef(0);
  const evidenceNodes = useRef(new Map<string, HTMLDivElement>());
  const explanationNodes = useRef(new Map<string, HTMLDivElement>());
  const reviewNode = useRef<HTMLDivElement>(null);
  const citationReturn = useRef<{ sample?: HTMLElement; evidence?: HTMLElement }>({});
  useEffect(() => {
    if (reviewOpen) reviewNode.current?.focus({ preventScroll: true });
  }, [reviewOpen]);
  useEffect(() => {
    const c = new AbortController();
    life.current = c;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      const current = generation.current;
      try {
        const value = await request<Run>(`/api/research-runs/${id}`, {
          signal: c.signal,
        });
        if (c.signal.aborted || current !== generation.current) return;
        setRun(value);
        setError("");
        if (value.status === "queued" || value.status === "running")
          timer = setTimeout(() => void load(), 1000);
      } catch (e) {
        if (!c.signal.aborted && current === generation.current)
          handle(e, onIdentityFailure, setError);
      }
    }
    void load();
    return () => {
      c.abort();
      life.current = null;
      if (timer) clearTimeout(timer);
    };
  }, [id, onIdentityFailure, revision]);
  async function retry() {
    const signal = life.current?.signal;
    if (!signal || signal.aborted || retrying.current) return;
    retrying.current = true;
    generation.current += 1;
    setBusy(true);
    try {
      retryKey.current ??= crypto.randomUUID();
      if (id) saveRetryKey(id, retryKey.current);
      await request(`/api/research-runs/${id}/retry`, {
        method: "POST",
        headers: { "Idempotency-Key": retryKey.current },
        signal,
      });
      retryKey.current = null;
      if (id) saveRetryKey(id, null);
      if (!signal.aborted) setRevision((x) => x + 1);
    } catch (e) {
      if (!signal.aborted) handle(e, onIdentityFailure, setError);
    } finally {
      retrying.current = false;
      if (!signal.aborted) setBusy(false);
    }
  }
  const explanationResult = run?.stages.find(
    (s) => s.name === "explanation",
  )?.result;
  const explanation = Array.isArray(explanationResult?.items)
    ? (explanationResult.items as Explanation[]).filter(
        (x) => x && typeof x === "object",
      )
    : undefined;
  const evidenceItems = run?.evidence?.items ?? [];
  const learning = run?.sample_learning;
  const comparedEvidence = evidenceItems.find(item => item.reference === sampleComparison);
  function canLocate(item: Explanation) {
    if (
      !item ||
      typeof item.reference !== "string" ||
      !/^E[1-5]$/.test(item.reference) ||
      typeof item.label !== "string" ||
      !item.label ||
      !(
        item.score === null ||
        (typeof item.score === "number" && Number.isFinite(item.score))
      )
    )
      return false;
    const evidence = evidenceItems.filter(
      (x) => x.reference === item.reference,
    );
    const references =
      explanation?.filter((x) => x?.reference === item.reference) ?? [];
    return (
      evidence.length === 1 &&
      references.length === 1 &&
      evidence[0].label === item.label &&
      evidence[0].score === item.score
    );
  }
  const checkOnlyFailure =
    run?.status === "failed" &&
    run.stages.length === 5 &&
    ["prepare", "cv", "evidence", "explanation"].every(
      (name) =>
        run.stages.filter((s) => s.name === name && s.status === "succeeded")
          .length === 1,
    ) &&
    run.stages.filter((s) => s.name === "check" && s.status === "failed")
      .length === 1;
  const reviewOriginals: ReviewOriginal[] | null =
    run &&
    (run.status === "succeeded" || checkOnlyFailure) &&
    run.stages.find((s) => s.name === "explanation")?.status === "succeeded" &&
    evidenceItems.length === 5 &&
    evidenceItems.every(
      (item) =>
        item &&
        canonicalLabels[item.reference] === item.label &&
        (item.score === null ||
          (typeof item.score === "number" &&
            Number.isFinite(item.score) &&
            item.score >= 0 &&
            item.score <= 1)),
    ) &&
    explanation?.length === 5 &&
    ["E1", "E2", "E3", "E4", "E5"].every((reference) =>
      explanation.some(
        (item) =>
          item.reference === reference &&
          canLocate(item) &&
          typeof item.text === "string" &&
          item.text.trim(),
      ),
    )
      ? [...explanation].sort((a, b) => a.reference.localeCompare(b.reference))
      : null;
  const firstOriginal = reviewOriginals?.[0];
  const sharedOriginal =
    explanationResult?.source === "local_rules" &&
    firstOriginal?.score != null &&
    reviewOriginals?.every(item => item.score !== null && item.text === firstOriginal.text)
      ? firstOriginal.text
      : null;
  const sourceLabel =
    explanationResult?.source === "external"
      ? "外部解释"
      : explanationResult?.source === "test_transport"
        ? "模拟传输（未外发）"
        : explanationResult?.source === "local_rules"
          ? "本地确定性说明（未外发）"
          : explanationResult?.source === "synthetic_stub"
            ? "本地测试替身"
            : "来源未标记";
  const issues = run?.stages.find((s) => s.name === "check")?.result?.issues as
    { code: string; reference: string }[] | undefined;
  const selected = evidenceItems.find(
    (item) => item.reference === selectedEvidence,
  );
  const checkStage = run?.stages.find((s) => s.name === "check");
  const failedStage = run?.stages.find(
    (s) => s.status === "failed" || s.status === "interrupted",
  );
  const runFinished =
    run?.status === "succeeded" ||
    run?.status === "failed" ||
    run?.status === "interrupted";
  function returnToCitation(kind: "sample" | "evidence", open: boolean) {
    if (open) return;
    const trigger = citationReturn.current[kind];
    delete citationReturn.current[kind];
    if (trigger) requestAnimationFrame(() => trigger.focus());
  }
  const displayProgress =
    showProgress && run?.status !== "failed" && run?.status !== "interrupted";
  const activeRun = run?.status === "queued" || run?.status === "running";
  const partialEvidence = Boolean(activeRun && run?.evidence);
  function locateExplanation(reference: string) {
    if (
      !explanation?.some(
        (item) => item.reference === reference && canLocate(item),
      )
    )
      return;
    setLocated(reference);
    setTab("explanation");
    requestAnimationFrame(() =>
      explanationNodes.current
        .get(reference)
        ?.scrollIntoView({ block: "center" }),
    );
  }
  return (
    <PageFrame kind="workspace">
      <div className="research-workspace">
        <PageHeader
          title={run?.run_number ? `研究运行结果 · 第 ${run.run_number} 次` : "研究运行结果"}
          leading={
            run && (
              <BackIconButton
                to={`/records/${run.record_id}`}
                label="返回上一级"
              />
            )
          }
          description="仅供研究与学习，不构成诊断。"
          actions={
            run && (
              <RevisionShortcuts runId={run.id} onIdentityFailure={onIdentityFailure} />
            )
          }
        />
        {run?.stages.some(stage => stage.name === "prepare" && stage.result?.replay_provenance === "v18_verified_snapshot") && (
          <Alert type="info" showIcon title="本次展示 v0.18 已核对的 CV 快照。真实问答请求另行记录。" />
        )}
        {libraryReturn?.entry && run && reviewOriginals && (
          <LibraryTransfer key={`${memory?.epoch}:${run.id}:${libraryReturn.entry.version}:${libraryReturn.answerTurnId ?? "article"}`}
            target={libraryReturn} onIdentityFailure={onIdentityFailure} onEvidence={setSelectedEvidence} />
        )}
        {error && <Alert type="error" showIcon title={error} />}
        {error && (
          <Button disabled={busy} onClick={() => setRevision((x) => x + 1)}>
            重新查询运行状态
          </Button>
        )}
        {run && (
          <ResultOverviewCard
            overview={run.result_overview?.run_id === run.id ? run.result_overview : undefined}
            waiting={run.status === "queued" || run.status === "running"}
            onSample={(reference, trigger) => {
              trigger.focus({ preventScroll: true });
              citationReturn.current.sample = trigger;
              setSampleComparison(reference ?? "source");
            }}
            onEvidence={(reference, trigger) => {
              trigger.focus({ preventScroll: true });
              citationReturn.current.evidence = trigger;
              setSelectedEvidence(reference);
            }}
            onQuestion={reviewOriginals && !displayProgress ? (context) => {
              setOverviewQuestion(context);
              setQuestionTarget(context.reference);
              setTab("followups");
              requestAnimationFrame(() => document.getElementById("followup-question")?.focus());
            } : undefined}
          />
        )}
        {!run && !error && (
          <Typography.Text role="status">加载中…</Typography.Text>
        )}
        {run && (
          <>
            <div className="research-status">
              {!displayProgress && (
                <StatusTag status={stageTone(run.status)}>
                  {statuses[run.status] || run.status}
                </StatusTag>
              )}
              <span>
                {reviewOpen
                  ? "人工复核已打开"
                  : explanation
                    ? "机器原稿"
                    : "机器原稿未就绪"}{" "}
                ·{" "}
                {run.evidence?.is_synthetic
                  ? "合成测试替身结果，仅验证流程"
                  : "研究结果"}
              </span>
              {reviewOriginals && (
                <span>
                  {draftStatus}；{formalStatus}
                </span>
              )}
            </div>
            {!displayProgress && run.stages.length > 0 && (
              <div className="research-stages" aria-label="运行阶段">
                {run.stages.map((stage) => (
                  <StatusTag key={stage.name} status={stageTone(stage.status)}>
                    {labels[stage.name] || "阶段"}：
                    {statuses[stage.status] || "未完成"}
                  </StatusTag>
                ))}
              </div>
            )}
            {checkOnlyFailure && reviewOriginals && (
              <Alert
                type="warning"
                showIcon
                title="本次运行的工程核对失败；仍可人工复核与保存。正式版本检查另行执行。"
              />
            )}
            <div className="confirm-layout research-main">
              <div className="run-inline-image">
                <Viewer src={`/api/image-records/${run.record_id}/image`} />
                <Button icon={<Maximize size={16} />} onClick={() => setOriginalOpen(true)}>全屏查看原图</Button>
              </div>
              <section
                className="research-five"
                aria-label={displayProgress ? "本次新分析" : "固定五项证据"}
              >
                {displayProgress && (
                  <>
                    <div className="progress-heading">
                      <h2>本次新分析</h2>
                      <span role="status">
                        <StatusTag
                          variant="solid"
                          status={runFinished ? stageTone(run.status) : "info"}
                        >
                          {runFinished ? statuses[run.status] : "进行中"}
                        </StatusTag>
                      </span>
                    </div>
                    <div className="progress-stages">
                      {run.stages.map((stage) => (
                        <div className="progress-stage" key={stage.name}>
                          <span
                            className={`progress-icon progress-icon-${stage.status}`}
                            aria-hidden="true"
                          >
                            {stage.status === "succeeded" ? (
                              <Check size={12} />
                            ) : stage.status === "running" ? (
                              <LoadingOutlined />
                            ) : stage.status === "queued" ? (
                              "○"
                            ) : (
                              "!"
                            )}
                          </span>
                          {labels[stage.name] || stage.name} ·{" "}
                          {statuses[stage.status] || stage.status}
                        </div>
                      ))}
                    </div>
                    {import.meta.env.DEV && runFinished && (
                      <Button
                        type="primary"
                        onClick={() => setShowProgress(false)}
                      >
                        查看分析结果
                      </Button>
                    )}
                  </>
                )}
                {(!displayProgress || partialEvidence) && (
                  <>
                    <h2>固定五项结果</h2>
                    {partialEvidence && (
                      <p role="status">{explanation
                        ? "五项结果和解释已可查看，工程核对仍在进行。"
                        : "五项证据已可查看，逐项解释尚未完成。"}</p>
                    )}
                    <p>分数默认保留四位。同一模型的同一标签，分数越高表示模型响应越强。</p>
                    <Disclosure label="如何读分数"><ScoreExplanation /></Disclosure>
                    {learning && <p><strong>本例学习问题</strong> {learning.question}</p>}
                    {Object.entries(canonicalLabels).map(
                      ([reference, label]) => {
                        const item = evidenceItems.find(
                          (x) => x.reference === reference,
                        );
                        return (
                          <div
                            className={`research-evidence${(selectedEvidence ?? libraryReturn?.reference) === reference ? " is-selected" : ""}`}
                            key={reference}
                            tabIndex={-1}
                            aria-label={`${label}的证据 ${reference}`}
                            ref={(node) => {
                              if (node)
                                evidenceNodes.current.set(reference, node);
                              else evidenceNodes.current.delete(reference);
                            }}
                          >
                            <div className="evidence-summary">
                              <strong>{label}</strong>
                              <span>{reference}</span>
                            </div>
                            <strong className="evidence-score">
                              {item
                                ? item.score === null
                                  ? "缺失"
                                  : item.score.toFixed(4)
                                : run.evidence
                                  ? "缺失"
                                  : failedStage
                                    ? "不可用"
                                    : "等待"}
                            </strong>
                            <div className="evidence-detail-row evidence-learning-row">
                              <div className="evidence-concept">
                                <div>{concepts[Number(reference.slice(1)) - 1]}</div>
                                {item?.score === null && <div>模型未提供本项分数。</div>}
                                {item?.score === 0 && <div>本次模型输出为数值零。</div>}
                                {learning && item && (
                                  <div>{sourceLabelComparison(learning, reference)}。</div>
                                )}
                              </div>
                              <div className="evidence-actions">
                                {item && (
                                  <Button
                                    type="link"
                                    onClick={() => setSelectedEvidence(reference)}
                                  >
                                    查看依据
                                  </Button>
                                )}
                                {learning && item && (
                                  <Button type="link" aria-label={`对照${label}的原标注`}
                                    onClick={() => setSampleComparison(reference)}>
                                    对照原标注
                                  </Button>
                                )}
                                {reviewOriginals && item && (
                                  <Button type="link" aria-label={`追问${label}`}
                                    onClick={() => {
                                      setOverviewQuestion(null);
                                      setQuestionTarget(reference);
                                      setTab("followups");
                                      requestAnimationFrame(() => document.getElementById("followup-question")?.focus());
                                    }}>
                                    追问本项
                                  </Button>
                                )}
                                <Button
                                  type="link"
                                  aria-label={`查看${label}的通用知识`}
                                  onClick={() => {
                                    setSelectedKnowledgeCatalog(null);
                                    setSelectedKnowledge(reference);
                                  }}
                                >
                                  查看知识
                                </Button>
                              </div>
                            </div>
                          </div>
                        );
                      },
                    )}
                    {failedStage && (
                      <div className="research-failure">
                        <p>
                          {labels[failedStage.name] || "阶段"}：
                          {errors[failedStage.error_code || ""] ||
                            "阶段未完成，请重试。"}
                        </p>
                        <Disclosure label="查看错误详情">
                          <p>
                            阶段：{labels[failedStage.name] || "未知"}；错误码：
                            {failedStage.error_code &&
                            errors[failedStage.error_code]
                              ? failedStage.error_code
                              : "未提供"}
                            。可重试未完成阶段。
                          </p>
                        </Disclosure>
                      </div>
                    )}
                    {(run.status === "failed" ||
                      run.status === "interrupted") && (
                        <div className="evidence-actions">
                          <Button
                            onClick={() => void retry()}
                            disabled={busy}
                            loading={busy}
                          >
                            重试未完成阶段
                          </Button>
                          <RouteButton to="/">返回工作台换图</RouteButton>
                        </div>
                    )}
                  </>
                )}
              </section>
            </div>
            {!displayProgress && (
              <div className="research-tab-card">
                <div
                  className="research-tabs"
                  role="tablist"
                  aria-label="研究工作区"
                >
                  {(
                    [
                      ["explanation", "解释"],
                      ["checks", "待核对"],
                      ["review", "人工复核"],
                      ["followups", "追问"],
                    ] as const
                  ).map(([key, text]) => (
                    <button
                      key={key}
                      type="button"
                      role="tab"
                      aria-selected={tab === key}
                      onClick={() => {
                        setTab(key);
                        if (key === "review" && reviewOriginals)
                          setReviewOpen(true);
                      }}
                    >
                      {text}
                    </button>
                  ))}
                </div>
                <div
                  hidden={tab !== "explanation"}
                  role="tabpanel"
                  aria-label="解释"
                >
                  <SurfaceCard
                    title="逐项解释"
                    description="查看本项机器原稿及对应证据。"
                  >
                    <Disclosure label="机器原稿的使用范围">
                      <p>机器文字基于结构化分数，未经人工核实。请结合证据核对原稿中没有依据的部位表述。工程核对通过不代表正文已验证。</p>
                    </Disclosure>
                    {explanation ? (
                      <>
                        <p>
                          来源：{sourceLabel}；提供方：
                          {String(explanationResult?.provider || "未记录")}
                          ；模型：
                          {String(explanationResult?.model || "未记录")}
                          ；提示词版本：
                          {String(
                            explanationResult?.prompt_version || "未记录",
                          )}
                        </p>
                        {sharedOriginal && <p><strong>五项原稿的共同说明</strong> {sharedOriginal}</p>}
                        {explanation.map((x, index) => (
                          <div
                            className={
                              located === x.reference ? "research-located" : ""
                            }
                            key={`${x.reference}-${index}`}
                            ref={(node) => {
                              if (node)
                                explanationNodes.current.set(x.reference, node);
                              else explanationNodes.current.delete(x.reference);
                            }}
                          >
                            <p>
                              <strong>
                                {x.label}（{x.reference}）
                              </strong>
                              ：{sharedOriginal ? x.score?.toFixed(4) : x.text}{" "}
                              {canLocate(x) ? (
                                <Button
                                  aria-label={`定位${x.label}的证据（${x.reference}）`}
                                  onClick={() =>
                                    setSelectedEvidence(x.reference)
                                  }
                                >
                                  查看依据
                                </Button>
                              ) : (
                                <Typography.Text type="secondary">
                                  引用无法定位
                                </Typography.Text>
                              )}
                            </p>
                            {located === x.reference && canLocate(x) && (
                              <p>
                                匹配依据：{x.reference} ·{" "}
                                {x.score === null ? "缺失" : x.score.toFixed(4)}
                              </p>
                            )}
                          </div>
                        ))}
                      </>
                    ) : (
                      <Typography.Text type="secondary">
                        解释尚不可用，已完成的证据会保留。
                      </Typography.Text>
                    )}
                  </SurfaceCard>
                  {run.evidence && (
                    <TrialExplanations
                      runId={run.id}
                      evidence={run.evidence.items}
                      onEvidence={setSelectedEvidence}
                      onIdentityFailure={onIdentityFailure}
                    />
                  )}
                  {run.evidence && (
                    <LocalExplanation
                      runId={run.id}
                      onOpenKnowledge={(reference, catalogSha) => {
                        setSelectedKnowledgeCatalog(catalogSha);
                        setSelectedKnowledge(reference);
                      }}
                      onIdentityFailure={onIdentityFailure}
                    />
                  )}
                </div>
                <div
                  hidden={tab !== "checks"}
                  role="tabpanel"
                  aria-label="待核对"
                >
                  <section className="run-checks">
                    <div className="run-checks-header">
                      <strong>工程核对</strong>
                      <StatusTag status={stageTone(checkStage?.status ?? "")}>
                        {checkStage?.status === "succeeded" ? "已检查" : statuses[checkStage?.status ?? ""] || "未检查"}
                      </StatusTag>
                      <span>仅适用于本次运行的机器原稿。正式版本检查另行执行。</span>
                    </div>
                    {checkStage?.status !== "succeeded" ? (
                      <p>{checkStage?.status === "failed" ? "运行级工程核对失败，未产生可用结论。" : "尚未完成工程核对。"}</p>
                    ) : issues?.length ? (
                      <ul className="run-check-list">
                        {issues.map((issue, index) => (
                          <li key={`${issue.code}-${index}`}>
                            <div>
                              <StatusTag status="warning">待人工核对</StatusTag>
                              <strong>{canonicalLabels[issue.reference] || issue.reference} · {issue.reference}</strong>
                              <p>{issue.code === "numeric_text_review" ? "解释正文含数字，请人工核对其含义与证据" : issue.code}</p>
                            </div>
                            {explanation?.some(item => item.reference === issue.reference && canLocate(item)) && (
                              <Button size="small" onClick={() => locateExplanation(issue.reference)}>定位解释</Button>
                            )}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p>{issues ? "已定义的引用与数值检查未发现冲突。" : "核对结果不可用。"}</p>
                    )}
                    <p className="run-check-note">工程核对不能判断医学正确性，原稿的检查结果不适用于人工稿。</p>
                  </section>
                </div>
                <div
                  hidden={tab !== "review"}
                  role="tabpanel"
                  aria-label="人工复核"
                >
                  {!reviewOriginals && (
                    <p>
                      完整运行和可定位的五项机器原稿就绪后，可开始人工复核。
                    </p>
                  )}
                  {reviewOriginals && (reviewOpen || memory) && (
                    <div
                      hidden={!reviewOpen}
                      ref={reviewNode}
                      tabIndex={-1}
                      aria-label="人工复核区域"
                    >
                      <ConnectedReview
                        runId={run.id}
                        originals={reviewOriginals}
                        onLocate={(reference) => setSelectedEvidence(reference)}
                        onIdentityFailure={onIdentityFailure}
                        onRefreshOriginal={() => setRevision((x) => x + 1)}
                        onDraftStatusChange={setDraftStatus}
                        onFormalStatusChange={setFormalStatus}
                        onRequestAttention={() => {
                          setReviewOpen(true);
                          setTab("review");
                        }}
                      />
                    </div>
                  )}
                </div>
                <div
                  role={tab === "followups" ? "tabpanel" : undefined}
                  aria-label={tab === "followups" ? "追问" : "常驻追问"}
                >
                  <Followups
                    key={`${run.id}:${memory?.owner ?? "anonymous"}`}
                    runId={run.id}
                    ready={!!reviewOriginals}
                    onEvidence={setSelectedEvidence}
                    onIdentityFailure={onIdentityFailure}
                    conversationOpen={tab === "followups"}
                    questionTarget={questionTarget}
                    overviewQuestion={overviewQuestion}
                    clearOverviewQuestion={() => setOverviewQuestion(null)}
                    draftStatus={draftStatus}
                    onSent={() => setTab("followups")}
                  />
                </div>
              </div>
            )}
            {run && memory && <RunGroups key={`${run.id}:${memory.owner}`} selectedRun={run.id} selectedStatus={run.status} recordId={run.record_id} onIdentityFailure={onIdentityFailure}/>}
            {learning && (
              <Drawer
                title="对照样例原标注"
                className="research-detail-drawer"
                open={sampleComparison !== null}
                onClose={() => setSampleComparison(null)}
                afterOpenChange={open => returnToCitation("sample", open)}
                size="min(480px, 100vw)"
              >
                {comparedEvidence && (
                  <p>
                    <strong>本次模型输出</strong> {comparedEvidence.label}（{comparedEvidence.reference}） ·{" "}
                    {comparedEvidence.score === null ? "分数缺失" : comparedEvidence.score.toFixed(4)}
                    {" · "}{sourceLabelComparison(learning, comparedEvidence.reference)}。
                  </p>
                )}
                <SampleLearningDetails sample={learning} />
              </Drawer>
            )}
            <KnowledgeDrawer
              runId={run.id}
              reference={selectedKnowledge}
              initialConversationId={selectedKnowledge === libraryReturn?.reference ? libraryReturn?.conversationId : undefined}
              catalogSha={selectedKnowledgeCatalog}
              onLibrary={memory?.active ? reference => {
                if (!memory.owner) return;
                const options = {state:{library:{owner:memory.owner,runId:run.id,reference} satisfies LibraryReturn}};
                if (!memory.guardNavigation({to:"/knowledge",options})) navigate("/knowledge",options);
              } : undefined}
              onClose={() => setSelectedKnowledge(null)}
              onEvidence={evidenceItems.some(item => item.reference === selectedKnowledge) ? reference => {
                setSelectedKnowledge(null);
                setSelectedEvidence(reference);
              } : undefined}
              onIdentityFailure={onIdentityFailure}
            />
            <Drawer
              title={<div className="research-drawer-title">依据{selected && <StatusTag status="info">当前发现：{selected.label}</StatusTag>}</div>}
              className="research-detail-drawer"
              placement="right"
              open={selectedEvidence !== null}
              keyboard={!originalOpen}
              onClose={() => setSelectedEvidence(null)}
              afterOpenChange={open => returnToCitation("evidence", open)}
              size="min(480px, 100vw)"
            >
              {selected && (
                <div className="evidence-details research-drawer-body">
                  <div className="evidence-identifiers">
                    <StatusTag status="neutral">影像：{run.record_id.slice(0, 8)}</StatusTag>
                    <StatusTag status="neutral">运行：{run.run_number ? `第 ${run.run_number} 次` : run.id.slice(0, 8)}</StatusTag>
                    <StatusTag status="neutral">证据项：{selected.reference}</StatusTag>
                  </div>
                  <h3 className="detail-section-title">模型输出</h3>
                  <div className="evidence-score-panel">
                    <strong>{selected.score === null ? "缺失" : selected.score.toFixed(4)}</strong>
                    <span>原始输出（未校准，保留 4 位小数）</span>
                  </div>
                  <h3 className="detail-section-title">区域与侧别</h3>
                  <div className="detail-facts">
                    <Button type="link" onClick={() => setOriginalOpen(true)}>在原图查看当前发现</Button>
                    <div className="detail-fact"><span>侧别</span><span>本次运行未提供侧别信息</span></div>
                    <div className="detail-fact"><span>响应图</span><span>本次未评价</span></div>
                  </div>
                  <h3 className="detail-section-title">模型与版本</h3>
                  <div className="detail-facts">
                    <div className="detail-fact"><span>视觉模型</span><span>{run.evidence?.model_version || "未提供"}</span></div>
                    <div className="detail-fact"><span>解释来源</span><span>{sourceLabel}</span></div>
                  </div>
                  <Disclosure label="来源详情">
                    <p>原始分数：{selected.score === null ? "缺失" : String(selected.score)}</p>
                    <p>记录：{run.record_id}</p>
                    <p>运行：{run.id}</p>
                    <p>输入摘要：{run.evidence?.input_sha256 || "未提供"}</p>
                    <p>保存摘要：{run.evidence?.saved_sha256 || "未提供"}</p>
                    <p>预处理：{run.evidence?.preprocessing_version || "未提供"}</p>
                    <p>运行创建时间：{run.created_at || "未提供"}</p>
                    <p>证据快照时间：{run.evidence?.created_at || "未提供"}</p>
                  </Disclosure>
                </div>
              )}
            </Drawer>
            {originalOpen && memory && (
              <RunImageViewer
                runId={run.id}
                recordId={run.record_id}
                inputSha={run.evidence?.input_sha256}
                savedSha={run.evidence?.saved_sha256}
                selected={selected?.reference}
                onClose={() => setOriginalOpen(false)}
                onIdentityFailure={onIdentityFailure}
              />
            )}
          </>
        )}
      </div>
    </PageFrame>
  );
}


function LibraryTransfer({target,onIdentityFailure,onEvidence}: {
  target: LibraryReturn;
  onIdentityFailure: Props["onIdentityFailure"];
  onEvidence: (reference: string) => void;
}) {
  const [body,setBody] = useState<string | null>();
  const [reload,setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void request<{run_id:string; base:string; body_key:string}>(`/api/research-runs/${target.runId}/followups?base=machine`, {signal:controller.signal})
      .then(value => {
        if (controller.signal.aborted) return;
        if (value.run_id !== target.runId || value.base !== "machine") throw Error("scope");
        setBody(value.body_key);
      }).catch(error => {
        if (controller.signal.aborted) return;
        if (error instanceof Error && error.message === "401") onIdentityFailure("401");
        else setBody(null);
      });
    return () => controller.abort();
  }, [target.runId,onIdentityFailure,reload]);
  const entry = target.entry!;
  return <SurfaceCard title={target.answerTurnId ? "待加入研究摘要的知识回答" : "待加入研究摘要的知识"}>
    <p>{entry.label} · {entry.source.version}</p>
    <p>{target.answerTurnId ? "目标为本次运行。请确认后将回答和原知识引用加入当前草稿。" : "目标为本次运行，条目以所选知识版本和机器原稿身份保存。"}</p>
    {target.reference && canonicalLabels[target.reference] && (
      <Button onClick={()=>onEvidence(target.reference!)}>查看原证据 {target.reference}</Button>
    )}
    {body === undefined && <p role="status">正在核对目标正文…</p>}
    {body === null && <Button onClick={() => {setBody(undefined);setReload(n=>n+1);}}>重试核对目标正文</Button>}
    {body && (target.answerTurnId
      ? <SummaryButton runId={target.runId} base="machine" bodyKey={body} kind="knowledge_answer" turnId={target.answerTurnId}
        knowledgeOrigin="library" onIdentityFailure={onIdentityFailure} />
      : <SummaryButton runId={target.runId} base="machine" bodyKey={body} kind="knowledge"
        reference={entry.knowledge_id} displaySha={entry.version} knowledgeMode="library" onIdentityFailure={onIdentityFailure} />)}
  </SurfaceCard>;
}
