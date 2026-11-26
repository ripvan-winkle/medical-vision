import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import { Drawer, Empty, Tooltip } from "antd";
import { ArrowUpOutlined, BookOutlined, CopyOutlined, LoadingOutlined, ThunderboltOutlined } from "@ant-design/icons";
import { Link } from "react-router";
import { useDraftMemory } from "./DraftMemory";
import { SummaryButton } from "./SummaryButton";
import { summaryItemLabel } from "./SummaryList";
import { request } from "./identity";
import { Alert, Button, Disclosure, Input, Select, SurfaceCard, Tag } from "./ui-contract/components";
import "./followups.css";
import { FollowupSources } from "./FollowupSources";
import { canonicalLabels } from "./Review";
import { E3Pilot, E3PilotMessage, type PilotTurn } from "./E3Pilot";
import { GenerationSources, generationErrors, generationModeLabels, type GenerationEvidence,
  type GenerationMode, type GenerationOrigin, type Literature, type ModeStatus } from "./GenerationSources";
import { GroundedFollowups } from "./GroundedFollowups";
import type { FrozenQuote, QuoteRequest } from "./QuoteSelection";
import type { OverviewQuestion } from "./ResultOverview";
import { SampleLearningDetails, type SampleLearning } from "./SampleLearning";
type Turn = {
  id: string;
  operation_id: string;
  created_at?: string;
  retry_of?: string;
  question: string;
  status: string;
  quotes?: FrozenQuote[];
  run_id?: string;
  run_number?: number;
  base?: string;
  body_key?: string;
  label?: string;
  source?: "local" | "legacy" | "e3";
  e3?: PilotTurn;
  requested_mode?: GenerationMode;
  generation_contract?: "five-label-v1";
  vision_knowledge?: boolean;
  can_continue?: boolean;
  can_recover_receipt?: boolean;
  receipt_recheck_at?: string;
  receipt_unconfirmed?: boolean;
  receipt_recovery?: { original_error_code: string; original_finished_at: string; recovered_at: string };
  knowledge_source?: "milvus" | "parent_recheck" | "empty_scope" | null;
  executed_mode?: GenerationMode | null;
  generation_origin?: GenerationOrigin | null;
  local_fallback?: { error_code: "invalid_output"; rejection_detail: string };
  error_code?: string | null;
  answer: { text: string; references: string[]; sample_source?: SampleLearning;
    knowledge_refs?: { reference: string }[]; evidence?: GenerationEvidence[]; literature?: Literature[];
    concepts?: { label: string; text: string }[]; zero_hits?: boolean } | null;
};
const messageTime = new Intl.DateTimeFormat("zh-CN", { dateStyle: "short", timeStyle: "short", hour12: false });

function MessageTime({ value }: { value?: string }) {
  if (!value || !Number.isFinite(Date.parse(value))) return null;
  return <time className="followup-message-time" dateTime={value}>{messageTime.format(new Date(value))}</time>;
}

function canSummarizeAnswer(turn: Turn) {
  const answer = turn.answer;
  return turn.status === "succeeded" && turn.source !== "legacy" &&
    Boolean(answer?.text.trim() && !answer.text.includes("超出") &&
      answer.references.length && answer.references.every(reference =>
        /^E[1-5]$/.test(reference) || (
          /^K[1-9]$/.test(reference) && answer.knowledge_refs?.some(source => source.reference === reference)
        ),
      ));
}

function CopyAnswerButton({ answer }: { answer: string }) {
  const [status, setStatus] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(answer);
      setStatus("已复制回答");
    } catch {
      setStatus("复制失败，请选中回答正文复制");
    }
  }

  return <span className="followup-copy-answer">
    <Tooltip title="复制回答">
      <Button type="text" size="small" icon={<CopyOutlined />} aria-label="复制回答" onClick={() => void copy()} />
    </Tooltip>
    <span role="status">{status}</span>
  </span>;
}

type Response = { run_id: string; base: string; label: string; body_key: string; read_only?: boolean; sample_questions?: string[]; items: Turn[] };
type Bases = {
  run_id: string;
  current: { key: string; revision: number } | null;
  history: { key: string; revision: number }[];
};
type RecordPage = { record_id: string; items: Turn[]; next_cursor: string | null };
type Marker = { key: string; question: string; mode?: GenerationMode; reference?: string; quotes?: QuoteRequest[];
  generationContract?: "five-label-v1";
  parent?: string;
  visionKnowledge?: boolean;
};
type QuoteDetail = FrozenQuote & { body: string };
type LiteratureResult = { citation: Literature; error?: string };
function readMarker(k: string): Marker | null {
  try {
    const m = JSON.parse(sessionStorage.getItem(k) || "null");
    return typeof m?.key === "string" && typeof m?.question === "string"
      ? m
      : null;
  } catch {
    return null;
  }
}
function writeMarker(k: string, m: Marker | null) {
  try {
    if (m) sessionStorage.setItem(k, JSON.stringify(m));
    else sessionStorage.removeItem(k);
    return true;
  } catch {
    return false;
  }
}
export function Followups({
  runId,
  ready,
  recordId,
  isE3PilotSample = false,
  incomingQuote,
  onQuoteReceived,
  onEvidence,
  onIdentityFailure,
  conversationOpen = true,
  compact = false,
  editingNotice,
  questionTarget,
  questionLaunch,
  overviewQuestion,
  clearOverviewQuestion,
  draftStatus,
  formalStatus,
  onSent,
  onOpenReviewRecords,
}: {
  runId: string;
  ready: boolean;
  recordId?: string;
  isE3PilotSample?: boolean;
  incomingQuote?: QuoteRequest | null;
  onQuoteReceived?: () => void;
  onEvidence: (r: string) => void;
  onIdentityFailure: (r: "401" | "503") => void;
  conversationOpen?: boolean;
  compact?: boolean;
  editingNotice?: string;
  questionTarget?: string | null;
  questionLaunch?: number;
  overviewQuestion?: OverviewQuestion | null;
  clearOverviewQuestion?: () => void;
  draftStatus?: string;
  formalStatus?: string;
  onSent?: () => void;
  onOpenReviewRecords?: () => void;
}) {
  const memory = useDraftMemory(),
    active = memory ? memory.active && !!memory.owner : true,
    owner = memory?.owner ?? "standalone",
    epoch = memory?.epoch ?? 0;
  const sessionManaged = Boolean(memory);
  const basisKey = `vision-followup-base:${owner}:${runId}`;
  const [, setRecordsRevision] = useState(0);
  useEffect(() => {
    const changed = () => setRecordsRevision(value => value + 1);
    window.addEventListener("vision-summary-updated", changed);
    return () => window.removeEventListener("vision-summary-updated", changed);
  }, []);
  const draft = active ? memory?.drafts.get(runId) : undefined;
  const savedRecords = draft?.owner === owner ? draft.content.summary ?? [] : [];

  const [base, setBase] = useState(() => {
      try {
        return sessionStorage.getItem(basisKey) || "machine";
      } catch {
        return "machine";
      }
    }),
    [question, setQuestion] = useState(""),
    [reload, setReload] = useState(0),
    [busy, setBusy] = useState<string | null>(null),
    [notice, setNotice] = useState("");
  const [mode, setMode] = useState<GenerationMode | null>(null);
  const [parentTurn, setParentTurn] = useState<{ scope: string; operation: string; question: string }>();
  const [knowledgeOpen, setKnowledgeOpen] = useState(false);
  const [modeProfile, setModeProfile] = useState<{ scope: string; value?: Partial<Record<GenerationMode, ModeStatus>>; failed?: boolean; e3?: boolean; visionKnowledge?: boolean; invited?: boolean; knowledgeRequired?: boolean; events?: boolean }>();
  const [modeRefresh, setModeRefresh] = useState(0);
  const recordScope = JSON.stringify([owner, epoch, recordId, runId]);
  const profile = modeProfile?.scope === recordScope ? modeProfile : undefined;
  const composerCapability = JSON.stringify([owner, runId, recordId]);
  const [fiveLabelScope, setFiveLabelScope] = useState<string>();
  const fiveLabel = fiveLabelScope === composerCapability;
  const invitedLearning = profile?.invited === true && fiveLabel;
  const qwenAvailable = profile?.value?.qwen === "ready" || profile?.value?.qwen === "isolated";
  const knowledgeRequired = profile?.knowledgeRequired === true;
  const plannedMode = knowledgeRequired ? "knowledge" : mode ?? (fiveLabel && (!invitedLearning || qwenAvailable) ? "qwen" : "local");
  const normalizedQuestion = question.normalize("NFKC").toUpperCase();
  const sizeQuestion = /多大|大小|直径|尺寸|长径|多少(?:毫米|厘米)|多(?:长|宽)/.test(normalizedQuestion)
    && !/分数|读数|模型响应|原值|概率/.test(normalizedQuestion);
  const imageMeasurement = /本图|图上|片上|(?:这|该|此|本)[张幅]|当前(?:胸片|影像|图片)|本次(?:胸片|影像|运行)/.test(normalizedQuestion);
  const statedLabels = new Set(normalizedQuestion.match(/(?<![A-Z0-9])E\d+/g) ?? []);
  for (const [reference, label] of Object.entries(canonicalLabels)) {
    if (normalizedQuestion.includes(label)) statedLabels.add(reference);
  }
  const remoteSize = fiveLabel && statedLabels.size === 1 && statedLabels.has("E5") &&
    (plannedMode === "qwen" || plannedMode === "knowledge" && profile?.visionKnowledge);
  const localSizeQuestion = sizeQuestion && (imageMeasurement || !remoteSize);
  const localClinical = invitedLearning && /确诊|诊断|治疗|用药|手术|患病概率|患病率|(?:我|患者|病人).{0,10}(?:是不是|是否|得了|有气胸)|(?:这|该|本)(?:张|图|片).*气胸/.test(normalizedQuestion);
  const selectedMode = !knowledgeRequired && (localClinical || localSizeQuestion && !invitedLearning) ? "local" : plannedMode;
  const [quotes, setQuotes] = useState<QuoteRequest[]>([]);
  const [quoteDetail, setQuoteDetail] = useState<{ status: "loading" | "failed" | "ready"; value?: QuoteDetail } | null>(null);
  const quoteRequest = useRef<AbortController | null>(null);
  const quoteTrigger = useRef<HTMLElement | null>(null);
  const retryKeys = useRef(new Map<string, string>());
  const [recordPage, setRecordPage] = useState<{ scope: string; value?: RecordPage; error?: boolean }>();
  const [olderPages, setOlderPages] = useState<{ scope: string; pages: RecordPage[] }>();
  const [recordRefresh, setRecordRefresh] = useState(0);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const recordAction = useRef<AbortController | null>(null);
  const recordRoot = `/api/research-runs/${runId}/record-followups`;
  const refreshRecord = useCallback(() => {
    recordAction.current?.abort();
    recordAction.current = null;
    setLoadingOlder(false);
    setOlderPages(undefined);
    setRecordPage(previous => previous?.value ? {
      ...previous, value: { ...previous.value, items: previous.value.items.filter(turn => turn.source !== "e3") },
    } : previous);
    setRecordRefresh(value => value + 1);
  }, []);
  const refreshConversation = useCallback(() => {
    refreshRecord();
    setReload(value => value + 1);
  }, [refreshRecord]);
  useEffect(() => {
    if (sessionManaged || !active || !recordId || !conversationOpen) return;
    window.addEventListener("focus", refreshRecord);
    return () => window.removeEventListener("focus", refreshRecord);
  }, [sessionManaged, active, recordId, conversationOpen, refreshRecord]);
  const recordTimeline = active && recordPage?.scope === recordScope ? recordPage : undefined;
  const older = olderPages?.scope === recordScope ? olderPages.pages : [];
  const olderCursor = older.length ? older[older.length - 1].next_cursor : recordTimeline?.value?.next_cursor;
  const recordTurns = [...(recordTimeline?.value?.items ?? []), ...older.flatMap(page => page.items)];
  const superseded = new Set(recordTurns.map(turn => turn.retry_of));
  const recordItems = [...new Map(recordTurns.reverse().map(turn => [`${turn.source ?? "local"}:${turn.id}`, turn])).values()]
    .filter(turn => turn.source !== "local" || !superseded.has(turn.id))
    .sort((a, b) => (a.created_at ?? "").localeCompare(b.created_at ?? "") || a.id.localeCompare(b.id));
  useEffect(() => {
    if (!incomingQuote) return;
    if (quotes.length >= 5) setNotice("每个问题最多可引用五段文字。");
    else if (!quotes.some(quote => JSON.stringify(quote) === JSON.stringify(incomingQuote))) {
      setQuotes(items => [...items, incomingQuote]);
      if (incomingQuote.run_id === runId && incomingQuote.kind === "body") {
        setBase(incomingQuote.base);
        if (/^E[1-5]$/.test(incomingQuote.reference)) setOwnReference(incomingQuote.reference);
        clearOverviewQuestion?.();
      }
    }
    onQuoteReceived?.();
  }, [clearOverviewQuestion, incomingQuote, onQuoteReceived, quotes, runId]);
  useEffect(() => () => {
    quoteRequest.current?.abort();
    recordAction.current?.abort();
    recordAction.current = null;
  }, [active, recordScope]);
  useEffect(() => {
    if (!active || !recordId || !conversationOpen) return;
    const controller = new AbortController();
    void request<RecordPage>(recordRoot, { signal: controller.signal }).then(value => {
      if (controller.signal.aborted) return;
      if (value.record_id !== recordId || !Array.isArray(value.items)) throw Error("scope");
      setRecordPage(previous => {
        const boundary = value.items[value.items.length - 1];
        const old = previous?.scope === recordScope ? previous.value : undefined;
        if (!old || !boundary || !value.next_cursor) return { scope: recordScope, value };
        const displaced = old.items.filter(item => item.source !== "e3" && (
          (item.created_at ?? "") < (boundary.created_at ?? "") ||
          (item.created_at === boundary.created_at && item.id < boundary.id)));
        return { scope: recordScope, value: {
          ...value, items: [...value.items, ...displaced],
          next_cursor: displaced.length ? old.next_cursor : value.next_cursor,
        } };
      });
    }).catch(error => {
      if (controller.signal.aborted) return;
      if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      else setRecordPage(previous => ({
        scope: recordScope, error: true,
        value: previous?.scope === recordScope && previous.value ? {
          ...previous.value, items: previous.value.items.filter(turn => turn.source !== "e3"),
        } : undefined,
      }));
    });
    return () => controller.abort();
  }, [active, conversationOpen, recordId, recordRoot, recordScope, recordRefresh, reload, onIdentityFailure]);
  useEffect(() => {
    if (!active || !ready || !recordId || !conversationOpen) return;
    const controller = new AbortController();
    void request<{ run_id: string; modes: Record<"qwen" | "knowledge", ModeStatus>; e3_pilot?: boolean; composer?: string; vision_knowledge?: boolean; invited_learning?: boolean; knowledge_required?: boolean; followup_events?: boolean }>(
      `/api/research-runs/${runId}/followup-modes`, { signal: controller.signal },
    ).then(response => {
      if (controller.signal.aborted) return;
      const statuses: ModeStatus[] = ["ready", "isolated", "not_configured", "approval_required"];
      if (response.run_id !== runId || !statuses.includes(response.modes?.knowledge) ||
        !statuses.includes(response.modes?.qwen)) throw Error("scope");
      if (response.composer === "five-label-v1") setFiveLabelScope(composerCapability);
      setModeProfile({ scope: recordScope, value: response.modes, e3: response.e3_pilot === true,
        visionKnowledge: response.vision_knowledge === true, invited: response.invited_learning === true,
        knowledgeRequired: response.knowledge_required === true,

        events: response.followup_events === true });
    }).catch(error => {
      if (controller.signal.aborted) return;
      if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      else setModeProfile(previous => previous?.scope === recordScope
        ? { ...previous, value: { qwen: previous.value?.qwen }, e3: false, failed: true }
        : { scope: recordScope, failed: true });
    });
    return () => controller.abort();
  }, [active, ready, recordId, runId, recordScope, composerCapability, conversationOpen, reload, modeRefresh, onIdentityFailure]);
  async function readOlder() {
    if (!olderCursor || recordAction.current) return;
    const controller = new AbortController();
    recordAction.current = controller;
    setLoadingOlder(true);
    try {
      const value = await request<RecordPage>(`${recordRoot}?cursor=${encodeURIComponent(olderCursor)}`, { signal: controller.signal });
      if (controller.signal.aborted) return;
      if (value.record_id !== recordId || !Array.isArray(value.items)) throw Error("scope");
      setOlderPages({ scope: recordScope, pages: [...older, value] });
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      else setNotice("更早的对话暂未读取，请重试。");
    } finally {
      if (recordAction.current === controller) {
        recordAction.current = null;
        setLoadingOlder(false);
      }
    }
  }
  async function openQuote(turn: Turn, index: number, trigger: HTMLElement) {
    quoteRequest.current?.abort();
    const controller = new AbortController();
    quoteRequest.current = controller;
    quoteTrigger.current = trigger;
    setQuoteDetail({ status: "loading" });
    try {
      const response = await request<{ quote: QuoteDetail }>(
        `/api/research-runs/${turn.run_id ?? runId}/followups/${turn.id}/quotes/${index}`, { signal: controller.signal },
      );
      if (controller.signal.aborted) return;
      const { quote } = response;
      if (!quote || quote.record_id !== recordId || typeof quote.body !== "string" ||
          Array.from(quote.body).slice(quote.start, quote.end).join("") !== quote.text) throw Error("source");
      setQuoteDetail({ status: "ready", value: quote });
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      else setQuoteDetail({ status: "failed" });
    }
  }
  const [sampleSource, setSampleSource] = useState<{ scope: string; sample: SampleLearning } | null>(null);
  const [evidenceSource, setEvidenceSource] = useState<{ scope: string; run: string; base: string; bodyKey: string; reference: string } | null>(null);
  const [source, setSource] = useState<{
    scope: string;
    turn: Turn;
    reference: string;
    status: "loading" | "failed" | "ready";
    snapshot?: {
      reference: string;
      corpus_version: string;
      catalog_sha256: string;
      entry: {
        excerpt: { text: string };
        source: {
          title: string;
          organization: string;
          version: string;
          location: string;
          url: string;
        };
        license: { name: string; url: string };
      };
    };
  } | null>(null);
  const sourceRequest = useRef<AbortController | null>(null);
  const literatureRequest = useRef<AbortController | null>(null);
  const literatureTrigger = useRef<HTMLElement>(null);
  const [literatureSource, setLiteratureSource] = useState<{
    scope: string; entries?: LiteratureResult[];
  } | null>(null);
  const focusedOverview = useRef<OverviewQuestion | null>(null);
  const [state, setState] = useState<{
      scope: string;
      status: "loading" | "failed" | "ready";
      value?: Response;
    } | null>(null),
    [versions, setVersions] = useState<{
      scope: string;
      items: { id: string; number: number }[];
      failed: boolean;
    } | null>(null);
  const [activeReference, setOwnReference] = useState<string | null>(null);
  const [compactSubmission, setCompactSubmission] = useState<string | null>(null);
  const [sending, setSending] = useState<{
    scope: string; id: string; question: string; mode?: GenerationMode; acknowledged?: boolean;
  } | null>(null);
  const compactResponse = useRef<HTMLElement>(null);
  function clearComposer() {
    setQuestion("");
    setQuotes([]);
    setNotice("");
  }
  useEffect(() => {
    setCompactSubmission(null);
    setOwnReference(questionTarget && /^E[1-5]$/.test(questionTarget) ? questionTarget : null);
    setQuestion("");
    setNotice("");
  }, [questionTarget, questionLaunch]);
  const [draftChoices, setDraftChoices] = useState<{
    scope: string;
    data: Bases | null;
  }>();
  const draftScope = JSON.stringify([owner, epoch, runId, draftStatus]);
  useEffect(() => {
    if (!memory || !active || !ready || !conversationOpen) return;
    const controller = new AbortController();
    void request<Bases>(
      `/api/research-runs/${runId}/followup-bases`, {signal:controller.signal},
    ).then(value => {
      if (controller.signal.aborted) return;
      if (value.run_id !== runId) throw Error("scope");
      setDraftChoices({scope:draftScope,data:value});
    }).catch(error => {
      if (controller.signal.aborted) return;
      if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      else setDraftChoices({scope:draftScope,data:null});
    });
    return () => controller.abort();
  }, [!!memory,active,ready,conversationOpen,runId,draftScope,reload,onIdentityFailure]);
  const scope = JSON.stringify([owner, epoch, runId, base]),
    markerKey = `vision-followup:${owner}:${runId}:${base}`,
    root = `/api/research-runs/${runId}/followups`,
    action = useRef<AbortController | null>(null);
  useEffect(
    () => () => {
      action.current?.abort();
      action.current = null;
      sourceRequest.current?.abort();
      literatureRequest.current?.abort();
    },
    [scope, active],
  );
  useEffect(() => {
    if (!active || !ready) return;
    const c = new AbortController();
    void (async () => {
      try {
        let cursor: string | null = null,
          items: { id: string; number: number }[] = [];
        do {
          const page: {
            items: { id: string; number: number }[];
            next_cursor: string | null;
          } = await request(
            `/api/research-runs/${runId}/revisions${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`,
            { signal: c.signal },
          );
          if (!Array.isArray(page.items)) throw Error("invalid");
          items = [...items, ...page.items];
          cursor = page.next_cursor;
        } while (cursor && !c.signal.aborted);
        if (!c.signal.aborted)
          setVersions({
            scope: JSON.stringify([owner, epoch, runId]),
            items,
            failed: false,
          });
      } catch (e) {
        if (c.signal.aborted) return;
        if (e instanceof Error && e.message === "401") onIdentityFailure("401");
        else
          setVersions({
            scope: JSON.stringify([owner, epoch, runId]),
            items: [],
            failed: true,
          });
      }
    })();
    return () => c.abort();
  }, [active, ready, owner, epoch, runId, formalStatus, onIdentityFailure]);
  useEffect(() => {
    if (!active || !ready) return;
    const c = new AbortController();
    setState(prior => prior?.scope === scope && prior.status === "ready" ? prior : { scope, status: "loading" });
    void request<Response>(`${root}?base=${encodeURIComponent(base)}`, {
      signal: c.signal,
    })
      .then((value) => {
        if (c.signal.aborted) return;
        if (
          value.run_id !== runId ||
          value.base !== base ||
          !Array.isArray(value.items)
        )
          throw Error("invalid");
        setState({ scope, status: "ready", value });
        setSending(previous => previous?.scope === scope && previous.acknowledged ? null : previous);
        const marker = readMarker(markerKey);
        const accepted = marker && value.items.find(x => x.operation_id === marker.key);
        if (marker && accepted) {
          if (!marker.visionKnowledge || accepted.status !== "pending") writeMarker(markerKey, null);
          setParentTurn(previous => previous?.operation === marker.parent ? undefined : previous);
          if (!marker.visionKnowledge || accepted.status === "succeeded") {
            setQuestion(previous => previous.trim() === marker.question ? "" : previous);
            setQuotes(previous => JSON.stringify(previous) === JSON.stringify(marker.quotes ?? []) ? [] : previous);
          }
          setNotice("");
        } else if (marker) {
          setNotice("上次操作回执未确认，请先恢复原问题。");
        }
      })
      .catch((e) => {
        if (c.signal.aborted) return;
        setSending(previous => previous?.scope === scope && previous.acknowledged ? null : previous);
        if (e instanceof Error && e.message === "401") onIdentityFailure("401");
        else setState({ scope, status: "failed" });
      });
    return () => c.abort();
  }, [
    active,
    ready,
    scope,
    runId,
    base,
    reload,
    root,
    markerKey,
    onIdentityFailure,
  ]);
  const current = active && state?.scope === scope ? state : null,
    items = current?.value?.items ?? [],
    pending = items.some((x) => x.status === "pending");
  const composerScope = JSON.stringify([owner, runId, base]);
  const lastComposerScope = useRef<string | null>(null);
  const visibleTurns = recordId ? recordItems : items;
  const [streamPreview, setStreamPreview] = useState<{ scope: string; operation: string; text: string } | null>(null);
  const activeStreamTurn = items.find(turn =>
    (turn.status === "pending" && (turn.requested_mode === "qwen" || turn.requested_mode === "knowledge")) ||
    (turn.status === "awaiting_receipt" && turn.vision_knowledge));
  const streamOperation = activeStreamTurn?.operation_id ??
    (sending?.scope === scope && sending.acknowledged && sending.mode && sending.mode !== "local" ? sending.id : undefined);
  const streamBody = current?.value?.body_key;
  const streamEnabled = profile?.events === true;
  const settleStreamReceipt = useEffectEvent((operation: string, body: string) => {
    const turn = items.find(item => item.operation_id === operation);
    const original = turn?.question ?? (sending?.id === operation ? sending.question : "");
    return checkReceipt(operation, runId, base, body, original);
  });
  useEffect(() => {
    if (!streamEnabled || !active || !conversationOpen || !streamOperation || !streamBody || typeof EventSource === "undefined") return;
    const operation = streamOperation;
    const body = streamBody;
    const params = new URLSearchParams({ base, body_key: streamBody });
    const stream = new EventSource(`/api/research-runs/${runId}/followup-events/${streamOperation}?${params}`);
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    let disposed = false;
    let receiptStarted = false;
    async function readTerminal(attempt: number) {
      if (disposed) return;
      const settled = await settleStreamReceipt(operation, body);
      if (!settled && !disposed && attempt < 3) {
        retryTimer = setTimeout(() => void readTerminal(attempt + 1), 500 * 2 ** attempt);
      }
    }
    stream.onmessage = message => {
      let value: { operation_id?: string; status?: string; preview?: unknown };
      try {
        value = JSON.parse(message.data);
      } catch {
        return;
      }
      if (!value || value.operation_id !== streamOperation || value.status === "busy") return;
      if (value.status === "pending" && typeof value.preview === "string") {
        setStreamPreview({ scope, operation: streamOperation, text: value.preview });
      } else if (typeof value.status === "string") {
        stream.close();
        setStreamPreview(null);
        if (value.status === "receipt_ready") {
          if (!receiptStarted) {
            receiptStarted = true;
            void readTerminal(0);
          }
        } else refreshConversation();
      }
    };
    stream.onerror = () => {
      setStreamPreview(previous => previous?.scope === scope && previous.operation === streamOperation ? null : previous);
    };
    return () => {
      disposed = true;
      clearTimeout(retryTimer);
      stream.onmessage = null;
      stream.onerror = null;
      stream.close();
      setStreamPreview(previous => previous?.scope === scope && previous.operation === streamOperation ? null : previous);
    };
  }, [streamEnabled, active, conversationOpen, streamOperation, streamBody, base, runId, scope, refreshConversation]);
  const visibleSend = active && sending?.scope === scope &&
    !visibleTurns.some(turn => turn.operation_id === sending.id) ? sending : null;
  const conversationScroll = useRef<HTMLDivElement>(null);
  const followNewest = useRef(true);
  const newestTurn = visibleTurns.at(-1);
  useEffect(() => {
    const viewport = conversationScroll.current;
    if (conversationOpen && viewport && followNewest.current) viewport.scrollTop = viewport.scrollHeight;
  }, [conversationOpen, newestTurn?.id, newestTurn?.status, visibleSend?.id]);
  const completedCompactTurn = compact && conversationOpen && current?.status === "ready"
    ? visibleTurns.find(turn => turn.operation_id === compactSubmission && turn.status !== "pending")
    : undefined;
  useEffect(() => {
    if (!completedCompactTurn) return;
    const answer = compactResponse.current;
    const panel = answer?.closest<HTMLElement>(".followups");
    if (!answer || !panel) return;
    panel.scrollTop += answer.getBoundingClientRect().top - panel.getBoundingClientRect().top - 12;
    answer.focus({ preventScroll: true });
    setCompactSubmission(null);
  }, [completedCompactTurn]);
  const pollingRecord = recordTimeline?.value?.items.slice(0, 20).some(turn => turn.status === "pending");
  const choices = draftChoices?.scope === draftScope ? draftChoices.data : undefined;
  const draftBase = base.startsWith("draft:");
  const dirty = Boolean(memory?.drafts.get(runId)?.dirty);
  const readOnly = current?.value?.read_only || (draftBase && (choices?.current?.key !== base || dirty || Boolean(editingNotice)));
  if (current?.status === "ready") {
    if (!readOnly) lastComposerScope.current = composerScope;
    else if (lastComposerScope.current === composerScope && (!draftBase || choices !== undefined || current.value?.read_only || dirty || editingNotice))
      lastComposerScope.current = null;
  }
  const composerMounted = lastComposerScope.current === composerScope;
  function chooseBase(value: string) {
    clearOverviewQuestion?.();
    setBase(value);
    try { sessionStorage.setItem(basisKey, value); } catch { /* Current session retains the choice. */ }
    setNotice("");
  }
  useEffect(() => {
    if (!overviewQuestion) return;
    setOwnReference(overviewQuestion.reference);
    clearComposer();
    setBase("machine");
    try { sessionStorage.setItem(basisKey, "machine"); } catch { /* Current session retains the choice. */ }
  }, [basisKey, overviewQuestion]);
  useEffect(() => {
    if (compact || !overviewQuestion || !conversationOpen || base !== "machine" || readOnly ||
        current?.status !== "ready" || focusedOverview.current === overviewQuestion) return;
    const composer = document.getElementById("followup-question");
    if (!composer) return;
    composer.focus();
    focusedOverview.current = overviewQuestion;
  }, [base, compact, conversationOpen, current?.status, overviewQuestion, readOnly]);
  useEffect(() => {
    if ((!pending && !pollingRecord) || !active || !conversationOpen) return;
    const t = setTimeout(() => setReload((x) => x + 1), 1000);
    return () => clearTimeout(t);
  }, [pending, pollingRecord, active, conversationOpen, reload]);
  async function perform(path: string, body: object, key: string) {
    if (!active || action.current) return;
    const c = new AbortController();
    action.current = c;
    setBusy(scope);
    setNotice("");
    const marker = readMarker(markerKey);
    if (marker?.key === key) setSending({ scope, id: key, question: marker.question, mode: marker.mode });
    let acknowledged = false;
    try {
      await request(path, {
        method: "POST",
        headers: { "Idempotency-Key": key },
        body: JSON.stringify(body),
        signal: c.signal,
      });
      if (!c.signal.aborted) {
        acknowledged = true;
        setSending(previous => previous?.scope === scope && previous.id === key
          ? { ...previous, acknowledged: true } : previous);
        setReload((x) => x + 1);
      }
    } catch (e) {
      if (c.signal.aborted) return;
      if (e instanceof Error && e.message === "401") onIdentityFailure("401");
      else {
        const marker = readMarker(markerKey);
        if (marker?.mode !== "local" && marker?.key === key && e instanceof Error && ["403", "404", "409", "422"].includes(e.message)) {
          writeMarker(markerKey, null);
          setNotice("当前问题未获准发送，输入已保留。");
        } else setNotice("操作回执未确认，请重新读取会话。");
        setReload((x) => x + 1);
      }
    } finally {
      if (!acknowledged) setSending(previous => previous?.scope === scope && previous.id === key ? null : previous);
      if (action.current === c) {
        action.current = null;
        setBusy(null);
      }
    }
  }
  const modeStatus = profile?.value?.[plannedMode];
  const knowledgeScope = JSON.stringify([owner, runId, current?.value?.body_key]);
  const awaitingKnowledge = selectedMode === "knowledge" &&
    items.some(turn => turn.status === "awaiting_receipt");
  const recheckTurn = items.find(turn => turn.status === "awaiting_receipt" && turn.receipt_recheck_at);
  const recheckOperation = recheckTurn?.operation_id;
  const recheckAt = recheckTurn?.receipt_recheck_at;
  const automaticRecheck = useRef<string | undefined>(undefined);
  const parent = selectedMode === "knowledge" && parentTurn?.scope === knowledgeScope ? parentTurn : undefined;
  async function checkReceipt(
    operation: string, targetRun: string, targetBase: string, bodyKey: string, originalQuestion: string, recoverFailed = false,
  ) {
    if (!active) return true;
    if (action.current) return false;
    const controller = new AbortController();
    action.current = controller;
    setBusy(scope);
    try {
      const result = await request<{ operation_id: string; status: string; turn: Turn }>(
        `/api/research-runs/${targetRun}/followup-receipts/${operation}?${new URLSearchParams({
          base: targetBase, body_key: bodyKey, ...(recoverFailed ? { recover_failed: "true" } : {}),
        })}`, { signal: controller.signal, ...(recoverFailed ? { headers: { "X-Vision-Receipt-Action": "recover-failed" } } : {}) },
      );
      if (controller.signal.aborted) return true;
      if (result.operation_id !== operation || result.turn.operation_id !== operation) throw Error("binding");
      const mergeTurns = (turns: Turn[]) => turns.map(turn => turn.id === result.turn.id ? {
        ...turn, ...result.turn, receipt_recheck_at: result.turn.receipt_recheck_at,
        receipt_unconfirmed: result.turn.receipt_unconfirmed,
      } : turn);
      const merge = (value: RecordPage): RecordPage => ({ ...value, items: mergeTurns(value.items) });
      const sameConversation = targetRun === runId && targetBase === base && bodyKey === current?.value?.body_key;
      const currentTurn = sameConversation && items.some(turn => turn.id === result.turn.id);
      const recordedTurn = recordTurns.some(turn => turn.id === result.turn.id);
      if (sameConversation) {
        if ((result.status === "succeeded" || result.status === "failed") && readMarker(markerKey)?.key === operation) {
          writeMarker(markerKey, null);
        }
        setState(previous => previous?.scope === scope && previous.value
          ? { ...previous, value: { ...previous.value, items: mergeTurns(previous.value.items) } } : previous);
      }
      setRecordPage(previous => previous?.scope === recordScope && previous.value
        ? { ...previous, value: merge(previous.value) } : previous);
      setOlderPages(previous => previous?.scope === recordScope
        ? { ...previous, pages: previous.pages.map(merge) } : previous);
      if (result.status === "succeeded" && sameConversation) {
        setQuestion(previous => previous.trim() === originalQuestion ? "" : previous);
      }
      setNotice(result.status === "awaiting_receipt" || result.status === "pending"
        ? result.turn.receipt_unconfirmed ? "暂时无法确认原操作是否已受理，可以稍后查看同一回执。"
          : "原操作尚未返回终态，可以稍后再次查回执。"
        : recoverFailed && result.status === "failed" ? "原操作回执尚未通过核对，原失败记录已保留。" : "");
      if (!currentTurn && !recordedTurn) refreshConversation();
      return result.status !== "awaiting_receipt" && result.status !== "pending";
    } catch (error) {
      if (controller.signal.aborted) return true;
      if (error instanceof Error && error.message === "401") onIdentityFailure("401");
      else setNotice(error instanceof Error && error.message === "403"
        ? "本轮回执暂不可用或已撤权。" : "暂未查到原操作回执，请稍后再查。");
      return error instanceof Error && ["401", "403", "404", "409", "binding"].includes(error.message);
    } finally {
      if (action.current === controller) {
        action.current = null;
        setBusy(null);
      }
    }
  }
  const runAutomaticRecheck = useEffectEvent(() => {
    const bodyKey = current?.value?.body_key;
    if (!recheckOperation || !recheckAt || !bodyKey || !recheckTurn || action.current) return;
    automaticRecheck.current = recheckOperation;
    void checkReceipt(recheckOperation, runId, base, bodyKey, recheckTurn.question);
  });
  useEffect(() => {
    if (!active || !conversationOpen || busy || !recheckOperation || !recheckAt ||
        automaticRecheck.current === recheckOperation) return;
    const timer = setTimeout(runAutomaticRecheck, 31_000);
    return () => clearTimeout(timer);
  }, [active, conversationOpen, busy, recheckOperation, recheckAt, scope]);
  const modeReady = selectedMode === "local" || modeStatus === "isolated" || modeStatus === "ready";
  const modeNotice = fiveLabel && plannedMode === "local" ? "当前使用本机资料与规则。"
    : fiveLabel ? (
    modeStatus === "not_configured" ? `${generationModeLabels[selectedMode]}服务尚未配置，当前输入已保留。`
      : modeStatus === "approval_required" ? "当前模式尚无有效发送许可，输入和历史已保留。"
      : modeStatus === "isolated" ? "当前为隔离测试服务。"
      : !modeReady ? "正在核对当前模式的服务与许可。" : null
  ) : selectedMode === "local" ? (recordId && !profile?.value
    ? "当前使用本机资料与规则。暂未核实生成服务状态。" : null) : modeStatus === "not_configured"
    ? selectedMode === "knowledge" ? "知识服务尚未配置获准的专用身份。可用本机规则继续。" : "Qwen 尚未配置。可用本机规则继续。"
    : modeStatus === "approval_required" ? "本次运行尚无有效单轮许可。可用本机规则继续。"
    : modeStatus === "isolated" ? "当前为隔离测试服务。"
    : modeStatus === "ready" ? "发送前仍会核对本轮问题和资料范围的单独许可。"
    : "暂未核实服务状态。可重新读取会话。";
  const localAvailability = recordId && plannedMode === "local" && profile?.value
    ? (["qwen"] as const).flatMap(value => {
      const status = profile.value?.[value];
      return status === "not_configured" ? [`${generationModeLabels[value]}未配置`]
        : status === "approval_required" ? [`${generationModeLabels[value]}尚无发送许可`] : [];
    }) : [];
  const unresolved = readMarker(markerKey);
  function restoreUnresolved(marker: Marker) {
    clearOverviewQuestion?.();
    setOwnReference(marker.reference ?? null);
    setQuestion(marker.question);
    setMode(marker.mode ?? "local");
    setQuotes(marker.quotes ?? []);
    setParentTurn(marker.parent ? { scope: knowledgeScope, operation: marker.parent, question: "原知识轮次" } : undefined);
    setNotice("");
  }
  function send() {
    const q = question.trim();
    const bodyKey = current?.value?.body_key;
    if (readOnly || (!modeReady && !readMarker(markerKey)) || !bodyKey || !q || q.length > 500 ||
      visibleSend || pending || awaitingKnowledge || busy === scope) return;
    const saved = readMarker(markerKey);
    if (saved?.visionKnowledge) {
      void checkReceipt(saved.key, runId, base, bodyKey, saved.question);
      return;
    }
    const namedReferences = new Set(q.normalize("NFKC").toUpperCase().match(/E[1-5](?!\d)/g) ?? []);
    for (const [reference, label] of Object.entries(canonicalLabels)) {
      if (q.includes(label)) namedReferences.add(reference);
    }
    const comparesItems = selectedMode === "local" && namedReferences.size === 2 && (!activeReference || namedReferences.has(activeReference));
    if (!fiveLabel && !saved && activeReference && !comparesItems && namedReferences.size && (namedReferences.size !== 1 || !namedReferences.has(activeReference))) {
      setNotice(`当前依据项是 ${activeReference}，请先切换依据项或修改问题。`);
      return;
    }
    const reference = activeReference;
    if (saved && ((saved.reference ?? null) !== reference || saved.question !== q || (saved.mode ?? "local") !== selectedMode || JSON.stringify(saved.quotes ?? []) !== JSON.stringify(quotes))) {
      setNotice("上一操作回执未确认，请先用原问题确认。");
      return;
    }
    const marker: Marker = saved ?? {
      key: crypto.randomUUID(), question: q, reference: reference ?? undefined, quotes, mode: selectedMode,
      generationContract: fiveLabel && selectedMode !== "local" ? "five-label-v1" : undefined,
      parent: parent?.operation,
      visionKnowledge: selectedMode === "knowledge" && profile?.visionKnowledge || undefined,
    };
    if (!writeMarker(markerKey, marker)) {
      setNotice("浏览器无法保存操作标识，暂不能安全提交，请检查浏览器存储。");
      return;
    }
    if (compact) setCompactSubmission(marker.key);
    else followNewest.current = true;
    onSent?.();
    void perform(root, {
      base, question: q,
      ...(marker.reference ? { reference: marker.reference } : {}),
      body_key: bodyKey,
      ...(marker.quotes?.length ? { quotes: marker.quotes } : {}),
      ...(marker.mode && marker.mode !== "local" ? { mode: marker.mode } : {}),
      ...(marker.generationContract ? { generation_contract: marker.generationContract } : {}),
      ...(marker.parent ? { parent_operation_id: marker.parent } : {}),
    }, marker.key);
  }
  function openEvidence(turn: Turn, reference: string) {
    const turnRun = turn.run_id ?? runId;
    const bodyKey = turn.body_key ?? current?.value?.body_key;
    if (turnRun === runId && bodyKey === current?.value?.body_key && !readOnly) {
      onEvidence(reference);
    } else if (bodyKey) {
      setEvidenceSource({ scope, run: turnRun, base: turn.base ?? base, bodyKey, reference });
    }
  }
  async function openSource(turn: Turn, reference: string) {
    sourceRequest.current?.abort();
    const c = new AbortController();
    sourceRequest.current = c;
    setSource({ scope, turn, reference, status: "loading" });
    try {
      const value = await request<{
        snapshot: NonNullable<typeof source>["snapshot"];
      }>(
        `/api/research-runs/${turn.run_id ?? runId}/followups/${turn.id}/knowledge/${reference}?base=${encodeURIComponent(turn.base ?? base)}`,
        { signal: c.signal },
      );
      if (c.signal.aborted) return;
      if (
        !value.snapshot ||
        value.snapshot.reference !== reference ||
        !value.snapshot.entry?.excerpt?.text ||
        !value.snapshot.entry?.source?.title ||
        !/^https:\/\//.test(value.snapshot.entry.source.url) ||
        !/^https:\/\//.test(value.snapshot.entry.license?.url)
      )
        throw Error("invalid snapshot");
      setSource({
        scope,
        turn,
        reference,
        status: "ready",
        snapshot: value.snapshot,
      });
    } catch (e) {
      if (c.signal.aborted) return;
      if (e instanceof Error && e.message === "401") onIdentityFailure("401");
      else setSource({ scope, turn, reference, status: "failed" });
    }
  }
  async function openLiterature(turn: Turn, citations: Literature[], trigger: HTMLElement) {
    literatureRequest.current?.abort();
    literatureTrigger.current = trigger;
    if (!turn.generation_contract || !citations.length) {
      setLiteratureSource({ scope, entries: citations.map(citation => ({ citation })) });
      return;
    }
    const { run_id: citationRun, body_key: citationBody, base: citationBase } = turn;
    if (!citationRun || !citationBody || !citationBase) {
      setLiteratureSource({ scope, entries: citations.map(citation => ({ citation, error: "本轮原文暂不可回访。" })) });
      return;
    }
    const controller = new AbortController();
    literatureRequest.current = controller;
    setLiteratureSource({ scope });
    const entries = await Promise.all(citations.map(async (citation): Promise<LiteratureResult> => {
      try {
        const value = await request<{ run_id: string; turn_id: string; body_key: string; citation: Literature }>(
          `/api/research-runs/${citationRun}/followups/${turn.id}/literature/${encodeURIComponent(citation.id)}?${
            new URLSearchParams({ base: citationBase, body_key: citationBody })}`, { signal: controller.signal },
        );
        const found = value.citation;
        if (value.run_id !== citationRun || value.turn_id !== turn.id || value.body_key !== citationBody ||
            found.id !== citation.id || found.display_id !== citation.display_id || found.version !== citation.version || found.location !== citation.location ||
            found.title !== citation.title || found.url !== citation.url || found.authors !== citation.authors ||
            found.license_url !== citation.license_url || found.upstream_version !== citation.upstream_version ||
            !found.excerpt?.trim()) throw Error("binding");
        return { citation: found };
      } catch (error) {
        const status = error instanceof Error ? error.message : "";
        if (!controller.signal.aborted && status === "401") {
          controller.abort();
          onIdentityFailure("401");
        }
        return { citation, error: status === "403" ? "本轮原文暂不可用或已撤权。" : "本轮原文暂不可回访。" };
      }
    }));
    if (!controller.signal.aborted) setLiteratureSource({ scope, entries });
  }
  async function remove(id: string) {
    if (action.current) return;
    const c = new AbortController();
    action.current = c;
    setBusy(scope);
    try {
      await request(`${root}/${id}?base=${encodeURIComponent(base)}`, {
        method: "DELETE",
        signal: c.signal,
      });
      if (!c.signal.aborted) {
        setOlderPages(previous => previous?.scope === recordScope ? {
          scope: recordScope, pages: previous.pages.map(page => ({ ...page, items: page.items.filter(turn => turn.id !== id) })),
        } : previous);
        setRecordPage(previous => previous?.scope === recordScope && previous.value ? {
          ...previous, value: { ...previous.value, items: previous.value.items.filter(turn => turn.id !== id) },
        } : previous);
        setReload(x => x + 1);
      }
    } catch (e) {
      if (!c.signal.aborted) {
        if (e instanceof Error && e.message === "401") onIdentityFailure("401");
        else setNotice("删除失败，请重新读取。");
      }
    } finally {
      if (action.current === c) {
        action.current = null;
        setBusy(null);
      }
    }
  }
  if (!ready)
    return (
      <SurfaceCard title="证据追问">
        <p>原稿或证据尚未就绪，暂不能追问。</p>
      </SurfaceCard>
    );
  const showGeneration = qwenAvailable;
  const knowledgeStatus = profile?.value?.knowledge;
  const knowledgeAvailable = knowledgeStatus === "ready" || knowledgeStatus === "isolated";
  const knowledgeNotice = profile?.failed ? "暂时无法读取知识增强状态"
    : knowledgeStatus === "not_configured" ? "知识增强未启用"
    : knowledgeStatus === "approval_required" ? "本次记录未获知识增强许可"
    : knowledgeStatus === "isolated" ? "知识增强可用（隔离测试）"
    : knowledgeStatus === "ready" ? "知识增强可用" : "正在核对知识增强状态";
  const returnToLocal = !showGeneration && plannedMode !== "local";
  const modeControls = recordId && !knowledgeRequired && (fiveLabel ? <Tooltip
    trigger={["hover", "focus"]}
    title={invitedLearning
      ? "开启后检索知识库，关闭后优先使用 Qwen。仅发送五项公开学习问题的规范化表述。"
      : "开启后检索知识库，关闭后使用 Qwen。"}>
    <Button type="text" size="small" className="followup-mode-button followup-knowledge-button"
      icon={<BookOutlined aria-hidden="true" />}
      aria-describedby="knowledge-capability"
      aria-pressed={plannedMode === "knowledge"} disabled={pending || busy === scope || (!knowledgeAvailable && plannedMode !== "knowledge")}
      onClick={() => setMode(plannedMode === "knowledge" ? (invitedLearning && !qwenAvailable ? "local" : "qwen") : "knowledge")}>
      知识增强
    </Button>
  </Tooltip> : <>
    {showGeneration && <Button type="text" size="small" className="followup-mode-button" icon={<ThunderboltOutlined aria-hidden="true" />}
      aria-label="使用生成服务" aria-pressed={plannedMode !== "local"} disabled={pending || busy === scope}
      onClick={() => setMode(plannedMode === "local" ? "qwen" : "local")}>使用生成服务</Button>}
    <Button type="text" size="small" className="followup-mode-button" icon={<BookOutlined aria-hidden="true" />}
      aria-expanded={knowledgeOpen} aria-controls="followup-knowledge"
      aria-describedby="knowledge-capability" disabled={!knowledgeAvailable && !(isE3PilotSample && profile?.e3)}
      onClick={() => setKnowledgeOpen(value => !value)}>知识增强</Button>
    {returnToLocal && <Button type="text" size="small" className="followup-mode-button"
      disabled={pending || busy === scope} onClick={() => setMode("local")}>返回本机规则</Button>}
  </>);
  const sendDisabled = !current?.value?.body_key || readOnly || !question.trim() || Boolean(visibleSend) || pending || awaitingKnowledge ||
    busy === scope || (!modeReady && !readMarker(markerKey));
  const composer = <form className="followups-composer" onSubmit={event => { event.preventDefault(); send(); }}>
    <div className="followup-context-tags" role="group" aria-label="提问上下文">
      {Object.entries(canonicalLabels).map(([reference, label]) => <Button key={reference} size="small"
        type={activeReference === reference ? "primary" : "default"} aria-pressed={activeReference === reference}
        onClick={() => {
          clearOverviewQuestion?.();
          setOwnReference(value => value === reference ? null : reference);
          setNotice("");
        }}>{reference} {label}</Button>)}
    </div>
    {!!quotes.length && <div className="followup-quote-tags" aria-label="已引用文字">
      {quotes.map((quote, index) => <span className="followup-quote-tag" key={`${quote.run_id}:${quote.reference}:${quote.start}:${quote.end}:${quote.body_sha256}`}>
        <span>{quote.text}</span><Button type="text" size="small" aria-label={`移除引用 ${index + 1}`}
          onClick={() => setQuotes(items => items.filter((_, position) => index !== position))}>×</Button>
      </span>)}
    </div>}
    {parent && <div className="followup-quote-tags" aria-label="续问所用轮次">
      <span className="followup-quote-tag"><span>续问 · {parent.question}</span>
        <Button type="text" size="small" aria-label="移除续问轮次" onClick={() => setParentTurn(undefined)}>×</Button>
      </span>
    </div>}
    {unresolved && <Button onClick={() => restoreUnresolved(unresolved)}>恢复上次未确认的问题</Button>}
    {unresolved?.visionKnowledge && current?.value?.body_key && <Button
      disabled={busy === scope} onClick={() => void checkReceipt(unresolved.key, runId, base, current.value!.body_key, unresolved.question)}>
      查看原操作回执
    </Button>}
    {!!localAvailability.length && <p className="followup-mode-notice" role="status">
      当前使用本机资料与规则。{localAvailability.join(" · ")}。
    </p>}
    {modeNotice && !localClinical && !(localSizeQuestion && plannedMode !== "local") && !localAvailability.length &&
      <p className="followup-mode-notice" role="status">{modeNotice}</p>}
    {!knowledgeRequired && fiveLabel && selectedMode !== "local" && !modeReady &&
      <Button type="link" size="small" className="followup-local-fallback" onClick={() => setMode("local")}>
        改用本机回答
      </Button>}
    {fiveLabel && plannedMode === "local" && (!invitedLearning || qwenAvailable) && <Button type="link" size="small" onClick={() => setMode("qwen")}>
      查看 Qwen 可用状态
    </Button>}
    {!knowledgeRequired && localClinical && plannedMode !== "local" && <p className="followup-mode-notice" role="status">本轮使用本机资料。</p>}
    {!knowledgeRequired && localSizeQuestion && !invitedLearning && !localClinical && plannedMode !== "local" && <p className="followup-mode-notice" role="status">
      本轮尺寸问题由本机资料与规则核对。
    </p>}
    <Input.TextArea
      id="followup-question"
      aria-label="输入问题"
      placeholder="输入问题"
      value={question}
      maxLength={500}
      onChange={event => setQuestion(event.target.value)}
      variant="borderless"
      autoSize={{ minRows: 3, maxRows: 6 }}
      onPressEnter={event => {
        if (event.shiftKey || event.nativeEvent.isComposing) return;
        event.preventDefault();
        if (!sendDisabled) send();
      }}
    />
    <div className="followup-composer-toolbar">
      {(knowledgeRequired || modeControls) && <div className="generation-mode-controls">
        {modeControls}
        <span id="knowledge-capability" role="status">{knowledgeNotice}</span>
        {profile?.failed && <Button size="small" onClick={() => {
          setModeProfile(previous => previous && { ...previous, failed: false });
          setModeRefresh(value => value + 1);
        }}>重试核对</Button>}
      </div>}
      <Tooltip title="发送问题">
        <Button type="primary" htmlType="submit" shape="circle" className="followup-composer-send" icon={<ArrowUpOutlined />}
          loading={Boolean(visibleSend || pending)}
          aria-label="发送问题" disabled={sendDisabled} />
      </Tooltip>
    </div>
    {!knowledgeRequired && !fiveLabel && <div id="followup-knowledge" className="followup-knowledge" aria-label="知识增强设置" hidden={!knowledgeOpen}>
      {knowledgeAvailable ? <Button size="small" aria-pressed={plannedMode === "knowledge"}
        disabled={pending || busy === scope} onClick={() => setMode(plannedMode === "knowledge" ? "local" : "knowledge")}>
        使用通用知识增强
      </Button> : <p>{knowledgeStatus === "approval_required" ? "当前账号或运行没有通用知识增强许可。"
        : knowledgeStatus === "not_configured" ? "通用检索服务尚未配置。"
        : "暂未核实通用知识服务状态。"}{isE3PilotSample && profile?.e3
        ? "暂时可用下方固定问题或本机规则。"
        : "暂时可用本机规则。"} </p>}
      {isE3PilotSample && profile?.e3 && current?.value?.body_key && <E3Pilot
        key={`e3-pilot:${scope}:${current.value.body_key}`} runId={runId} base={base}
        bodyKey={current.value.body_key} readOnly={Boolean(readOnly)} refresh={reload}
        onRefresh={refreshConversation} onIdentityFailure={onIdentityFailure} />}
      {isE3PilotSample && profile?.value && !profile.e3 && <p>此样例的 E3 固定问题需要专用许可。</p>}
    </div>}
  </form>;
  const questionEntry = <>
    {activeReference && <div className="followups-suggestions" aria-label="建议问题（选择后可修改）">
      {[
        `${activeReference} 的分数和来源是什么？`,
        `${activeReference} 的${canonicalLabels[activeReference]}是什么意思？`,
        `${activeReference} 和样例原标注如何对照？`,
      ].map(text => (
        <button type="button" className="followup-suggestion" key={text} disabled={pending} onClick={() => setQuestion(text)}>
          <Tag>{text}</Tag>
        </button>
      ))}
    </div>}
    {notice && <p role="alert">{notice}</p>}
    {composer}
  </>;
  const basisLabel = <p>当前依据：{current?.value?.label}{current?.value?.read_only ? "（只读）" : ""}</p>;
  const sources = conversationOpen && current?.value?.body_key && (
    <FollowupSources
      key={`sources:${scope}:${current.value.body_key}`}
      runId={runId}
      base={base}
      bodyKey={current.value.body_key}
      reference={activeReference ?? (compact ? null : "E1")}
      onReferenceChange={reference => {
        clearOverviewQuestion?.();
        setOwnReference(reference);
        setNotice("");
      }}
      onIdentityFailure={onIdentityFailure}
    />
  );
  return (
    <SurfaceCard
      className={compact ? "followups" : "followups followups-full"}
      title={compact ? (activeReference ? `追问${canonicalLabels[activeReference]}（${activeReference}）` : "证据追问") : (
        <div className="followups-title">
          <h2>证据追问</h2>
          <span>可选择同步草稿、机器原稿或正式版本作为依据。</span>
        </div>
      )}
      style={compact ? { overflow: "auto" } : undefined}
    >
      {onOpenReviewRecords && <Button size="small" className="followup-open-records"
        onClick={onOpenReviewRecords}>我的研究记录</Button>}
      {compact && (current?.status === "ready" || composerMounted) && <div className="followups-compact-composer">
        {basisLabel}
        {composerMounted && questionEntry}
      </div>}
      <div className="followups-context">
        <label htmlFor="followup-base">正文依据</label>
        <Select
          id="followup-base"
          aria-label="正文依据"
          size="small"
          virtual={false}
          value={base}
          options={[
            { value: "machine", label: "机器原稿" },
            ...(choices?.current ? [{value:choices.current.key,label:`当前同步草稿 #${choices.current.revision}`}] : []),
            ...(choices?.history ?? []).map(item=>({value:item.key,label:`历史草稿 #${item.revision}（只读）`})),
            ...(draftBase && ![choices?.current?.key,...(choices?.history ?? []).map(item=>item.key)].includes(base)
              ? [{value:base,label:"先前选择的草稿"}] : []),
            ...(versions?.scope === JSON.stringify([owner, epoch, runId])
              ? versions.items.map(item => ({ value: item.id, label: `已保存版本 v${item.number}` }))
              : []),
          ]}
          onChange={chooseBase}
        />
        {!compact && <span>仅基于所选正文与本次运行的证据。模型分数未经校准。</span>}
      </div>
      {editingNotice && <p role="status">{editingNotice}。追问依据仍以本区显示的正文为准。</p>}
      {conversationOpen && base === "machine" && overviewQuestion && (
        <p>来自本次结果说明 · {overviewQuestion.reference} · {overviewQuestion.quote}</p>
      )}
      {choices === null && <p role="alert">草稿正文列表暂不可用，可重新读取会话。</p>}
      {draftBase && dirty && <p>草稿有未同步改动。现有回答仍使用先前同步的正文。</p>}
      {draftBase && readOnly && <p>若要继续追问，请同步并明确选择新的草稿正文。</p>}
      {versions?.scope === JSON.stringify([owner, epoch, runId]) &&
        versions.failed && (
          <p role="alert">保存版本列表暂不可用，机器原稿仍可选择。</p>
        )}
      {!current || current.status === "loading" ? (
        <p role="status">正在读取会话…</p>
      ) : null}
      {current?.status === "failed" && (
        <>
          <Alert
            type="warning"
            showIcon
            title="会话读取失败，已有问题不会丢失。"
          />
          <Button onClick={() => setReload((x) => x + 1)}>重试读取正文</Button>
        </>
      )}
      {(current?.status === "ready" || composerMounted || Boolean(recordId && recordTimeline?.value)) && (
        <>
          <div className="followups-layout">
          {!compact && <aside className="followups-basis-panel">
            {basisLabel}
            {sources}
            {savedRecords.length > 0 && <section className="followup-retained" aria-label="已保留的研究记录">
              <h3>已保留的研究记录</h3>
              <ul>
              {savedRecords.map(item => {
                const turn = item.kind === "answer" ? visibleTurns.find(turn => turn.id === item.turn_id) : undefined;
                return <li key={item.id}>
                  <strong>{summaryItemLabel(item)}</strong>
                  {item.kind === "personal" && <p>{item.text}</p>}
                  {turn && <Button type="link" size="small" onClick={() => {
                    const target = document.getElementById(`followup-turn-${turn.id}`);
                    target?.focus({preventScroll: true});
                    target?.scrollIntoView({block: "nearest"});
                  }}>{turn.question}</Button>}
                </li>;
              })}
              </ul>
            </section>}
          </aside>}
          <div className="followups-conversation-panel">
          <div className="followups-conversation-toolbar">
          <Button size="small" onClick={refreshConversation}>重新读取会话</Button>
          </div>
          <div className="followups-conversation-messages" ref={compact ? undefined : conversationScroll}
            role={compact ? undefined : "region"} aria-label={compact ? undefined : "对话记录"}
            tabIndex={compact ? undefined : 0}
            onScroll={compact ? undefined : event => {
              const { scrollHeight, scrollTop, clientHeight } = event.currentTarget;
              followNewest.current = scrollHeight - scrollTop - clientHeight < 24;
            }}>
          {conversationOpen && recordId && recordTimeline?.error && <p role="alert">影像对话读取失败，可重新读取。</p>}
          {conversationOpen && recordId && !recordTimeline && <p role="status">正在读取影像对话…</p>}
          {conversationOpen && recordId && olderCursor &&
            <Button disabled={loadingOlder} onClick={() => void readOlder()}>查看更早对话</Button>}
          {conversationOpen && !visibleSend && visibleTurns.length === 0 && (!recordId || recordTimeline?.value) && (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={recordId ? "本张影像还没有追问。" : "当前正文还没有追问。"} />
          )}
          {conversationOpen && <div className="followup-thread" aria-label="影像对话消息">
            {visibleTurns.map((turn) => {
              const turnRun = turn.run_id ?? runId, turnBase = turn.base ?? base;
              const sameBody = turnRun === runId && (!turn.body_key || turn.body_key === current?.value?.body_key);
              const generatedTurn = !!turn.requested_mode && turn.requested_mode !== "local";
              const rejectedRealQwen = turn.status === "failed" && turn.executed_mode === "qwen" &&
                turn.generation_origin === "external" && turn.error_code === "invalid_output";
              const answer = turn.status === "succeeded" || turn.status === "approved" ? turn.answer : null;
              const turnRoot = `/api/research-runs/${turnRun}/followups`;
              return (
              <article id={`followup-turn-${turn.source === "e3" ? "e3-" : ""}${turn.id}`} className="followup-turn" key={`${turn.source ?? "local"}:${turn.id}`} tabIndex={-1}
                ref={turn === completedCompactTurn ? compactResponse : undefined}>
                <p className="followup-message-question">{turn.question}</p>
                <MessageTime value={turn.created_at} />
                <p className="followup-turn-source">
                  {!sameBody && <>{turn.run_number ? `第 ${turn.run_number} 次运行 · ` : ""}{turn.label ?? "来源正文"}
                    {turnRun !== runId && <> · <Link to={`/runs/${turnRun}`}>打开来源运行</Link></>} · </>}
                  {turn.e3 ? "来源 · E3 固定知识增强" : turn.source === "legacy" ? "来源 · 历史试验"
                    : turn.local_fallback ? "来源 · Vision 本机资料 · Qwen 回答未通过核对"
                    : turn.error_code === "receipt_not_found" ? "请求 · 知识增强"
                    : rejectedRealQwen ? "请求 · Qwen"
                    : generatedTurn ? (turn.executed_mode ? `来源 · ${generationModeLabels[turn.executed_mode]}`
                      : turn.status === "pending" ? "正在核对服务许可" : "本轮未调用生成服务") : (answer?.knowledge_refs?.length ? "来源 · 本机资料与规则" : "来源 · 本地规则")}
                  {turn.generation_origin === "isolated" && " · 隔离测试"}
                  {turn.executed_mode === "qwen" && !turn.local_fallback && !!answer?.knowledge_refs?.length && " · Vision 附加出处"}
                  {turn.vision_knowledge && answer?.zero_hits && " · 未命中"}
                  {turn.vision_knowledge && answer?.zero_hits && !!answer.knowledge_refs?.length && " · 回答来自 Vision 本机资料"}
                  {turn.knowledge_source && " · " + {
                    milvus: "知识库检索", parent_recheck: "核对父轮出处", empty_scope: "无可用资料",
                  }[turn.knowledge_source]}
                </p>
                {turn.e3 && <E3PilotMessage turn={turn.e3} onEvidence={() => openEvidence(turn, "E3")}
                  onRefresh={refreshConversation} onIdentityFailure={onIdentityFailure} />}
                {turn.quotes?.map((quote, index) => <Button type="link" size="small" key={index}
                  onClick={event => void openQuote(turn, index, event.currentTarget)}>回到原句 · {quote.text}</Button>)}
                {turn.source === "legacy" && turn.status !== "approved" && <p>历史试验状态：{{
                  inflight: "等待", pending_review: "待审核", failed: "失败", unknown: "未知", rejected: "已拒绝",
                }[turn.status] ?? "不可用"}</p>}
                {(turn.status === "pending" || turn.status === "awaiting_receipt") &&
                  streamPreview?.scope === scope && streamPreview.operation === turn.operation_id && streamPreview.text &&
                  <p className="followup-message-answer followup-stream-text" aria-label="正在生成的回答">{streamPreview.text}</p>}
                {turn.status === "pending" && (
                  <p role="status" className="followup-progress"><LoadingOutlined aria-hidden="true" />
                    {turn.requested_mode === "knowledge" ? "知识增强正在处理，问题已保存…"
                      : turn.requested_mode === "qwen" ? "Qwen 正在处理，问题已保存…" : "正在处理，问题已保存…"}
                  </p>
                )}
                {(turn.status === "awaiting_receipt" || turn.status === "failed" && turn.can_recover_receipt) && turn.body_key && (
                  <p role="status">{turn.status === "awaiting_receipt" && (turn.receipt_unconfirmed
                    ? "暂时无法确认原操作是否已受理。"
                    : <>{turn.receipt_recheck_at && <LoadingOutlined aria-hidden="true" />} 正在等待原操作回执。</>)}<Button
                    type="link" size="small" disabled={busy === scope}
                    onClick={() => void checkReceipt(turn.operation_id, turnRun, turnBase, turn.body_key!, turn.question,
                      turn.can_recover_receipt)}>
                    查看原操作回执
                  </Button></p>
                )}
                {turn.receipt_recovery && <p className="followup-turn-source">
                  由原操作回执恢复 · 原失败 <code>{turn.receipt_recovery.original_error_code}</code>
                  {" · "}<MessageTime value={turn.receipt_recovery.original_finished_at} />
                </p>}
                {turn.status === "failed" && turn.source !== "legacy" && turn.source !== "e3" && (
                  <>
                    <p role="alert">{generatedTurn && turn.error_code
                      ? rejectedRealQwen ? "已调用 Qwen，回复未通过核对"
                        : turn.generation_contract && turn.error_code === "not_configured" ? "所选服务尚未配置"
                        : turn.generation_contract && turn.error_code === "not_authorized" ? "本轮未获得有效发送许可"
                        : generationErrors[turn.error_code] ?? "生成失败"
                      : "处理失败"}，问题已保留。{turn.error_code === "receipt_not_found" && sameBody && !readOnly
                        && "可以继续提交新问题。"}</p>
                    {(recordId || !readOnly) && <>
                    {!turn.vision_knowledge && <Button
                      disabled={busy === scope || pending}
                      onClick={() => {
                        const key = retryKeys.current.get(turn.id) ?? crypto.randomUUID();
                        retryKeys.current.set(turn.id, key);
                        void perform(`${turnRoot}/${turn.id}/retry`, { base: turnBase, body_key: turn.body_key ?? current?.value?.body_key }, key);
                      }}
                    >
                      重试此问题
                    </Button>}
                    {sameBody && !readOnly && <Button
                      disabled={busy === scope}
                      onClick={() => void remove(turn.id)}
                    >
                      删除失败问题
                    </Button>}
                    </>}
                  </>
                )}
                {generatedTurn && sameBody && !readOnly &&
                  (turn.status === "failed" || turn.status === "awaiting_receipt" || answer?.zero_hits) &&
                  !answer?.knowledge_refs?.length && <Button type="link" size="small"
                    onClick={() => {
                      setMode("local");
                      clearOverviewQuestion?.();
                      setParentTurn(undefined);
                      setQuestion(turn.question);
                    }}>用本机资料继续</Button>}
                {answer && (
                  <>
                    {!!answer.concepts?.length && <p className="followup-turn-source">通用术语</p>}
                    <p className="followup-message-answer research-sentence-text"
                      data-quote-reference={turn.id}
                      data-quote-kind="answer" data-quote-base={turnBase} data-quote-run={turnRun}>{answer.text}</p>
                    <CopyAnswerButton answer={answer.text} />
                    {generatedTurn && <GenerationSources evidence={answer.evidence ?? []}
                      evidenceTitle={answer.concepts?.length ? "本图数值" : undefined}
                      onEvidence={reference => openEvidence(turn, reference)} />}
                    {generatedTurn && (Boolean(answer.literature?.length) || answer.zero_hits) &&
                      <Button color="primary" variant="text" aria-haspopup="dialog"
                        onClick={event => void openLiterature(turn, answer.literature ?? [], event.currentTarget)}>
                        查看知识增强原文
                      </Button>}
                    {sameBody && !readOnly && turn.can_continue && knowledgeAvailable && <Button type="link" size="small"
                      onClick={() => {
                        setMode("knowledge");
                        setParentTurn({ scope: knowledgeScope, operation: turn.operation_id, question: turn.question });
                        document.getElementById("followup-question")?.focus();
                      }}>沿此轮续问</Button>}
                    {sameBody && !generatedTurn && canSummarizeAnswer(turn) && <SummaryButton runId={runId} base={base} bodyKey={current?.value?.body_key} kind="answer" turnId={turn.id} onIdentityFailure={onIdentityFailure} />}
                    {(answer.references?.length || answer.sample_source) && <div className="followup-next">
                    {!generatedTurn && turn.source !== "legacy" && (answer.references ?? [])
                      .filter((x) => /^E[1-5]$/.test(x))
                      .map((x) => (
                        <Button key={x} color="primary" variant="text" onClick={() => {
                          openEvidence(turn, x);
                        }}>
                          查看 {x} 依据
                        </Button>
                      ))}
                    {turn.source !== "legacy" && (answer.references ?? [])
                      .filter((x) => /^K[1-9]$/.test(x) &&
                        (!generatedTurn || answer.knowledge_refs?.some(source => source.reference === x)))
                      .map((x) => (
                        <Button
                          key={x}
                          color="primary" variant="text"
                          onClick={() => void openSource(turn, x)}
                        >
                          {x === "K6" ? "查看尺寸界限原文" : x === "K7" ? "查看症状原文" : x === "K8" ? "查看气短机制原文" : `查看 ${x} 原文`}
                        </Button>
                      ))}
                    {answer.sample_source && <Button color="primary" variant="text" onClick={() => {
                      if (turn.answer?.sample_source) setSampleSource({ scope, sample: turn.answer.sample_source });
                    }}>查看本例原标注</Button>}
                    </div>}
                  </>
                )}
              </article>
              );
            })}
            {visibleSend && <article className="followup-turn">
              <p className="followup-message-question">{visibleSend.question}</p>
              {streamPreview?.scope === scope && streamPreview.operation === visibleSend.id && streamPreview.text &&
                <p className="followup-message-answer followup-stream-text" aria-label="正在生成的回答">{streamPreview.text}</p>}
              <p role="status" className="followup-progress"><LoadingOutlined aria-hidden="true" />
                {visibleSend.acknowledged ? "问题已提交，正在读取处理状态…" : "正在提交问题…"}
              </p>
            </article>}
          </div>}
          {compact && sources && (readOnly ? sources : <Disclosure label="查看追问依据">{sources}</Disclosure>)}
          {!compact && !readOnly && !draftBase && conversationOpen && current?.value?.body_key && (
            <GroundedFollowups
              key={`${scope}:${current.value.body_key}`}
              runId={runId}
              base={base}
              bodyKey={current.value.body_key}
              question={question}
              onIdentityFailure={onIdentityFailure}
            />
          )}
          </div>
          {!compact && composerMounted && <div className="followups-conversation-entry">{questionEntry}</div>}
          </div>
          </div>
        </>
      )}
      <Drawer title="引用原句" open={active && quoteDetail !== null}
        onClose={() => { quoteRequest.current?.abort(); setQuoteDetail(null); }}
        afterOpenChange={open => { if (!open) quoteTrigger.current?.focus({ preventScroll: true }); }}
        size="min(480px, 100vw)">
        {quoteDetail?.status === "loading" && <p role="status">正在读取冻结原文…</p>}
        {quoteDetail?.status === "failed" && <p role="alert">原句暂不可回访，可关闭后重试。</p>}
        {quoteDetail?.value && <FrozenQuoteText quote={quoteDetail.value} />}
      </Drawer>
      <Drawer title="知识增强原文" open={active && literatureSource?.scope === scope}
        onClose={() => { literatureRequest.current?.abort(); setLiteratureSource(null); }}
        afterOpenChange={open => { if (!open) literatureTrigger.current?.focus({ preventScroll: true }); }}
        size="min(480px, 100vw)">
        {active && literatureSource?.scope === scope && (
          !literatureSource.entries ? <p role="status">正在核对本轮文献…</p> :
            <section className="followup-literature" aria-label="获准文献">
              <h3>获准文献</h3>
              {!literatureSource.entries.length && <p>本轮没有可引用的文献。</p>}
              {literatureSource.entries.map(({ citation, error }) => <article key={citation.id}>
                <h4>[{citation.display_id ?? citation.id}] {citation.title}</h4>
                <p>{citation.version}{citation.location && ` · ${citation.location}`}</p>
                {error ? <p role="alert">{error}</p> : <>
                  {(citation.authors || citation.upstream_version) && <p>
                    {[citation.authors, citation.upstream_version && `来源版本 ${citation.upstream_version}`].filter(Boolean).join(" · ")}
                  </p>}
                  {citation.excerpt && <blockquote>{citation.excerpt}</blockquote>}
                  <div className="followup-next">
                    {citation.url.startsWith("https://") && <a href={citation.url} target="_blank" rel="noopener noreferrer">查看出处</a>}
                    {citation.license_url?.startsWith("https://") && <a href={citation.license_url}
                      target="_blank" rel="noopener noreferrer">许可与使用条款</a>}
                  </div>
                </>}
              </article>)}
            </section>
        )}
      </Drawer>
      <Drawer title="本轮绑定的证据"
        open={active && evidenceSource?.scope === scope}
        onClose={() => setEvidenceSource(null)} size="min(480px, 100vw)">
        {active && evidenceSource?.scope === scope && <FollowupSources
          runId={evidenceSource.run} base={evidenceSource.base} bodyKey={evidenceSource.bodyKey}
          reference={evidenceSource.reference} onIdentityFailure={onIdentityFailure} />}
      </Drawer>
      <Drawer
        title="本次回答的样例原标注"
        open={active && sampleSource?.scope === scope}
        onClose={() => setSampleSource(null)}
        size="min(480px, 100vw)"
      >
        {active && sampleSource?.scope === scope && <SampleLearningDetails sample={sampleSource.sample} />}
      </Drawer>
      <Drawer
        title="本次回答的知识原文"
        rootClassName="followups-source-drawer"
        motion={{ motionAppear: false, motionEnter: false, motionLeave: false }}
        open={active && source?.scope === scope}
        onClose={() => {
          sourceRequest.current?.abort();
          setSource(null);
        }}
        size="min(480px, 100vw)"
      >
        {source?.scope === scope && source.status === "loading" && (
          <p role="status">正在读取原文快照…</p>
        )}
        {source?.scope === scope && source.status === "failed" && (
          <>
            <p role="alert">原文快照读取失败。</p>
            <Button
              onClick={() => void openSource(source.turn, source.reference)}
            >
              重查原文
            </Button>
          </>
        )}
        {source?.scope === scope &&
          source.status === "ready" &&
          source.snapshot && (
            <>
              <p>
                {source.snapshot.reference} · {source.snapshot.corpus_version}
              </p>
              <blockquote>{source.snapshot.entry.excerpt.text}</blockquote>
              <p>
                {source.snapshot.entry.source.title} ·{" "}
                {source.snapshot.entry.source.organization}
              </p>
              <p>
                {source.snapshot.entry.source.version} ·{" "}
                {source.snapshot.entry.source.location}
              </p>
              <p>资料摘要：{source.snapshot.catalog_sha256}</p>
              {(source.turn.run_id ?? runId) === runId &&
                (source.turn.body_key ?? current?.value?.body_key) === current?.value?.body_key &&
                <SummaryButton runId={runId} base={base} bodyKey={current?.value?.body_key} kind="knowledge"
                  turnId={source.turn.id} reference={source.reference} onIdentityFailure={onIdentityFailure} />}
              <p>
                <a
                  href={source.snapshot.entry.source.url}
                  target="_blank"
                  rel="noreferrer"
                >
                  原始出处
                </a>{" "}
                ·{" "}
                <a
                  href={source.snapshot.entry.license.url}
                  target="_blank"
                  rel="noreferrer"
                >
                  {source.snapshot.entry.license.name}
                </a>
              </p>
            </>
          )}
      </Drawer>
    </SurfaceCard>
  );
}


function FrozenQuoteText({ quote }: { quote: QuoteDetail }) {
  const body = Array.from(quote.body);
  return <>
    <p>{quote.kind === "answer" ? "原回答" : quote.label} · {quote.kind === "body" ? quote.reference : "已保存正文"}</p>
    <p className="research-sentence-text">
      {body.slice(0, quote.start).join("")}<mark>{quote.text}</mark>{body.slice(quote.end).join("")}
    </p>
    <Link to={`/runs/${quote.run_id}`}>打开来源运行</Link>
  </>;
}
