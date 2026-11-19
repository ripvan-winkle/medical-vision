import type { ReportSnapshot } from "./reportSnapshot";

export const reportSections = {
  image: "保存影像",
  evidence: "五项结果",
  explanation: "解释",
  opinions: "个人意见",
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

export function exportSnapshot(report: ReportSnapshot, selection: ReportPresentation) {
  return {
    ...report,
    presentation: {
      schema: "medical-vision-report-presentation/0.2",
      sections: allSections.filter(section => selection.sections.includes(section)),
      summaryItemIds: selection.sections.includes("summary")
        ? (report.summary ?? []).filter(item => selection.summaryItemIds.includes(item.id)).map(item => item.id)
        : [],
    },
  };
}
