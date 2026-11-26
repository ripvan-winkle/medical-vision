import { useEffect, useState } from "react";
import "./grounded-followups.css";
import { useDraftMemory } from "./DraftMemory";
import { request } from "./identity";
import { canonicalLabels } from "./Review";
import { SampleLearningDetails, type SampleLearning } from "./SampleLearning";
import { Alert, Button } from "./ui-contract/components";

export type SourceBundle = {
  run_id: string; base: string; body_key: string; label: string; reference: string;
  evidence: { reference: string; label: string; score: number | null; model_version: string };
  image_scores?: { reference: string; label: string; score: number | null }[];
  sample: { status: "matched" | "unavailable"; data: SampleLearning | null };
  knowledge: {
    status: "matched" | "no_match" | "read_failed";
    corpus_version?: string; catalog_sha256?: string;
    entries: { knowledge_id: string; label: string; excerpt: { text: string };
      concept: { text: string }; limitation: string;
      source: { title: string; organization: string; version: string; location: string; url: string };
      license: { name: string; url: string } }[];
  };
};

export function FollowupSources({ runId, base, bodyKey, reference, onReferenceChange, onIdentityFailure }: {
  runId: string; base: string; bodyKey: string; reference: string | null; onReferenceChange?: (reference: string) => void;
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const memory = useDraftMemory();
  const active = memory ? memory.active && !!memory.owner : true;
  const scope = JSON.stringify([memory?.owner, memory?.epoch, runId, base, bodyKey, reference]);
  const [retry, setRetry] = useState(0);
  const [state, setState] = useState<{ scope: string; status: "ready" | "failed" | "changed"; data?: SourceBundle } | null>(null);
  useEffect(() => {
    if (!active || !reference) return;
    const controller = new AbortController();
    request<SourceBundle>(`/api/research-runs/${runId}/followup-sources/${reference}?base=${encodeURIComponent(base)}&body_key=${encodeURIComponent(bodyKey)}`, { signal: controller.signal })
      .then(data => {
        if (controller.signal.aborted) return;
        if (data.run_id !== runId || data.base !== base || data.body_key !== bodyKey || data.reference !== reference || data.evidence.reference !== reference) throw Error("scope mismatch");
        setState({ scope, status: "ready", data });
      }).catch(error => {
        if (controller.signal.aborted) return;
        if (error instanceof Error && error.message === "401") onIdentityFailure("401");
        else setState({ scope, status: error instanceof Error && error.message === "409" ? "changed" : "failed" });
      });
    return () => controller.abort();
  }, [active, scope, runId, base, bodyKey, reference, retry, onIdentityFailure]);
  const current = active && state?.scope === scope ? state : null;
  const data = current?.data;
  if (!active) return null;
  return <section className="followup-sources" aria-label="所选正文的三类依据">
    {onReferenceChange && <div className="followup-source-picker" role="group" aria-label="查看依据项">
      {Object.entries(canonicalLabels).map(([item, label]) => <Button key={item} size="small"
        type={item === reference ? "primary" : "default"} aria-pressed={item === reference}
        aria-label={`查看 ${item} ${label}的依据`}
        onClick={() => onReferenceChange(item)}>{item} {label}</Button>)}
    </div>}
    <p>本图模型数值、数据集原标注与通用知识分别提供依据，不等同于诊断。以下是所选正文的源证据与当前检索资料，不替换历史回答的引用快照。</p>
    {reference && !current && <p role="status">正在读取本项依据…</p>}
    {current?.status === "changed" && <Alert type="warning" title="正文身份已变化，请重新读取会话。" />}
    {current?.status === "failed" && <><Alert type="warning" title="本项依据读取失败，已有会话和数值仍保留。" /><Button onClick={() => { setState(null); setRetry(x => x + 1); }}>重试读取依据</Button></>}
    {data && <>
      <p>依据正文：{data.label} · 当前项 {data.reference}</p>
      <section className="followup-source-group">
        <h3>本图模型数值（E）</h3>
        {data.image_scores?.length ? <dl className="followup-image-scores">
          {data.image_scores.map(item => <div key={item.reference}>
            <dt>{item.reference} {item.label}</dt>
            <dd>{item.score === null ? "缺失" : String(item.score)}</dd>
          </div>)}
        </dl> : <>
          <p>{data.evidence.label} · {data.evidence.reference}</p>
          <p>原始分数：{data.evidence.score === null ? "缺失" : String(data.evidence.score)}</p>
        </>}
        <p>模型：{data.evidence.model_version}；输出未经校准，不是患病概率。区域与侧别未提供。</p>
      </section>
      {onReferenceChange && <section className="followup-source-group">
        <h3>样例原标注（数据集来源）</h3>
        {data.sample.status === "matched" && data.sample.data ? <><p>以下为当前登记资料版本，不是历史保存时的资料快照；训练关系仅针对下列具名模型。</p><SampleLearningDetails sample={data.sample.data} /></> : <p>本正文没有可核对的登记样例资料；本人上传、合成输入或未匹配样例不得套用其他样例标注。</p>}
      </section>}
      {onReferenceChange && <section className="followup-source-group">
        <h3>当前检索的通用知识（K）</h3>
        {data.knowledge.status === "no_match" && <p>当前知识集没有与本项匹配的资料。</p>}
        {data.knowledge.status === "read_failed" && <><p>知识目录读取失败，不等于没有相关知识。模型数值和样例资料仍可读。</p><Button onClick={() => { setState(null); setRetry(x => x + 1); }}>重试读取依据</Button></>}
        {data.knowledge.status === "matched" && data.knowledge.entries.map(entry => <article key={entry.knowledge_id}>
          <h4>{entry.knowledge_id} · {entry.label}</h4><p>{entry.concept.text}</p><p>{entry.limitation}</p>
          <blockquote>{entry.excerpt.text}</blockquote>
          <p>{entry.source.organization} · {entry.source.version} · {entry.source.location}</p>
          <p>语料：{data.knowledge.corpus_version} · 摘要：{data.knowledge.catalog_sha256}</p>
          <a href={entry.source.url} target="_blank" rel="noreferrer">原文：{entry.source.title}</a>{" · "}
          <a href={entry.license.url} target="_blank" rel="noreferrer">{entry.license.name}</a>
        </article>)}
      </section>}
    </>}
  </section>;
}
