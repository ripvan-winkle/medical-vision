import { useState, type ReactNode } from "react";
import { Button } from "../ui-contract/components";

export function ReportDetail({ label, paper, children }: { label: string; paper: boolean; children: ReactNode }) {
  const [expanded, setExpanded] = useState(false);
  return <section className="report-detail">
    <Button type="link" className="report-detail-toggle report-controls" aria-expanded={expanded}
      onClick={() => setExpanded(value => !value)}>{label}</Button>
    <div className={paper || expanded ? "report-detail-content" : "report-detail-content report-detail-collapsed"}>
      {children}
    </div>
  </section>;
}
