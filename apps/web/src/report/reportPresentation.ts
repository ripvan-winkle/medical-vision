import type { ReportSnapshot } from "./reportSnapshot";

export const reportSections = {
  image: "保存影像",
  source: "影像来源和模型",
  evidence: "五项结果和复核",
  note: "总体备注",
  summary: "研究摘要",
  check: "工程核对详情",
} as const;

export type ReportSection = keyof typeof reportSections;
export type ReportPresentation = { sections: ReportSection[]; summaryItemIds: string[] };
const allSections = Object.keys(reportSections) as ReportSection[];

export function presentationKey(owner: string, report: ReportSnapshot) {
  const {runId, revisionId, attemptId} = report.binding;
  return "vision-report-presentation:" + JSON.stringify([owner,runId,revisionId,attemptId]);
}

export function fullPresentation(report: ReportSnapshot): ReportPresentation {
  return {sections: allSections, summaryItemIds: (report.summary ?? []).map(item => item.id)};
}

export function readPresentation(key: string, report: ReportSnapshot): ReportPresentation {
  const defaults = fullPresentation(report);
  try {
    const saved = JSON.parse(sessionStorage.getItem(key) ?? "null");
    if (Array.isArray(saved?.sections) && Array.isArray(saved?.summaryItemIds)) {
      return {
        sections: defaults.sections.filter(section => saved.sections.includes(section)),
        summaryItemIds: defaults.summaryItemIds.filter(id => saved.summaryItemIds.includes(id)),
      };
    }
  } catch { /* Selection remains usable in memory. */ }
  return defaults;
}

export function exportSnapshot(report: ReportSnapshot, selection: ReportPresentation) {
  return {
    ...report,
    presentation: {
      schema: "medical-vision-report-presentation/0.1",
      sections: allSections.filter(section => selection.sections.includes(section)),
      summaryItemIds: selection.sections.includes("summary")
        ? (report.summary ?? []).filter(item => selection.summaryItemIds.includes(item.id)).map(item => item.id)
        : [],
    },
  };
}
