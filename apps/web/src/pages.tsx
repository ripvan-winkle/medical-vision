import { RunResult } from "./Research";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { Route, Routes, useLocation, useNavigate } from "react-router";
import {
  ArrowUpRight,
  ClipboardList,
  Lock,
  ScanLine,
  ShieldCheck,
  Sparkles,
  UserRound,
  UsersRound,
} from "lucide-react";
import { LoginFlow } from "./LoginFlow";
import "./login.css";
import {
  Alert,
  AppShell,
  Button,
  EmptyState,
  Input,
  PageFrame,
  PageHeader,
  Select,
  StatusTag,
  SurfaceCard,
  Table,
} from "./ui-contract/components";
import { RouteButton } from "./RouteButton";
import { Workspace, Confirm, Records, RecordDetail } from "./Images";
import { RevisionHistory } from "./RevisionHistory";
import { Report } from "./Report";
import { Help } from "./Help";
import { request, type User } from "./identity";
import { useDraftMemory } from "./DraftMemory";

type ListedUser = {
  id: string;
  username: string;
  role: string;
  active: boolean;
};
export function Login({ onLogin }: { onLogin: (u: User) => void }) {
  const [name, setName] = useState(""),
    [password, setPassword] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const nav = useNavigate();
  const submitting = useRef(false);
  const loginEdited = useRef(false);
  useEffect(() => {
    if (
      !import.meta.env.DEV ||
      window.location.hostname !== "127.0.0.1" ||
      window.location.port !== "15173"
    )
      return;
    const controller = new AbortController();
    void fetch("/__local_acceptance_credentials", {
      signal: controller.signal,
      cache: "no-store",
    })
      .then((response) => (response.ok ? response.json() : null))
      .then((value: { username?: unknown; password?: unknown } | null) => {
        if (
          !controller.signal.aborted &&
          !loginEdited.current &&
          value?.username === "review_a" &&
          typeof value.password === "string"
        ) {
          setName(value.username);
          setPassword(value.password);
        }
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);
  function onLoginKeyDown(e: KeyboardEvent<HTMLFormElement>) {
    if (
      e.key !== "Enter" ||
      e.repeat ||
      e.nativeEvent.isComposing ||
      e.nativeEvent.keyCode === 229 ||
      !(e.target instanceof HTMLInputElement)
    )
      return;
    e.preventDefault();
    if (!submitting.current) e.currentTarget.requestSubmit();
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      const u = await request<User>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username: name, password }),
      });
      setPassword("");
      onLogin(u);
      nav("/");
    } catch (e) {
      setError(
        e instanceof Error && e.message === "503"
          ? "身份服务暂不可用，请稍后重试。"
          : "登录失败，请检查用户名和密码或稍后重试。",
      );
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }
  return (
    <main className="vision-login">
      <section className="vision-login-hero">
        <LoginFlow />
        <div className="vision-login-brand">
          <span className="vision-login-brand-mark" aria-hidden="true">
            <ShieldCheck size={18} />
          </span>
          <span>
            <strong>Medical Vision</strong>
            <small>医学影像研究工作台</small>
          </span>
        </div>
        <div className="vision-login-copy">
          <span className="vision-login-pill">
            <Sparkles size={12} aria-hidden="true" />
            Medical Vision · 研究复核
          </span>
          <h1>登录影像研究复核工作台</h1>
          <p>
            查看模型输出、核对原始依据、记录人工意见与保存版本。仅供医学研究与学习辅助，不构成诊断、治疗或临床决策。
          </p>
        </div>
        <ul className="vision-login-highlights">
          <li><span>MEMBER ACCESS</span><strong>受邀成员访问</strong></li>
          <li><span>IMAGE ANALYSIS</span><strong>胸片研究分析</strong></li>
          <li><span>HUMAN REVIEW</span><strong>证据与人工复核</strong></li>
        </ul>
      </section>
      <section className="vision-login-panel">
        <form
          className="vision-login-card"
          onSubmit={submit}
          onKeyDownCapture={onLoginKeyDown}
        >
          <h2>登录系统</h2>
          <p>使用本项目受邀账号，开始影像复核。</p>
          <div className="vision-login-fields">
            <div className="vision-login-field">
              <label htmlFor="vision-login-username">用户名</label>
              <Input
                id="vision-login-username"
                size="large"
                prefix={<UserRound size={16} aria-hidden="true" />}
                placeholder="请输入您的用户名"
                autoComplete="username"
                value={name}
                onChange={(e) => {
                  loginEdited.current = true;
                  setName(e.target.value);
                }}
                required
              />
            </div>
            <div className="vision-login-field">
              <label htmlFor="vision-login-password">密码</label>
              <Input.Password
                id="vision-login-password"
                size="large"
                prefix={<Lock size={16} aria-hidden="true" />}
                placeholder="请输入密码"
                autoComplete="current-password"
                value={password}
                onChange={(e) => {
                  loginEdited.current = true;
                  setPassword(e.target.value);
                }}
                required
              />
            </div>
            {error && <Alert type="error" showIcon title={error} />}
            <Button
              className="vision-login-submit"
              size="large"
              type="primary"
              htmlType="submit"
              loading={busy}
              disabled={busy}
            >
              <span>{busy ? "登录中…" : "进入影像工作台"}</span>
              <ArrowUpRight size={16} aria-hidden="true" />
            </Button>
          </div>
        </form>
      </section>
      <footer className="vision-login-footer">仅供研究与学习，不构成临床诊断。</footer>
    </main>
  );
}
export function Setup() {
  const [code, setCode] = useState(""),
    [password, setPassword] = useState(""),
    [message, setMessage] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      await request("/api/auth/setup", {
        method: "POST",
        body: JSON.stringify({ code, password }),
      });
      setCode("");
      setPassword("");
      setMessage("设置成功，请返回登录。");
    } catch {
      setMessage("设置失败，请检查设置码、密码或联系管理员。");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="login-area standalone">
      <form className="login-card" onSubmit={submit}>
        <h1>首次设置</h1>
        <p>请输入管理员通过受信渠道提供的一次性设置码。</p>
        <label>
          设置码
          <Input
            value={code}
            onChange={(e) => setCode(e.target.value)}
            autoComplete="off"
            required
          />
        </label>
        <label>
          新密码（至少 6 字符）
          <Input
            type="password"
            minLength={6}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
            required
          />
        </label>
        {message && <p role="status">{message}</p>}
        <Button type="primary" htmlType="submit" loading={busy} disabled={busy}>
          {busy ? "处理中…" : "完成设置"}
        </Button>
        <RouteButton to="/login">返回登录</RouteButton>
      </form>
    </div>
  );
}
export function Shell({
  user,
  update,
  onIdentityFailure,
  onExplicitLogout,
}: {
  user: User;
  update: (u: User | null) => void;
  onIdentityFailure: (reason: "401" | "503") => void;
  onExplicitLogout?: () => void;
}) {
  const [err, setErr] = useState(""),
    [busy, setBusy] = useState(false);
  const nav = useNavigate();
  const draftMemory = useDraftMemory();
  const guardedNavigate = (path: string) => {
    if (!draftMemory?.guardNavigation({ to: path })) nav(path);
  };
  async function logout() {
    onExplicitLogout?.();
    setBusy(true);
    setErr("");
    try {
      await request("/api/auth/logout", { method: "POST" });
      update(null);
      nav("/login");
    } catch {
      if (contentRef.current) contentRef.current.scrollTop = 0;
      setErr("退出失败，请重试。");
    } finally {
      setBusy(false);
    }
  }
  const { pathname } = useLocation();
  const contentRef = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    if (contentRef.current) contentRef.current.scrollTop = 0;
  }, [pathname]);
  const items = [
    { key: "/", label: "影像工作台", icon: <ScanLine size={16} /> },
    { key: "/records", label: "影像记录", icon: <ClipboardList size={16} /> },
    ...(user.role === "admin"
      ? [{ key: "/users", label: "用户管理", icon: <UsersRound size={16} /> }]
      : []),
  ];
  const selectedKey =
    pathname === "/" || pathname.startsWith("/confirm/")
      ? "/"
      : pathname.startsWith("/runs/")
        ? "/records"
        : (["/records", "/users"].find(
            (path) => pathname === path || pathname.startsWith(path + "/"),
          ) ?? "");

  return (
    <AppShell
      brand="Medical Vision"
      brandIcon={<ShieldCheck size={18} />}
      title="影像研究工作台"
      onTitleClick={() => guardedNavigate("/")}
      items={items.map((item) => ({
        ...item,
        "aria-current": selectedKey === item.key ? "page" : undefined,
      }))}
      selectedKey={selectedKey}
      onNavigate={guardedNavigate}
      contentRef={contentRef}
      user={{
        name: user.username,
        initials: [...user.username].slice(0, 2).join("").toUpperCase(),
        badges: <StatusTag status="neutral">{user.role}</StatusTag>,
        actions: [
          { key: "help", label: "使用指南" },
          { key: "logout", label: busy ? "退出中…" : "退出", disabled: busy },
        ],
        onAction: (key) => {
          if (key === "help") guardedNavigate("/help");
          else if (key === "logout" && !busy) void logout();
        },
      }}
    >
      {err && (
        <div className="shell-feedback">
          <Alert type="error" showIcon title={err} />
        </div>
      )}
      <Routes>
        <Route path="/help" element={<Help />} />
        <Route
          path="/"
          element={<Workspace onIdentityFailure={onIdentityFailure} />}
        />
        <Route
          path="/confirm/:id"
          element={<Confirm onIdentityFailure={onIdentityFailure} />}
        />
        <Route
          path="/records"
          element={<Records onIdentityFailure={onIdentityFailure} />}
        />
        <Route
          path="/records/:id"
          element={<RecordDetail onIdentityFailure={onIdentityFailure} />}
        />
        <Route
          path="/runs/:id"
          element={<RunResult onIdentityFailure={onIdentityFailure} />}
        />
        <Route
          path="/runs/:id/history"
          element={<RevisionHistory onIdentityFailure={onIdentityFailure} />}
        />
        <Route
          path="/runs/:id/history/:revisionId"
          element={<RevisionHistory onIdentityFailure={onIdentityFailure} />}
        >
          <Route
            path="report"
            element={<Report onIdentityFailure={onIdentityFailure} />}
          />
        </Route>
        <Route
          path="/users"
          element={
            user.role === "admin" ? (
              <Users onIdentityFailure={onIdentityFailure} />
            ) : (
              <PageFrame kind="management">
                <PageHeader title="无权访问" />
              </PageFrame>
            )
          }
        />
        <Route
          path="*"
          element={
            <PageFrame kind="workspace">
              <PageHeader
                title="页面不存在"
                actions={<RouteButton to="/">返回工作台</RouteButton>}
              />
            </PageFrame>
          }
        />
      </Routes>
    </AppShell>
  );
}
function Users({
  onIdentityFailure,
}: {
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const lifetime = useRef<AbortController | null>(null);
  const [items, setItems] = useState<ListedUser[]>([]),
    [name, setName] = useState(""),
    [role, setRole] = useState("user"),
    [code, setCode] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [loading, setLoading] = useState(true);
  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const rows = await request<ListedUser[]>("/api/users", { signal });
        if (signal?.aborted) return;
        setItems(rows);
        setError("");
      } catch (e) {
        if (signal?.aborted) return;
        if (
          e instanceof Error &&
          (e.message === "401" || e.message === "503")
        ) {
          setItems([]);
          setCode("");
          onIdentityFailure(e.message);
        } else setError("用户列表加载失败，请重试。");
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [onIdentityFailure],
  );
  useEffect(() => {
    const c = new AbortController();
    lifetime.current = c;
    void load(c.signal);
    return () => {
      c.abort();
      lifetime.current = null;
    };
  }, [load]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setCode("");
    setError("");
    const signal = lifetime.current?.signal;
    if (!signal || signal.aborted) return;
    try {
      const result = await request<{ code: string }>("/api/users/invite", {
        signal,
        method: "POST",
        body: JSON.stringify({ username: name, role }),
      });
      if (signal.aborted) return;
      setCode(result.code);
      await load(signal);
    } catch (e) {
      if (signal.aborted) return;
      if (e instanceof Error && (e.message === "401" || e.message === "503")) {
        setItems([]);
        setCode("");
        onIdentityFailure(e.message);
      } else setError("开通失败，请检查账号状态或稍后重试。");
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }
  return (
    <PageFrame kind="management">
      <PageHeader
        title="用户管理"
        description="请在线下核实身份，并通过受信渠道单独交付设置码。"
        badge={
          <StatusTag status="info" icon={<ShieldCheck size={15} />}>
            管理员设置
          </StatusTag>
        }
      />
      <SurfaceCard title="受邀开通" icon={<UsersRound size={15} />}>
        <form className="invite-form" onSubmit={submit}>
          <label className="field">
            用户名
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              pattern={String.raw`[A-Za-z0-9_.\-]+`}
              maxLength={80}
            />
          </label>
          <div className="field">
            <label htmlFor="invite-role">角色</label>
            <Select
              id="invite-role"
              value={role}
              onChange={setRole}
              getPopupContainer={(trigger: HTMLElement) =>
                trigger.closest<HTMLElement>(".vision-session") ?? document.body
              }
              options={[
                { value: "user", label: "user" },
                { value: "admin", label: "admin" },
              ]}
            />
          </div>
          <Button
            type="primary"
            htmlType="submit"
            loading={busy}
            disabled={busy}
          >
            {busy ? "处理中…" : "创建或重新签发设置码"}
          </Button>
        </form>
        {code && (
          <div className="invitation-result" role="status">
            <Alert
              type="info"
              showIcon
              title="设置码只在本次显示，24 小时内有效"
              description={<code>{code}</code>}
            />
          </div>
        )}
      </SurfaceCard>
      <SurfaceCard
        title="用户列表"
        icon={<UsersRound size={15} />}
        bodyStyle={{ padding: 0 }}
      >
        {loading ? (
          <div className="table-feedback" role="status">
            加载中…
          </div>
        ) : error ? (
          <div className="table-feedback">
            <Alert
              type="error"
              showIcon
              title={error}
              action={
                <Button
                  onClick={() => {
                    const signal = lifetime.current?.signal;
                    if (signal && !signal.aborted) void load(signal);
                  }}
                >
                  重试
                </Button>
              }
            />
          </div>
        ) : items.length === 0 ? (
          <EmptyState title="暂无用户" />
        ) : (
          <Table
            rowKey="id"
            dataSource={items}
            scroll={{ x: 520 }}
            pagination={false}
            columns={[
              { title: "用户名", dataIndex: "username" },
              {
                title: "角色",
                render: (_, item) => (
                  <StatusTag status="neutral">{item.role}</StatusTag>
                ),
              },
              {
                title: "状态",
                render: (_, item) => (
                  <StatusTag status={item.active ? "success" : "warning"}>
                    {item.active ? "已开通" : "待设置"}
                  </StatusTag>
                ),
              },
            ]}
          />
        )}
      </SurfaceCard>
    </PageFrame>
  );
}
