import { useState } from "react";
import { GenerationSources, generationErrors, type GenerationEvidence, type GenerationOrigin } from "./GenerationSources";
import { SampleLearningQuestion, type SampleLearning } from "./SampleLearning";
import { Button, Disclosure, SurfaceCard } from "./ui-contract/components";
import "./result-overview.css";

type Sentence = { id: string; text: string; sample?: boolean; reference?: string };

export type ResultOverview = {
  version: "run-result-overview-v1";
  run_id: string;
  basis: "local_evidence";
  model_version: string | null;
  available: number;
  total: number;
  sample: SampleLearning | null;
  sentences: Sentence[];
  limitation: string;
  generation?: { status: "generated"; mode: "qwen"; origin: GenerationOrigin; text: string; highlights: GenerationEvidence[]; evidence: GenerationEvidence[] }
    | { status: "fallback"; reason: string };
};

export type OverviewQuestion = { reference: string; quote: string };

type Props = {
  overview?: ResultOverview;
  reading?: boolean;
  hideReadingLimitation?: boolean;
  imageLabel?: string;
  liveSample?: SampleLearning | null;
  onEvidence?: (reference: string, trigger: HTMLElement) => void;
  onSample?: (reference: string | undefined, trigger: HTMLElement) => void;
  onQuestion?: (quote: OverviewQuestion, trigger: HTMLElement) => void;
};

export function ResultOverviewCard({ overview, reading = false, hideReadingLimitation = false, imageLabel, liveSample, onEvidence, onSample, onQuestion }: Props) {
  const [modelOpen, setModelOpen] = useState(false);
  if (!overview && reading) return (
    <section className="result-overview result-overview-reading" aria-labelledby="live-result-overview">
      <h2 id="live-result-overview">本次结果说明</h2>
      <p>本次运行未保存结果说明。可从固定五项和机器原稿核对已有资料。</p>
    </section>
  );
  if (!overview) return (
    <SurfaceCard title="本次结果说明" className="result-overview">
      <p>该正式版本未保存本次结果说明。</p>
    </SurfaceCard>
  );
  const sample = reading && liveSample !== undefined ? liveSample : overview.sample;
  const generated = reading && overview.sample && !sample ? undefined : overview.generation;
  const generation = generated?.status === "generated" ? <>
    <h3>Qwen 整图说明{generated.origin === "isolated" ? "（隔离测试）" : ""}</h3>
    <p className="result-overview-line">{generated.text}</p>
    <GenerationSources evidence={generated.evidence} literature={[]} onEvidence={onEvidence} />
    <h3>本机规则说明</h3>
  </> : generated?.status === "fallback" ? (
    <p role="status">整图生成{generationErrors[generated.reason] ? ` · ${generationErrors[generated.reason]}` : "暂不可用"}。下方为本机规则说明。</p>
  ) : null;
  if (reading) return (
    <section className="result-overview result-overview-reading" aria-labelledby="live-result-overview">
      <h2 id="live-result-overview">本次结果说明</h2>
      <p className="result-overview-meta">
        <strong>{sample ? `研究样例 ${sample.sample_id.split("-").at(-1)} · ${sample.source_entry}` : imageLabel || "本次影像"}</strong>
        {sample && onSample && <Button type="link" size="small" onClick={event => onSample(undefined, event.currentTarget)}>查看原标注</Button>}
      </p>
      <SampleLearningQuestion question={sample?.question} />
      <Disclosure label="查看整图模型说明" open={modelOpen} onOpenChange={setModelOpen}>
        {modelOpen && <>
          {generation}
          {overview.sentences.filter(sentence => (!sentence.sample || sample) &&
            sentence.id !== "annotation" && (sentence.id !== "next" || !overview.sample)).map(sentence => (
            <p className="result-overview-line" key={sentence.id}>
              {sentence.text}
              {sentence.id === "response" && sentence.reference && onEvidence &&
                <Button type="link" size="small" onClick={event => onEvidence(sentence.reference!, event.currentTarget)}>查看 {sentence.reference} 依据</Button>}
              {sentence.id === "response" && sentence.reference && onQuestion &&
                <Button type="link" size="small" onClick={event => onQuestion({ reference: sentence.reference!, quote: sentence.text }, event.currentTarget)}>从这句继续问</Button>}
            </p>
          ))}
          {!hideReadingLimitation && <p className="result-overview-limit">{overview.limitation}</p>}
        </>}
      </Disclosure>
    </section>
  );
  return (
    <SurfaceCard title="本次结果说明" className="result-overview">
      <p className="result-overview-meta">
        {sample && <strong>研究样例 {sample.sample_id.split("-").at(-1)} · {sample.source_entry}{" · "}</strong>}
        <span>{overview.available}/{overview.total} 项有分数 · 本地规则根据本次 Evidence 生成</span>
      </p>
      {generation}
      {overview.sentences.filter(sentence => !hideReadingLimitation || !sample || sentence.id !== "next").map(sentence => (
        <div className="result-overview-sentence" key={sentence.id}><p>{sentence.text}</p></div>
      ))}
      {sample && (
        <p>原标注来源 {sample.source_name} · {sample.version} · {sample.source_entry}（{sample.source_url}）</p>
      )}
      {!hideReadingLimitation && <p className="result-overview-limit">{overview.limitation}</p>}
    </SurfaceCard>
  );
}
