// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useEffect } from "react";
import { DraftMemoryProvider, useDraftMemory } from "./DraftMemory";
import { RecordOrganization } from "./RecordOrganization";
const record={id:"r1",display_name:"原始名称",source_label:"原始来源",archived:false,metadata_version:0};
const reply=(value:unknown,status=200)=>Promise.resolve(new Response(JSON.stringify(value),{status}));
function Host({changed}:{changed:()=>void}) {const m=useDraftMemory()!;useEffect(()=>m.authorize("a"),[m.authorize]);return <RecordOrganization record={record} onChanged={changed} onIdentityFailure={()=>{}}/>;}
const mount=(changed=vi.fn())=>render(<DraftMemoryProvider><Host changed={changed}/></DraftMemoryProvider>);
beforeEach(()=>{vi.stubGlobal("matchMedia",()=>({matches:false,addEventListener(){},removeEventListener(){}}));vi.stubGlobal("ResizeObserver",class {observe(){} unobserve(){} disconnect(){}});});
afterEach(()=>{cleanup();vi.unstubAllGlobals();});
it("rejects controls and overlong names while retaining the input",async()=>{
 const fetchMock=vi.fn();vi.stubGlobal("fetch",fetchMock);mount();fireEvent.click(await screen.findByRole("button",{name:"重命名"}));
 const input=screen.getByLabelText("记录名称") as HTMLInputElement;fireEvent.change(input,{target:{value:"🩺".repeat(81)}});fireEvent.click(screen.getByRole("button",{name:"确认保存"}));
 expect(await screen.findByText("名称须为 1–80 个字符。")).toBeTruthy();expect(input.value).toBe("🩺".repeat(81));expect(fetchMock).not.toHaveBeenCalled();
 fireEvent.change(input,{target:{value:"第一行\n第二行"}});fireEvent.click(screen.getByRole("button",{name:"确认保存"}));
 expect(await screen.findByText("名称不能包含换行或控制字符。")).toBeTruthy();expect(input.value).toBe("第一行\n第二行");expect(fetchMock).not.toHaveBeenCalled();
});
it("keeps the intended rename on a stale-version conflict until explicit adoption",async()=>{
 const calls:unknown[]=[];const changed=vi.fn();vi.stubGlobal("fetch",vi.fn((_url,options)=>{calls.push(JSON.parse(options.body));return calls.length===1?reply({current:{...record,display_name:"其他修改",metadata_version:1}},409):reply({...record,outcome:"applied",display_name:"我的输入",metadata_version:2});}));mount(changed);
 fireEvent.click(await screen.findByRole("button",{name:"重命名"}));fireEvent.change(screen.getByLabelText("记录名称"),{target:{value:"我的输入"}});fireEvent.click(screen.getByRole("button",{name:"确认保存"}));
 expect(await screen.findByText(/记录已被其他操作修改/)).toBeTruthy();expect((screen.getByLabelText("记录名称") as HTMLInputElement).value).toBe("我的输入");
 fireEvent.click(screen.getByRole("button",{name:"采用最新状态并保留输入"}));fireEvent.click(screen.getByRole("button",{name:"确认保存"}));await waitFor(()=>expect(changed).toHaveBeenCalledOnce());
 expect(calls).toEqual([{expected_version:0,display_name:"我的输入"},{expected_version:1,display_name:"我的输入"}]);
});
it("queries current metadata before resolving a lost successful archive reply",async()=>{
 const calls:string[]=[];const changed=vi.fn();vi.stubGlobal("fetch",vi.fn((_url,options)=>{calls.push(options.method||"GET");return options.method==="PUT"?Promise.reject(Error("lost")):reply({...record,archived:true,metadata_version:1});}));mount(changed);
 fireEvent.click(await screen.findByRole("button",{name:"归 档"}));fireEvent.click(screen.getByRole("button",{name:"确认归档"}));expect(await screen.findByText(/结果未知/)).toBeTruthy();expect(changed).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole("button",{name:"查询当前状态"}));await waitFor(()=>expect(changed).toHaveBeenCalledOnce());expect(calls).toEqual(["PUT","GET"]);
});

it("preserves an open rename and its input across same-account revalidation",async()=>{
 function Shell() { const m=useDraftMemory()!;useEffect(()=>m.authorize("a"),[m.authorize]);return <><button onClick={()=>m.suspend()}>暂停验证</button><button onClick={()=>m.authorize("a")}>恢复验证</button><RecordOrganization record={record} onChanged={()=>{}} onIdentityFailure={()=>{}}/></>; }
 render(<DraftMemoryProvider><Shell/></DraftMemoryProvider>);
 fireEvent.click(await screen.findByRole("button",{name:"重命名"}));fireEvent.change(screen.getByLabelText("记录名称"),{target:{value:"保留输入"}});
 fireEvent.click(screen.getByRole("button",{name:"暂停验证"}));fireEvent.click(screen.getByRole("button",{name:"恢复验证"}));
 expect((screen.getByLabelText("记录名称") as HTMLInputElement).value).toBe("保留输入");
});

it("keeps an interrupted operation unknown until current metadata is queried",async()=>{
 function Shell() {const m=useDraftMemory()!;useEffect(()=>m.authorize("a"),[m.authorize]);return <><button onClick={()=>m.suspend()}>暂停验证</button><button onClick={()=>m.authorize("a")}>恢复验证</button><RecordOrganization record={record} onChanged={()=>{}} onIdentityFailure={()=>{}}/></>;}
 vi.stubGlobal("fetch",vi.fn((_url,options)=>options.method==="PUT" ? new Promise((_resolve,reject)=>options.signal.addEventListener("abort",()=>reject(Error("aborted")))) : reply({...record,display_name:"原始名称",metadata_version:0})));
 render(<DraftMemoryProvider><Shell/></DraftMemoryProvider>);fireEvent.click(await screen.findByRole("button",{name:"重命名"}));fireEvent.change(screen.getByLabelText("记录名称"),{target:{value:"保留意图"}});fireEvent.click(screen.getByRole("button",{name:"确认保存"}));
 fireEvent.click(screen.getByRole("button",{name:"暂停验证"}));fireEvent.click(screen.getByRole("button",{name:"恢复验证"}));
 expect(await screen.findByText(/操作结果未知/)).toBeTruthy();expect((screen.getByLabelText("记录名称") as HTMLInputElement).value).toBe("保留意图");expect(screen.getByRole("button",{name:"查询当前状态"})).toBeTruthy();
});

it("marks the current write unknown synchronously when its signal aborts before cleanup",async()=>{
 let suspend!:()=>void, authorize!:()=>void;
 function Shell(){const m=useDraftMemory()!;suspend=m.suspend;authorize=()=>m.authorize("a");useEffect(()=>m.authorize("a"),[m.authorize]);return <RecordOrganization record={record} onChanged={()=>{}} onIdentityFailure={()=>{}}/>;}
 vi.stubGlobal("fetch",vi.fn((_url,options)=>new Promise((_resolve,reject)=>options.signal.addEventListener("abort",()=>reject(Error("aborted")),{once:true}))));
 render(<DraftMemoryProvider><Shell/></DraftMemoryProvider>);
 fireEvent.click(await screen.findByRole("button",{name:"重命名"}));fireEvent.change(screen.getByLabelText("记录名称"),{target:{value:"实际中断输入"}});fireEvent.click(screen.getByRole("button",{name:"确认保存"}));
 await act(async()=>{suspend();await Promise.resolve();});await act(async()=>{authorize();});
 expect(await screen.findByText(/操作结果未知/)).toBeTruthy();expect((screen.getByLabelText("记录名称") as HTMLInputElement).value).toBe("实际中断输入");expect(screen.getByRole("button",{name:"查询当前状态"})).toBeTruthy();
});
