import { Drawer } from "antd";
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { BackIconButton } from "./BackIconButton";
import { useDraftMemory } from "./DraftMemory";
import { request } from "./identity";
import { canonicalLabels } from "./Review";
import { LibrarySource, type LibraryEntry } from "./KnowledgeSource";
import { KnowledgeConversation } from "./KnowledgeConversation";
import { Alert, Button, Input, PageFrame, PageHeader, Select, SurfaceCard } from "./ui-contract/components";
import "./knowledge-library.css";

export type { LibraryEntry } from "./KnowledgeSource";
export type LibraryReturn = {
  owner: string; runId: string; reference?: string; entry?: LibraryEntry; answerTurnId?: string; conversationId?: string;
};
type Result = { status: "empty" | "matched" | "no_match"; items: LibraryEntry[] };
type Target = { run_id: string; display_name: string };
type History = { items: LibraryEntry[]; next_offset: number | null };
type QuestionHistory = {
  items: {id:string;run_id:string | null;label:string;knowledge_id:string;source_version:string;latest_question:string}[];
  next_offset:number | null;
};
type IdentityFailure = (reason: "401" | "503") => void;

function identityFailure(error: unknown, handle: IdentityFailure) {
  if (error instanceof Error && error.message === "401") handle("401");
}

export function KnowledgeLibrary({ onIdentityFailure }: { onIdentityFailure: IdentityFailure }) {
  const memory = useDraftMemory();
  const location = useLocation();
  const owner = memory?.active ? memory.owner : null;
  const state = location.state?.library as LibraryReturn | undefined;
  const study = owner && state?.owner === owner ? state : undefined;
  return owner
    ? <LibraryView key={JSON.stringify([owner, memory?.epoch, location.key])} owner={owner} study={study} onIdentityFailure={onIdentityFailure} />
    : <p role="status">正在核对阅读账号…</p>;
}

function LibraryView({ owner, study, onIdentityFailure }: {
  owner: string; study?: LibraryReturn; onIdentityFailure: IdentityFailure;
}) {
  const navigate = useNavigate();
  const firstQuery = study?.reference ? canonicalLabels[study.reference] ?? "" : "";
  const [input, setInput] = useState(firstQuery);
  const [query, setQuery] = useState({ value: firstQuery, serial: 0 });
  const [result, setResult] = useState<{ serial: number; data: Result | null }>();
  const [history, setHistory] = useState<History | null>();
  const [historyReload, setHistoryReload] = useState(0);
  const [historyOffset, setHistoryOffset] = useState(0);
  const [selection, setSelection] = useState<{ entry: LibraryEntry; serial: number }>();
  const [detail, setDetail] = useState<{ serial: number; entry: LibraryEntry | null }>();
  const [targets, setTargets] = useState<Target[] | null>();
  const [chooseStudy, setChooseStudy] = useState(false);
  const [target, setTarget] = useState<string>();
  const [targetRetry, setTargetRetry] = useState(0);
  const [targetQuery, setTargetQuery] = useState("");
  const [submittedTargetQuery, setSubmittedTargetQuery] = useState("");
  const [concepts,setConcepts] = useState<LibraryEntry[] | null>();
  const [conceptRetry,setConceptRetry] = useState(0);
  const [questions,setQuestions] = useState<QuestionHistory | null>();
  const [questionPage,setQuestionPage] = useState(0);
  const [questionRetry,setQuestionRetry] = useState(0);
  const [selectedSession,setSelectedSession] = useState<string>();
  const [answerTransfer,setAnswerTransfer] = useState<{entry:LibraryEntry;turnId:string}>();
  useEffect(() => {
    if (!query.value) return;
    const controller = new AbortController();
    void request<Result>(`/api/knowledge-library/search?q=${encodeURIComponent(query.value)}`, {signal: controller.signal})
      .then(data => { if (!controller.signal.aborted) setResult({ serial: query.serial, data }); })
      .catch(error => {
        if (controller.signal.aborted) return;
        identityFailure(error, onIdentityFailure);
        setResult({ serial: query.serial, data: null });
      });
    return () => controller.abort();
  }, [query, onIdentityFailure]);
  useEffect(() => {
    const controller = new AbortController();
    void request<History>(`/api/knowledge-library/history?before=${historyOffset}`, {signal: controller.signal})
      .then(data => { if (!controller.signal.aborted) setHistory(data); })
      .catch(error => {
        if (controller.signal.aborted) return;
        identityFailure(error, onIdentityFailure);
        setHistory(null);
      });
    return () => controller.abort();
  }, [historyReload, historyOffset, onIdentityFailure]);
  useEffect(() => {
    if (!selection) return;
    const controller = new AbortController();
    const { knowledge_id, version } = selection.entry;
    void request<LibraryEntry>(`/api/knowledge-library/entries/${knowledge_id}/${version}/open`, {method:"POST",signal:controller.signal})
      .then(entry => {
        if (controller.signal.aborted) return;
        if (entry.knowledge_id !== knowledge_id || entry.version !== version) throw Error("scope");
        setDetail({ serial: selection.serial, entry });
        setHistoryOffset(0);
        setHistoryReload(value => value + 1);
      })
      .catch(error => {
        if (controller.signal.aborted) return;
        identityFailure(error, onIdentityFailure);
        setDetail({ serial: selection.serial, entry: null });
      });
    return () => controller.abort();
  }, [selection, onIdentityFailure]);
  useEffect(() => {
    if (!chooseStudy) return;
    const controller = new AbortController();
    void request<{items: Target[]}>(`/api/knowledge-library/research-targets?q=${encodeURIComponent(submittedTargetQuery)}`, {signal:controller.signal})
      .then(data => { if (!controller.signal.aborted) setTargets(data.items); })
      .catch(error => {
        if (controller.signal.aborted) return;
        identityFailure(error,onIdentityFailure);
        setTargets(null);
      });
    return () => controller.abort();
  }, [chooseStudy, targetRetry, submittedTargetQuery, onIdentityFailure]);
  useEffect(() => {
    const controller = new AbortController();
    void request<{items:LibraryEntry[]}>("/api/knowledge-questions/concepts", {signal:controller.signal})
      .then(data => { if (!controller.signal.aborted) setConcepts(Array.isArray(data.items) ? data.items : null); })
      .catch(error => { if (!controller.signal.aborted) { identityFailure(error,onIdentityFailure); setConcepts(null); } });
    return () => controller.abort();
  }, [conceptRetry,onIdentityFailure]);
  useEffect(() => {
    const controller = new AbortController();
    void request<QuestionHistory>(`/api/knowledge-questions/conversations?offset=${questionPage}`, {signal:controller.signal})
      .then(data => { if (!controller.signal.aborted) setQuestions(Array.isArray(data.items) ? data : null); })
      .catch(error => { if (!controller.signal.aborted) { identityFailure(error,onIdentityFailure); setQuestions(null); } });
    return () => controller.abort();
  }, [questionPage,questionRetry,onIdentityFailure]);

  const visible = result?.serial === query.serial ? result.data : undefined;
  const opened = selection && detail?.serial === selection.serial ? detail.entry : undefined;
  const backState = study ? { libraryReturn: {...study, entry: undefined} } : undefined;
  const select = (entry: LibraryEntry) => {
    setSelectedSession(undefined);
    setAnswerTransfer(undefined);
    setChooseStudy(false);
    setTarget(undefined);
    setTargets(undefined);
    setDetail(undefined);
    setSelection(old => ({entry,serial:(old?.serial ?? 0) + 1}));
  };
  function closeReader() {
    setSelection(undefined);
    setDetail(undefined);
    setSelectedSession(undefined);
    setChooseStudy(false);
    setAnswerTransfer(undefined);
  }
  function takeToStudy(runId: string, selected: LibraryEntry | null | undefined, turnId?: string) {
    if (!selected) return;
    navigate(`/runs/${runId}`, {state: {openReview: true, libraryReturn: {
      owner, runId, reference: study?.reference, entry: selected, answerTurnId: turnId,
    } satisfies LibraryReturn}});
  }
  function chooseAnswer(entry:LibraryEntry, turnId:string) {
    setTargets(undefined);
    setTarget(undefined);
    setAnswerTransfer({entry,turnId});
    setChooseStudy(true);
    setTargetRetry(n=>n+1);
  }
  function openHistory(item:QuestionHistory["items"][number]) {
    if (item.run_id) {
      navigate(`/runs/${item.run_id}`, {state:{libraryReturn:{owner,runId:item.run_id,
        reference:`E${item.knowledge_id.slice(1)}`,conversationId:item.id} satisfies LibraryReturn}});
      return;
    }
    setSelection(undefined);
    setChooseStudy(false);
    setAnswerTransfer(undefined);
    setSelectedSession(item.id);
  }
  return <PageFrame kind="workspace">
    <PageHeader title="知识库" leading={study ? <BackIconButton to={`/runs/${study.runId}`} state={backState} label="返回原研究" /> : undefined} />
    <SurfaceCard title="常用概念">
      {concepts === undefined && <p role="status">正在读取常用概念…</p>}
      {concepts === null && <><Alert type="warning" title="常用概念读取失败。" /><Button onClick={()=>setConceptRetry(n=>n+1)}>重试读取概念</Button></>}
      <div className="library-controls">{concepts?.map(entry => <Button key={entry.knowledge_id} onClick={()=>select(entry)}>{entry.label}</Button>)}</div>
    </SurfaceCard>
    <SurfaceCard title="按概念检索">
      <form className="library-controls" onSubmit={event => {
        event.preventDefault();
        setQuery(old => ({value:input.trim(),serial:old.serial+1}));
      }}>
        <Input aria-label="知识概念" value={input} maxLength={100} onChange={event=>setInput(event.target.value)} />
        <Button type="primary" htmlType="submit" aria-label="检索知识">检索</Button>
      </form>
      {!query.value && <p>请输入概念，例如气胸或胸腔积液。</p>}
      {query.value && visible === undefined && <p role="status">正在检索…</p>}
      {query.value && visible === null && <><Alert type="warning" title="知识检索失败。" /><Button onClick={()=>setQuery(old=>({...old,serial:old.serial+1}))}>重试检索</Button></>}
      {visible?.status === "no_match" && <p>没有匹配的知识条目。</p>}
      {visible?.items.map(entry => <LibraryRow key={entry.version} entry={entry} onOpen={select} />)}
    </SurfaceCard>
    <SurfaceCard title="我的知识问答">
      {questions === undefined && <p role="status">正在读取知识问答历史…</p>}
      {questions === null && <><Alert type="warning" title="知识问答历史读取失败。" /><Button onClick={()=>setQuestionRetry(n=>n+1)}>重试问答历史</Button></>}
      {questions?.items.length === 0 && <p>还没有知识问答。</p>}
      {questions?.items.map(item => <div className="library-row library-question-row" key={item.id}>
        <div>
          <p>{item.label} · {item.run_id ? "研究抽屉" : "独立知识库"} · 来源版本 {item.source_version}</p>
          <p>最近问题 {item.latest_question}</p>
        </div>
        <Button aria-label={`重开${item.label}问答 · ${item.source_version}`} onClick={()=>openHistory(item)}>重开{item.label}问答</Button>
      </div>)}
      {questionPage > 0 && <Button onClick={()=>setQuestionPage(n=>n-20)}>上一页问答</Button>}
      {questions?.next_offset != null && <Button onClick={()=>setQuestionPage(questions.next_offset!)}>下一页问答</Button>}
    </SurfaceCard>
    <SurfaceCard title="我的阅读历史">
      {history === undefined && <p role="status">正在读取阅读历史…</p>}
      {history === null && <><Alert type="warning" title="阅读历史暂不可用。" /><Button onClick={()=>setHistoryReload(x=>x+1)}>重试阅读历史</Button></>}
      {history?.items.length === 0 && <p>还没有阅读记录。</p>}
      {history?.items.map(entry => <LibraryRow key={entry.version} entry={entry} onOpen={select} />)}
      {historyOffset > 0 && <Button onClick={()=>setHistoryOffset(value=>value-50)}>上一页阅读历史</Button>}
      {history?.next_offset != null && <Button onClick={()=>setHistoryOffset(history.next_offset!)}>下一页阅读历史</Button>}
    </SurfaceCard>
    <Drawer open={Boolean(selection || selectedSession)} onClose={closeReader} destroyOnHidden
      title={selection ? selection.entry.label : "知识追问"}
      size="min(640px, 100vw)" classNames={{ body: "library-reader" }}>
    {selection && <section aria-label="知识原文">
      {opened === undefined && <p role="status">正在读取所选版本…</p>}
      {opened === null && <><Alert type="warning" title="知识版本读取失败。" /><Button onClick={()=>select(selection.entry)}>重试读取原文</Button></>}
      {opened && <>
        <LibrarySource entry={opened} />
        {study
          ? <Button onClick={()=>takeToStudy(study.runId,opened)}>将此版本带回原研究</Button>
          : <Button onClick={()=>{setAnswerTransfer(undefined);setChooseStudy(true);}}>选择研究以添加摘要</Button>}
      </>}
    </section>}
    {(opened || selectedSession) && <SurfaceCard title="知识追问">
      <KnowledgeConversation key={selectedSession ?? `${opened?.version}:${selection?.serial}`} initialId={selectedSession}
        start={opened ? {knowledge_id:opened.knowledge_id,version:opened.version} : undefined} onIdentityFailure={onIdentityFailure}
        onActivity={()=>setQuestionRetry(n=>n+1)} onTransfer={chooseAnswer} />
    </SurfaceCard>}
    {chooseStudy && <SurfaceCard title={answerTransfer ? "确认知识回答的目标研究" : "确认知识摘要的目标研究"}>
        <div className="library-controls">
          <form className="library-controls" onSubmit={event=>{
            event.preventDefault();
            setTarget(undefined);
            setTargets(undefined);
            setSubmittedTargetQuery(targetQuery.trim());
            setTargetRetry(n=>n+1);
          }}>
            <Input aria-label="研究名称" value={targetQuery} maxLength={100} onChange={event=>setTargetQuery(event.target.value)} />
            <Button htmlType="submit">查找研究</Button>
          </form>
          {targets === undefined && <p role="status">正在读取可用研究…</p>}
          {targets === null && <><Alert type="warning" title="研究列表读取失败。" /><Button onClick={()=>setTargetRetry(x=>x+1)}>重试读取研究</Button></>}
          {targets?.length === 0 && <p>没有匹配的已完成研究。</p>}
          {!!targets?.length && <>
            <Select aria-label="摘要目标研究" placeholder="请选择已完成的研究" value={target} onChange={setTarget} options={targets.map(item=>({value:item.run_id,label:item.display_name}))} />
            <Button disabled={!target} onClick={()=>target && takeToStudy(target,answerTransfer?.entry ?? opened,answerTransfer?.turnId)}>带到所选研究</Button>
          </>}
        </div>
    </SurfaceCard>}
    </Drawer>
  </PageFrame>;
}

function LibraryRow({entry,onOpen}: {entry:LibraryEntry;onOpen:(entry:LibraryEntry)=>void}) {
  return <div className="library-row">
    <span>{entry.label} · {entry.source.version}</span>
    <Button type="link" onClick={()=>onOpen(entry)} aria-label={`阅读${entry.label} ${entry.source.version}`}>阅读原文</Button>
  </div>;
}
