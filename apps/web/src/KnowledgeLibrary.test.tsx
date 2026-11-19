// @vitest-environment jsdom
import { useEffect } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { DraftMemoryProvider, useDraftMemory } from "./DraftMemory";
import { KnowledgeLibrary } from "./KnowledgeLibrary";

const entry = {
  knowledge_id:"K901", version:"a".repeat(64), label:"合成概念",
  corpus_version:"fixture", concept:{text:"合成解释"}, excerpt:{text:"隔离原文"},
  limitation:"本地测试", source:{
    title:"合成资料", organization:"测试机构", version:"v1", location:"第 1 节",
    url:"https://example.org/source",
  }, license:{name:"测试许可",url:"https://example.org/license"},
};
const onIdentityFailure = vi.fn();
const answer = (value: unknown, status = 200) => new Response(JSON.stringify(value),{status});

function Account({owner}: {owner:string}) {
  const memory = useDraftMemory()!;
  useEffect(() => { memory.authorize(owner); }, [memory.authorize,owner]);
  return <KnowledgeLibrary onIdentityFailure={onIdentityFailure} />;
}

function View({owner}: {owner:string}) {
  return <MemoryRouter initialEntries={["/knowledge"]}>
    <DraftMemoryProvider><Account owner={owner} /></DraftMemoryProvider>
  </MemoryRouter>;
}

afterEach(() => { cleanup();vi.unstubAllGlobals(); });

it("keeps search and source retry available when reading history fails", async () => {
  let detailAttempts=0;
  vi.stubGlobal("fetch",vi.fn(async (path:string)=>{
    if(path.includes("/knowledge-questions/")) return answer({items:[],next_offset:null});
    if(path.includes("/history")) return answer({},503);
    if(path.includes("/search")) return answer({status:"matched",items:[entry]});
    detailAttempts++;
    return detailAttempts === 1 ? answer({},503) : answer(entry);
  }));
  render(<View owner="a" />);
  expect(await screen.findByText("阅读历史暂不可用。")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("知识概念"), {target:{value:"合成概念"}});
  fireEvent.click(screen.getByRole("button",{name:"检索知识"}));
  fireEvent.click(await screen.findByRole("button",{name:"阅读合成概念 v1"}));
  expect(await screen.findByText("知识版本读取失败。")).toBeTruthy();
  fireEvent.click(screen.getByRole("button",{name:"重试读取原文"}));
  expect(await screen.findByText("隔离原文")).toBeTruthy();
});

it("ignores a delayed reading response after switching accounts", async () => {
  let resolveOld: (value:Response)=>void=()=>{};
  const old = new Promise<Response>(resolve=>{resolveOld=resolve;});
  const fetcher=vi.fn().mockImplementationOnce(()=>old)
    .mockImplementation(async ()=>answer({items:[],next_offset:null}));
  vi.stubGlobal("fetch",fetcher);
  const view=render(<View owner="a" />);
  expect(await screen.findByText("正在读取阅读历史…")).toBeTruthy();
  view.rerender(<View owner="b" />);
  expect(await screen.findByText("还没有阅读记录。")).toBeTruthy();
  await act(async ()=>{resolveOld(answer({items:[entry],next_offset:null}));});
  expect(screen.queryByText(/合成概念 · v1/)).toBeNull();
});

it("distinguishes same-concept history versions and ignores the prior session response", async () => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  const histories = [
    {id:"new",run_id:null,label:entry.label,knowledge_id:entry.knowledge_id,source_version:"v2",latest_question:"新版未找到依据的问题"},
    {id:"old",run_id:null,label:entry.label,knowledge_id:entry.knowledge_id,source_version:"v1",latest_question:"旧版定义问题"},
  ];
  let resolveOld: (value:Response)=>void=()=>{};
  const delayed = new Promise<Response>(resolve=>{resolveOld=resolve;});
  vi.stubGlobal("fetch",vi.fn(async (path:string)=>{
    if (path.includes("/conversations?")) return answer({items:histories,next_offset:null});
    if (path.endsWith("/conversations/old")) return delayed;
    if (path.endsWith("/conversations/new")) return answer({id:"new",run_id:null,body_key:null,
      entry:{...entry,source:{...entry.source,version:"v2"}},turns:[{id:"miss",question:"新版未找到依据的问题",status:"no_match",answer:null}]});
    return answer({items:[],next_offset:null});
  }));
  render(<View owner="a" />);
  expect(await screen.findByText(/最近问题 新版未找到依据的问题/)).toBeTruthy();
  expect(screen.getByText(/来源版本 v1/)).toBeTruthy();
  expect(screen.getByText(/来源版本 v2/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button",{name:`重开${entry.label}问答 · v1`}));
  fireEvent.click(screen.getByRole("button",{name:`重开${entry.label}问答 · v2`}));
  expect(await screen.findByText(/当前概念没有匹配到这个问题/)).toBeTruthy();
  await act(async ()=>{resolveOld(answer({id:"old",run_id:null,body_key:null,entry,
    turns:[{id:"late",question:"旧版定义问题",status:"succeeded",answer:"迟到的旧正文"}]}));});
  expect(screen.queryByText("迟到的旧正文")).toBeNull();
});
