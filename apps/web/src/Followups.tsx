import { useEffect, useRef, useState } from "react";
import { Drawer, Empty } from "antd";
import { Send } from "lucide-react";
import { useDraftMemory } from "./DraftMemory";
import { SummaryButton } from "./SummaryButton";
import { request } from "./identity";
import { Alert, Button, Disclosure, Input, Select, SurfaceCard } from "./ui-contract/components";
import "./followups.css";
import { FollowupSources } from "./FollowupSources";
import { GroundedFollowups } from "./GroundedFollowups";
import type { OverviewQuestion } from "./ResultOverview";
import { SampleLearningDetails, type SampleLearning } from "./SampleLearning";
type Turn = {
  id: string;
  operation_id: string;
  question: string;
  status: "pending" | "failed" | "succeeded";
  answer: { text: string; references: string[]; sample_source?: SampleLearning } | null;
};
type Response = { run_id: string; base: string; label: string; body_key: string; read_only?: boolean; sample_questions?: string[]; items: Turn[] };
type Conversation = { base: string; body_key: string; label: string; turns: number };
type Bases = {
  run_id: string;
  current: { key: string; revision: number } | null;
  history: { key: string; revision: number }[];
  conversations?: Conversation[];
};
type Marker = { key: string; question: string; reference?: string };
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
  onEvidence,
  onIdentityFailure,
  conversationOpen = true,
  compact = false,
  editingNotice,
  questionTarget,
  overviewQuestion,
  clearOverviewQuestion,
  draftStatus,
  formalStatus,
  onSent,
}: {
  runId: string;
  ready: boolean;
  onEvidence: (r: string) => void;
  onIdentityFailure: (r: "401" | "503") => void;
  conversationOpen?: boolean;
  compact?: boolean;
  editingNotice?: string;
  questionTarget?: string | null;
  overviewQuestion?: OverviewQuestion | null;
  clearOverviewQuestion?: () => void;
  draftStatus?: string;
  formalStatus?: string;
  onSent?: () => void;
}) {
  const memory = useDraftMemory(),
    active = memory ? memory.active && !!memory.owner : true,
    owner = memory?.owner ?? "standalone",
    epoch = memory?.epoch ?? 0;
  const basisKey = `vision-followup-base:${owner}:${runId}`;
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
  const [sampleSource, setSampleSource] = useState<{ scope: string; sample: SampleLearning } | null>(null);
  const [source, setSource] = useState<{
    scope: string;
    turn: string;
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
  const [historyMode, setHistoryMode] = useState(false);
  const [historySelection, setHistorySelection] = useState<{ from: string; key: string } | null>(null);
  const [historyReference, setHistoryReference] = useState<string | null>(null);
  const [draftChoices, setDraftChoices] = useState<{
    scope: string;
    data: Bases | null;
  }>();
  const draftScope = JSON.stringify([owner, epoch, runId, draftStatus, reload]);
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
  }, [!!memory,active,ready,conversationOpen,runId,draftScope,onIdentityFailure]);
  const scope = JSON.stringify([owner, epoch, runId, base, historyMode, historySelection?.key]),
    markerKey = `vision-followup:${owner}:${runId}:${base}`,
    root = `/api/research-runs/${runId}/followups`,
    action = useRef<AbortController | null>(null);
  useEffect(
    () => () => {
      action.current?.abort();
      action.current = null;
      sourceRequest.current?.abort();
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
    setState({ scope, status: "loading" });
    void request<Response>(`${root}?base=${encodeURIComponent(base)}${historyMode ? "&history_view=1" : ""}`, {
      signal: c.signal,
    })
      .then((value) => {
        if (c.signal.aborted) return;
        if (
          value.run_id !== runId ||
          value.base !== base ||
          (historySelection && value.body_key !== historySelection.key) ||
          !Array.isArray(value.items)
        )
          throw Error("invalid");
        setState({ scope, status: "ready", value });
        if (historyMode) return;
        const marker = readMarker(markerKey);
        if (marker && value.items.some((x) => x.operation_id === marker.key)) {
          writeMarker(markerKey, null);
          setQuestion("");
          setNotice("");
        } else if (marker) {
          setQuestion(marker.question);
          setNotice("上次操作回执未确认；可用原操作标识再次发送。");
        }
      })
      .catch((e) => {
        if (c.signal.aborted) return;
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
    historyMode,
    historySelection,
    reload,
    root,
    markerKey,
    onIdentityFailure,
  ]);
  const current = active && state?.scope === scope ? state : null,
    items = current?.value?.items ?? [],
    pending = items.some((x) => x.status === "pending");
  const choices = draftChoices?.scope === draftScope ? draftChoices.data : undefined;
  const otherConversations = choices?.conversations?.filter(
    item => item.body_key !== current?.value?.body_key,
  );
  const draftBase = base.startsWith("draft:");
  const dirty = Boolean(memory?.drafts.get(runId)?.dirty);
  const readOnly = historyMode || current?.value?.read_only || (draftBase && (choices?.current?.key !== base || dirty || Boolean(editingNotice)));
  function chooseBase(value: string) {
    clearOverviewQuestion?.();
    setBase(value);
    setHistoryMode(false);
    setHistorySelection(null);
    setHistoryReference(null);
    try { sessionStorage.setItem(basisKey, value); } catch { /* Current session retains the choice. */ }
    setNotice("");
    setQuestion("");
  }
  function openHistory(item: Conversation) {
    clearOverviewQuestion?.();
    setHistorySelection({ from: historySelection?.from ?? base, key: item.body_key });
    setHistoryReference(null);
    setHistoryMode(true);
    setBase(item.base);
    setQuestion("");
    setNotice("");
  }
  useEffect(() => {
    if (!overviewQuestion) return;
    setBase("machine");
    setHistoryMode(false);
    setHistorySelection(null);
    setHistoryReference(null);
    try { sessionStorage.setItem(basisKey, "machine"); } catch { /* Current session retains the choice. */ }
  }, [basisKey, overviewQuestion]);
  useEffect(() => {
    if (!overviewQuestion || !conversationOpen || base !== "machine" || readOnly ||
        current?.status !== "ready" || focusedOverview.current === overviewQuestion) return;
    const composer = document.getElementById("followup-question");
    if (!composer) return;
    composer.focus();
    focusedOverview.current = overviewQuestion;
  }, [base, conversationOpen, current?.status, overviewQuestion, readOnly]);
  useEffect(() => {
    if (!pending || !active) return;
    const t = setTimeout(() => setReload((x) => x + 1), 1000);
    return () => clearTimeout(t);
  }, [pending, active, reload]);
  async function perform(path: string, body: object, key: string) {
    if (!active || action.current) return;
    const c = new AbortController();
    action.current = c;
    setBusy(scope);
    setNotice("");
    try {
      await request(path, {
        method: "POST",
        headers: { "Idempotency-Key": key },
        body: JSON.stringify(body),
        signal: c.signal,
      });
      if (!c.signal.aborted) setReload((x) => x + 1);
    } catch (e) {
      if (c.signal.aborted) return;
      if (e instanceof Error && e.message === "401") onIdentityFailure("401");
      else {
        setNotice("操作回执未确认，请重新读取会话。");
        setReload((x) => x + 1);
      }
    } finally {
      if (action.current === c) {
        action.current = null;
        setBusy(null);
      }
    }
  }
  function send() {
    const q = question.trim();
    const bodyKey = current?.value?.body_key;
    if (readOnly || !bodyKey || !q || q.length > 500 || pending || busy === scope) return;
    const saved = readMarker(markerKey);
    if (saved && saved.question !== q) {
      setNotice("上一操作回执未确认，请先用原问题确认。");
      return;
    }
    const reference = base === "machine" ? overviewQuestion?.reference : undefined;
    const marker = saved ?? { key: crypto.randomUUID(), question: q, reference };
    if (!writeMarker(markerKey, marker)) {
      setNotice("浏览器无法保存操作标识，暂不能安全提交，请检查浏览器存储。");
      return;
    }
    onSent?.();
    void perform(root, {
      base, question: q,
      ...(marker.reference ? { reference: marker.reference } : {}),
      body_key: bodyKey,
    }, marker.key);
  }
  async function openSource(turn: string, reference: string) {
    sourceRequest.current?.abort();
    const c = new AbortController();
    sourceRequest.current = c;
    setSource({ scope, turn, reference, status: "loading" });
    try {
      const value = await request<{
        snapshot: NonNullable<typeof source>["snapshot"];
      }>(
        `${root}/${turn}/knowledge/${reference}?base=${encodeURIComponent(base)}`,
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
      if (!c.signal.aborted) setReload((x) => x + 1);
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
  const composer = <form className="followups-composer" onSubmit={event => { event.preventDefault(); send(); }}>
    <Input.TextArea
      id="followup-question"
      aria-label="输入问题"
      placeholder={questionTarget ? `提问：${questionTarget} 的分数、依据或措辞…` : "提问：这次运行的输出、依据或措辞…"}
      value={question}
      maxLength={500}
      onChange={event => setQuestion(event.target.value)}
      autoSize={{ minRows: 1, maxRows: 4 }}
      showCount
    />
    <Button type="primary" htmlType="submit" icon={<Send size={14} />}
      disabled={!question.trim() || pending || busy === scope}
    >
      发送问题
    </Button>
  </form>;
  return (
    <SurfaceCard
      className="followups"
      title="证据追问"
      description={compact ? undefined : "可选择同步草稿、机器原稿或正式版本作为依据。"}
      style={compact ? { overflow: "auto" } : undefined}
    >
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
        {conversationOpen && <Button onClick={() => {
          if (historyMode) chooseBase(historySelection?.from ?? base);
          else setHistoryMode(true);
        }}>
          {historyMode ? "返回追问" : "只读查看会话"}
        </Button>}
      </div>
      {editingNotice && <p role="status">{editingNotice}。追问依据仍以本区显示的正文为准。</p>}
      {conversationOpen && base === "machine" && overviewQuestion && (
        <p>来自本次结果说明 · {overviewQuestion.reference} · {overviewQuestion.quote}</p>
      )}
      {choices === null && <p role="alert">草稿正文列表暂不可用，可重新读取会话。</p>}
      {draftBase && dirty && <p>草稿有未同步改动。现有回答仍使用先前同步的正文。</p>}
      {draftBase && readOnly && !historyMode && <p>若要继续追问，请同步并明确选择新的草稿正文。</p>}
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
          <Button onClick={() => setReload((x) => x + 1)}>重新读取会话</Button>
        </>
      )}
      {current?.status === "ready" && (
        <>
          <div className={compact ? "followups-compact-composer" : undefined}>
            <p>当前依据：{current.value?.label}{historyMode || current.value?.read_only ? "（只读）" : ""}</p>
            {compact && !readOnly && <>{notice && <p role="alert">{notice}</p>}{composer}</>}
          </div>
          {conversationOpen && otherConversations && (
            <Disclosure label={`本次运行的其他正文对话（${otherConversations.length}）`}>
              {otherConversations.length ? otherConversations.map(item => (
                <p key={item.body_key}>
                  <Button size="small" onClick={() => openHistory(item)}>
                    只读查看 {item.label} · {item.turns} 问
                  </Button>
                </p>
              )) : <p>其他正文暂无可回访对话。</p>}
            </Disclosure>
          )}
          {conversationOpen && current.value?.body_key && (
            <FollowupSources
              key={`${scope}:${current.value.body_key}:${historyReference ?? questionTarget}`}
              runId={runId}
              base={base}
              bodyKey={current.value.body_key}
              target={historyReference ?? questionTarget}
              onIdentityFailure={onIdentityFailure}
            />
          )}
          {conversationOpen && items.length === 0 && (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前正文还没有追问。" />
          )}
          {conversationOpen &&
            items.map((turn) => (
              <article className="followup-turn" key={turn.id}>
                <p>
                  <strong>问题：</strong>
                  {turn.question}
                </p>
                <p>回答使用的正文：{current.value?.label}</p>
                {turn.status === "pending" && (
                  <p role="status">正在处理，问题已保存…</p>
                )}
                {turn.status === "failed" && (
                  <>
                    <p role="alert">处理失败，问题已保留。</p>
                    {!readOnly && <>
                    <Button
                      disabled={busy === scope || pending}
                      onClick={() =>
                        void perform(
                          `${root}/${turn.id}/retry`,
                          { base, body_key: current.value?.body_key },
                          crypto.randomUUID(),
                        )
                      }
                    >
                      重试此问题
                    </Button>
                    <Button
                      disabled={busy === scope}
                      onClick={() => void remove(turn.id)}
                    >
                      删除失败问题
                    </Button>
                    </>}
                  </>
                )}
                {turn.status === "succeeded" && turn.answer && (
                  <>
                    <p><strong>回答来源</strong> · 本地规则</p>
                    <p>{turn.answer.text}</p>
                    {turn.answer.references.length > 0 && !turn.answer.text.includes("超出") && <SummaryButton runId={runId} base={base} bodyKey={current?.value?.body_key} kind="answer" turnId={turn.id} onIdentityFailure={onIdentityFailure} />}
                    {turn.answer.references
                      .filter((x) => /^E[1-5]$/.test(x))
                      .map((x) => (
                        <Button key={x} onClick={() => {
                          if (historyMode || current.value?.read_only) {
                            setHistoryReference(x);
                            document.querySelector(".followup-sources")?.scrollIntoView({ block: "nearest" });
                          } else onEvidence(x);
                        }}>
                          查看 {x} 依据
                        </Button>
                      ))}
                    {turn.answer.references
                      .filter((x) => /^K[1-5]$/.test(x))
                      .map((x) => (
                        <Button
                          key={x}
                          onClick={() => void openSource(turn.id, x)}
                        >
                          查看 {x} 原文
                        </Button>
                      ))}
                    {turn.answer.sample_source && <Button onClick={() => {
                      if (turn.answer?.sample_source) setSampleSource({ scope, sample: turn.answer.sample_source });
                    }}>查看本例原标注</Button>}
                  </>
                )}
              </article>
            ))}
          {!readOnly && <>
          <div className="followups-suggestions" aria-label="建议问题（选择后可修改）">
            {[
              ...(current.value?.sample_questions ?? []),
              questionTarget ? `${questionTarget} 的分数和来源是什么？` : "E1 的来源是什么？",
              "肺不张是什么意思？",
              "E1 的分数及肺不张的概念是什么？",
              "这个分数意味着什么？",
              "能判断侧别吗？",
            ].map((x) => (
              <Button size="small" key={x} disabled={pending} onClick={() => setQuestion(x)}>
                {x}
              </Button>
            ))}
          </div>
          {!compact && <>{notice && <p role="alert">{notice}</p>}{composer}</>}
          </>}
          <Button onClick={() => setReload((x) => x + 1)}>重新读取会话</Button>
          {!compact && !readOnly && !draftBase && conversationOpen && current.value?.body_key && (
            <GroundedFollowups
              key={`${scope}:${current.value.body_key}`}
              runId={runId}
              base={base}
              bodyKey={current.value.body_key}
              question={question}
              onIdentityFailure={onIdentityFailure}
            />
          )}
        </>
      )}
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
              <SummaryButton runId={runId} base={base} bodyKey={current?.value?.body_key} kind="knowledge" turnId={source.turn} reference={source.reference} onIdentityFailure={onIdentityFailure} />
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
