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

export function GenerationSources({ evidence, onEvidence, evidenceTitle = "本次 Evidence" }: {
  evidence: GenerationEvidence[];
  onEvidence?: (reference: string, trigger: HTMLElement) => void;
  evidenceTitle?: string;
}) {
  if (!evidence.length) return null;
  return <div className="generation-sources">
    <section aria-label={evidenceTitle}>
      <h4>{evidenceTitle}</h4>
      <ul>{evidence.map(item => <li key={item.reference}>
        {item.label}（{item.reference}） · {item.score === null ? "缺失" : String(item.score)}
        {onEvidence && <Button type="link" size="small" onClick={event => onEvidence(item.reference, event.currentTarget)}>查看 {item.reference} 依据</Button>}
      </li>)}</ul>
    </section>
  </div>;
}
