import "./sample-learning.css";

export type SampleLearning = {
  version: string;
  sample_id: string;
  source_entry: string;
  source_name: string;
  source_url: string;
  source_metadata_sha256: string;
  source_view: string;
  source_labels: { name: string; meaning: string; reference: string | null }[];
  training_model: string;
  training_split: "train" | "dev" | "holdout" | "absent";
  question: string;
  comparison: string;
};

const splitLabels: Record<SampleLearning["training_split"], string> = {
  train: "见于训练清单，仅用于学习对照。",
  dev: "见于开发验证清单。",
  holdout: "见于留出清单。",
  absent: "在已核训练、开发和留出清单中均未匹配该文件名。",
};

export function SampleLearningQuestion({ question, id }: { question?: string; id?: string }) {
  if (!question) return null;
  return <p id={id} className="sample-learning-question"><strong>学习问题</strong> {question}</p>;
}

export function SampleLearningDetails({ sample, showLearning = true }: { sample: SampleLearning; showLearning?: boolean }) {
  const noFinding = sample.source_labels.some(label => label.name === "No Finding");
  return (
    <section aria-label="样例原标注资料">
      <p><strong>原始条目</strong> {sample.source_entry} · {sample.source_view}</p>
      <ul>
        {sample.source_labels.map(label => (
          <li key={label.name}>
            {label.meaning}（{label.name}）
            {label.reference ? ` · 对应 ${label.reference}` : noFinding ? "" : " · 超出模型五项"}
          </li>
        ))}
      </ul>
      {noFinding && <p>“无发现”是数据集条目，可能受原报告和标注完整性影响。</p>}
      <p><strong>训练关系</strong> {sample.training_model}。{splitLabels[sample.training_split]}</p>
      {showLearning && <>
        <SampleLearningQuestion question={sample.question} />
        <p><strong>对照操作</strong> {sample.comparison}</p>
      </>}
      <p>
        <a href={sample.source_url} target="_blank" rel="noreferrer">{sample.source_name}</a>
        {" · 资料版本 "}{sample.version}
      </p>
    </section>
  );
}

export function sourceLabelComparison(sample: SampleLearning, reference: string, label?: string) {
  const matching = sample.source_labels.find(label => label.reference === reference);
  if (matching) return `原资料标有${matching.meaning}`;
  if (sample.source_labels.some(label => label.name === "No Finding")) {
    return "原资料标记无发现，未单列本项";
  }
  return label ? `原资料未列${label}，该项的参考状态仍未知` : "原资料未标本项，可能存在漏标";
}
