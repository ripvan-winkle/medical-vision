// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { App } from "./App";

beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  vi.stubGlobal("matchMedia", (media: string) => ({
    media,
    matches: false,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
it("resumes the exact protected route and router state after the original account signs back in", async () => {
  const original = { id: "owner", username: "reviewer", role: "user", expires_at: "2099-01-01T00:00:00Z" };
  let identity: "valid" | "expired" | "unavailable" = "valid";
  const fetchMock = vi.fn(async (path: string) => {
    if (path === "/api/auth/me") {
      if (identity === "expired") return new Response("{}", { status: 401 });
      if (identity === "unavailable") return new Response("{}", { status: 503 });
      return Response.json(original);
    }
    if (path === "/api/auth/login") {
      identity = "unavailable";
      return Response.json(original);
    }
    if (path === "/api/research-runs/run-a") return Response.json({
      id: "run-a", record_id: "record-a", run_number: 2, status: "succeeded", evidence: null, stages: [],
    });
    return new Response("{}", { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  const entry = {
    pathname: "/runs/run-a", search: "?records=q%3Dexample", hash: "#result",
    state: { openReview: true, marker: "original-history-entry" },
  };
  function LocationProbe() {
    const location = useLocation();
    return <output data-testid="entry">{location.pathname + location.search + location.hash} {location.state?.marker}</output>;
  }
  render(<MemoryRouter initialEntries={[entry]}><LocationProbe /><App /></MemoryRouter>);
  await screen.findByRole("heading", { name: "研究运行结果 · 第 2 次" });
  identity = "expired";
  fireEvent.focus(window);
  await screen.findByText("会话已失效。使用原账号重新登录可回到原页面。");
  fireEvent.change(screen.getByLabelText("用户名"), { target: { value: "reviewer" } });
  fireEvent.change(screen.getByLabelText("密码"), { target: { value: "test-password" } });
  fireEvent.click(screen.getByRole("button", { name: "进入影像工作台" }));
  await screen.findByText("身份服务暂不可用。");
  expect(screen.queryByRole("heading", { name: "研究运行结果 · 第 2 次" })).toBeNull();
  identity = "valid";
  fireEvent.click(screen.getByRole("button", { name: /重\s*试/ }));
  expect(await screen.findByRole("heading", { name: "研究运行结果 · 第 2 次" })).toBeTruthy();
  expect(screen.getByTestId("entry").textContent).toBe("/runs/run-a?records=q%3Dexample#result original-history-entry");
  expect(fetchMock.mock.calls.filter(([path]) => path === "/api/auth/login")).toHaveLength(1);
});

it("opens the workbench after ordinary login from the login route", async () => {
  const user = { id: "owner", username: "reviewer", role: "user", expires_at: "2099-01-01T00:00:00Z" };
  let signedIn = false;
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    if (path === "/api/auth/login") {
      signedIn = true;
      return Response.json(user);
    }
    if (path === "/api/auth/me") return signedIn ? Response.json(user) : new Response("{}", { status: 401 });
    if (path === "/api/samples") return Response.json([]);
    return new Response("{}", { status: 404 });
  }));
  render(<MemoryRouter initialEntries={["/login"]}><App /></MemoryRouter>);
  await screen.findByText("登录系统");
  fireEvent.change(screen.getByLabelText("用户名"), { target: { value: "reviewer" } });
  fireEvent.change(screen.getByLabelText("密码"), { target: { value: "test-password" } });
  fireEvent.click(screen.getByRole("button", { name: "进入影像工作台" }));
  expect(await screen.findByRole("heading", { name: "影像工作台" })).toBeTruthy();
});
it("hides old identity on focus and recovers to login after revocation", async () => {
  let calls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path === "/api/auth/me") {
        calls++;
        return calls === 1
          ? new Response(
              JSON.stringify({
                id: "1",
                username: "admin",
                role: "admin",
                expires_at: "2099-01-01T00:00:00Z",
              }),
            )
          : new Response("{}", { status: 401 });
      }
      if (path === "/api/users")
        return new Response(
          JSON.stringify([
            { id: "2", username: "private-name", role: "user", active: true },
          ]),
        );
      return new Response("{}");
    }),
  );
  render(
    <MemoryRouter initialEntries={["/users"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("private-name")).toBeTruthy();
  fireEvent.focus(window);
  await waitFor(() => expect(screen.queryByText("private-name")).toBeNull());
  expect(await screen.findByText("登录系统")).toBeTruthy();
});
it("shows unavailable and permits recovery without retaining prior identity", async () => {
  let calls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path === "/api/auth/me") {
        calls++;
        return calls === 1
          ? new Response("{}", { status: 503 })
          : new Response("{}", { status: 401 });
      }
      return new Response("{}");
    }),
  );
  render(
    <MemoryRouter>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("身份服务暂不可用。")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /重\s*试/ }));
  expect(await screen.findByText("登录系统")).toBeTruthy();
});
it("ignores an old identity response after a newer revalidation", async () => {
  let resolveOld!: (response: Response) => void;
  let calls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path !== "/api/auth/me") return Promise.resolve(new Response("{}"));
      calls++;
      if (calls === 1)
        return new Promise<Response>((resolve) => {
          resolveOld = resolve;
        });
      return Promise.resolve(new Response("{}", { status: 401 }));
    }),
  );
  render(
    <MemoryRouter>
      <App />
    </MemoryRouter>,
  );
  fireEvent(
    window,
    new StorageEvent("storage", { key: "vision-session-invalidated" }),
  );
  expect(await screen.findByText("登录系统")).toBeTruthy();
  resolveOld(
    new Response(
      JSON.stringify({
        id: "old",
        username: "old-identity",
        role: "admin",
        expires_at: "2099-01-01T00:00:00Z",
      }),
    ),
  );
  await waitFor(() => expect(screen.queryByText("old-identity")).toBeNull());
});
it("masks existing user data when identity service fails and recovers on retry", async () => {
  let calls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path === "/api/auth/me") {
        calls++;
        if (calls === 1)
          return new Response(
            JSON.stringify({
              id: "1",
              username: "old-admin",
              role: "admin",
              expires_at: "2099-01-01T00:00:00Z",
            }),
          );
        if (calls === 2) return new Response("{}", { status: 503 });
        return new Response("{}", { status: 401 });
      }
      if (path === "/api/users")
        return new Response(
          JSON.stringify([
            { id: "2", username: "private-row", role: "user", active: true },
          ]),
        );
      return new Response("{}");
    }),
  );
  render(
    <MemoryRouter initialEntries={["/users"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("private-row")).toBeTruthy();
  fireEvent(
    window,
    new StorageEvent("storage", { key: "vision-session-invalidated" }),
  );
  expect(await screen.findByText("身份服务暂不可用。")).toBeTruthy();
  expect(screen.queryByText("private-row")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /重\s*试/ }));
  expect(await screen.findByText("登录系统")).toBeTruthy();
});
it("revalidates an expired session without keeping its identity", async () => {
  let calls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      calls++;
      return calls === 1
        ? new Response(
            JSON.stringify({
              id: "1",
              username: "expired-user",
              role: "user",
              expires_at: "2000-01-01T00:00:00Z",
            }),
          )
        : new Response("{}", { status: 401 });
    }),
  );
  render(
    <MemoryRouter>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("登录系统")).toBeTruthy();
  expect(screen.queryByText("expired-user")).toBeNull();
});
it("revalidates after logout even if localStorage writes fail", async () => {
  let sessions = 0;
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("denied");
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path === "/api/auth/me")
        return ++sessions === 1
          ? new Response(
              JSON.stringify({
                id: "1",
                username: "old-admin",
                role: "admin",
                expires_at: "2099-01-01T00:00:00Z",
              }),
            )
          : new Response("{}", { status: 401 });
      if (path === "/api/auth/logout") return new Response("{}");
      return new Response('{"status":"ready"}');
    }),
  );
  render(
    <MemoryRouter>
      <App />
    </MemoryRouter>,
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "old-admin的用户菜单" }),
  );
  expect(await screen.findByText("old-admin")).toBeTruthy();
  fireEvent.click(screen.getByRole("menuitem", { name: "退出" }));
  expect(await screen.findByText("登录系统")).toBeTruthy();
  expect(screen.queryByText("old-admin")).toBeNull();
  vi.restoreAllMocks();
});
it("hides prior invitation and user list on invite service failure", async () => {
  let invitations = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      if (path === "/api/auth/me")
        return new Response(
          JSON.stringify({
            id: "1",
            username: "admin",
            role: "admin",
            expires_at: "2099-01-01T00:00:00Z",
          }),
        );
      if (path === "/api/users")
        return new Response(
          JSON.stringify([
            { id: "2", username: "private-row", role: "user", active: false },
          ]),
        );
      if (path === "/api/users/invite" && init?.method === "POST")
        return ++invitations === 1
          ? new Response(JSON.stringify({ code: "one-time-sensitive-code" }))
          : new Response("{}", { status: 503 });
      return new Response("{}");
    }),
  );
  render(
    <MemoryRouter initialEntries={["/users"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("private-row")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("用户名"), {
    target: { value: "person" },
  });
  fireEvent.click(screen.getByText("创建或重新签发设置码"));
  expect(await screen.findByText("one-time-sensitive-code")).toBeTruthy();
  fireEvent.click(screen.getByText("创建或重新签发设置码"));
  await waitFor(() => expect(screen.queryByText("private-row")).toBeNull());
  expect(screen.queryByText("one-time-sensitive-code")).toBeNull();
  expect(await screen.findByText("身份服务暂不可用。")).toBeTruthy();
});
it.each([401, 503])(
  "clears issued code if the subsequent list request returns %s",
  async (status) => {
    let lists = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => {
        if (path === "/api/auth/me")
          return new Response(
            JSON.stringify({
              id: "1",
              username: "admin",
              role: "admin",
              expires_at: "2099-01-01T00:00:00Z",
            }),
          );
        if (path === "/api/users")
          return ++lists === 1
            ? new Response(
                JSON.stringify([
                  {
                    id: "2",
                    username: "private-row",
                    role: "user",
                    active: false,
                  },
                ]),
              )
            : new Response("{}", { status });
        if (path === "/api/users/invite")
          return new Response(JSON.stringify({ code: "sensitive-code" }));
        return new Response("{}");
      }),
    );
    render(
      <MemoryRouter initialEntries={["/users"]}>
        <App />
      </MemoryRouter>,
    );
    expect(await screen.findByText("private-row")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("用户名"), {
      target: { value: "person" },
    });
    fireEvent.click(screen.getByText("创建或重新签发设置码"));
    await waitFor(() => expect(screen.queryByText("private-row")).toBeNull());
    expect(screen.queryByText("sensitive-code")).toBeNull();
    expect(
      await screen.findByText(
        status === 503 ? "身份服务暂不可用。" : "登录系统",
      ),
    ).toBeTruthy();
  },
);
it("discards a late invitation after identity invalidation", async () => {
  let resolveInvite!: (response: Response) => void;
  let meCalls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me")
        return Promise.resolve(
          ++meCalls === 1
            ? new Response(
                JSON.stringify({
                  id: "1",
                  username: "admin",
                  role: "admin",
                  expires_at: "2099-01-01T00:00:00Z",
                }),
              )
            : new Response("{}", { status: 401 }),
        );
      if (path === "/api/users")
        return Promise.resolve(
          new Response(
            JSON.stringify([
              { id: "2", username: "private-row", role: "user", active: false },
            ]),
          ),
        );
      if (path === "/api/users/invite")
        return new Promise<Response>((resolve) => {
          resolveInvite = resolve;
        });
      return Promise.resolve(new Response("{}"));
    }),
  );
  render(
    <MemoryRouter initialEntries={["/users"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("private-row")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("用户名"), {
    target: { value: "person" },
  });
  fireEvent.click(screen.getByText("创建或重新签发设置码"));
  fireEvent(
    window,
    new StorageEvent("storage", { key: "vision-session-invalidated" }),
  );
  expect(await screen.findByText("登录系统")).toBeTruthy();
  resolveInvite(new Response(JSON.stringify({ code: "late-secret" })));
  await waitFor(() => expect(screen.queryByText("late-secret")).toBeNull());
});
it("ignores a late user-list result after session invalidation", async () => {
  let resolveList!: (response: Response) => void;
  let meCalls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me")
        return Promise.resolve(
          ++meCalls === 1
            ? new Response(
                JSON.stringify({
                  id: "1",
                  username: "admin",
                  role: "admin",
                  expires_at: "2099-01-01T00:00:00Z",
                }),
              )
            : new Response("{}", { status: 401 }),
        );
      if (path === "/api/users")
        return new Promise<Response>((resolve) => {
          resolveList = resolve;
        });
      return Promise.resolve(new Response("{}"));
    }),
  );
  render(
    <MemoryRouter initialEntries={["/users"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("加载中…")).toBeTruthy();
  fireEvent(
    window,
    new StorageEvent("storage", { key: "vision-session-invalidated" }),
  );
  expect(await screen.findByText("登录系统")).toBeTruthy();
  resolveList(
    new Response(
      JSON.stringify([
        { id: "2", username: "late-private", role: "user", active: true },
      ]),
    ),
  );
  await waitFor(() => expect(screen.queryByText("late-private")).toBeNull());
});
it("retains invitation and draft while same identity is revalidated", async () => {
  let resolveCheck!: (response: Response) => void;
  let checks = 0;
  const admin = {
    id: "a",
    username: "admin",
    role: "admin",
    expires_at: "2099-01-01T00:00:00Z",
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/me")
        return ++checks === 1
          ? Promise.resolve(new Response(JSON.stringify(admin)))
          : new Promise<Response>((r) => {
              resolveCheck = r;
            });
      if (path === "/api/users") return Promise.resolve(new Response("[]"));
      if (path === "/api/users/invite")
        return Promise.resolve(
          new Response(JSON.stringify({ code: "test-only-code" })),
        );
      return Promise.resolve(new Response("{}"));
    }),
  );
  render(
    <MemoryRouter initialEntries={["/users"]}>
      <App />
    </MemoryRouter>,
  );
  const input = await screen.findByLabelText("用户名");
  fireEvent.change(input, { target: { value: "draft-user" } });
  fireEvent.click(screen.getByText("创建或重新签发设置码"));
  expect(await screen.findByText("test-only-code")).toBeTruthy();
  fireEvent.focus(window);
  expect(screen.getByText("test-only-code").closest("[inert]")).toBeTruthy();
  resolveCheck(new Response(JSON.stringify(admin)));
  await waitFor(() =>
    expect(screen.getByText("test-only-code").closest("[inert]")).toBeNull(),
  );
  expect((screen.getByLabelText("用户名") as HTMLInputElement).value).toBe(
    "draft-user",
  );
});
it.each([
  ["/login", "用户名"],
  ["/setup", "设置码"],
])("retains anonymous %s input during focus 401", async (path, label) => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response("{}", { status: 401 })),
  );
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  const input = await screen.findByLabelText(label);
  fireEvent.change(input, { target: { value: "draft-value" } });
  input.focus();
  fireEvent.focus(window);
  await waitFor(() => expect(document.activeElement).toBe(input));
  expect((screen.getByLabelText(label) as HTMLInputElement).value).toBe(
    "draft-value",
  );
});
it("clears management state when background revalidation changes identity", async () => {
  let calls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path === "/api/auth/me")
        return new Response(
          JSON.stringify(
            ++calls === 1
              ? {
                  id: "a",
                  username: "admin",
                  role: "admin",
                  expires_at: "2099-01-01T00:00:00Z",
                }
              : {
                  id: "b",
                  username: "other",
                  role: "user",
                  expires_at: "2099-01-01T00:00:00Z",
                },
          ),
        );
      if (path === "/api/users")
        return new Response(
          JSON.stringify([
            { id: "z", username: "private-row", role: "user", active: true },
          ]),
        );
      return new Response("{}");
    }),
  );
  render(
    <MemoryRouter initialEntries={["/users"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("private-row")).toBeTruthy();
  fireEvent.focus(window);
  expect(await screen.findByRole("heading", { name: "影像工作台" })).toBeTruthy();
  expect(screen.queryByText("private-row")).toBeNull();
});
it("background 503 removes protected data and stays unavailable", async () => {
  let calls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path === "/api/auth/me")
        return ++calls === 1
          ? new Response(
              JSON.stringify({
                id: "a",
                username: "admin",
                role: "admin",
                expires_at: "2099-01-01T00:00:00Z",
              }),
            )
          : new Response("{}", { status: 503 });
      if (path === "/api/users")
        return new Response(
          JSON.stringify([
            { id: "z", username: "private-row", role: "user", active: true },
          ]),
        );
      return new Response("{}");
    }),
  );
  render(
    <MemoryRouter initialEntries={["/users"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("private-row")).toBeTruthy();
  fireEvent.focus(window);
  expect(await screen.findByText("身份服务暂不可用。")).toBeTruthy();
  expect(screen.queryByText("private-row")).toBeNull();
});
it("clears management state if same user loses admin role", async () => {
  let calls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path === "/api/auth/me")
        return new Response(
          JSON.stringify({
            id: "same",
            username: "person",
            role: ++calls === 1 ? "admin" : "user",
            expires_at: "2099-01-01T00:00:00Z",
          }),
        );
      if (path === "/api/users")
        return new Response(
          JSON.stringify([
            { id: "z", username: "private-row", role: "user", active: true },
          ]),
        );
      return new Response("{}");
    }),
  );
  render(
    <MemoryRouter initialEntries={["/users"]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByText("private-row")).toBeTruthy();
  fireEvent.focus(window);
  expect(await screen.findByText("无权访问")).toBeTruthy();
  expect(screen.queryByText("private-row")).toBeNull();
});
