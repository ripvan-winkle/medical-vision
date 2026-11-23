import { RunResult } from "./Research";
import {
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
  BookOpen,
  ClipboardList,
  Lock,
  ScanLine,
  ShieldCheck,
  Sparkles,
  UserRound,
  UsersRound,
} from "lucide-react";
import { KnowledgeLibrary } from "./KnowledgeLibrary";
import { LoginFlow } from "./LoginFlow";
import { AccountManagement } from "./AccountManagement";
import "./login.css";
import {
  Alert,
  AppShell,
  Button,
  Input,
  PageFrame,
  PageHeader,
  StatusTag,
  SurfaceCard,
} from "./ui-contract/components";
import { RouteButton } from "./RouteButton";
import { Workspace, Confirm, Records, RecordDetail } from "./Images";
import { RevisionHistory } from "./RevisionHistory";
import { Report } from "./Report";
import { Help } from "./Help";
import { request, type IdentityFailure, type User } from "./identity";
import { useDraftMemory } from "./DraftMemory";

export function Login({ onLogin, resumingSession }: {
  onLogin: (u: User) => void;
  resumingSession?: boolean;
}) {
  const prefill = import.meta.env.DEV && !resumingSession && location.origin === "http://127.0.0.1:15173";
  const [name, setName] = useState(prefill ? import.meta.env.VITE_LOCAL_LOGIN_USERNAME ?? "" : ""),
    [password, setPassword] = useState(prefill ? import.meta.env.VITE_LOCAL_LOGIN_PASSWORD ?? "" : ""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const submitting = useRef(false);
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
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    const credentials = new FormData(e.currentTarget);
    try {
      const u = await request<User>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username: credentials.get("username"), password: credentials.get("password") }),
      });
      setPassword("");
      onLogin(u);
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
          <li><span>MEMBER ACCESS</span><strong>项目账号登录</strong></li>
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
          <p>{resumingSession
            ? "会话已失效。使用原账号重新登录可回到原页面。"
            : "使用管理员提供的账号和密码登录。"}</p>
          <div className="vision-login-fields">
            <div className="vision-login-field">
              <label htmlFor="vision-login-username">用户名</label>
              <Input
                id="vision-login-username"
                name="username"
                size="large"
                prefix={<UserRound size={16} aria-hidden="true" />}
                placeholder="请输入您的用户名"
                autoComplete="username"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>
            <div className="vision-login-field">
              <label htmlFor="vision-login-password">密码</label>
              <Input.Password
                id="vision-login-password"
                name="password"
                size="large"
                prefix={<Lock size={16} aria-hidden="true" />}
                placeholder="请输入密码"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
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
    { key: "/knowledge", label: "知识库", icon: <BookOpen size={16} /> },
    ...(user.role === "admin"
      ? [{ key: "/users", label: "账号管理", icon: <UsersRound size={16} /> }]
      : []),
  ];
  const selectedKey =
    pathname === "/" || pathname.startsWith("/confirm/")
      ? "/"
      : pathname.startsWith("/runs/")
        ? "/records"
        : (["/records", "/users", "/knowledge"].find(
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
          { key: "settings", label: "账号设置" },
          { key: "logout", label: busy ? "退出中…" : "退出", disabled: busy },
        ],
        onAction: (key) => {
          if (key === "help") guardedNavigate("/help");
          else if (key === "settings") guardedNavigate("/settings");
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
        <Route path="/help" element={<Help onIdentityFailure={onIdentityFailure} />} />
        <Route
          path="/settings"
          element={<AccountSettings accountId={user.id} onIdentityFailure={onIdentityFailure} />}
        />
        <Route path="/knowledge" element={<KnowledgeLibrary onIdentityFailure={onIdentityFailure} />} />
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
              <AccountManagement accountId={user.id} onIdentityFailure={onIdentityFailure} />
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

function AccountSettings({
  accountId,
  onIdentityFailure,
}: {
  accountId: string;
  onIdentityFailure: IdentityFailure;
}) {
  const [account, setAccount] = useState<(User & { status: "active" }) | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    void request<User & { status: "active" }>("/api/auth/settings", {
      signal: controller.signal,
    }).then((value) => {
      if (controller.signal.aborted) return;
      if (value.id !== accountId) onIdentityFailure("401");
      else setAccount(value);
    }).catch((error: unknown) => {
      if (controller.signal.aborted) return;
      if (error instanceof Error && (error.message === "401" || error.message === "503")) {
        onIdentityFailure(error.message);
      } else {
        setError(true);
      }
    });
    return () => controller.abort();
  }, [accountId, onIdentityFailure]);
  return (
    <PageFrame kind="management">
      <PageHeader title="账号设置" />
      <SurfaceCard>
        {account ? (
          <dl className="detail-facts">
            <div className="detail-fact"><dt>用户名</dt><dd>{account.username}</dd></div>
            <div className="detail-fact"><dt>角色</dt><dd>{account.role === "admin" ? "管理员" : "普通用户"}</dd></div>
            <div className="detail-fact"><dt>账号状态</dt><dd>{account.status === "active" ? "已启用" : "状态未知"}</dd></div>
          </dl>
        ) : error ? (
          <Alert type="error" showIcon title="账号设置加载失败，请刷新后重试。" />
        ) : (
          <p role="status">正在读取账号设置…</p>
        )}
      </SurfaceCard>
    </PageFrame>
  );
}
