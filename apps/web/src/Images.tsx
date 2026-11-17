import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type PointerEvent,
} from "react";
import { useNavigate, useParams } from "react-router";
import { Checkbox, Modal } from "antd";
import { RouteButton } from "./RouteButton";
import { request } from "./identity";
import { RunEntry } from "./Research";
import {
  Alert,
  Button,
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
};
type Details = {
  source_label: string;
  source_kind: string;
  view_evidence: string;
  width: number;
  height: number;
  status?: string;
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
    source_kind: string;
    run_status: string | null;
    latest_revision: { id: string; number: number; saved_at: string } | null;
    updated_at: string;
  }[];
  next_cursor: string | null;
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
    [file, setFile] = useState<File | null>(null),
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
  const submitRef = useRef<HTMLButtonElement>(null);
  const restoreFileFocus = useRef(false);
  const nav = useNavigate();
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
  async function choose(sample?: string) {
    const signal = lifetime.current?.signal;
    if (!signal || signal.aborted || pending) return;
    const setError = sample ? setSampleError : setFileError;
    const restoreFocus =
      !sample && document.activeElement === submitRef.current;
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
    <PageFrame kind="workspace">
      <PageHeader
        title="影像工作台"
        description="选择一张胸部正位图片，预览并确认后创建记录。选择图片不会运行模型。"
        actions={
          <RouteButton to="/records" type="default">
            查看全部记录
          </RouteButton>
        }
      />
      <SurfaceCard
        title="上传自己的图片"
        description="PNG / JPEG · 单张 · 最大 10 MiB"
        bodyStyle={{ display: "grid", gap: "var(--space-4)" }}
      >
        <UploadZone
          label="选择影像文件"
          pickerRef={pickerRef}
          pickerOnly
          accept="image/png,image/jpeg"
          hint="点击选择一张 PNG 或 JPEG 图片"
          pendingHint="正在准备图片预览…"
          pending={pending === "file"}
          disabled={pending === "sample"}
          onFile={(selected) => {
            setFile(selected);
            setFileError("");
          }}
        />
        {file && (
          <Typography.Text className="file-name" role="status">
            已选择 {file.name}
          </Typography.Text>
        )}
        {fileError && <Alert type="error" showIcon title={fileError} />}
        <div>
          <Button
            ref={submitRef}
            type="primary"
            disabled={!!pending}
            loading={pending === "file"}
            onClick={() => void choose()}
          >
            查看并确认
          </Button>
        </div>
      </SurfaceCard>
      <SurfaceCard
        title="或者选择一张样例"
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
              <SurfaceCard
                className="sample-card"
                key={sample.id}
                bodyStyle={{ padding: "var(--space-4)" }}
              >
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
                  <Button
                    disabled={!sample.available}
                    aria-label={`查看${sample.label}来源`}
                    onClick={() => setSampleDialog({ sample, kind: "source" })}
                  >
                    来源
                  </Button>
                  <Button
                    disabled={!sample.available}
                    aria-label={`放大${sample.label}`}
                    onClick={() => setSampleDialog({ sample, kind: "zoom" })}
                  >
                    放大
                  </Button>
                  <Button
                    disabled={!sample.available || !!pending}
                    onClick={() => void choose(sample.id)}
                  >
                    选择样例
                  </Button>
                </div>
              </SurfaceCard>
            ))}
          </div>
        ) : (
          <EmptyState title="暂无可显示的样例" />
        )}
      </SurfaceCard>
      <Modal
        title={
          sampleDialog
            ? `${sampleDialog.sample.label} · ${sampleDialog.kind === "source" ? "来源" : "只读预览"}`
            : "样例"
        }
        open={sampleDialog !== null}
        onCancel={() => setSampleDialog(null)}
        footer={null}
        destroyOnHidden
      >
        {sampleDialog?.kind === "source" && (
          <div className="detail-facts">
            <p>来源：{sampleDialog.sample.label}</p>
            <p>视位证据：{sampleDialog.sample.view_evidence || "未记录"}</p>
            <p>处理：{sampleDialog.sample.processing || "未记录"}</p>
            <p>原始摘要：{sampleDialog.sample.input_sha256 || "未记录"}</p>
            <p>样例摘要：{sampleDialog.sample.sha256 || "未记录"}</p>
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
        <Button
          htmlType="button"
          aria-label="放大"
          onClick={() => setScale((s) => Math.min(4, s + 0.25))}
        >
          放大
        </Button>
        <Button
          htmlType="button"
          aria-label="缩小"
          onClick={() => setScale((s) => Math.max(0.5, s - 0.25))}
        >
          缩小
        </Button>
        <Button htmlType="button" onClick={reset}>
          适应 / 复位
        </Button>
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
    [accepted, setAccepted] = useState(false),
    [previewReady, setPreviewReady] = useState(false);
  const life = useRef<AbortController | null>(null);
  const nav = useNavigate();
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
    if (!signal || signal.aborted || !accepted || !previewReady || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await request<{ id: string }>(
        `/api/image-inputs/${id}/confirm`,
        { method: "POST", signal, body: JSON.stringify({ confirmed: true }) },
      );
      if (!signal.aborted) nav(`/records/${result.id}`);
    } catch (e) {
      if (!signal.aborted) {
        if (e instanceof Error && e.message === "404")
          setError("输入不存在或已过期，请重新选择。");
        else failure(e, onIdentityFailure, setError);
      }
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }
  return (
    <PageFrame kind="workspace">
      <PageHeader
        title="确认输入与范围"
        actions={
          <RouteButton to="/" type="default">
            重新选择
          </RouteButton>
        }
      />
      {details ? (
        <div className="confirm-layout">
          <Viewer
            src={`/api/image-inputs/${id}/image`}
            onReady={setPreviewReady}
          />
          <SurfaceCard title="输入与来源">
            <div className="detail-facts">
              <div>来源：{details.source_label}</div>
              <div>
                尺寸：{details.width} × {details.height}
              </div>
              <div>视位证据：{details.view_evidence}</div>
              <div>
                来源类型：
                {details.source_kind === "sample" ? "研究样例" : "本人上传"}
              </div>
              <div>支持范围：单张 PNG / JPEG 正位胸片；视位需人工确认。</div>
              <div>
                本地研究模型：
                {details.research_settings?.cv_status === "candidate" &&
                details.research_settings.cv_model_version &&
                details.research_settings.cv_preprocessing_version
                  ? `计划使用 ${details.research_settings.cv_model_version}；预处理 ${details.research_settings.cv_preprocessing_version}。配置可识别，权重尚未验证，实际运行结果以运行记录为准。`
                  : details.research_settings?.cv_status === "invalid"
                    ? "模型配置无效，无法确认计划版本。"
                    : details.research_settings?.cv_status === "missing"
                      ? "模型配置缺失，无法确认计划版本。"
                      : "配置信息不足，无法确认计划版本。"}
                本步不运行。
              </div>
              <div>本步仅在本地保存，不向外部服务发送图片。</div>
              <details>
                <summary>查看数据去向</summary>
                <p>
                  本步只在本机暂存并创建本人记录；选择和确认均不会启动研究运行。
                </p>
                <p>
                  后续解释请求的结构化证据字段为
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
              </details>
            </div>
            <form onSubmit={submit}>
              <Checkbox
                className="check"
                checked={accepted}
                onChange={(e) => setAccepted(e.target.checked)}
              >
                我已确认这是正位胸片，并了解输入范围。
              </Checkbox>
              <Button
                type="primary"
                htmlType="submit"
                loading={busy}
                disabled={!accepted || !previewReady || busy}
              >
                {busy ? "保存中…" : "确认并创建待分析记录"}
              </Button>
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
function RecordThumbnail({ id }: { id: string }) {
  const [failed, setFailed] = useState(false);
  return failed ? (
    <span>缩略图不可用</span>
  ) : (
    <img
      className="record-thumbnail"
      src={`/api/image-records/${id}/thumbnail`}
      alt="记录影像缩略图"
      onError={() => setFailed(true)}
    />
  );
}
export function Records({ onIdentityFailure }: Props) {
  const [data, setData] = useState<Listing | null>(null),
    [cursors, setCursors] = useState<string[]>([""]),
    [revision, setRevision] = useState(0),
    [error, setError] = useState("");
  useEffect(() => {
    const c = new AbortController();
    setData(null);
    setError("");
    request<Listing>(
      `/api/image-records?cursor=${encodeURIComponent(cursors[cursors.length - 1])}`,
      { signal: c.signal },
    )
      .then((v) => {
        if (!c.signal.aborted) setData(v);
      })
      .catch((e) => {
        if (!c.signal.aborted) {
          if (e instanceof Error && e.message === "400")
            setError("分页已失效，请刷新第一页。");
          else failure(e, onIdentityFailure, setError);
        }
      });
    return () => c.abort();
  }, [cursors, revision, onIdentityFailure]);
  return (
    <PageFrame kind="management">
      <PageHeader
        title="我的影像记录"
        description="仅显示当前账号的记录，不重新运行分析。"
      />
      {error && (
        <>
          <Alert type="error" showIcon title={error} />
          <Button onClick={() => setRevision((n) => n + 1)}>重试当前页</Button>
          <Button
            onClick={() => {
              setCursors([""]);
              setRevision((n) => n + 1);
            }}
          >
            刷新第一页
          </Button>
        </>
      )}
      <SurfaceCard bodyStyle={{ padding: 0 }}>
        {!data && !error && (
          <div className="table-feedback" role="status">
            加载中…
          </div>
        )}
        {data &&
          (data.items.length === 0 ? (
            <EmptyState
              title="暂无记录，请先选择影像。"
              action={<RouteButton to="/">返回影像工作台</RouteButton>}
            />
          ) : (
            <Table
              rowKey="id"
              dataSource={data.items}
              scroll={{ x: 480 }}
              pagination={false}
              columns={[
                {
                  title: "影像",
                  width: 96,
                  render: (_, record) => <RecordThumbnail id={record.id} />,
                },
                { title: "来源", dataIndex: "source_label" },
                {
                  title: "状态",
                  render: (_, record) => (
                    <StatusTag status="neutral">
                      {(
                        {
                          queued: "等待",
                          running: "处理中",
                          succeeded: "已完成",
                          failed: "失败",
                          interrupted: "中断",
                        } as Record<string, string>
                      )[record.run_status || ""] || "未运行"}
                    </StatusTag>
                  ),
                },
                {
                  title: "最新版本",
                  render: (_, record) =>
                    record.latest_revision
                      ? `人工 v${record.latest_revision.number}`
                      : "尚无正式版本",
                },
                {
                  title: "更新时间",
                  render: (_, record) =>
                    new Date(record.updated_at).toLocaleString(),
                },
                {
                  title: "操作",
                  fixed: "end",
                  width: 88,
                  render: (_, record) => (
                    <RouteButton to={`/records/${record.id}`}>查看</RouteButton>
                  ),
                },
              ]}
            />
          ))}
        <Toolbar
          className="table-feedback"
          right={
            <div className="pager">
              <Button
                disabled={cursors.length === 1}
                onClick={() => setCursors((p) => p.slice(0, -1))}
              >
                上一页
              </Button>
              <span>第 {cursors.length} 页</span>
              <Button
                disabled={!data?.next_cursor}
                onClick={() => {
                  if (data?.next_cursor)
                    setCursors((p) => [...p, data.next_cursor!]);
                }}
              >
                下一页
              </Button>
              <Button
                onClick={() => {
                  setCursors([""]);
                  setRevision((n) => n + 1);
                }}
              >
                刷新列表
              </Button>
            </div>
          }
        />
      </SurfaceCard>
    </PageFrame>
  );
}
export function RecordDetail(props: Props) {
  const { id } = useParams();
  return <RecordDetailForId key={id} id={id} {...props} />;
}
function RecordDetailForId({
  id,
  onIdentityFailure,
}: Props & { id: string | undefined }) {
  const [data, setData] = useState<Details | null>(null),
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
  }, [load]);
  return (
    <PageFrame kind="workspace">
      <PageHeader
        title="影像记录"
        actions={
          <RouteButton to="/records" type="default">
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
              <StatusTag status="neutral">{data.status || "待分析"}</StatusTag>
            }
          >
            <div className="detail-facts">
              <div>来源：{data.source_label}</div>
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
              <RunEntry recordId={id} onIdentityFailure={onIdentityFailure} />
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
