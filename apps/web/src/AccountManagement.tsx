import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Modal } from "antd";
import { UsersRound } from "lucide-react";
import { request, type IdentityFailure, type User } from "./identity";
import { Alert, Button, DialogActions, EmptyState, Input, PageFrame, PageHeader, Select, SurfaceCard, Table } from "./ui-contract/components";

type Account = Pick<User, "id" | "username" | "role"> & {
  active: boolean;
  state: "active" | "pending" | "disabled";
  has_password: boolean;
};
type Operation = "reset-password" | "disable" | "enable";
const roles = [{ value: "user", label: "普通用户" }, { value: "admin", label: "管理员" }] as const;
const actions = { "reset-password": "重设密码", disable: "停用", enable: "启用" };
const descriptions = {
  "reset-password": "重设密码后，该账号会退出所有会话，请用新密码重新登录。",
  disable: "该账号会退出所有会话。已有研究和报告仍归原账号。",
  enable: "该账号可以用现有密码重新登录。",
};
const failureCode = (error: unknown) => error instanceof Error ? error.message : "";

export function AccountManagement({ accountId, onIdentityFailure }: {
  accountId: string;
  onIdentityFailure: IdentityFailure;
}) {
  const lifetime = useRef<AbortController | null>(null);
  const writing = useRef(false);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<User["role"]>("user");
  const [target, setTarget] = useState<{ account: Account; operation: Operation } | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async (signal: AbortSignal) => {
    setLoading(true);
    setListError("");
    try {
      const data = await request<Account[]>("/api/users", { signal });
      if (!signal.aborted) setAccounts(data);
    } catch (error) {
      if (signal.aborted) return;
      setAccounts([]);
      const code = failureCode(error);
      if (code === "401" || code === "503") onIdentityFailure(code);
      else setListError(code === "403" ? "无权读取账号列表。" : "账号列表加载失败，请重试。");
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  }, [onIdentityFailure]);

  useEffect(() => {
    const controller = new AbortController();
    lifetime.current = controller;
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  function close() {
    setTarget(null);
    setNewPassword("");
    setError("");
  }

  function choose(account: Account, operation: Operation) {
    setError("");
    setNewPassword("");
    setTarget({ account, operation });
  }

  async function submit(event: FormEvent, edit = false) {
    event.preventDefault();
    const signal = lifetime.current?.signal;
    if (!signal || signal.aborted || writing.current || (edit && !target)) return;
    const change = edit ? target : null;
    const suffix = change ? `/${change.account.id}/${change.operation}` : "";
    const details = change ? change.operation === "reset-password" ? { password: newPassword } : undefined
      : { username: name, role, password };
    writing.current = true;
    setBusy(true);
    setError("");
    setNotice("");
    setPassword("");
    setNewPassword("");
    try {
      await request(`/api/users${suffix}`, { method: "POST", signal, body: JSON.stringify(details) });
      if (signal.aborted) return;
      if (!change) {
        setName("");
        setRole("user");
        setNotice(`已新增 ${name}，现在可以登录。`);
      } else {
        close();
        setNotice(`${change.account.username} 已${actions[change.operation]}。`);
        if (change.account.id === accountId && change.operation === "reset-password") {
          onIdentityFailure("401");
          return;
        }
      }
      await load(signal);
    } catch (error) {
      if (signal.aborted) return;
      const code = failureCode(error);
      if (code === "401") onIdentityFailure(code);
      else if (code === "503") setError("暂时无法确认操作结果，请刷新账号列表后核对。");
      else if (code === "409") setError(change ? "账号状态已变化，请刷新列表后核对。"
        : "用户名已存在，请在列表中管理原账号。");
      else setError("操作未完成，请检查输入和管理员权限。");
    } finally {
      writing.current = false;
      if (!signal.aborted) setBusy(false);
    }
  }

  return <PageFrame kind="management">
    <PageHeader title="账号管理" />
    <SurfaceCard title="新增账号" icon={<UsersRound size={15} />}>
      <form className="account-form" onSubmit={event => void submit(event)}>
        <label className="account-field">
          用户名
          <Input value={name} onChange={event => setName(event.target.value)} name="username"
            required disabled={busy} pattern={String.raw`[A-Za-z0-9_.\-]+`} maxLength={80} autoComplete="off" />
        </label>
        <label className="account-field">
          初始密码
          <Input.Password value={password} onChange={event => setPassword(event.target.value)}
            name="new-password" minLength={6} maxLength={256} autoComplete="new-password" disabled={busy} required />
        </label>
        <div className="account-field">
          <label htmlFor="account-role">角色</label>
          <Select<User["role"]> id="account-role" value={role} onChange={setRole} options={[...roles]} disabled={busy}
            getPopupContainer={(trigger: HTMLElement) => trigger.closest<HTMLElement>(".vision-session") ?? document.body} />
        </div>
        <Button type="primary" htmlType="submit" loading={busy && !target} disabled={busy}>新增账号</Button>
      </form>
      {!target && error && <Alert className="account-form-feedback" type="error" title={error} showIcon />}
    </SurfaceCard>
    <SurfaceCard title="账号列表" icon={<UsersRound size={15} />} bodyStyle={{ padding: 0 }}
      extra={<Button size="small" disabled={busy || loading} onClick={() => {
        const signal = lifetime.current?.signal;
        if (signal) void load(signal);
      }}>刷新账号列表</Button>}>
      {notice && <div className="table-feedback" role="status">{notice}</div>}
      {loading ? <div className="table-feedback" role="status">加载中…</div>
        : listError ? <div className="table-feedback"><Alert type="error" title={listError} showIcon /></div>
        : accounts.length === 0 ? <EmptyState title="暂无账号" />
        : <Table rowKey="id" dataSource={accounts} scroll={{ x: 540 }} columns={[
          { title: "用户名", dataIndex: "username" },
          { title: "角色", render: (_, item) => item.role === "admin" ? "管理员" : "普通用户" },
          { title: "状态", render: (_, item) => item.active ? "已启用" : item.has_password ? "已停用" : "待设置密码" },
          { title: "操作", render: (_, account) => (
            <div className="account-actions">
              <Button size="small" disabled={busy} aria-label={`重设密码 ${account.username}`}
                onClick={() => choose(account, "reset-password")}>重设密码</Button>
              {account.id !== accountId && (account.active || account.has_password) &&
                <Button size="small" disabled={busy} danger={account.active}
                  aria-label={`${account.active ? "停用" : "启用"} ${account.username}`}
                  onClick={() => choose(account, account.active ? "disable" : "enable")}>
                  {account.active ? "停用" : "启用"}
                </Button>}
            </div>
          ) },
        ]} />}
    </SurfaceCard>
    <Modal title={target ? `${actions[target.operation]} ${target.account.username}` : "管理账号"}
      open={target !== null} getContainer={false} destroyOnHidden onCancel={() => { if (!busy) close(); }}
      footer={<DialogActions cancel={<Button disabled={busy} onClick={close}>取消</Button>}>
        <Button type="primary" danger={target?.operation === "disable"} htmlType="submit" form="account-action"
          loading={busy} disabled={busy}>确认{target && actions[target.operation]}</Button>
      </DialogActions>}>
      {target && <form id="account-action" onSubmit={event => void submit(event, true)}>
        <p>{descriptions[target.operation]}</p>
        {target.operation === "reset-password" && <label className="account-field">
          新密码
          <Input.Password value={newPassword} onChange={event => setNewPassword(event.target.value)} name="new-password"
            minLength={6} maxLength={256} autoComplete="new-password" disabled={busy} required />
        </label>}
        {error && <Alert className="account-form-feedback" type="error" title={error} showIcon />}
      </form>}
    </Modal>
  </PageFrame>;
}
