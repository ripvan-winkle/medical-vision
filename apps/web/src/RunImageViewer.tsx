import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { Crosshair, Maximize, X, ZoomIn, ZoomOut } from "lucide-react";
import { useDraftMemory } from "./DraftMemory";
import { request, type IdentityFailure } from "./identity";
import { canonicalLabels } from "./Review";
import { Alert, Button, Toolbar } from "./ui-contract/components";
import "./run-image-viewer.css";

type Size = { width: number; height: number };
type Point = { x: number; y: number };
type Box = Size & Point & { reference: string };
type Catalog = Size & {
  coordinates: "saved-image-pixels";
  input_sha256: string;
  saved_sha256: string;
  source: { kind: "reviewed" | "synthetic"; title: string; version: string; locator: string; asset_sha256: string };
  boxes: Box[];
};
export type RegionResponse = { run_id: string; record_id: string; catalog: Catalog | null };
type ImageAsset = { url: string; sha: string; scope: string };
type RegionState = { scope: string; value: RegionResponse | null; failed: boolean };
type Props = {
  runId: string;
  recordId: string;
  inputSha?: string;
  savedSha?: string;
  selected?: string;
  onClose: () => void;
  onIdentityFailure: IdentityFailure;
};
const center = { x: 0, y: 0 };
const sha256 = /^[a-f0-9]{64}$/;
const patterns = ["none", "8 4", "2 4", "9 3 2 3", "12 3"];
const regionColors = ["#ffcf66", "#86f5df", "#ff9bd3", "#9bc9ff", "#ebc7ff"];

function regionalCatalog(
  result: RegionResponse | null, props: Pick<Props, "runId" | "recordId" | "inputSha">,
  sha: string, size: Size,
) {
  const catalog = result?.catalog;
  if (!catalog || result.run_id !== props.runId || result.record_id !== props.recordId ||
      catalog.coordinates !== "saved-image-pixels" || catalog.input_sha256 !== props.inputSha ||
      catalog.saved_sha256 !== sha || catalog.width !== size.width || catalog.height !== size.height) return null;
  const source = catalog.source;
  if (!source || !["reviewed", "synthetic"].includes(source.kind) || !sha256.test(source.asset_sha256 ?? "") ||
      ![source.title, source.version, source.locator].every(value => typeof value === "string" && value.trim())) return null;
  if (!Array.isArray(catalog.boxes) || !catalog.boxes.length || catalog.boxes.length > 100 ||
      !catalog.boxes.every(box => box && /^E[1-5]$/.test(box.reference) &&
        [box.x, box.y, box.width, box.height].every(Number.isFinite) &&
        box.x >= 0 && box.y >= 0 && box.width > 0 && box.height > 0 &&
        box.x + box.width <= size.width && box.y + box.height <= size.height)) return null;
  return catalog;
}

function boundedPan(point: Point, size: Size, frame: Size): Point {
  const dx = Math.max(0, (size.width - frame.width) / 2);
  const dy = Math.max(0, (size.height - frame.height) / 2);
  return { x: Math.max(-dx, Math.min(dx, point.x)), y: Math.max(-dy, Math.min(dy, point.y)) };
}

export function RunImageViewer(props: Props) {
  const { runId, recordId, savedSha, selected, onClose, onIdentityFailure } = props;
  const { track, active, epoch } = useDraftMemory()!;
  const [attempt, setAttempt] = useState(0);
  const [asset, setAsset] = useState<ImageAsset | null>(null);
  const [decoded, setDecoded] = useState<(Size & { url: string }) | null>(null);
  const [failedScope, setFailedScope] = useState<string | null>(null);
  const [regionState, setRegionState] = useState<RegionState | null>(null);
  const [mode, setMode] = useState<"current" | "all">(selected ? "current" : "all");
  const [frame, setFrame] = useState<Size>({ width: 0, height: 0 });
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<Point>(center);
  const dialog = useRef<HTMLDialogElement>(null);
  const viewport = useRef<HTMLDivElement>(null);
  const drag = useRef<(Point & { id: number; origin: Point }) | null>(null);
  const scope = JSON.stringify([epoch, attempt, runId, recordId, savedSha]);

  useLayoutEffect(() => {
    const element = dialog.current;
    if (!element || !active) return;
    element.showModal();
    return () => {
      drag.current = null;
      element.close();
    };
  }, [active]);

  useEffect(() => {
    const element = viewport.current;
    if (!element) return;
    const readSize = () => setFrame({ width: element.clientWidth, height: element.clientHeight });
    readSize();
    const observer = new ResizeObserver(readSize);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    const { signal } = controller;
    const untrack = track(controller);
    const path = `/api/research-runs/${runId}`;
    let url: string | undefined;
    function failIdentity(error: unknown) {
      if (error instanceof Error && error.message === "401") {
        controller.abort();
        onIdentityFailure("401");
      }
    }
    void (async () => {
      try {
        const response = await fetch(`${path}/original`, {
          signal, cache: "no-store", credentials: "same-origin",
        });
        if (!response.ok) throw new Error(String(response.status));
        const sha = response.headers.get("X-Vision-Image-SHA256");
        if (!sha || !sha256.test(sha) || (savedSha && sha !== savedSha) ||
            response.headers.get("X-Vision-Run") !== runId ||
            response.headers.get("X-Vision-Record") !== recordId) throw new Error("binding");
        const blob = await response.blob();
        if (signal.aborted) return;
        if (blob.type !== "image/png" || !blob.size) throw new Error("image");
        url = URL.createObjectURL(blob);
        setAsset({ url, sha, scope });
      } catch (error) {
        if (signal.aborted) return;
        failIdentity(error);
        if (!signal.aborted) setFailedScope(scope);
      }
    })();
    void request<RegionResponse>(`${path}/image-regions`, { signal }).then((value) => {
      if (!signal.aborted) {
        setRegionState({ scope, value, failed: false });
      }
    }).catch((error: unknown) => {
      if (signal.aborted) return;
      failIdentity(error);
      if (!signal.aborted) setRegionState({ scope, value: null, failed: true });
    });
    return () => {
      controller.abort();
      untrack();
      if (url) URL.revokeObjectURL(url);
    };
  }, [active, scope, runId, recordId, savedSha, onIdentityFailure, track]);

  const failure = failedScope === scope;
  const region = active && regionState?.scope === scope ? regionState : null;
  const image = active && asset?.scope === scope && !failure ? asset : null;
  const original = decoded?.url === image?.url ? decoded : null;
  const catalog = image && original ? regionalCatalog(region?.value ?? null, props, image.sha, original) : null;
  const boxes = catalog?.boxes.filter(box => mode === "all" || box.reference === selected) ?? [];
  const references = [...new Set(boxes.map(box => box.reference))];
  const factor = original ? Math.min(frame.width / original.width, frame.height / original.height) : 0;
  const size = original ? { width: original.width * factor * zoom, height: original.height * factor * zoom } : { width: 0, height: 0 };
  const offset = boundedPan(pan, size, frame);

  function fit() {
    drag.current = null;
    setZoom(1);
    setPan(center);
  }
  function retry() {
    fit();
    setAttempt(value => value + 1);
  }
  function changeZoom(delta: number) {
    setPan(offset);
    setZoom(value => Math.min(4, Math.max(0.5, value + delta)));
  }
  function startDrag(event: PointerEvent<HTMLDivElement>) {
    if (!original || !event.isPrimary || event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, origin: offset };
  }
  function move(event: PointerEvent<HTMLDivElement>) {
    const pointer = drag.current;
    if (!pointer || pointer.id !== event.pointerId) return;
    setPan(boundedPan({
      x: pointer.origin.x + event.clientX - pointer.x,
      y: pointer.origin.y + event.clientY - pointer.y,
    }, size, frame));
  }
  function stopDrag(event: PointerEvent<HTMLDivElement>) {
    if (drag.current?.id === event.pointerId) drag.current = null;
  }
  function moveWithKey(event: KeyboardEvent<HTMLDivElement>) {
    const steps: Record<string, Point> = {
      ArrowLeft: { x: -40, y: 0 }, ArrowRight: { x: 40, y: 0 },
      ArrowUp: { x: 0, y: -40 }, ArrowDown: { x: 0, y: 40 },
    };
    const direction = steps[event.key];
    if (!original || !direction) return;
    event.preventDefault();
    setPan(boundedPan({ x: offset.x + direction.x, y: offset.y + direction.y }, size, frame));
  }

  return (
    <dialog className="run-original-dialog" ref={dialog} aria-labelledby="run-original-title"
      onCancel={event => { event.preventDefault(); onClose(); }}>
      <div className="run-original-panel">
        <header className="run-original-header">
          <h2 id="run-original-title">原图查看</h2>
          <Button autoFocus type="text" aria-label="关闭原图查看" icon={<X size={20} />} onClick={onClose} />
        </header>
        <Toolbar className="run-original-tools" aria-label="原图视图控制">
          <Button icon={<ZoomIn size={16} />} aria-label="放大原图" disabled={!original || zoom >= 4} onClick={() => changeZoom(0.25)} />
          <Button icon={<ZoomOut size={16} />} aria-label="缩小原图" disabled={!original || zoom <= 0.5} onClick={() => changeZoom(-0.25)} />
          <output aria-label="相对适应比例">{Math.round(zoom * 100)}%</output>
          <Button icon={<Maximize size={15} />} disabled={!original} onClick={fit}>适应窗口</Button>
          <Button icon={<Crosshair size={15} />} disabled={!original}
            onClick={() => { fit(); setMode(selected ? "current" : "all"); }}>复位视图</Button>
        </Toolbar>
        <div className="run-original-viewport" ref={viewport} tabIndex={0} role="region"
          aria-label="原图画布，放大后可拖动或用方向键平移"
          onPointerDown={startDrag} onPointerMove={move}
          onPointerUp={stopDrag} onPointerCancel={stopDrag} onLostPointerCapture={stopDrag}
          onKeyDown={moveWithKey}>
          {failure ? (
            <Alert type="error" showIcon title="原图读取失败。"
              action={<Button onClick={retry}>重试原图</Button>} />
          ) : !original && <p role="status">正在读取原图…</p>}
          {image && (
            <div className="run-original-plane" style={{
              width: size.width, height: size.height,
              transform: `translate(calc(-50% + ${offset.x}px), calc(-50% + ${offset.y}px))`,
            }}>
              <img key={image.url} alt="当前运行的保存原图" src={image.url} draggable={false}
                onLoad={event => {
                  const { naturalWidth, naturalHeight } = event.currentTarget;
                  if (naturalWidth && naturalHeight) setDecoded({ url: image.url, width: naturalWidth, height: naturalHeight });
                  else setFailedScope(scope);
                }}
                onError={() => setFailedScope(scope)} />
              {original && boxes.length > 0 && (
                <svg className="run-original-overlay" viewBox={`0 0 ${original.width} ${original.height}`} aria-hidden="true">
                  {boxes.map((box, index) => {
                    const style = Number(box.reference[1]) - 1;
                    return <rect key={index} data-reference={box.reference} x={box.x} y={box.y}
                      width={box.width} height={box.height} fill="none" stroke={regionColors[style]}
                      strokeWidth={2} strokeDasharray={patterns[style]} vectorEffect="non-scaling-stroke" />;
                  })}
                </svg>
              )}
            </div>
          )}
        </div>
        <footer className="run-original-details">
          {catalog ? <>
            {catalog.source.kind === "synthetic" && <p>合成几何测试区域，仅验证显示。</p>}
            <Toolbar className="run-original-region-tools" aria-label="区域显示">
              {selected && <Button aria-pressed={mode === "current"} onClick={() => setMode("current")}>当前项</Button>}
              <Button aria-pressed={mode === "all"} onClick={() => setMode("all")}>全部区域</Button>
            </Toolbar>
            {mode === "current" && selected && <p>当前发现：{canonicalLabels[selected]}（{selected}）</p>}
            {references.length > 0 ? (
              <ul className="run-original-legend" aria-label="区域图例">
                {references.map(reference => (
                  <li key={reference}>
                    <svg width="30" height="10" aria-hidden="true">
                      <path d="M0 5 H30" stroke={regionColors[Number(reference[1]) - 1]}
                        strokeWidth="3" strokeDasharray={patterns[Number(reference[1]) - 1]} />
                    </svg>
                    {canonicalLabels[reference]}（{reference}） · {boxes.filter(box => box.reference === reference).length} 个区域
                  </li>
                ))}
              </ul>
            ) : <p>当前项无可用区域依据。</p>}
            <details>
              <summary>区域来源与坐标</summary>
              <p>{catalog.source.title} · {catalog.source.version} · {catalog.source.locator}</p>
              <p>来源资料 SHA-256 {catalog.source.asset_sha256}</p>
              <p>保存原图 SHA-256 {catalog.saved_sha256}</p>
              <p>保存原图像素坐标（左、上、宽、高），{catalog.width} × {catalog.height}</p>
              <ul>{boxes.map((box, index) => <li key={index}>{box.reference} · {box.x}，{box.y}，{box.width}，{box.height}</li>)}</ul>
            </details>
          </> : region?.failed ? (
            <p role="status">区域资料暂不可读。可继续查看原图。</p>
          ) : region && (!region.value?.catalog || original) ? (
            <p>本次运行无已核实的区域依据。</p>
          ) : null}
          <p>本次运行未提供侧别信息。</p>
        </footer>
      </div>
    </dialog>
  );
}
