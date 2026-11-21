export const analysisLabels = {
  unrun: "未运行", queued: "等待", running: "处理中", succeeded: "已完成", failed: "失败", interrupted: "中断",
};
export const reviewLabels = { unsaved: "未保存版本", unreviewed: "未复核", partial: "部分复核", complete: "全部已复核" };
export const sourceLabels = { sample: "样例", upload: "上传" };
export const sortLabels = {
  created_desc: "创建时间 · 最新", created_asc: "创建时间 · 最早",
  updated_desc: "更新时间 · 最新", updated_asc: "更新时间 · 最早",
  saved_desc: "最近保存 · 最新", saved_asc: "最近保存 · 最早",
};
export const filterKeys = ["q", "analysis", "review", "source", "start", "end"] as const;
export type FilterKey = typeof filterKeys[number];
export type Filters = Record<FilterKey, string>;
export function readFilters(query: URLSearchParams): Filters {
  return {q:query.get("q") || "", analysis:query.get("analysis") || "", review:query.get("review") || "",
    source:query.get("source") || "", start:query.get("start") || "", end:query.get("end") || ""};
}
function midnight(day: string, advance: number): string {
  if (!/^\d{4}-\d\d-\d\d$/.test(day)) throw new Error("请输入有效的创建日期。");
  const [year,month,date] = day.split("-").map(Number);
  const value = new Date(0);
  value.setFullYear(year,month-1,date);
  value.setHours(0,0,0,0);
  if (year < 1 || value.getFullYear() !== year || value.getMonth() !== month-1 || value.getDate() !== date)
    throw new Error("请输入有效的创建日期。");
  if (advance) value.setDate(value.getDate()+advance);
  return value.toISOString();
}
export function applyFilters(query: URLSearchParams, filters?: Filters): URLSearchParams {
  const result = new URLSearchParams();
  for (const key of ["mode","sort"]) {
    // Keep navigation context, even when repairing an invalid filter.
    const value = query.get(key);
    if (key === "mode" && value === "archived" || key === "sort" && value && Object.hasOwn(sortLabels,value))
      result.set(key,value);
  }
  if (!filters) return result;
  if (filters.start && filters.end && filters.start > filters.end) throw new Error("起日不能晚于止日。");
  const keyword = filters.q.trim();
  const characters = Array.from(keyword);
  if (characters.length > 80 || characters.some(char => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127))
    throw new Error("搜索关键词须为 80 个字符以内，且不能含控制字符。");
  for (const key of filterKeys) {
    const value = key === "q" ? keyword : filters[key];
    if (value) result.set(key, value);
  }
  const existing = readFilters(query);
  const unchangedDates = filters.start === existing.start && filters.end === existing.end;
  const existingZone = unchangedDates ? query.get("zone") : null;
  if (filters.start) result.set("from", (existingZone && query.get("from")) || midnight(filters.start,0));
  if (filters.end) result.set("until", (existingZone && query.get("until")) || midnight(filters.end,1));
  if (filters.start || filters.end) result.set("zone", existingZone || Intl.DateTimeFormat().resolvedOptions().timeZone);
  return result;
}

export function withRecordList(path: string, query: string) {
  return `${path}?${new URLSearchParams({ records: query })}`;
}

export function recordListPath(search: string) {
  const query = new URLSearchParams(search).get("records");
  if (query === null) return undefined;
  return query ? `/records?${query}` : "/records";
}

export function carryRecordList(path: string, search: string) {
  const query = new URLSearchParams(search).get("records");
  return query === null ? path : withRecordList(path, query);
}
