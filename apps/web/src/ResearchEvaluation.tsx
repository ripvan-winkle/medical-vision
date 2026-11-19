import { canonicalLabels } from "./Review";
import type { SampleLearning } from "./SampleLearning";
import { StatusTag, Table } from "./ui-contract/components";
import "./research-evaluation.css";

export type ResearchEvaluationRun = {
  id: string;
  sample_learning?: SampleLearning;
  evidence_source?: { kind: string; label: string; matches_evidence: boolean };
  evidence: {
    model_version: string;
    preprocessing_version: string;
    is_synthetic: boolean;
    created_at?: string;
    input_sha256?: string;
    saved_sha256?: string;
    items: { reference: string; label: string; score: number | null }[];
  } | null;
  stages: { name: string; status: string; error_code: string | null; result: Record<string, unknown> | null }[];
};

export type ResearchGuideReturn = {
  owner: string;
  runId: string;
  search: string;
  scrollTop: number;
  tab: "explanation" | "checks" | "review" | "followups";
  reviewOpen: boolean;
  machineExpanded: boolean;
  evaluationOpen: boolean;
};

export const evaluationAnchor = "model-evaluation";

function researchScope(run?: ResearchEvaluationRun) {
  if (!run?.evidence) return "本地胸片研究流程的固定五项";
  if (run.evidence.is_synthetic) return "本次合成测试输入，仅用于验证流程";
  if (run.evidence_source?.kind === "sample" || run.sample_learning)
    return "本次所选学习样例";
  if (run.evidence_source?.kind === "upload") return "本次上传的单张胸片";
  return "本次运行输入，来源类别未记录";
}

export function ModelSource({ run }: { run: ResearchEvaluationRun }) {
  const evidence = run.evidence;
  if (!evidence) return <p role="status">本次运行尚无证据快照，实际模型及预处理未记录。</p>;
  const source = run.evidence_source;
  return <dl className="evaluation-facts">
    <dt>运行</dt><dd>{run.id}</dd>
    <dt>实际模型</dt><dd>{evidence.model_version || "未记录"}</dd>
    <dt>预处理</dt><dd>{evidence.preprocessing_version || "未记录"}</dd>
    <dt>数据范围</dt><dd>{researchScope(run)}</dd>
    <dt>影像来源</dt><dd>{source?.label || run.sample_learning?.source_name || "未记录"}</dd>
    <dt>证据快照时间</dt><dd>{evidence.created_at || "未记录"}</dd>
    <dt>输入摘要</dt><dd>{evidence.input_sha256 || "未记录"}</dd>
    <dt>保存摘要</dt><dd>{evidence.saved_sha256 || "未记录"}</dd>
  </dl>;
}

export function ResearchEvaluation({ run }: { run: ResearchEvaluationRun }) {
  const { evidence, evidence_source: source } = run;
  const explanation = run.stages.find(stage => stage.name === "explanation");
  const check = run.stages.find(stage => stage.name === "check");
  const issues = check?.status === "succeeded" && Array.isArray(check.result?.issues) ? check.result.issues : null;
  const version = typeof check?.result?.version === "string" ? check.result.version : null;
  const explanationSource = ({
    external: "外部解释",
    local_rules: "本地确定性说明",
    synthetic_stub: "合成测试替身",
    test_transport: "模拟传输",
  } as Record<string, string>)[String(explanation?.result?.source)] ?? "解释来源未记录";
  return <div className="evaluation-dimensions">
    <section aria-label="来源正确">
      <h3>来源正确</h3>
      <StatusTag status={source?.matches_evidence ? "success" : "warning"}>
        {source?.matches_evidence ? "输入摘要匹配" : source ? "输入摘要未能匹配" : "来源证据缺口"}
      </StatusTag>
      <p>{source?.matches_evidence
        ? "运行证据的输入及保存摘要与原影像记录一致。核对范围是本次影像和证据快照。"
        : "缺少可与本次证据快照匹配的影像来源。可查看已记录的模型与快照字段。"}</p>
    </section>
    <section aria-label="解释忠实">
      <h3>解释忠实</h3>
      <StatusTag status={issues === null || issues.length ? "warning" : "success"}>
        {issues === null ? check?.status === "failed" ? "工程核对失败" : "工程核对结果缺口"
          : issues.length ? `工程核对有 ${issues.length} 条提示` : "工程核对无规则提示"}
      </StatusTag>
      <p>{explanationSource}{version ? ` · ${version}` : ""}。工程规则检查引用、标签、分数及文本缺失或数字提示。语义忠实度需另行核验。</p>
      {evidence?.is_synthetic && <p>本次记录只用于合成流程验证。</p>}
    </section>
    <section aria-label="医学评价">
      <h3>医学评价</h3>
      <StatusTag status="warning">医学评价证据缺口</StatusTag>
      <p>当前没有与本次视觉模型及预处理绑定的医学评价。样例原标注用于学习对照，单图分数和工程核对无法验证医学表现。</p>
    </section>
  </div>;
}

export function EvaluationTable({ run }: { run?: ResearchEvaluationRun }) {
  const scope = researchScope(run);
  const sample = run?.evidence_source?.matches_evidence && !run.evidence?.is_synthetic ? run.sample_learning : undefined;
  const rows = Object.entries(canonicalLabels).map(([reference, label]) => {
    const matching = sample?.source_labels.filter(item => item.reference === reference) ?? [];
    const evidence = run?.evidence?.items.filter(item => item.reference === reference) ?? [];
    const value = evidence.length === 1 && evidence[0].label === label ? evidence[0].score : null;
    const score = typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1 ? value : null;
    const annotation = matching.map(item => item.name).join("、");
    return {
      reference,
      task: `${label}（${reference}）`,
      source: annotation && sample ? <>{sample.source_name} · {sample.source_entry}</>
        : run?.evidence ? "本次 Evidence；未登记独立评价来源" : "未登记评价来源",
      scope,
      finding: <>
        {score !== null && <span>本图分数 {score.toFixed(4)}。 </span>}
        {run && score === null && <span>本图分数缺失。 </span>}
        {annotation ? <span>源标注含 {annotation}，仅供对照。 </span>
          : sample && <span>本项无可对照原标注。 </span>}
        <span>独立医学评价缺口。</span>
      </>,
    };
  });
  return <div className="evaluation-table">
    {run?.evidence && <p>本次模型 {run.evidence.model_version || "未记录"} · 预处理 {run.evidence.preprocessing_version || "未记录"}</p>}
    <div className="evaluation-desktop">
      <Table dataSource={rows} rowKey="reference" size="small" pagination={false} columns={[
        { title: "评价任务", dataIndex: "task", width: "19%", ellipsis: false },
        { title: "来源", dataIndex: "source", width: "25%", ellipsis: false },
        { title: "数据范围", dataIndex: "scope", width: "22%", ellipsis: false },
        { title: "结果或缺口", dataIndex: "finding", width: "34%", ellipsis: false },
      ]} />
    </div>
    <ul className="evaluation-mobile" aria-label="逐项评价">
      {rows.map(row => <li key={row.reference}>
        <h3>{row.task}</h3>
        <dl>
          <dt>来源</dt><dd>{row.source}</dd>
          <dt>数据范围</dt><dd>{row.scope}</dd>
          <dt>结果或缺口</dt><dd>{row.finding}</dd>
        </dl>
      </li>)}
    </ul>
  </div>;
}
