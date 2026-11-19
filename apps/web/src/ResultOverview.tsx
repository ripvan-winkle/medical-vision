import type { MouseEvent } from "react";
import type { SampleLearning } from "./SampleLearning";
import { Button, SurfaceCard } from "./ui-contract/components";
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
};

export type OverviewQuestion = { reference: string; quote: string };

type Props = {
  overview?: ResultOverview;
  waiting?: boolean;
  onEvidence?: (reference: string, trigger: HTMLElement) => void;
  onSample?: (reference: string | undefined, trigger: HTMLElement) => void;
  onQuestion?: (quote: OverviewQuestion) => void;
};

export function ResultOverviewCard({ overview, waiting, onEvidence, onSample, onQuestion }: Props) {
  if (!overview) return (
    <SurfaceCard title="本次结果说明" className="result-overview">
      <p>{waiting === undefined ? "该正式版本未保存本次结果说明。"
        : waiting ? "等待本次运行的 Evidence，可在下方查看进度。"
        : "本次运行尚无可用 Evidence。请查看失败原因或重试未完成阶段。"}</p>
    </SurfaceCard>
  );
  const sample = overview.sample;
  return (
    <SurfaceCard title="本次结果说明" className="result-overview">
      <p className="result-overview-meta">
        {sample && <strong>研究样例 {sample.sample_id.split("-").at(-1)} · {sample.source_entry}{" · "}</strong>}
        <span>{overview.available}/{overview.total} 项有分数 · 本地规则根据本次 Evidence 生成</span>
      </p>
      {overview.sentences.map(sentence => (
        <div className="result-overview-sentence" key={sentence.id}>
          <p>
            {sentence.id === "annotation" && sample && onSample ? (
              <button type="button" className="result-overview-citation"
                aria-label={`查看原标注 · ${sentence.text}`}
                onClick={event => onSample(undefined, event.currentTarget)}>
                {sentence.text}
              </button>
            ) : sentence.id === "response" && sentence.reference && onEvidence ? (
              <button type="button" className="result-overview-citation"
                aria-label={`查看 ${sentence.reference} 依据 · ${sentence.text}`}
                onClick={event => onEvidence(sentence.reference!, event.currentTarget)}>
                {sentence.text}
              </button>
            ) : sentence.text}
          </p>
          {(onSample || onEvidence) && <div className="result-overview-actions">
            {sentence.sample && sentence.id === "response" && sample && onSample && (
              <Button size="small" type="link"
                onClick={(event: MouseEvent<HTMLElement>) => onSample(sentence.reference, event.currentTarget)}>
                查看原标注
              </Button>
            )}
            {sentence.reference && sentence.id === "response" && onQuestion && (
              <Button size="small" type="link"
                onClick={() => onQuestion({ reference: sentence.reference!, quote: sentence.text })}>
                从这句继续问
              </Button>
            )}
          </div>}
        </div>
      ))}
      {sample && !onSample && (
        <p>原标注来源 {sample.source_name} · {sample.version} · {sample.source_entry}（{sample.source_url}）</p>
      )}
      <p className="result-overview-limit">{overview.limitation}</p>
    </SurfaceCard>
  );
}
