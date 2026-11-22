import type { ResultReading } from "./report/reading";
import { useCallback, useEffect, useId, useRef, useState, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { useLocation, useNavigate, useParams } from "react-router";
import { Drawer, Tooltip } from "antd";
import { LoadingOutlined, QuestionCircleOutlined } from "@ant-design/icons";
import { Check, Maximize } from "lucide-react";
import { BackIconButton } from "./BackIconButton";
import { KnowledgeDrawer } from "./KnowledgeDrawer";
import type { LibraryReturn } from "./KnowledgeLibrary";
import { SummaryButton } from "./SummaryButton";
import { LocalExplanation } from "./LocalExplanation";
import { Followups } from "./Followups";
import { TrialExplanations } from "./TrialExplanations";
import { request } from "./identity";
import { unsupportedImageDepthMessage } from "./imageInput";
import { Viewer } from "./Images";
import { RunImageViewer, type RegionResponse } from "./RunImageViewer";
import { ResultOverviewCard, type OverviewQuestion, type ResultOverview } from "./ResultOverview";
import { RouteButton } from "./RouteButton";
import { recordListPath, withRecordList } from "./recordQuery";
import { canonicalLabels, ScoreExplanation, type ReviewOriginal } from "./Review";
import { RunGroups } from "./RunGroups";
import { RevisionShortcuts } from "./RevisionShortcuts";
import { ConnectedReview } from "./ConnectedReview";
import { QuoteSelection, type QuoteRequest } from "./QuoteSelection";
import { checkIssueText, matchCheckSentence, RunCheckedText, type CheckIssue } from "./RunCheckedText";
import { useDraftMemory } from "./DraftMemory";
import { SampleLearningDetails, sourceLabelComparison } from "./SampleLearning";
import { evaluationAnchor, ModelSource, ResearchEvaluation, type ResearchEvaluationRun, type ResearchGuideReturn } from "./ResearchEvaluation";
import "./research-reading.css";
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
const NO_CHECK_ISSUES: CheckIssue[] = [];
type CheckLocation = {
  reason: string;
  reference: string;
  body: string | undefined;
  sentence?: { raw: string; start: number; end: number };
  number?: number;
  message?: string;
};
const editingNotice = "正在编辑未同步草稿";
type Run = ResearchEvaluationRun & {
  run_number?: number;
  record_id: string;
  status: string;
  created_at?: string;
  result_overview?: ResultOverview;
  result_reading?: ResultReading;
  reading_digest?: string;
  explanation_focus?: string[] | null;
};
const concepts: Record<string, string> = {
  E1: "肺组织部分或全部含气减少。",
  E2: "心脏轮廓在影像上显得增大。",
  E3: "胸膜腔内出现液体。",
  E4: "胸膜腔内出现气体。",
  E5: "肺部局灶性占位，性质需结合其他信息判断。",
};

const readingPointers: Record<string, string> = {
  E1: "回看原片时，可请判读者指出哪些区域提示肺组织膨胀不足；本次模型只给出整张图的分类分数。",
  E2: "核对心影时可以先看胸片的投照方式。本次模型输出的是分类分数，心胸比需在原片上测量。",
  E3: "要回答积液在哪一侧、有多少，需要查看影像判读或测量记录。本次分数只对应积液这一项。",
  E4: "要了解图中哪一侧有气体、范围多大，需要回到原片判读。本次分数只对应气胸这一项。",
  E5: "要知道疑似占位的直径，需要原影像上的测量值。本次模型给出的是肿块这一项的分类分数。",
};

function aboveReadingThreshold(score: number | null | undefined) {
  return typeof score === "number" && score > 0.5;
}

function findingScoreText(score: number) {
  const rounded = score.toFixed(4);
  return rounded === "0.5000" && score !== 0.5 ? String(score) : rounded;
}

function ResultHelp({ label, children, active, setActive, iconSize }: {
  label: string;
  children: ReactNode;
  active: string | null;
  setActive: Dispatch<SetStateAction<string | null>>;
  iconSize?: number;
}) {
  const id = useId();
  const trigger = useRef<HTMLSpanElement>(null);
  const clickedOpen = useRef(false);
  const open = active === id;
  function setOpen(visible: boolean) {
    if (!visible) clickedOpen.current = false;
    setActive(current => visible ? id : current === id ? null : current);
  }
  useEffect(() => {
    if (!open) {
      clickedOpen.current = false;
      return;
    }
    function dismiss(event: MouseEvent) {
      if (event.target instanceof Node && !trigger.current?.contains(event.target))
        setActive(current => current === id ? null : current);
    }
    document.addEventListener("click", dismiss, true);
    return () => document.removeEventListener("click", dismiss, true);
  }, [id, open, setActive]);
  return <Tooltip title={<div id={id} className="research-help-content">{children}</div>} open={open} trigger={[]}>
    <span className="research-help-trigger" ref={trigger}>
      <Button className="research-result-help" type="text" size="small" aria-label={label}
        aria-describedby={open ? id : undefined}
        icon={<QuestionCircleOutlined style={iconSize ? { fontSize: iconSize } : undefined} />}
        onPointerEnter={event => { if (event.pointerType === "mouse") setOpen(true); }}
        onPointerLeave={event => { if (event.pointerType === "mouse") setOpen(false); }}
        onClick={() => {
          clickedOpen.current = !clickedOpen.current;
          setOpen(clickedOpen.current);
        }}
        onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
        onKeyDown={event => { if (event.key === "Escape") setOpen(false); }} />
    </span>
  </Tooltip>;
}

function OverallReading({ evidence, waiting }: { evidence: EvidenceItem[]; waiting: boolean }) {
  const readings = Object.entries(canonicalLabels).map(([reference, label]) => {
    const matches = evidence.filter(item => item.reference === reference && item.label === label);
    const value = matches.length === 1 ? matches[0].score : null;
    const score = typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1 ? value : null;
    return { label, score };
  });
  const available = readings.filter(item => item.score !== null).length;
  const missing = readings.filter(item => item.score === null).map(item => item.label);
  return <SurfaceCard className="research-reading-card" bodyStyle={{ padding: "var(--space-4)" }}>
    <h2 className="research-reading-heading">总体解读</h2>
    {!evidence.length ? <p>{waiting ? "正在等待模型输出。" : "目前没有可用于解读的模型分数。"}</p> : <>
      <p>这份说明来自本地证据。五项里有 {available} 项有分数。
        {missing.length > 0 && `${missing.join("、")}没有可用分数，不能按零分看待。`}
        {readings.some(item => item.score === 0) && "已给出的分数中有数值零。"}</p>
      <p>对同一模型的同一标签，分数越高，表示模型的响应越强。想核对某一项，可点该项的「查看依据」，查看原始分数和来源。</p>
      <p className="research-reading-limit">分数未经校准，不能当作患病概率，也不能用来排除疾病。仅凭这些分数无法作出诊断、判断位置或侧别，也不能比较不同项目的严重程度。</p>
    </>}
  </SurfaceCard>;
}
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
  unsupported_bit_depth: unsupportedImageDepthMessage,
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
  else if (error instanceof Error && error.message === "415") set(unsupportedImageDepthMessage);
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
  recordsQuery,
}: Props & { recordId: string; recordsQuery?: string }) {
  return (
    <RunEntryForRecord
      key={recordId}
      recordId={recordId}
      onIdentityFailure={onIdentityFailure}
      recordsQuery={recordsQuery}
    />
  );
}
function RunEntryForRecord({
  recordId,
  onIdentityFailure,
  recordsQuery,
}: Props & { recordId: string; recordsQuery?: string }) {
  const [id, setId] = useState<string | null>(null),
    [loading, setLoading] = useState(true),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [revision, setRevision] = useState(0);
  const life = useRef<AbortController | null>(null);
  const starting = useRef(false);
  const nav = useNavigate();
  const runPath = (id: string) => recordsQuery === undefined ? `/runs/${id}` : withRecordList(`/runs/${id}`, recordsQuery);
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
        nav(runPath(r.id), { state: { showProgress: true } });
    } catch (e) {
      if (!signal.aborted) {
        if (e instanceof Error && e.message === "401") onIdentityFailure("401");
        else if (e instanceof Error && e.message === "415") setError(unsupportedImageDepthMessage);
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
      {error === unsupportedImageDepthMessage ? <RouteButton to="/">返回工作台换图</RouteButton> : error && (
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
        <RouteButton to={runPath(id)}>查看研究运行</RouteButton>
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
  const guideState = location.state?.researchGuideReturn as ResearchGuideReturn | undefined;
  const guideReturn = memory?.active && guideState?.owner === memory.owner && guideState?.runId === id
    ? guideState : undefined;
  const [runHistoryOpen, setRunHistoryOpen] = useState(location.hash === "#reanalyze");
  const [showProgress, setShowProgress] = useState(
    () => location.state?.showProgress === true,
  );
  const [run, setRun] = useState<Run | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [revision, setRevision] = useState(0),
    [reviewOpen, setReviewOpen] = useState(()=>guideReturn?.reviewOpen ?? location.state?.openReview === true),
    [tab, setTab] = useState<"explanation" | "review" | "followups">(
      guideReturn?.tab === "review" || guideReturn?.tab === "followups" ? guideReturn.tab
        : location.state?.openReview === true ? "review" : "explanation",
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
    [located, setLocated] = useState<CheckLocation | null>(null),
    [machineExpanded, setMachineExpanded] = useState(guideReturn?.machineExpanded ?? false),
    [details, setDetails] = useState<"source" | "evaluation" | "checks" | null>(guideReturn?.evaluationOpen ? "evaluation" : null),
    [activeHelp, setActiveHelp] = useState<string | null>(null),
    [tentative, setTentative] = useState(false),
    [draftStatus, setDraftStatus] = useState("草稿状态核对中"),
    [formalStatus, setFormalStatus] = useState("正式版本状态核对中");
  const life = useRef<AbortController | null>(null);
  const [followupQuote, setFollowupQuote] = useState<QuoteRequest | null>(null);
  const [questionLaunch, setQuestionLaunch] = useState(0);
  const questionReturn = useRef<HTMLElement | null>(null);
  function launchItemQuestion(reference: string, trigger: HTMLElement, context?: OverviewQuestion) {
    questionReturn.current = trigger;
    setOverviewQuestion(context ?? null);
    setFollowupQuote(null);
    setQuestionTarget(reference);
    setQuestionLaunch(value => value + 1);
    setTabsCollapsed(false);
    setTab("followups");
    requestAnimationFrame(() => document.getElementById("followup-question")?.focus());
  }
  const workspace = useRef<HTMLDivElement>(null);
  const restoredGuide = useRef(false);
  const retryKey = useRef<string | null>(id ? savedRetryKey(id) : null);
  const retrying = useRef(false);
  const generation = useRef(0);
  const evidenceNodes = useRef(new Map<string, HTMLDivElement>());
  const explanationNodes = useRef(new Map<string, HTMLDivElement>());
  const activeLocation = useRef(0);
  const pendingSentenceFocus = useRef<string | null>(null);
  const [regionStatus, setRegionStatus] = useState<{ location: CheckLocation; text: string } | null>(null);
  const regionRun = run?.id, regionRecord = run?.record_id;
  const inputSha = run?.evidence?.input_sha256, savedSha = run?.evidence?.saved_sha256;
  useEffect(() => {
    if (!located || !regionRun) return;
    const controller = new AbortController();
    void request<RegionResponse>(`/api/research-runs/${regionRun}/image-regions`, { signal: controller.signal })
      .then(value => {
        if (controller.signal.aborted) return;
        if (value.run_id !== regionRun || value.record_id !== regionRecord) throw Error("scope");
        const catalog = value.catalog;
        if (catalog && (catalog.input_sha256 !== inputSha || catalog.saved_sha256 !== savedSha)) throw Error("source");
        const count = catalog?.boxes.filter(box => box.reference === located.reference).length ?? 0;
        setRegionStatus({ location: located, text: count && catalog
          ? `${catalog.source.kind === "synthetic" ? "合成测试" : "已核实"}区域 ${count} 处 · ${catalog.source.title}`
          : "本项无可用区域依据" });
      }).catch(error => {
        if (controller.signal.aborted) return;
        if (error instanceof Error && error.message === "401") onIdentityFailure("401");
        else setRegionStatus({ location: located, text: "区域资料暂不可读" });
      });
    return () => controller.abort();
  }, [located, regionRun, regionRecord, inputSha, savedSha, onIdentityFailure]);
  const reviewNode = useRef<HTMLDivElement>(null);
  const followupTab = useRef<HTMLButtonElement>(null);
  const recordsTrigger = useRef<HTMLElement>(null);
  const [recordsFromChat, setRecordsFromChat] = useState(false);
  const citationReturn = useRef<{ sample?: HTMLElement; evidence?: HTMLElement }>({});
  useEffect(() => {
    if (!run || !guideReturn || restoredGuide.current) return;
    const frame = requestAnimationFrame(() => {
      const content = workspace.current?.closest(".app-content");
      if (!content) return;
      content.scrollTop = guideReturn.scrollTop;
      restoredGuide.current = true;
    });
    return () => cancelAnimationFrame(frame);
  }, [guideReturn, run]);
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
        if (value.status === "queued" || value.status === "running") {
          setShowProgress(true);
          timer = setTimeout(() => void load(), 1000);
        }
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
  function openEvaluationGuide() {
    if (!memory?.active || !memory.owner || !run) return;
    const state: ResearchGuideReturn = {
      owner: memory.owner, runId: run.id, search: location.search,
      tab, reviewOpen, machineExpanded, evaluationOpen: details === "evaluation",
      scrollTop: workspace.current?.closest(".app-content")?.scrollTop ?? 0,
    };
    const to = `/help#${evaluationAnchor}`;
    const options = { state: { researchGuideReturn: state } };
    if (!memory.guardNavigation({ to, options })) navigate(to, options);
  }
  async function retry() {
    const signal = life.current?.signal;
    if (!signal || signal.aborted || retrying.current) return;
    retrying.current = true;
    generation.current += 1;
    setBusy(true);
    setShowProgress(true);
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
  const explanationStage = run?.stages.find(
    (s) => s.name === "explanation",
  );
  const explanationResult = explanationStage?.result;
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
      ? [...explanation].sort((a, b) => a.reference.localeCompare(b.reference)).map(original => ({
        ...original,
        reviewText: run.result_reading?.items.find(item => item.reference === original.reference)?.text || undefined,
      }))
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
  const checkStage = run?.stages.find((s) => s.name === "check");
  const storedIssues = checkStage?.result?.issues;
  const issues = Array.isArray(storedIssues) ? storedIssues as CheckIssue[] : undefined;
  const gaps = evidenceItems.filter(item => item.score === null);
  const gapIssues = (issues ?? []).filter(issue => ["missing_reference", "missing_text"].includes(issue.code));
  const actions = (issues ?? []).filter(issue => !gapIssues.includes(issue));
  const [tabsCollapsed, setTabsCollapsed] = useState(false);
  const selected = evidenceItems.find(
    (item) => item.reference === selectedEvidence,
  );
  const readingIssues = checkStage?.status === "succeeded" ? issues ?? NO_CHECK_ISSUES : NO_CHECK_ISSUES;
  const focus = Array.isArray(run?.explanation_focus) ? run.explanation_focus : null;
  // Focus membership and order come from the Run contract. This comparison
  // only explains why a member was selected.
  const highestEvidence = evidenceItems.reduce<EvidenceItem | undefined>((highest, item) =>
    typeof item.score === "number" && (highest?.score == null || item.score > highest.score)
      ? item : highest, undefined);
  const showLocalReading = !machineExpanded && focus !== null && explanationResult?.source === "local_rules";
  const displayedSharedOriginal = machineExpanded && focus === null ? sharedOriginal : null;
  const displayedOriginals = machineExpanded ? explanation ?? [] : (focus ?? []).flatMap(reference =>
    explanation?.filter(item => item.reference === reference) ?? [],
  );
  const unexplained = focus?.filter(reference => !explanation?.some(item =>
    item.reference === reference && typeof item.text === "string" && item.text.trim(),
  )) ?? [];
  const draftNotice = tentative ? editingNotice : run && memory?.drafts.get(run.id)?.dirty
    ? "人工草稿未同步" : undefined;
  const failedStage = run?.stages.find(
    (s) => s.status === "failed" || s.status === "interrupted",
  );
  function returnToCitation(kind: "sample" | "evidence", open: boolean) {
    if (open) return;
    const trigger = citationReturn.current[kind];
    delete citationReturn.current[kind];
    if (trigger) requestAnimationFrame(() => trigger.focus());
  }
  const activeRun = run?.status === "queued" || run?.status === "running";
  const failedRun = run?.status === "failed" || run?.status === "interrupted";
  const runOverview = run?.result_overview?.run_id === run?.id ? run?.result_overview : undefined;
  const displayProgress = showProgress || activeRun ||
    (failedRun && location.state?.showProgress !== false && location.state?.openReview !== true);
  useEffect(() => {
    if (!showProgress || location.state?.showProgress === true) return;
    navigate({ pathname: location.pathname, search: location.search, hash: location.hash }, {
      replace: true,
      state: { ...location.state, showProgress: true },
    });
  }, [showProgress, location, navigate]);
  const viewResults = useCallback((review = false) => {
    setShowProgress(false);
    setReviewOpen(review);
    setTab(review ? "review" : "explanation");
    navigate({ pathname: location.pathname, search: location.search, hash: location.hash }, {
      replace: true,
      state: { ...location.state, showProgress: false, openReview: review },
    });
    workspace.current?.closest(".app-content")?.scrollTo?.({ top: 0 });
  }, [location, navigate]);
  useEffect(() => {
    if (showProgress && run?.status === "succeeded") viewResults();
  }, [showProgress, run?.status, viewResults]);
  async function locateExplanation(issue: CheckIssue) {
    const { reference, sentence_target: target } = issue;
    const candidates = explanation?.filter(candidate => candidate.reference === reference);
    const item = candidates?.length === 1 ? candidates[0] : undefined;
    const attempt = ++activeLocation.current;
    const body = typeof item?.text === "string" ? item.text : undefined;
    const result: CheckLocation = { reference, body, reason: checkIssueText[issue.code] ?? issue.code };
    if (!target) {
      result.message = "旧核对回执仅记录了证据项，只能定位到本项。";
    } else {
      try {
        result.sentence = body ? await matchCheckSentence(body, target) : undefined;
      } catch {
        result.message = "暂无法校验核对回执的正文，可继续查看本项依据。";
      }
      if (result.sentence) {
        result.number = target.number;
      } else {
        result.message ??= "核对回执的正文或句序与当前原稿不匹配，无法定位原句。";
      }
    }
    if (attempt !== activeLocation.current) return;
    pendingSentenceFocus.current = reference;
    setLocated(result);
    setDetails(null);
    setMachineExpanded(true);
    setTabsCollapsed(false);
    setTab("explanation");
  }
  return (
    <PageFrame kind="workspace" className="research-reading-page">
      <div className="research-workspace" ref={workspace}>
        <PageHeader
          title={displayProgress ? "研究分析进度" : run?.run_number ? `研究运行结果 · 第 ${run.run_number} 次` : "研究运行结果"}
          leading={
            run && (
              <BackIconButton
                to={recordListPath(location.search) ?? `/records/${run.record_id}`}
                label={recordListPath(location.search) ? "返回影像记录" : "返回上一级"}
              />
            )
          }
          description="仅供研究与学习，不构成诊断。"
          actions={
            run && !displayProgress && (
              <div className="evaluation-actions">
                <Button onClick={() => setDetails("source")}>模型来源</Button>
                <Button aria-label="评价" onClick={() => setDetails("evaluation")}>评价</Button>
                <RevisionShortcuts runId={run.id} onIdentityFailure={onIdentityFailure} onHistory={() => setRunHistoryOpen(true)} />
              </div>
            )
          }
        />
        {run?.stages.some(stage => stage.name === "prepare" && stage.result?.replay_provenance === "v18_verified_snapshot") && (
          <Alert type="info" showIcon title="本次展示 v0.18 已核对的 CV 快照。真实问答请求另行记录。" />
        )}
        {!displayProgress && libraryReturn?.entry && run && reviewOriginals && (
          <LibraryTransfer key={`${memory?.epoch}:${run.id}:${libraryReturn.entry.version}:${libraryReturn.answerTurnId ?? "article"}`}
            target={libraryReturn} onIdentityFailure={onIdentityFailure} onEvidence={setSelectedEvidence} />
        )}
        {error && <Alert type="error" showIcon title={error} />}
        {error && (
          <Button disabled={busy} onClick={() => setRevision((x) => x + 1)}>
            重新查询运行状态
          </Button>
        )}
        {!run && !error && (
          <Typography.Text role="status">加载中…</Typography.Text>
        )}
        {run && (
          <>
            <Drawer title={details === "source" ? "模型来源" : details === "checks" ? "运行核对详情" : "评价证据"}
              className="research-detail-drawer" open={details !== null && !displayProgress}
              onClose={() => setDetails(null)} size="min(480px, 100vw)"
              afterOpenChange={open => {
                const reference = pendingSentenceFocus.current;
                if (open || !reference) return;
                pendingSentenceFocus.current = null;
                requestAnimationFrame(() => {
                  const node = explanationNodes.current.get(reference) ?? document.getElementById("research-location-fallback");
                  node?.focus({ preventScroll: true });
                  (node?.querySelector("mark") ?? node)?.scrollIntoView?.({ block: "center" });
                });
              }}>
              {details === "source" && <>
                <ModelSource run={run} />
                {explanation && <dl className="evaluation-facts">
                  <dt>解释来源</dt><dd>{sourceLabel}</dd>
                  <dt>解释提供方</dt><dd>{String(explanationResult?.provider || "未记录")}</dd>
                  <dt>解释模型</dt><dd>{String(explanationResult?.model || "未记录")}</dd>
                  <dt>提示词版本</dt><dd>{String(explanationResult?.prompt_version || "未记录")}</dd>
                </dl>}
              </>}
              {details === "evaluation" && <>
                <ResearchEvaluation run={run} />
                <div className="evaluation-actions evaluation-drawer-actions">
                  {!displayProgress && <Button onClick={() => setDetails("checks")}>查看工程核对</Button>}
                  {memory?.active && <Button onClick={openEvaluationGuide}>查看模型与评价指南</Button>}
                </div>
              </>}
              {details === "checks" && (
                  <section className="run-checks">
                    <div className="run-checks-header">
                      <strong>工程核对</strong>
                      <StatusTag status={stageTone(checkStage?.status ?? "")}>
                        {checkStage?.status === "succeeded" ? "已检查" : statuses[checkStage?.status ?? ""] || "未检查"}
                      </StatusTag>
                      <span>仅适用于本次运行的机器原稿。正式版本检查另行执行。</span>
                    </div>
                    {draftNotice && <p role="status">{draftNotice}。下方回执仍对应机器原稿。</p>}
                    <h3>证据缺口</h3>
                    {gaps.length || gapIssues.length ? (
                      <ul className="run-check-list">
                        {gaps.map(item => <li key={`score-${item.reference}`}>
                          <span>{item.label} · {item.reference} · 缺少模型分数</span>
                          <Button size="small" onClick={() => setSelectedEvidence(item.reference)}>查看依据</Button>
                        </li>)}
                        {gapIssues.map((issue, index) => <li key={index}>
                          <span>{issue.reference} · {issue.code === "missing_text" ? "缺少解释正文" : "缺少解释引用"}</span>
                          {evidenceItems.some(item => item.reference === issue.reference) &&
                            <Button size="small" onClick={() => setSelectedEvidence(issue.reference)}>查看依据</Button>}
                        </li>)}
                      </ul>
                    ) : <p>本次记录未列出证据缺项。</p>}
                    <h3>核对动作</h3>
                    {checkStage?.status !== "succeeded" ? (
                      <p>{checkStage?.status === "failed" ? "运行级工程核对失败，未产生可用结论。" : "尚未完成工程核对。"}</p>
                    ) : actions.length ? (
                      <ul className="run-check-list">
                        {actions.map((issue, index) => (
                          <li key={`${issue.code}-${index}`}>
                            <div>
                              <StatusTag status="warning">待人工核对</StatusTag>
                              <strong>{canonicalLabels[issue.reference] || issue.reference} · {issue.reference}</strong>
                              <p>{checkIssueText[issue.code] ?? issue.code}
                                {issue.sentence_target ? ` · 第 ${issue.sentence_target.number} 句` : ""}</p>
                            </div>
                            {evidenceItems.some(item => item.reference === issue.reference) && (
                              <Button size="small" onClick={() => void locateExplanation(issue)}>
                                {issue.sentence_target ? "定位句子" : "定位解释"}
                              </Button>
                            )}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p>{issues ? "本次没有待处理的核对动作。" : "核对结果不可用。"}</p>
                    )}
                    <p className="run-check-note">工程核对不能判断医学正确性，原稿的检查结果不适用于人工稿。</p>
                  </section>
              )}
            </Drawer>
            {!displayProgress && <div className="research-status">
              <StatusTag status={stageTone(run.status)}>{statuses[run.status] || run.status}</StatusTag>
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
                  {tentative ? editingNotice : draftStatus}
                  {tab !== "review" && <> · {formalStatus}</>}
                </span>
              )}
            </div>}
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
                          status={stageTone(run.status)}
                        >
                          {run.status === "succeeded" ? "分析完成" : statuses[run.status] || "等待"}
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
                    {run.evidence?.is_synthetic && <p>合成测试替身结果，仅验证流程。</p>}
                    {failedRun && failedStage && (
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
                            {failedStage.error_code === "unsupported_bit_depth" ? "。" : "。可重试未完成阶段。"}
                          </p>
                        </Disclosure>
                      </div>
                    )}
                    {failedRun && (
                        <div className="research-recovery-actions">
                          {failedStage?.error_code !== "unsupported_bit_depth" && <Button
                            onClick={() => void retry()}
                            disabled={busy}
                            loading={busy}
                          >
                            重试未完成阶段
                          </Button>}
                          <RouteButton to="/">返回工作台换图</RouteButton>
                          {checkOnlyFailure && reviewOriginals && <Button onClick={() => viewResults(true)}>打开人工复核</Button>}
                        </div>
                    )}
                  </>
                )}
                {displayProgress && run.status !== "succeeded" && run.evidence && (
                  <Disclosure label="查看已有证据" className="research-progress-evidence">
                    <p className="research-reading-limit">
                      解释 {statuses[explanationStage?.status ?? ""] || "尚未就绪"} · 工程核对 {statuses[checkStage?.status ?? ""] || "尚未就绪"}
                    </p>
                    {Object.entries(canonicalLabels).map(([reference, label]) => {
                      const item = evidenceItems.find(value => value.reference === reference);
                      return <div className="research-progress-item" key={reference} role="group" aria-label={`${label}的证据 ${reference}`}>
                        <span>{label}（{reference}）</span>
                        <strong>{item?.score?.toFixed(4) ?? "缺失"}</strong>
                        {item && <Button type="link" aria-label={`查看 ${reference} 依据`} onClick={event => {
                          citationReturn.current.evidence = event.currentTarget;
                          setSelectedEvidence(reference);
                        }}>查看依据</Button>}
                      </div>;
                    })}
                  </Disclosure>
                )}
                {!displayProgress && (
                  <>
                    <div className="research-evidence-heading">
                      <h2>固定五项结果</h2>
                      <ResultHelp label="如何读分数" iconSize={14} active={activeHelp} setActive={setActiveHelp}>
                        <p>分数默认保留四位。同一模型的同一标签，分数越高表示模型响应越强。</p>
                        <ScoreExplanation />
                      </ResultHelp>
                    </div>
                    {Object.entries(canonicalLabels).map(
                      ([reference, label]) => {
                        const item = evidenceItems.find(
                          (x) => x.reference === reference,
                        );
                        return (
                          <div
                            className={`research-evidence${aboveReadingThreshold(item?.score) ? " is-above-threshold" : ""}${(selectedEvidence ?? libraryReturn?.reference) === reference ? " is-selected" : ""}`}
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
                              {aboveReadingThreshold(item?.score) && <span className="threshold-label">超过解读阈值</span>}
                            </div>
                            <strong className="evidence-score">
                              {item
                                ? item.score === null
                                  ? "缺失"
                                  : findingScoreText(item.score)
                                : run.evidence
                                  ? "缺失"
                                  : failedStage
                                    ? "不可用"
                                    : "等待"}
                            </strong>
                            <div className="evidence-detail-row evidence-learning-row">
                              <div className="evidence-concept">
                                {concepts[reference]}
                                {(item?.score === null || item?.score === 0) && (
                                  <div>{item.score === null ? "模型未提供本项分数。" : "本次模型输出为数值零。"}</div>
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
                                {item && reviewOriginals && <Button type="link"
                                  aria-label={`追问本项 ${reference}`}
                                  onClick={event => launchItemQuestion(reference, event.currentTarget)}>追问本项</Button>}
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
                  </>
                )}
              </section>
            </div>
            {!displayProgress && (
              <div className="research-tab-card">
                <div className="research-tab-toolbar">
                <div
                  className="research-tabs"
                  role="tablist"
                  aria-label="研究工作区"
                >
                  {(
                    [
                      ["explanation", "解释"],
                      ["review", "人工复核"],
                      ["followups", "追问"],
                    ] as const
                  ).map(([key, text]) => (
                    <button
                      key={key}
                      type="button"
                      role="tab"
                      ref={key === "followups" ? followupTab : undefined}
                      aria-selected={tab === key}
                      onClick={() => {
                        if (key !== "review") setRecordsFromChat(false);
                        setTabsCollapsed(false);
                        setTab(key);
                        if (key === "review" && reviewOriginals)
                          setReviewOpen(true);
                      }}
                    >
                      {text}
                    </button>
                  ))}
                </div>
                  <div className="research-tab-tools">
                    {tab === "explanation" && <span className="research-version-label">机器原稿</span>}
                    <Button type="link" aria-controls="research-tab-content" aria-expanded={!tabsCollapsed}
                      onClick={() => setTabsCollapsed(value => !value)}>
                      {tabsCollapsed ? "展开" : "收起"}
                    </Button>
                  </div>
                </div>
                <div className="research-tab-content" id="research-tab-content" data-collapsed={tabsCollapsed || undefined}>
                <div
                  className="research-explanation-panel"
                  hidden={tab !== "explanation"}
                  role="tabpanel"
                  aria-label="解释"
                >
                  <div className="research-explanation-title">
                    <h2>结果解释</h2>
                    <span className="research-version-label">机器原稿</span>
                  </div>
                  <ResultOverviewCard
                    overview={runOverview}
                    reading
                    hideReadingLimitation
                    imageLabel={run.evidence_source?.label}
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
                    onQuestion={reviewOriginals ? (context, trigger) =>
                      launchItemQuestion(context.reference, trigger, context) : undefined}
                  />
                  {!runOverview && <OverallReading evidence={evidenceItems} waiting={activeRun} />}
                  {draftNotice && <p role="status">{draftNotice}。解读仍依据本次模型输出。</p>}
                  <section className="research-reading-basis research-reading-callout" aria-label="依据与限制">
                    <h2 className="research-reading-heading">依据与限制</h2>
                    <p>{run.result_reading?.limitation ?? <>0.5 仅用于选择解读条目。{runOverview && `${runOverview.limitation}低分也不能排除疾病。`}</>}{" "}
                      <Button type="link" onClick={() => setDetails("checks")}>运行核对详情</Button>
                    </p>
                  </section>
                  <section className="research-reading-basis research-reading-topics" aria-label="单项解读">
                    <h2 className="research-reading-heading">单项解读</h2>
                    {focus?.length === 0 && <p>本次五项分数均缺失，无法选出默认解读。可查看本次运行及证据缺口。</p>}
                    {focus === null && <p>本次运行缺少可用于选择单项的证据记录。</p>}
                    {!explanation && <p>逐项解释尚不可用，可查看已记录的证据。</p>}
                    <Button aria-expanded={machineExpanded} type="link" onClick={() => {
                      setMachineExpanded(value => !value);
                      setLocated(null);
                    }}>{machineExpanded ? "收起完整五项解释" : "查看完整五项解释"}</Button>
                  </section>
                  {(machineExpanded || !!focus?.length) && <section className="research-machine-originals"
                    aria-label={showLocalReading ? "本次重点项说明" : "机器原稿与来源"}>
                    <div className="research-original-text">
                      {!showLocalReading && <p>机器文字基于结构化分数，未经人工核实。请结合证据核对原稿中没有依据的部位表述。工程核对通过不代表正文已验证。</p>}
                    {explanation ? (
                      <>
                        {displayedSharedOriginal && <section className="research-shared-original">
                          <h3>五项原稿的共同说明</h3>
                          <p>{displayedSharedOriginal}</p>
                        </section>}
                        {displayedOriginals.map((x, index) => {
                          const candidates = evidenceItems.filter(item => item.reference === x.reference);
                          const evidence = candidates.length === 1 ? candidates[0] : undefined;
                          const label = evidence?.label ?? x.label;
                          const score = evidence ? evidence.score : x.score;
                          const location = located?.reference === x.reference && evidence &&
                            explanation.filter(item => item.reference === x.reference).length === 1 ? located : null;
                          const sentence = location?.body === x.text ? location?.sentence : undefined;
                          const reading = showLocalReading && evidence && canLocate(x) && typeof evidence.score === "number"
                            ? evidence : null;
                          const hasInlineReceipt = readingIssues.some(issue =>
                            issue.reference === x.reference && issue.sentence_target);
                          return (
                          <div
                            className={
                              `research-reading-entry${location && !sentence ? " research-located" : ""}`
                            }
                            key={`${x.reference}-${index}`}
                            tabIndex={-1}
                            data-reading-reference={x.reference}
                            ref={(node) => {
                              if (node)
                                explanationNodes.current.set(x.reference, node);
                              else explanationNodes.current.delete(x.reference);
                            }}
                          >
                            <p className="research-reading-score-row">
                              <strong>
                                {label}（{x.reference}）
                              </strong>
                              <span className={sentence ? undefined : "research-reading-score"}>{sentence ? <span className="research-sentence-text" data-quote-reference={x.reference} data-quote-base="machine">
                                {x.text.slice(0, sentence.start + sentence.raw.length - sentence.raw.trimStart().length)}
                                <mark aria-label={`待核对第 ${location?.number} 句`}>{sentence.raw.trim()}</mark>
                                {sentence.raw.slice(sentence.raw.trimEnd().length)}{x.text.slice(sentence.end)}
                              </span> : typeof score === "number" ? score.toFixed(4) : "缺失"}</span>
                              {canLocate(x) ? (
                                <Button
                                  type="link" size="small"
                                  aria-label={`定位${x.label}的证据（${x.reference}）`}
                                  onClick={event => {
                                    citationReturn.current.evidence = event.currentTarget;
                                    setSelectedEvidence(x.reference);
                                  }}
                                >
                                  查看依据
                                </Button>
                              ) : (
                                <Typography.Text type="secondary">
                                  引用无法定位
                                </Typography.Text>
                              )}
                            </p>
                            {reading && (
                              <p>
                                {run.result_reading?.items.find(item => item.reference === reading.reference)?.text ?? <>
                                {reading.reference === highestEvidence?.reference
                                  ? "本项是本次最高模型响应，因此列入解读。"
                                  : "本项原始分数大于 0.5，因此列入解读。"}
                                {learning ? `${sourceLabelComparison(learning, reading.reference, reading.label)}。`
                                  : "本次影像未提供可对照的样例原标注。"}</>}
                                {learning && <Button type="link" aria-label={`查看${reading.label}原标注（${reading.reference}）`}
                                  onClick={event => {
                                    citationReturn.current.sample = event.currentTarget;
                                    setSampleComparison(reading.reference);
                                  }}>查看原标注</Button>}
                              </p>
                            )}
                            {!location && !displayedSharedOriginal && (!reading || hasInlineReceipt) && typeof x.text === "string" && <RunCheckedText
                              body={x.text} reference={x.reference} issues={readingIssues}
                              evidenceScore={evidence?.score}
                              scoreDifference={evidence && `解释记录 ${x.score ?? "缺失"}，Evidence 原值 ${evidence.score ?? "缺失"}`}
                              labelDifference={evidence && `解释标签 ${x.label}，Evidence 标签 ${evidence.label}`}
                              onEvidence={evidence && (event => {
                                citationReturn.current.evidence = event.currentTarget;
                                setSelectedEvidence(evidence.reference);
                              })}
                            />}
                            {location && !sentence && !displayedSharedOriginal && typeof x.text === "string" && <p data-quote-reference={x.reference} data-quote-base="machine">{x.text}</p>}
                            {location && evidence && (
                              <section className="research-sentence-evidence" aria-label="定位依据">
                                {sentence && <p>{location.reason}</p>}
                                {location.message && <p role="status">{location.message}</p>}
                                {!location.message && !sentence && <p role="status">当前机器原稿已变化，原句定位已失效。</p>}
                                <p>匹配依据：{evidence.reference} · {evidence.score === null ? "缺失" : evidence.score.toFixed(4)}</p>
                                <p>Evidence 原始分数：{evidence.score === null ? "缺失" : String(evidence.score)}</p>
                                <p>{regionStatus && regionStatus.location === location ? regionStatus.text : "正在核对区域资料"} · 本次运行未提供侧别信息</p>
                                <p>运行 {run.id} · 机器原稿 · 证据快照 {run.evidence?.created_at || "时间未提供"} · {run.evidence?.model_version || "模型未提供"}</p>
                                {!canLocate(x) && <Button size="small" onClick={event => {
                                  citationReturn.current.evidence = event.currentTarget;
                                  setSelectedEvidence(evidence.reference);
                                }}>查看现有依据</Button>}
                              </section>
                            )}
                          </div>
                          );
                        })}
                      </>
                    ) : (
                      <Typography.Text type="secondary">
                        解释尚不可用，已完成的证据会保留。
                      </Typography.Text>
                    )}
                    {unexplained.map(reference => (
                      <p key={reference}>{canonicalLabels[reference]}（{reference}）的逐项解释暂不可用。
                        <Button type="link" onClick={event => {
                          citationReturn.current.evidence = event.currentTarget;
                          setSelectedEvidence(reference);
                        }}>查看本项依据</Button>
                      </p>
                    ))}
                    {located && explanation?.filter(x => x.reference === located.reference).length !== 1 && (
                      <p id="research-location-fallback" role="status" tabIndex={-1}>当前解释无法匹配该核对项。
                        {evidenceItems.some(item => item.reference === located.reference) &&
                          <Button size="small" onClick={event => {
                            citationReturn.current.evidence = event.currentTarget;
                            setSelectedEvidence(located.reference);
                          }}>查看现有依据</Button>}
                      </p>
                    )}
                    </div>
                  </section>}
                  {run.evidence && (
                    <TrialExplanations
                      runId={run.id}
                      evidence={run.evidence.items}
                      onEvidence={setSelectedEvidence}
                      onIdentityFailure={onIdentityFailure}
                    />
                  )}
                  {run.evidence && machineExpanded && (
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
                        readingDigest={run.reading_digest}
                        commonOriginalLimitation={run.result_reading?.common_original_limitation}
                        openResearchRecords={recordsFromChat}
                        onSkipReview={() => {
                          setRecordsFromChat(false);
                          setTab("followups");
                          requestAnimationFrame(() => followupTab.current?.focus());
                        }}
                        onReturnToConversation={recordsFromChat ? () => {
                          setRecordsFromChat(false);
                          setTab("followups");
                          requestAnimationFrame(() => recordsTrigger.current?.focus());
                        } : undefined}
                        onLocate={(reference) => setSelectedEvidence(reference)}
                        onIdentityFailure={onIdentityFailure}
                        onRefreshOriginal={() => setRevision((x) => x + 1)}
                        onDraftStatusChange={setDraftStatus}
                        onFormalStatusChange={setFormalStatus}
                        onTentativeChange={setTentative}
                        onRequestAttention={() => {
                          setReviewOpen(true);
                          setTabsCollapsed(false);
                          setTab("review");
                        }}
                      />
                    </div>
                  )}
                </div>
                <div role="tabpanel" aria-label="追问" hidden={tab !== "followups"}>
                  {questionReturn.current && <Button type="link" onClick={() => {
                    setTab("explanation");
                    requestAnimationFrame(() => questionReturn.current?.focus());
                  }}>{overviewQuestion ? "返回本次结果说明" : "返回本项结果"}</Button>}
                  <Followups
                    key={`${run.id}:${memory?.owner ?? "anonymous"}`}
                    runId={run.id}
                    recordId={run.record_id}
                    isE3PilotSample={learning?.sample_id === "sample-2"}
                    incomingQuote={followupQuote}
                    onQuoteReceived={() => setFollowupQuote(null)}
                    ready={!!reviewOriginals}
                    onOpenReviewRecords={memory ? (trigger) => {
                      recordsTrigger.current = trigger;
                      setRecordsFromChat(true);
                      setReviewOpen(true);
                      setTabsCollapsed(false);
                      setTab("review");
                    } : undefined}
                    onEvidence={setSelectedEvidence}
                    onIdentityFailure={onIdentityFailure}
                    conversationOpen={tab === "followups"}
                    editingNotice={draftNotice}
                    questionTarget={questionTarget}
                    questionLaunch={questionLaunch}
                    overviewQuestion={overviewQuestion}
                    clearOverviewQuestion={() => {
                      setOverviewQuestion(null);
                      questionReturn.current = null;
                    }}
                    draftStatus={draftStatus}
                    formalStatus={formalStatus}
                  />
                </div>
                </div>
              </div>
            )}
            {!displayProgress && <Drawer
              title="运行历史"
              className="research-detail-drawer"
              open={runHistoryOpen}
              onClose={() => setRunHistoryOpen(false)}
              size="min(560px, 100vw)"
            >
              <RunGroups key={`${run.id}:${memory?.owner}`} selectedRun={run.id} selectedStatus={run.status}
                recordId={run.record_id} onIdentityFailure={onIdentityFailure} embedded />
            </Drawer>}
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
                <SampleLearningDetails sample={learning} showLearning={false} />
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
                  <section className="evidence-interpretation" aria-label={`${selected.label}的本项解读`}>
                    <h3 className="detail-section-title">{selected.label} · 本项解读</h3>
                    <p>{concepts[selected.reference]}</p>
                    {selected.score === null ? <p>本次运行没有给出{selected.label}的分数。</p> : <>
                      <p>模型对「{selected.label}」这一特征的响应为 <strong>{findingScoreText(selected.score)}</strong>。
                        {aboveReadingThreshold(selected.score)
                          ? "超过 0.5，按本项目的规则列为重点解读项。"
                          : focus?.includes(selected.reference) && selected.reference === highestEvidence?.reference
                            ? "本次五项中分数最高，按规则列入解读。"
                            : "本项分数未超过 0.5 的解读阈值。"}
                      </p>
                      <p>{readingPointers[selected.reference]}</p>
                    </>}
                    {learning && <p>样例原标注：{sourceLabelComparison(learning, selected.reference, selected.label)}。</p>}
                  </section>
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
            {!displayProgress && <QuoteSelection root={workspace} runId={run.id} onQuote={quote => {
              questionReturn.current = null;
              setFollowupQuote(quote);
              setTabsCollapsed(false);
              setTab("followups");
              requestAnimationFrame(() => document.getElementById("followup-question")?.focus());
            }} />}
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
