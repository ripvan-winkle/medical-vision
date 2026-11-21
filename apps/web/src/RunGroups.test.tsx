// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useEffect } from "react";
import { MemoryRouter, useLocation } from "react-router";
import { DraftMemoryProvider, useDraftMemory } from "./DraftMemory";
import { RunGroups } from "./RunGroups";

const onIdentityFailure = vi.fn();
const groupReply=(status:string)=>Response.json({current_id:"run-one",items:[
  {id:"run-one",run_number:1,status,created_at:"2026-11-18T00:00:00Z",version_count:0},
]});

function Authorized({status,recordId="record"}:{status:string;recordId?:string}) {
  const memory=useDraftMemory()!;
  const authorize=memory.authorize;
  const location=useLocation();
  useEffect(()=>authorize("owner"),[authorize]);
  return <><p>{location.pathname}</p><RunGroups key={recordId} selectedRun="run-one" selectedStatus={status} recordId={recordId} onIdentityFailure={onIdentityFailure}/></>;
}

afterEach(()=>{
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

function setupFetch(fetchMock:typeof fetch) {
  vi.stubGlobal("matchMedia",()=>({matches:false,addEventListener(){},removeEventListener(){},addListener(){},removeListener(){}}));
  vi.stubGlobal("ResizeObserver",class {observe(){} unobserve(){} disconnect(){}});
  vi.stubGlobal("fetch",fetchMock);
}
const wrap=(status:string,recordId?:string)=><MemoryRouter><DraftMemoryProvider><Authorized status={status} recordId={recordId}/></DraftMemoryProvider></MemoryRouter>;

it("refreshes groups on the same page when the running status becomes terminal",async()=>{
  let status="running";
  const mock=vi.fn(async()=>groupReply(status));
  setupFetch(mock);
  const view=render(wrap("running"));
  await screen.findByText("运行中");
  expect(screen.getByText("当前运行")).toBeTruthy();
  expect(screen.queryByRole("button",{name:"重新分析"})).toBeNull();
  status="succeeded";
  view.rerender(wrap("succeeded"));
  expect(await screen.findByRole("button",{name:"重新分析"})).toBeTruthy();
  expect(mock).toHaveBeenCalledTimes(2);
});

it("does not navigate from an unmounted late receipt and retains the original key for lookup",async()=>{
  let complete!: (value:Response)=>void;
  let signal:AbortSignal|null|undefined;
  let key:string|undefined;
  const mock=vi.fn((input:RequestInfo|URL,options?:RequestInit)=>{
    const path=String(input);
    if(options?.method==="POST") {
      key=(options.headers as Record<string,string>)["Idempotency-Key"];
      signal=options.signal;
      return new Promise<Response>(resolve=>{complete=resolve;});
    }
    if(path.endsWith("/operations/"+key)) return Promise.resolve(Response.json({lookup:"resolved",id:"run-two",run_number:2}));
    return Promise.resolve(groupReply("succeeded"));
  });
  setupFetch(mock);
  const view=render(wrap("succeeded"));
  fireEvent.click(await screen.findByRole("button",{name:"重新分析"}));
  fireEvent.click(await screen.findByRole("button",{name:"确认发起"}));
  await waitFor(()=>expect(key).toBeTruthy());
  view.rerender(wrap("succeeded","other-record"));
  expect(signal?.aborted).toBe(true);
  complete(Response.json({id:"run-two",run_number:2}));
  expect(screen.queryByText("/runs/run-two")).toBeNull();
  view.rerender(wrap("succeeded"));
  fireEvent.click(await screen.findByRole("button",{name:"处理重新分析发起"}));
  fireEvent.click(await screen.findByRole("button",{name:"查询发起结果"}));
  expect(await screen.findByText("/runs/run-two")).toBeTruthy();
  expect(mock.mock.calls.filter(([,options])=>options?.method==="POST")).toHaveLength(1);
});
