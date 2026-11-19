import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type PointerEvent,
} from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
import { useDraftMemory } from "./DraftMemory";
import { analysisLabels, applyFilters, readFilters, reviewLabels, sortLabels, sourceLabels, type FilterKey } from "./recordQuery";
import { RecordOrganization } from "./RecordOrganization";
import { useIsMobileViewport } from "./ui-contract/components/useIsMobileViewport";
import { Checkbox, Modal, Tooltip } from "antd";
import { Eye, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { BackIconButton } from "./BackIconButton";
import { RouteButton } from "./RouteButton";
import { request } from "./identity";
import { RunGroups } from "./RunGroups";
import { RunEntry, startResearchRun } from "./Research";
import { canonicalLabels } from "./Review";
import { SampleLearningDetails, type SampleLearning } from "./SampleLearning";
import {
  Alert,
  Button,
  Disclosure,
  EmptyState,
  PageFrame,
  PageHeader,
  StatusTag,
  SurfaceCard,
  Table,
  Toolbar,
  Typography,
  UploadZone,
} from "./ui-contract/components";

type Sample = {
  id: string;
  label: string;
  available: boolean;
  view_evidence?: string | null;
  sha256?: string | null;
  input_sha256?: string | null;
  processing?: string | null;
  sample_learning?: SampleLearning;
};
type Details = {
  sample_learning?: SampleLearning;
  source_label: string;
  source_kind: string;
  view_evidence: string;
  width: number;
  height: number;
  status?: string;
  run_number?:number|null;
  latest_revision?:{number:number}|null;
  display_name?: string;
  archived?: boolean;
  metadata_version?: number;
  created_at?: string;
  updated_at?: string;
  research_settings?: {
    cv_configured: boolean;
    cv_status?: "missing" | "invalid" | "candidate";
    cv_model_version?: string | null;
    cv_preprocessing_version?: string | null;
    explanation_source: string | null;
    explanation_provider: string | null;
    explanation_model: string | null;
  };
  input_sha256: string;
  saved_sha256: string;
};
type Listing = {
  items: {
    id: string;
    source_label: string;
    display_name: string;
    archived: boolean;
    metadata_version: number;
    source_kind: string;
    run_status: string | null;
    latest_revision: { id: string; number: number; saved_at: string } | null;
    updated_at: string;
    created_at: string;
    review_status: keyof typeof reviewLabels;
  }[];
  next_cursor: string | null;
  matched_count: number;
  counts: {active:number; archived:number};
};
type Props = { onIdentityFailure: (reason: "401" | "503") => void };
function failure(
  error: unknown,
  onIdentityFailure: Props["onIdentityFailure"],
  setError: (value: string) => void,
) {
  if (error instanceof Error && error.message === "401")
    onIdentityFailure("401");
  else
    setError(
      error instanceof Error && !/^\d+$/.test(error.message)
        ? error.message
        : "操作未完成，请重试。",
    );
}
async function stage(form: FormData, signal: AbortSignal) {
  const response = await fetch("/api/image-inputs", {
    method: "POST",
    body: form,
    signal,
    credentials: "same-origin",
    cache: "no-store",
  });
  if (!response.ok) {
    if (response.status === 401) throw new Error(String(response.status));
    const data: unknown = await response.json().catch(() => null);
    throw new Error(
      typeof data === "object" &&
        data !== null &&
        "detail" in data &&
        typeof data.detail === "string"
        ? data.detail
        : "输入无效",
    );
  }
  return (await response.json()) as { id: string };
}
export function Workspace({ onIdentityFailure }: Props) {
  const [samples, setSamples] = useState<Sample[]>([]),
    [selectedSample, setSelectedSample] = useState<string | null>(null),
    [fileError, setFileError] = useState(""),
    [sampleError, setSampleError] = useState(""),
    [pending, setPending] = useState<"file" | "sample" | null>(null),
    [loading, setLoading] = useState(true),
    [sampleDialog, setSampleDialog] = useState<{
      sample: Sample;
      kind: "source" | "zoom";
    } | null>(null);
  const lifetime = useRef<AbortController | null>(null);
  const pickerRef = useRef<HTMLButtonElement>(null);
  const restoreFileFocus = useRef(false);
  const nav = useNavigate();
  const [params] = useSearchParams();
  const guidedSample = params.get("sample");
  useEffect(() => {
    if (!samples.some((sample) => sample.id === guidedSample && sample.available)) return;
    const button = document.getElementById(`workspace-${guidedSample}`);
    button?.focus({ preventScroll: true });
    button?.scrollIntoView?.({ block: "center" });
  }, [guidedSample, samples]);
  useEffect(() => {
    if (pending || !fileError || !restoreFileFocus.current) return;
    restoreFileFocus.current = false;
    if (document.hasFocus() && document.activeElement === document.body)
      pickerRef.current?.focus();
  }, [fileError, pending]);
  useEffect(() => {
    const c = new AbortController();
    lifetime.current = c;
    request<Sample[]>("/api/samples", { signal: c.signal })
      .then((v) => {
        if (
          !Array.isArray(v) ||
          !v.every(
            (s) =>
              typeof s.id === "string" &&
              typeof s.label === "string" &&
              typeof s.available === "boolean",
          )
        )
          throw new Error("样例列表响应无效");
        if (!c.signal.aborted) setSamples(v);
      })
      .catch((e) => {
        if (!c.signal.aborted) failure(e, onIdentityFailure, setSampleError);
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => {
      c.abort();
      lifetime.current = null;
    };
  }, [onIdentityFailure]);
  async function choose(sample?: string, file?: File) {
    const signal = lifetime.current?.signal;
    if (!signal || signal.aborted || pending) return;
    const setError = sample ? setSampleError : setFileError;
    const restoreFocus = !sample;
    setError("");
    const form = new FormData();
    if (sample) form.append("sample_id", sample);
    else if (file) form.append("file", file);
    else {
      setError("请先选择一张图片。");
      return;
    }
    setPending(sample ? "sample" : "file");
    try {
      const item = await stage(form, signal);
      if (!signal.aborted) nav(`/confirm/${item.id}`);
    } catch (e) {
      if (!signal.aborted) {
        if (restoreFocus && !(e instanceof Error && e.message === "401"))
          restoreFileFocus.current = true;
        failure(e, onIdentityFailure, setError);
      }
    } finally {
      if (!signal.aborted) setPending(null);
    }
  }
  return (
    <PageFrame kind="workspace" className="image-workspace">
      <PageHeader
        title="影像工作台"
        description="选择一张胸部正位图片，预览并确认后创建记录。选择图片不会运行模型。"
        actions={
          <>
            <RouteButton to="/help">样例使用指南</RouteButton>
            <RouteButton to="/records" type="default">查看全部记录</RouteButton>
          </>
        }
      />
      <SurfaceCard
        title="上传自己的图片"
        description="PNG / JPEG · 单张 · 最大 10 MiB"
        bodyStyle={{ paddingBlockStart: "calc(var(--space-5) - 15px)", display: "grid", gap: "var(--space-4)" }}
      >
        <UploadZone
          label="选择影像文件"
          pickerRef={pickerRef}
          pickerOnly
          accept="image/png,image/jpeg"
          hint="点击选择png/jpg，或把图片拖到这里"
          pendingHint="正在准备图片预览…"
          pending={pending === "file"}
          disabled={pending === "sample"}
          onFile={(selected) => {
            void choose(undefined, selected);
          }}
        />
        {fileError && <Alert type="error" showIcon title={fileError} />}
      </SurfaceCard>
      <SurfaceCard
        title="或者选择一张示例"
        bodyStyle={{ paddingBlockStart: "calc(var(--space-5) - 15px)" }}
        description={
          <>
            各样例的实际来源请查看卡片。以下为 NIH 数据集参考资料：{" "}
            <Typography.Link
              href="https://nihcc.app.box.com/v/ChestXray-NIHCC"
              target="_blank"
              rel="noreferrer"
            >
              NIH 下载入口
            </Typography.Link>
            {" · "}
            <Typography.Link
              href="https://arxiv.org/abs/1705.02315"
              target="_blank"
              rel="noreferrer"
            >
              Wang 等，CVPR 2017
            </Typography.Link>
            。仅供研究参考。
          </>
        }
      >
        {sampleError && <Alert type="error" showIcon title={sampleError} />}
        {pending === "sample" && (
          <Typography.Text type="secondary" role="status">
            正在准备样例预览…
          </Typography.Text>
        )}
        {loading ? (
          <Typography.Text type="secondary" role="status">
            加载中…
          </Typography.Text>
        ) : samples.length ? (
          <div className="sample-grid">
            {samples.map((sample) => (
              <div key={sample.id} className="sample-card-wrap">
              <SurfaceCard className={`sample-card${selectedSample === sample.id ? " is-selected" : ""}`}
                style={selectedSample === sample.id ? { background: "var(--color-primary-soft)" } : undefined}
                bodyStyle={{ padding: "var(--space-4)" }}>
                <button id={`workspace-${sample.id}`} type="button" className="sample-select" disabled={!sample.available || !!pending}
                  aria-label={`选择${sample.label}`} aria-pressed={selectedSample === sample.id}
                  onClick={() => { setSelectedSample(sample.id); void choose(sample.id); }} />
                {sample.available && (
                  <img
                    className="sample-thumbnail"
                    src={`/api/samples/${sample.id}/image`}
                    alt={`${sample.label} 缩略图`}
                  />
                )}
                <Typography.Text strong>{sample.label}</Typography.Text>
                <StatusTag status={sample.available ? "info" : "neutral"}>
                  {sample.available ? "可用于本地研究" : "暂不可用"}
                </StatusTag>
                <div className="sample-actions">
                  <Tooltip title="查看来源"><Button type="text" icon={<Eye size={18} />}
                    disabled={!sample.available}
                    aria-label={`查看${sample.label}来源`}
                    onClick={() => setSampleDialog({ sample, kind: "source" })}
                  /></Tooltip>
                  <Tooltip title="预览"><Button type="text" icon={<ZoomIn size={18} />}
                    disabled={!sample.available}
                    aria-label={`放大${sample.label}`}
                    onClick={() => setSampleDialog({ sample, kind: "zoom" })}
                  /></Tooltip>
                </div>
              </SurfaceCard>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState title="暂无可显示的样例" />
        )}
      </SurfaceCard>
      <Modal
        title={
          sampleDialog
            ? sampleDialog.kind === "source" ? "来源" : `${sampleDialog.sample.label} · 只读预览`
            : "样例"
        }
        open={sampleDialog !== null}
        onCancel={() => setSampleDialog(null)}
        footer={<Button type="primary" onClick={() => setSampleDialog(null)}>确定</Button>}
        destroyOnHidden
      >
        {sampleDialog?.kind === "source" && (
          <div className="detail-facts">
            {[["来源", sampleDialog.sample.label], ["视位证据", sampleDialog.sample.view_evidence], ["处理", sampleDialog.sample.processing], ["原始摘要", sampleDialog.sample.input_sha256], ["样例摘要", sampleDialog.sample.sha256]].map(([label, value]) => <div className="detail-fact" key={label}><span>{label}</span><span>{value || "未记录"}</span></div>)}
            {sampleDialog.sample.sample_learning && (
              <SampleLearningDetails sample={sampleDialog.sample.sample_learning} />
            )}
          </div>
        )}
        {sampleDialog?.kind === "zoom" && (
          <SamplePreview
            key={sampleDialog.sample.id}
            sample={sampleDialog.sample}
          />
        )}
      </Modal>
      <Alert
        type="warning"
        showIcon
        title="仅供研究与学习，不构成诊断。输入在本地处理，不调用模型。"
      />
      <RecentStudies onIdentityFailure={onIdentityFailure} />
    </PageFrame>
  );
}
function SamplePreview({ sample }: { sample: Sample }) {
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  return (
    <>
      {failed && (
        <Alert type="error" showIcon title="样例预览不可用，请重试或关闭。" />
      )}
      <img
        className="sample-zoom-image"
        src={`/api/samples/${sample.id}/image?attempt=${attempt}`}
        alt={`${sample.label}只读预览`}
        onLoad={() => setFailed(false)}
        onError={() => setFailed(true)}
      />
      {failed && (
        <Button
          onClick={() => {
            setFailed(false);
            setAttempt((value) => value + 1);
          }}
        >
          重试样例预览
        </Button>
      )}
    </>
  );
}
export function Viewer({
  src,
  onReady,
}: {
  src: string;
  onReady?: (ready: boolean) => void;
}) {
  const [scale, setScale] = useState(1),
    [offset, setOffset] = useState({ x: 0, y: 0 }),
    [imageError, setImageError] = useState(false),
    [attempt, setAttempt] = useState(0);
  const drag = useRef<{ x: number; y: number; ox: number; oy: number } | null>(
    null,
  );
  const windowRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = windowRef.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    let previous: { width: number; height: number } | null = null;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (
        previous &&
        (previous.width !== width || previous.height !== height)
      ) {
        setScale(1);
        setOffset({ x: 0, y: 0 });
        drag.current = null;
      }
      previous = { width, height };
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  function down(e: PointerEvent<HTMLDivElement>) {
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current = { x: e.clientX, y: e.clientY, ox: offset.x, oy: offset.y };
  }
  function move(e: PointerEvent<HTMLDivElement>) {
    if (drag.current)
      setOffset({
        x: drag.current.ox + e.clientX - drag.current.x,
        y: drag.current.oy + e.clientY - drag.current.y,
      });
  }
  function reset() {
    setScale(1);
    setOffset({ x: 0, y: 0 });
  }
  return (
    <div className="viewer-box">
      <Toolbar className="viewer-actions">
        <Tooltip title="放大"><Button
          htmlType="button"
          type="text"
          aria-label="放大"
          icon={<ZoomIn size={12} />}
          onClick={() => setScale((s) => Math.min(4, s + 0.25))}
        /></Tooltip>
        <Tooltip title="缩小"><Button
          htmlType="button"
          type="text"
          aria-label="缩小"
          icon={<ZoomOut size={12} />}
          onClick={() => setScale((s) => Math.max(0.5, s - 0.25))}
        /></Tooltip>
        <Tooltip title="适应 / 复位"><Button type="text" htmlType="button" aria-label="适应 / 复位" icon={<RotateCcw size={12} />} onClick={reset} /></Tooltip>
        <span>{Math.round(scale * 100)}%</span>
      </Toolbar>
      <div
        className="image-window"
        ref={windowRef}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={() => {
          drag.current = null;
        }}
        onPointerCancel={() => {
          drag.current = null;
        }}
      >
        <img
          src={`${src}?attempt=${attempt}`}
          onLoad={() => {
            setImageError(false);
            onReady?.(true);
          }}
          onError={() => {
            setImageError(true);
            onReady?.(false);
          }}
          alt="已选择的影像预览"
          draggable={false}
          style={{
            transform: `translate(${offset.x}px, ${offset.y}px) scale(${scale})`,
          }}
        />
      </div>
      {imageError && (
        <Alert
          type="error"
          showIcon
          title="图片加载失败，请重试或重新选择。"
          action={
            <Button
              htmlType="button"
              onClick={() => {
                setImageError(false);
                onReady?.(false);
                setAttempt((n) => n + 1);
              }}
            >
              重试图片
            </Button>
          }
        />
      )}
      <small>拖动平移，使用按钮缩放或复位。</small>
    </div>
  );
}
export function Confirm(props: Props) {
  const { id } = useParams();
  return <ConfirmForId key={id} id={id} {...props} />;
}
function ConfirmForId({
  id,
  onIdentityFailure,
}: Props & { id: string | undefined }) {
  const [details, setDetails] = useState<Details | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [discarding, setDiscarding] = useState(false),
    [accepted, setAccepted] = useState(false),
    [previewReady, setPreviewReady] = useState(false);
  const life = useRef<AbortController | null>(null);
  const submitting = useRef(false);
  const nav = useNavigate();
  async function discard() {
    const signal = life.current?.signal;
    if (!signal || signal.aborted || submitting.current) return false;
    submitting.current = true;
    setDiscarding(true);
    setError("");
    try {
      await request(`/api/image-inputs/${id}`, { method: "DELETE", signal });
      return !signal.aborted;
    } catch (e) {
      if (signal.aborted) return false;
      if (e instanceof Error && ["404", "409"].includes(e.message)) return true;
      failure(e, onIdentityFailure, () => setError("无法释放暂存图片，请重试更换图片。"));
      return false;
    } finally {
      submitting.current = false;
      if (!signal.aborted) setDiscarding(false);
    }
  }
  useEffect(() => {
    const c = new AbortController();
    life.current = c;
    request<Details>(`/api/image-inputs/${id}`, { signal: c.signal })
      .then((v) => {
        if (!c.signal.aborted) setDetails(v);
      })
      .catch((e) => {
        if (!c.signal.aborted) {
          if (e instanceof Error && e.message === "404")
            setError("输入不存在或已过期，请重新选择。 ");
          else failure(e, onIdentityFailure, setError);
        }
      });
    return () => {
      c.abort();
      life.current = null;
    };
  }, [id, onIdentityFailure]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const signal = life.current?.signal;
    if (!signal || signal.aborted || !accepted || !previewReady || submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    let confirmed = false;
    try {
      const result = await request<{ id: string }>(
        `/api/image-inputs/${id}/confirm`,
        { method: "POST", signal, body: JSON.stringify({ confirmed: true }) },
      );
      if (signal.aborted) return;
      confirmed = true;
      const run = await startResearchRun(result.id, signal);
      if (!signal.aborted) nav(`/runs/${run.id}`, { state: { showProgress: true }, replace: true });
    } catch (e) {
      if (!signal.aborted) {
        if (confirmed && !(e instanceof Error && e.message === "401"))
          setError("影像记录已创建，但未能取得运行结果。可再次点击“开始分析”以继续同一条记录。");
        else if (e instanceof Error && e.message === "404")
          setError("输入不存在或已过期，请重新选择。");
        else failure(e, onIdentityFailure, setError);
      }
    } finally {
      submitting.current = false;
      if (!signal.aborted) setBusy(false);
    }
  }
  return (
    <PageFrame kind="workspace">
      <PageHeader
        title="确认研究影像"
        leading={<BackIconButton to="/" label="重新选择" disabled={busy || discarding} beforeNavigate={discard} />}
      />
      {details ? (
        <div className="confirm-layout">
          <Viewer
            src={`/api/image-inputs/${id}/image`}
            onReady={setPreviewReady}
          />
          <SurfaceCard bodyStyle={{ paddingBlock: "10px 15px" }}>
            <div className="detail-facts">
              <h3 className="detail-section-title">基本信息</h3>
              <div className="detail-fact"><span>来源</span><span>{details.source_label}</span></div>
              <div className="detail-fact"><span>尺寸</span><span>{details.width} × {details.height}</span></div>
              <div className="detail-fact"><span>视位证据</span><span>{details.view_evidence}</span></div>
              <div className="detail-fact"><span>来源类型</span><span>{details.source_kind === "sample" ? "研究样例" : "本人上传"}</span></div>
              <div className="detail-fact"><span>输入要求</span><span>单张 PNG / JPEG 正位胸片；视位需人工确认。</span></div>
              <div className="detail-fact"><span>记录与运行</span><span>开始分析时创建记录，并记录创建与更新时间。</span></div>
              {details.sample_learning && (
                <>
                  <h3 className="detail-section-title">本例学习问题</h3>
                  <p>{details.sample_learning.question}</p>
                  <Disclosure label="查看样例来源与原标注">
                    <SampleLearningDetails sample={details.sample_learning} />
                  </Disclosure>
                </>
              )}
              <h3 className="detail-section-title">本次分析范围</h3>
              <div className="scope-tags">
                {Object.values(canonicalLabels).map(label => <StatusTag key={label} status="info">{label}</StatusTag>)}
              </div>
              <div className="gray-6-text">固定五项，不增减、不新增病种。</div>
              <h3 className="detail-section-title">拟用模型</h3>
              <div className="detail-fact"><span>本地研究模型</span><span>
                {details.research_settings?.cv_status === "candidate" &&
                details.research_settings.cv_model_version &&
                details.research_settings.cv_preprocessing_version
                  ? `计划使用 ${details.research_settings.cv_model_version}；预处理 ${details.research_settings.cv_preprocessing_version}。配置可识别，权重尚未验证，实际运行结果以运行记录为准。`
                  : details.research_settings?.cv_status === "invalid"
                    ? "模型配置无效，无法确认计划版本。"
                    : details.research_settings?.cv_status === "missing"
                      ? "模型配置缺失，无法确认计划版本。"
                      : "配置信息不足，无法确认计划版本。"}
                </span>
              </div>
              <div>请仅使用获准在本机研究的影像。应用解码后移除原文件元数据，另存 PNG，并在本机进行图像分析。</div>
              <Disclosure label="查看数据去向">
                <p>
                  选择图片只在本机暂存。点击“开始分析”将创建本人记录并启动研究运行。
                </p>
                <p>
                  默认使用本机规则解释。若有单独授权，外部解释请求的结构化证据字段为
                  reference、label、score，并附固定系统提示；不发送影像像素或记录编号。外发须另行授权。
                </p>
                <p>
                  解释服务：
                  {details.research_settings?.explanation_source === "external"
                    ? `已配置 ${details.research_settings.explanation_provider || "提供方未记录"} / ${details.research_settings.explanation_model || "模型未记录"}，并不表示已授权外发`
                    : details.research_settings?.explanation_source ===
                        "test_transport"
                      ? "测试传输（未外发）"
                      : details.research_settings
                        ? "未配置外部解释服务"
                        : "配置信息未提供"}
                  。
                </p>
              </Disclosure>
            </div>
            <form onSubmit={submit}>
              <Checkbox
                className="check"
                checked={accepted}
                onChange={(e) => setAccepted(e.target.checked)}
              >
                我确认这是用于研究的正位胸片
              </Checkbox>
              <div className="confirm-actions">
                <Button type="primary" htmlType="submit" loading={busy} disabled={!accepted || !previewReady || busy || discarding}>
                  {busy ? "正在启动…" : "开始分析"}
                </Button>
                <Button htmlType="button" disabled={busy || discarding} loading={discarding}
                  onClick={async () => { if (await discard()) nav("/"); }}>更换图片</Button>
              </div>
            </form>
          </SurfaceCard>
        </div>
      ) : (
        !error && (
          <Typography.Text type="secondary" role="status">
            加载中…
          </Typography.Text>
        )
      )}
      {error && <Alert type="error" showIcon title={error} />}
    </PageFrame>
  );
}
type RecentItem = {id:string; display_name:string; source_label:string; run_id:string; status:string; updated_at:string};
const runLabel = (status: string | null | undefined) => ({queued:"等待",running:"处理中",succeeded:"已完成",failed:"失败",interrupted:"中断"} as Record<string,string>)[status || ""] || "未运行";
function RecentStudies({onIdentityFailure}:Props) {
  const memory=useDraftMemory();
  const [items,setItems]=useState<RecentItem[] | null>(null), [error,setError]=useState(false), [retry,setRetry]=useState(0);
  useEffect(()=>{
    if (memory && (!memory.active || !memory.owner)) return;
    const c=new AbortController(), untrack=memory?.track(c); setItems(null); setError(false);
    request<{items:RecentItem[]}>("/api/image-records-recent",{signal:c.signal}).then(v=>{if(!Array.isArray(v.items)) throw Error("invalid recent response"); if(!c.signal.aborted) setItems(v.items);}).catch(e=>{if(!c.signal.aborted){if(e instanceof Error && e.message==="401") onIdentityFailure("401"); else setError(true);}});
    return ()=>{c.abort();untrack?.();};
  },[memory?.active,memory?.owner,memory?.epoch,memory?.track,onIdentityFailure,retry]);
  return (
    <SurfaceCard className="recent-studies" title="最近研究" description="最多五条未归档的本人研究。继续查看不会重新运行。">
      {error ? (
        <>
          <Alert type="warning" showIcon title="最近研究读取失败。" />
          <Button onClick={() => setRetry(x => x + 1)}>重试最近研究</Button>
        </>
      ) : !items ? (
        <p role="status">正在读取最近研究…</p>
      ) : (
        <Table<RecentItem>
          rowKey="id"
          size="small"
          pagination={false}
          scroll={{ x: 640 }}
          locale={{ emptyText: "暂无可继续的研究。" }}
          dataSource={items}
          columns={[
            { title: "影像名称", dataIndex: "display_name" },
            { title: "来源", dataIndex: "source_label" },
            { title: "分析状态", render: (_, item) => runLabel(item.status) },
            { title: "最近活动", render: (_, item) => new Date(item.updated_at).toLocaleString() },
            { title: "操作", width: 88, ellipsis: false, render: (_, item) => <RouteButton type="text" to={`/runs/${item.run_id}`}>继续</RouteButton> },
          ]}
        />
      )}
    </SurfaceCard>
  );
}
export function Records(props: Props) {
  const [params, setParams] = useSearchParams();
  const memory = useDraftMemory();
  return <RecordsMode key={memory?.owner ?? ""} {...props} params={params} setParams={setParams} />;
}

function RecordsMode({onIdentityFailure, params, setParams}: Props & {
  params: URLSearchParams; setParams: (params: URLSearchParams) => void;
}) {
  const memory = useDraftMemory();
  const narrow = useIsMobileViewport(768);
  const query = params.toString();
  const mode = params.get("mode") === "archived" ? "archived" : "active";
  const applied = readFilters(params);
  const draftKey = JSON.stringify(applied);
  const [editing, setEditing] = useState({key:draftKey, filters:applied});
  const draft = editing.key === draftKey ? editing.filters : applied;
  const [formError,setFormError] = useState("");
  const [page,setPage] = useState({query,cursors:[""]});
  const cursors = page.query === query ? page.cursors : [""];
  const cursor = cursors[cursors.length-1];
  const [revision,setRevision] = useState(0);
  const [result,setResult] = useState<{key:string; data?:Listing; error?:string}>({key:""});
  const pageKey = JSON.stringify([query,cursor,revision]);
  const visible = result.key === pageKey ? result.data : undefined;
  const error = result.key === pageKey ? result.error : undefined;
  useEffect(()=>{
    if (memory && (!memory.active || !memory.owner)) return;
    const controller = new AbortController();
    const untrack = memory?.track(controller);
    const requestParams = new URLSearchParams(query);
    // Forward invalid URL parameters to the API so it can reject them explicitly.
    requestParams.append("cursor",cursor);
    request<Listing>(`/api/image-records?${requestParams}`,{signal:controller.signal}).then(data=>{
      if (!controller.signal.aborted) setResult({key:pageKey,data});
    }).catch((reason:unknown)=>{
      if (controller.signal.aborted) return;
      if (reason instanceof Error && reason.message === "409") {
        setResult({key:pageKey,error:"记录已变化，请返回第一页。"});
      } else if (reason instanceof Error && ["400","422"].includes(reason.message)) {
        setResult({key:pageKey,error:cursor ? "分页已失效，请返回第一页。" : "筛选、排序或列表条件无效，请修正或清空。"});
      } else {
        failure(reason,onIdentityFailure,message=>setResult({key:pageKey,error:message}));
      }
    });
    return ()=>{controller.abort();untrack?.();};
  },[query,cursor,pageKey,onIdentityFailure,memory?.active,memory?.owner,memory?.epoch,memory?.track]);
  const changed = () => {setPage({query,cursors:[""]});setRevision(n=>n+1);};
  const navigate = (next: URLSearchParams) => {
    setPage({query:next.toString(),cursors:[""]});
    setRevision(n=>n+1);
    setParams(next);
  };
  const changeOption = (key: "mode" | "sort", value:string) => {
    if (params.get(key) === value) return;
    const next = new URLSearchParams(params);
    next.set(key,value);
    navigate(next);
  };
  function apply(clear = false) {
    try {
      navigate(applyFilters(params, clear ? undefined : draft));
      setEditing({key:"",filters:applied});
      setFormError("");
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "日期条件无效。");
    }
  }
  function edit(key:FilterKey,value:string) {
    setEditing({key:draftKey,filters:{...draft,[key]:value}});
    setFormError("");
  }
  const filters = [
    ["analysis","分析状态",analysisLabels],
    ["review","复核状态",reviewLabels],
    ["source","来源",sourceLabels],
  ] as const;
  const summary = filters.flatMap(([key,label,labels])=>{
    const value = applied[key];
    return value ? [`${label}：${(labels as Record<string,string>)[value] ?? value}`] : [];
  });
  if (applied.start || applied.end) summary.push(`创建日期：${applied.start || "不限"} 至 ${applied.end || "不限"}（${params.get("zone") || "时区无效"}）`);
  const helper = {display:"flex",flexWrap:"wrap",gap:"var(--space-2)",alignItems:"center"} as const;
  const sort = params.get("sort") ?? "created_desc";
  return <PageFrame kind="management"><PageHeader title="我的影像记录" />
    <div style={helper}><Button type={mode==="active"?"primary":"default"} onClick={()=>changeOption("mode","active")}>未归档（{visible?.counts?.active ?? "—"}）</Button><Button type={mode==="archived"?"primary":"default"} onClick={()=>changeOption("mode","archived")}>已归档（{visible?.counts?.archived ?? "—"}）</Button></div>
    <SurfaceCard>
      <form onSubmit={e=>{e.preventDefault();apply();}}>
        <div style={helper}>
          {filters.map(([key,label,labels])=><label key={key}>{label} <select value={draft[key]} onChange={e=>edit(key,e.target.value)}>
            <option value="">全部</option>{Object.entries(labels).map(([value,name])=><option value={value} key={value}>{name}</option>)}
          </select></label>)}
          <label>创建起日 <input type="date" value={draft.start} onChange={e=>edit("start",e.target.value)}/></label>
          <label>创建止日 <input type="date" value={draft.end} onChange={e=>edit("end",e.target.value)}/></label>
          <Button type="primary" htmlType="submit">应用筛选</Button>
          <Button onClick={()=>apply(true)}>清空筛选</Button>
        </div>
        {formError && <p role="alert">{formError}</p>}
      </form>
      <div style={helper}>
        <p style={{overflowWrap:"anywhere"}}>已应用：{summary.join(" · ") || "全部条件"}{JSON.stringify(draft)!==draftKey && " · 筛选有待应用更改"}</p>
        <label>排序 <select value={sort} onChange={e=>changeOption("sort",e.target.value)}>
          {Object.entries(sortLabels).map(([value,name])=><option key={value} value={value}>{name}</option>)}
        </select></label>
      </div>
      {visible && <p>当前模式匹配{visible.matched_count ?? visible.items.length}条／全部{visible.counts?.[mode]}条</p>}
    </SurfaceCard>
    {error && <><Alert type="error" showIcon title={error}/><Button onClick={()=>setRevision(n=>n+1)}>重试当前页</Button><Button onClick={changed}>返回第一页</Button></>}
    {narrow && !!visible?.items.length && <p>左右滑动表格可查看完整信息和操作。</p>}
    <SurfaceCard bodyStyle={{padding:0}}>{!visible&&!error&&<div className="table-feedback" role="status">加载中…</div>}
      {visible && (visible.items.length===0 ? <EmptyState title={(visible.counts?.[mode] ?? 0)>0 ? "没有符合条件的记录。" : mode==="archived"?"暂无已归档记录。":"暂无记录，请先选择影像。"} action={(visible.counts?.[mode] ?? 0)>0 ? <Button onClick={()=>apply(true)}>清空筛选</Button> : <RouteButton to="/">返回影像工作台</RouteButton>}/> : <Table rowKey="id" dataSource={visible.items} scroll={{x:1020}} pagination={false} columns={[
        {title:"名称",width:narrow ? 192 : undefined,render:(_,record)=>record.display_name || record.source_label},
        {title:"来源",dataIndex:"source_label"},
        {title:"分析状态",render:(_,record)=>runLabel(record.run_status)},
        {title:"复核状态",render:(_,record)=>reviewLabels[record.review_status] || "未保存版本"},
        {title:"最新版本",render:(_,record)=>record.latest_revision?`人工 v${record.latest_revision.number}`:"尚无正式版本"},
        {title:"创建时间",render:(_,record)=>record.created_at && new Date(record.created_at).toLocaleString()},
        {title:"更新时间",render:(_,record)=>new Date(record.updated_at).toLocaleString()},
        {title:"操作",fixed:narrow ? undefined : "end",width:250,ellipsis:false,render:(_,record)=><><RouteButton type="text" to={`/records/${record.id}${query ? "?" + query : ""}`}>查看</RouteButton><RecordOrganization tableActions record={{...record,display_name:record.display_name || record.source_label}} onChanged={changed} onIdentityFailure={onIdentityFailure}/></>},
      ]}/>)}
      <Toolbar className="table-feedback" right={<div className="pager" style={helper}><Button disabled={!visible || cursors.length===1} onClick={()=>setPage({query,cursors:cursors.slice(0,-1)})}>上一页</Button><span>第 {cursors.length} 页</span><Button disabled={!visible?.next_cursor} onClick={()=>{if(visible?.next_cursor)setPage({query,cursors:[...cursors,visible.next_cursor]});}}>下一页</Button><Button onClick={changed}>刷新列表</Button></div>}/>
    </SurfaceCard>
  </PageFrame>;
}
export function RecordDetail(props: Props) {
  const { id } = useParams();
  return <RecordDetailForId key={id} id={id} {...props} />;
}
function RecordDetailForId({
  id,
  onIdentityFailure,
}: Props & { id: string | undefined }) {
  const [params] = useSearchParams();
  const memory = useDraftMemory();
  const [data, setData] = useState<Details | null>(null),
    [revision, setRevision] = useState(0),
    [error, setError] = useState("");
  const load = useCallback(
    (signal: AbortSignal) => {
      request<Details>(`/api/image-records/${id}`, { signal })
        .then((v) => {
          if (!signal.aborted) setData(v);
        })
        .catch((e) => {
          if (!signal.aborted) failure(e, onIdentityFailure, setError);
        });
    },
    [id, onIdentityFailure],
  );
  useEffect(() => {
    const c = new AbortController();
    load(c.signal);
    return () => c.abort();
  }, [load, revision]);
  return (
    <PageFrame kind="workspace">
      <PageHeader
        title="影像记录"
        actions={
          <RouteButton to={`/records${params.size ? "?" + params.toString() : ""}`} type="default">
            返回记录
          </RouteButton>
        }
      />
      {data ? (
        <div className="confirm-layout">
          <Viewer src={`/api/image-records/${id}/image`} />
          <SurfaceCard
            title="记录信息"
            extra={
              <StatusTag status="neutral">{data.status === "未运行" ? "未运行" : runLabel(data.status)}</StatusTag>
            }
          >
            <div className="detail-facts">
              <div>名称：{data.display_name || data.source_label}</div>
              <div>来源：{data.source_label}</div>
              <div>整理状态：{data.archived ? "已归档" : "未归档"}</div>
              {data.run_number && <div>当前运行：第 {data.run_number} 次 · {data.latest_revision ? `人工 v${data.latest_revision.number}` : "尚无正式版本"}</div>}
              {id && data.metadata_version !== undefined && <RecordOrganization record={{id,display_name:data.display_name || data.source_label,source_label:data.source_label,archived:!!data.archived,metadata_version:data.metadata_version}} onChanged={()=>setRevision(n=>n+1)} onIdentityFailure={onIdentityFailure} />}
              <div>视位证据：{data.view_evidence}</div>
              <div>
                尺寸：{data.width} × {data.height}
              </div>
              <div>模型候选：v0.15；具体运行状态见下方。</div>
              {data.created_at && (
                <div>
                  创建时间：{new Date(data.created_at).toLocaleString()}
                </div>
              )}
              {data.updated_at && (
                <div>
                  更新时间：{new Date(data.updated_at).toLocaleString()}
                </div>
              )}
            </div>
            {id && (
              <>
                <RunEntry recordId={id} onIdentityFailure={onIdentityFailure} />
                {memory && <RunGroups key={`${id}:${memory.owner}`} recordId={id} onIdentityFailure={onIdentityFailure}/>}
              </>
            )}
          </SurfaceCard>
        </div>
      ) : error ? (
        <Alert type="error" showIcon title={error} />
      ) : (
        <Typography.Text type="secondary" role="status">
          加载中…
        </Typography.Text>
      )}
    </PageFrame>
  );
}
