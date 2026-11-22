import { Button } from "./ui-contract/components";

export type GenerationMode = "local" | "qwen" | "knowledge";
export type GenerationOrigin = "isolated" | "external";
export type ModeStatus = "not_configured" | "approval_required" | "isolated" | "ready";
export type GenerationEvidence = { reference: string; label: string; score: number | null };
export type Literature = {
  id: string; display_id?: string; title: string; excerpt?: string; url: string; version: string; location?: string;
  authors?: string | null; license_url?: string | null; upstream_version?: string | null;
};
export const generationModeLabels = { local: "本机规则", qwen: "Qwen", knowledge: "知识增强" };
export const generationErrors: Record<string, string> = {
  not_configured: "服务未配置，可使用本机规则",
  not_authorized: "本轮未获得有效许可，可使用本机规则",
  timeout: "服务响应超时",
  provider_error: "服务暂不可用",
  receipt_not_found: "知识服务未找到原操作回执",
  invalid_output: "生成正文或引用未通过核对",
  no_evidence: "本次缺少可用分数",
  source_changed: "资料或会话已变化",
};

export function GenerationSources({ evidence, literature, noHits, onEvidence, onLiterature, evidenceTitle = "本次 Evidence" }: {
  evidence: GenerationEvidence[];
  literature: Literature[];
  noHits?: boolean;
  onEvidence?: (reference: string, trigger: HTMLElement) => void;
  onLiterature?: (citation: Literature) => void;
  evidenceTitle?: string;
}) {
  return <div className="generation-sources">
    {!!evidence.length && <section aria-label={evidenceTitle}>
      <h4>{evidenceTitle}</h4>
      <ul>{evidence.map(item => <li key={item.reference}>
        {item.label}（{item.reference}） · {item.score === null ? "缺失" : String(item.score)}
        {onEvidence && <Button type="link" size="small" onClick={event => onEvidence(item.reference, event.currentTarget)}>查看 {item.reference} 依据</Button>}
      </li>)}</ul>
    </section>}
    {(!!literature.length || noHits) && <section aria-label="获准文献">
      <h4>获准文献</h4>
      {noHits && <p>本轮没有可引用的文献。</p>}
      {literature.map(item => <div key={item.id}>
        <p><strong>[{item.display_id ?? item.id}] {item.title}</strong> · {item.version}{item.location && ` · ${item.location}`}</p>
        {onLiterature
          ? <Button type="link" onClick={() => onLiterature(item)}>查看原文 {item.display_id ?? item.id}</Button>
          : <>{item.excerpt && <blockquote>{item.excerpt}</blockquote>}
            {item.url.startsWith("https://") && <a href={item.url} target="_blank" rel="noopener noreferrer">查看出处</a>}</>}
      </div>)}
    </section>}
  </div>;
}
