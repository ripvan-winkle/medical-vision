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
const managedAdmin = { id: "1", username: "manager", role: "admin", expires_at: "2099-01-01T00:00:00Z" };
const managedUser = { id: "2", username: "created-user", role: "user", active: true, state: "active", has_password: true };
const fixturePassword = "fixture-only-credential";

function addFixtureAccount() {
  fireEvent.change(screen.getByLabelText("用户名"), { target: { value: managedUser.username } });
  fireEvent.change(screen.getByLabelText("初始密码"), { target: { value: fixturePassword } });
  fireEvent.click(screen.getByRole("button", { name: "新增账号" }));
}

it("creates a direct-login account and clears its password field", async () => {
  let created = false;
  const fetchMock = vi.fn(async (path: string, options?: RequestInit) => {
    if (path === "/api/auth/me") return Response.json(managedAdmin);
    if (path === "/api/users" && options?.method === "POST") {
      expect(JSON.parse(String(options.body))).toEqual({
        username: managedUser.username, role: "user", password: fixturePassword,
      });
      created = true;
      return Response.json(managedUser, { status: 201 });
    }
    if (path === "/api/users") return Response.json(created ? [managedUser] : []);
    return Response.json({});
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<MemoryRouter initialEntries={["/users"]}><App /></MemoryRouter>);
  await screen.findByRole("heading", { name: "账号管理" });
  addFixtureAccount();
  expect(await screen.findByText("已新增 created-user，现在可以登录。")).toBeTruthy();
  expect(await screen.findByText("已启用")).toBeTruthy();
  expect(screen.getByLabelText<HTMLInputElement>("初始密码").value).toBe("");
  expect(screen.queryByText(fixturePassword)).toBeNull();
});

it.each(["disable", "enable", "reset-password"] as const)(
  "calls the requested account action: %s",
  async operation => {
    const labels = { disable: "停用", enable: "启用", "reset-password": "重设密码" };
    const account = { ...managedUser, active: operation !== "enable" };
    const label = labels[operation];
    const fetchMock = vi.fn(async (path: string) => {
      if (path === "/api/auth/me") return Response.json(managedAdmin);
      if (path === "/api/users") return Response.json([account]);
      return Response.json({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<MemoryRouter initialEntries={["/users"]}><App /></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: `${label} ${account.username}` }));
    if (operation === "reset-password")
      fireEvent.change(screen.getByLabelText("新密码"), { target: { value: fixturePassword } });
    fireEvent.click(screen.getByRole("button", { name: `确认${label}` }));
    expect(await screen.findByText(`${account.username} 已${label}。`)).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith(`/api/users/${account.id}/${operation}`, expect.objectContaining({
      method: "POST",
      body: operation === "reset-password" ? JSON.stringify({ password: fixturePassword }) : undefined,
    }));
    expect(screen.queryByLabelText<HTMLInputElement>("新密码")?.value ?? "").toBe("");
  },
);

it("denies direct access to account management for a regular user", async () => {
  const fetchMock = vi.fn(async (path: string) => {
    if (path === "/api/auth/me") return Response.json({ ...managedAdmin, role: "user" });
    return Response.json({});
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<MemoryRouter initialEntries={["/users"]}><App /></MemoryRouter>);
  expect(await screen.findByRole("heading", { name: "无权访问" })).toBeTruthy();
  expect(screen.queryByText("账号管理")).toBeNull();
  expect(fetchMock.mock.calls.some(([path]) => path === "/api/users")).toBe(false);
});

it.each([401, 503])("clears management data if list reload returns %s", async status => {
  let lists = 0;
  vi.stubGlobal("fetch", vi.fn(async (path: string, options?: RequestInit) => {
    if (path === "/api/auth/me") return Response.json(managedAdmin);
    if (path === "/api/users" && options?.method === "POST") return Response.json(managedUser);
    if (path === "/api/users")
      return ++lists === 1 ? Response.json([managedUser]) : new Response("{}", { status });
    return Response.json({});
  }));
  render(<MemoryRouter initialEntries={["/users"]}><App /></MemoryRouter>);
  await screen.findByText(managedUser.username);
  addFixtureAccount();
  await screen.findByText(status === 503 ? "身份服务暂不可用。" : "登录系统");
  expect(screen.queryByText(managedUser.username)).toBeNull();
});

it("discards a late creation result after identity invalidation", async () => {
  let resolveCreation!: (response: Response) => void;
  let checks = 0;
  vi.stubGlobal("fetch", vi.fn((path: string, options?: RequestInit) => {
    if (path === "/api/auth/me") return Promise.resolve(++checks === 1
      ? Response.json(managedAdmin) : new Response("{}", { status: 401 }));
    if (path === "/api/users" && options?.method === "POST")
      return new Promise<Response>(resolve => { resolveCreation = resolve; });
    if (path === "/api/users") return Promise.resolve(Response.json([]));
    return Promise.resolve(Response.json({}));
  }));
  render(<MemoryRouter initialEntries={["/users"]}><App /></MemoryRouter>);
  await screen.findByRole("heading", { name: "账号管理" });
  addFixtureAccount();
  fireEvent(window, new StorageEvent("storage", { key: "vision-session-invalidated" }));
  await screen.findByText("登录系统");
  resolveCreation(Response.json(managedUser, { status: 201 }));
  await waitFor(() => expect(screen.queryByText("已新增 created-user，现在可以登录。")).toBeNull());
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
it("keeps the administrator's form during same-account revalidation", async () => {
  let resolveCheck!: (response: Response) => void;
  let checks = 0;
  vi.stubGlobal("fetch", vi.fn((path: string) => {
    if (path === "/api/auth/me") return ++checks === 1
      ? Promise.resolve(Response.json(managedAdmin))
      : new Promise<Response>(resolve => { resolveCheck = resolve; });
    if (path === "/api/users") return Promise.resolve(Response.json([]));
    return Promise.resolve(Response.json({}));
  }));
  render(<MemoryRouter initialEntries={["/users"]}><App /></MemoryRouter>);
  const input = await screen.findByLabelText<HTMLInputElement>("用户名");
  fireEvent.change(input, { target: { value: "draft-user" } });
  fireEvent.focus(window);
  expect(input.closest("[inert]")).toBeTruthy();
  resolveCheck(Response.json(managedAdmin));
  await waitFor(() => expect(input.closest("[inert]")).toBeNull());
  expect(input.value).toBe("draft-user");
});
it.each(["/login", "/setup"])("retains login input during focus 401 at %s", async path => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 401 })));
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
  const input = await screen.findByLabelText<HTMLInputElement>("用户名");
  expect(screen.queryByText("首次设置")).toBeNull();
  fireEvent.change(input, { target: { value: "draft-value" } });
  input.focus();
  fireEvent.focus(window);
  await waitFor(() => expect(document.activeElement).toBe(input));
  expect(input.value).toBe("draft-value");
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
