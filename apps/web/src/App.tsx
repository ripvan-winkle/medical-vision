import { useCallback, useEffect, useRef, useState } from "react";
import { Navigate, Route, Routes, useLocation, useMatch } from "react-router";
import { request, type User } from "./identity";
import { Login, Setup, Shell } from "./pages";
import { Alert, Button, UIProvider } from "./ui-contract/components";
import { DraftMemoryProvider, useDraftMemory } from "./DraftMemory";
import { HistoryNavigationGuard } from "./HistoryNavigationGuard";

export function App({ historyBlocking = false }: { historyBlocking?: boolean }) {
  return (
    <UIProvider>
      <DraftMemoryProvider>
        {historyBlocking && <HistoryNavigationGuard />}
        <SessionGate />
      </DraftMemoryProvider>
    </UIProvider>
  );
}

function SessionGate() {
  const { suspend, authorize, clear } = useDraftMemory()!;
  const location = useLocation();
  const atHome = location.pathname === "/" && !location.search && !location.hash && location.state == null;
  const loginRoute = useMatch("/login");
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<"checking" | "ready" | "unavailable">(
    "checking",
  );
  const [masked, setMasked] = useState(false);
  const [newAccountHome, setNewAccountHome] = useState(false);
  const generation = useRef(0);
  const controller = useRef<AbortController | null>(null);
  const confirmed = useRef(false);
  const currentUser = useRef<User | null>(null);
  const lastVerifiedOwner = useRef<string | null>(null);
  const hardPending = useRef(false);
  const revalidate = useCallback(
    async (mode: "hard" | "background" = "hard") => {
      if (mode === "background" && hardPending.current) return;
      suspend();
      const soft = mode === "background" && confirmed.current;
      const prior = currentUser.current;
      const current = ++generation.current;
      controller.current?.abort();
      const next = new AbortController();
      controller.current = next;
      if (soft) {
        if (prior) setMasked(true);
      } else {
        hardPending.current = true;
        currentUser.current = null;
        confirmed.current = false;
        setUser(null);
        setMasked(false);
        setStatus("checking");
      }
      try {
        const result = await request<User>("/api/auth/me", {
          signal: next.signal,
        });
        if (generation.current !== current) return;
        if (
          !Number.isFinite(Date.parse(result.expires_at)) ||
          Date.parse(result.expires_at) <= Date.now()
        )
          throw new Error("401");
        if (lastVerifiedOwner.current && lastVerifiedOwner.current !== result.id)
          setNewAccountHome(true);
        lastVerifiedOwner.current = result.id;
        currentUser.current = result;
        authorize(result.id);
        confirmed.current = true;
        setUser(result);
        setMasked(false);
        setStatus("ready");
      } catch (error) {
        if (generation.current !== current || next.signal.aborted) return;
        currentUser.current = null;
        setUser(null);
        setMasked(false);
        const anonymous = error instanceof Error && error.message === "401";
        confirmed.current = anonymous;
        setStatus(anonymous ? "ready" : "unavailable");
      } finally {
        if (generation.current === current) hardPending.current = false;
      }
    },
    [suspend, authorize],
  );
  const identityFailed = useCallback(
    (reason: "401" | "503") => {
      suspend();
      ++generation.current;
      controller.current?.abort();
      currentUser.current = null;
      confirmed.current = reason === "401";
      hardPending.current = false;
      setUser(null);
      setMasked(false);
      setStatus(reason === "401" ? "ready" : "unavailable");
    },
    [suspend],
  );
  const changed = useCallback(
    (value?: User | null) => {
      if (value === null) {
        clear();
        lastVerifiedOwner.current = null;
        setNewAccountHome(false);
      }
      try {
        localStorage.setItem(
          "vision-session-invalidated",
          String(Date.now()) + Math.random(),
        );
      } catch {
        /* Focus and expiry still fail closed. */
      }
      void revalidate("hard");
    },
    [revalidate, clear],
  );
  useEffect(() => {
    void revalidate("hard");
    const focus = () => {
      if (document.visibilityState === "visible") void revalidate("background");
    };
    const storage = (event: StorageEvent) => {
      if (event.key === "vision-session-invalidated") void revalidate("hard");
    };
    window.addEventListener("focus", focus);
    document.addEventListener("visibilitychange", focus);
    window.addEventListener("storage", storage);
    return () => {
      ++generation.current;
      controller.current?.abort();
      window.removeEventListener("focus", focus);
      document.removeEventListener("visibilitychange", focus);
      window.removeEventListener("storage", storage);
    };
  }, [revalidate]);
  useEffect(() => {
    if (!user) return;
    const wait = Math.max(0, Date.parse(user.expires_at) - Date.now());
    if (!Number.isFinite(wait)) {
      void revalidate("hard");
      return;
    }
    const timer = window.setTimeout(
      () => void revalidate("hard"),
      Math.min(wait, 2147483647),
    );
    return () => window.clearTimeout(timer);
  }, [user, revalidate]);
  useEffect(() => {
    if (atHome) setNewAccountHome(false);
  }, [atHome, newAccountHome]);
  if (status === "checking")
    return <main className="loading">正在验证会话…</main>;
  if (status === "unavailable")
    return (
      <main className="loading">
        <Alert
          type="error"
          showIcon
          title="身份服务暂不可用。"
          action={<Button onClick={() => void revalidate("hard")}>重试</Button>}
        />
      </main>
    );
  if (user && (loginRoute || (newAccountHome && !atHome)))
    return <Navigate to="/" replace />;
  return (
    <>
      {masked && (
        <div className="session-mask" role="status">
          正在验证会话…
        </div>
      )}
      <div
        inert={masked}
        className={
          masked ? "vision-session session-content-masked" : "vision-session"
        }
      >
        <Routes>
          <Route path="/setup" element={<Setup />} />
          <Route path="/login" element={<Login onLogin={changed} />} />
          <Route
            path="*"
            element={
              user ? (
                <Shell
                  key={`${user.id}:${user.role}`}
                  user={user}
                  update={changed}
                  onExplicitLogout={clear}
                  onIdentityFailure={identityFailed}
                />
              ) : (
                <Login onLogin={changed} resumingSession={lastVerifiedOwner.current !== null} />
              )
            }
          />
        </Routes>
      </div>
    </>
  );
}
