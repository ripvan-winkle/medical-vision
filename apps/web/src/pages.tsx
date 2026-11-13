import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { Link, NavLink, Route, Routes, useNavigate } from "react-router";
import { getStatus } from "./api";
import { request, type User } from "./identity";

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
  async function submit(e: FormEvent) {
    e.preventDefault();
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
      setBusy(false);
    }
  }
  return (
    <div className="login">
      <section className="intro">
        <div className="login-brand">
          <span className="brand-icon" aria-hidden="true">
            ✣
          </span>
          <span>
            <strong>Medical Vision</strong>
            <small>医学影像研究工作台</small>
          </span>
        </div>
        <div>
          <span className="login-tag">✦ Medical Vision · 研究复核</span>
          <h1>登录影像研究复核工作台</h1>
          <p>
            查看模型输出、核对原始依据、记录人工意见与保存版本。仅供医学研究与学习辅助，不构成诊断、治疗或临床决策。
          </p>
        </div>
        <small>仅供研究与学习，不构成临床诊断。</small>
      </section>
      <section className="login-area">
        <form className="login-card" onSubmit={submit}>
          <h2>登录系统</h2>
          <p>使用本项目受邀账号，开始影像复核。</p>
          <label>
            用户名
            <input
              autoComplete="username"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </label>
          <label>
            密码
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <button disabled={busy}>
            {busy ? "登录中…" : "进入影像工作台 ↗"}
          </button>
          <p>
            <Link to="/setup">受邀账号首次设置</Link>
          </p>
        </form>
      </section>
    </div>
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
          <input
            value={code}
            onChange={(e) => setCode(e.target.value)}
            autoComplete="off"
            required
          />
        </label>
        <label>
          新密码（至少 6 字符）
          <input
            type="password"
            minLength={6}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
            required
          />
        </label>
        {message && <p role="status">{message}</p>}
        <button disabled={busy}>{busy ? "处理中…" : "完成设置"}</button>
        <p>
          <Link to="/login">返回登录</Link>
        </p>
      </form>
    </div>
  );
}
export function Shell({
  user,
  update,
  onIdentityFailure,
}: {
  user: User;
  update: (u: User | null) => void;
  onIdentityFailure: (reason: "401" | "503") => void;
}) {
  const [err, setErr] = useState(""),
    [busy, setBusy] = useState(false);
  const nav = useNavigate();
  async function logout() {
    setBusy(true);
    setErr("");
    try {
      await request("/api/auth/logout", { method: "POST" });
      update(null);
      nav("/login");
    } catch {
      setErr("退出失败，请重试。");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="shell">
      <header>
        <b>Medical Vision</b>
        <span>影像研究工作台</span>
        <span className="spacer" />
        {user.username}
        <button className="secondary" disabled={busy} onClick={logout}>
          {busy ? "退出中…" : "退出"}
        </button>
      </header>
      <aside>
        <NavLink to="/" end>
          影像工作台
        </NavLink>
        {user.role === "admin" && <NavLink to="/users">用户管理</NavLink>}
      </aside>
      <main>
        {err && <p role="alert">{err}</p>}
        <Routes>
          <Route path="/" element={<Home />} />
          <Route
            path="/users"
            element={
              user.role === "admin" ? (
                <Users onIdentityFailure={onIdentityFailure} />
              ) : (
                <section>
                  <h1>无权访问</h1>
                </section>
              )
            }
          />
          <Route
            path="*"
            element={
              <section>
                <h1>页面不存在</h1>
                <Link to="/">返回工作台</Link>
              </section>
            }
          />
        </Routes>
      </main>
    </div>
  );
}
function Home() {
  const [status, setStatus] = useState("检查中");
  useEffect(() => {
    const c = new AbortController();
    getStatus("/api/ready", c.signal)
      .then(setStatus)
      .catch(() => {
        if (!c.signal.aborted) setStatus("不可用");
      });
    return () => c.abort();
  }, []);
  return (
    <section>
      <h1>影像研究工作台</h1>
      <div className="card">
        <h2>服务连接</h2>
        <p>数据库就绪：{status}</p>
        <small>仅供研究与学习，不构成临床诊断。</small>
      </div>
    </section>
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
    <section>
      <h1>用户管理</h1>
      <p>请在线下核实身份，并通过受信渠道单独交付设置码。</p>
      <div className="card">
        <h2>受邀开通</h2>
        <form onSubmit={submit}>
          <label>
            用户名
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              pattern="[A-Za-z0-9_.-]+"
              maxLength={80}
            />
          </label>
          <label>
            角色
            <select value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="user">user</option>
              <option value="admin">admin</option>
            </select>
          </label>
          <button disabled={busy}>
            {busy ? "处理中…" : "创建或重新签发设置码"}
          </button>
        </form>
        {code && (
          <div role="status">
            <p>设置码只在本次显示，24 小时内有效：</p>
            <code>{code}</code>
          </div>
        )}
      </div>
      <div className="card">
        <h2>用户列表</h2>
        {loading ? (
          <p>加载中…</p>
        ) : error ? (
          <p role="alert">
            {error}{" "}
            <button
              onClick={() => {
                const signal = lifetime.current?.signal;
                if (signal && !signal.aborted) void load(signal);
              }}
            >
              重试
            </button>
          </p>
        ) : items.length === 0 ? (
          <p>暂无用户</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>用户名</th>
                <th>角色</th>
                <th>状态</th>
              </tr>
            </thead>
            <tbody>
              {items.map((u) => (
                <tr key={u.id}>
                  <td>{u.username}</td>
                  <td>{u.role}</td>
                  <td>{u.active ? "已开通" : "待设置"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}
