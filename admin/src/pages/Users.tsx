import React from "react";
import { api, Me, hasPerm } from "../api";

interface UserRow {
  id: number; email: string; full_name: string; is_active: boolean; is_staff: boolean;
  roles: string[]; last_login_at?: string | null; created_at?: string;
}
interface ListResp { items: UserRow[]; total: number; pages: number }

export default function Users({ me }: { me: Me }) {
  const [data, setData] = React.useState<ListResp | null>(null);
  const [roles, setRoles] = React.useState<Array<{ name: string; description: string }>>([]);
  const [q, setQ] = React.useState("");
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string } | null>(null);
  const [showCreate, setShowCreate] = React.useState(false);

  const load = React.useCallback(() => {
    api.get<ListResp>(`/users?q=${encodeURIComponent(q)}&page_size=50`).then(setData).catch((e) => setMsg({ ok: false, text: e.message }));
  }, [q]);
  React.useEffect(() => { load(); }, [load]);
  React.useEffect(() => {
    if (hasPerm(me, "user.view")) api.get<Array<{ name: string; description: string }>>("/users/roles").then(setRoles).catch(() => {});
  }, [me]);

  async function toggleSuspend(u: UserRow) {
    try {
      if (u.is_active) await api.post(`/users/${u.id}/suspend`, {});
      else await api.post(`/users/${u.id}/reactivate`, {});
      setMsg({ ok: true, text: `${u.email} ${u.is_active ? "suspended" : "reactivated"}` });
      load();
    } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  }

  return (
    <>
      <h1 className="page-title">Users &amp; Roles</h1>
      <p className="page-sub">Least-privilege RBAC. Role assignment is reserved to the Super Administrator and fully audited.</p>
      {msg && <p className={msg.ok ? "msg-ok" : "msg-err"}>{msg.text}</p>}

      <div className="toolbar">
        <input className="input" placeholder="Search email/name…" value={q} onChange={(e) => setQ(e.target.value)} />
        {hasPerm(me, "user.create") && <button className="btn btn-primary btn-sm" onClick={() => setShowCreate(true)}>+ Create staff account</button>}
        <span className="muted">{data?.total ?? 0} users</span>
      </div>

      <div className="panel" style={{ padding: 0, overflowX: "auto" }}>
        <table>
          <thead><tr><th>User</th><th>Roles</th><th>Status</th><th>Last login</th><th>Actions</th></tr></thead>
          <tbody>
            {(data?.items ?? []).map((u) => (
              <tr key={u.id}>
                <td><strong>{u.full_name}</strong><div className="muted" style={{ fontSize: 11 }}>{u.email}</div></td>
                <td>{u.roles.map((r) => <span key={r} className="badge badge-blue" style={{ marginRight: 4 }}>{r}</span>)}</td>
                <td>{u.is_active ? <span className="badge badge-green">active</span> : <span className="badge badge-red">suspended</span>}</td>
                <td className="muted">{u.last_login_at ? new Date(u.last_login_at).toLocaleString() : "never"}</td>
                <td>
                  {hasPerm(me, "user.suspend") && (
                    <button className={`btn btn-sm ${u.is_active ? "btn-danger" : "btn-ghost"}`} onClick={() => toggleSuspend(u)}>
                      {u.is_active ? "Suspend" : "Reactivate"}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {showCreate && <CreateUser roles={roles} onClose={() => setShowCreate(false)} onDone={() => { setShowCreate(false); load(); }} />}
    </>
  );
}

function CreateUser({ roles, onClose, onDone }: { roles: Array<{ name: string; description: string }>; onClose: () => void; onDone: () => void }) {
  const [email, setEmail] = React.useState("");
  const [fullName, setFullName] = React.useState("");
  const [role, setRole] = React.useState("content_cataloguer");
  const [result, setResult] = React.useState<{ initial_password?: string; notice?: string } | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  async function submit() {
    setError(null);
    try {
      const res = await api.post<{ initial_password?: string; notice?: string }>("/users", { email, full_name: fullName, roles: [role] });
      setResult(res);
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
  }

  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.6)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100 }} onClick={onClose}>
      <div className="panel" style={{ width: 460, maxWidth: "92vw" }} onClick={(e) => e.stopPropagation()}>
        <h2>Create staff account</h2>
        {result ? (
          <>
            <p className="msg-ok">Account created.</p>
            <div className="notice" style={{ background: "rgba(76,195,138,0.08)", borderColor: "rgba(76,195,138,0.4)", color: "var(--text)", padding: 12, borderRadius: 8, fontSize: 13 }}>
              One-time password (shown once, never stored in plain text):<br />
              <code style={{ fontSize: 15 }}>{result.initial_password}</code>
              <div className="muted" style={{ marginTop: 8 }}>{result.notice}</div>
            </div>
            <button className="btn btn-primary" style={{ marginTop: 14 }} onClick={onDone}>Done</button>
          </>
        ) : (
          <>
            <div className="field"><label>Email</label><input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
            <div className="field"><label>Full name</label><input className="input" value={fullName} onChange={(e) => setFullName(e.target.value)} /></div>
            <div className="field">
              <label>Role</label>
              <select className="input" value={role} onChange={(e) => setRole(e.target.value)}>
                {roles.filter((r) => !["public_viewer", "premium_subscriber"].includes(r.name)).map((r) => (
                  <option key={r.name} value={r.name}>{r.name} — {r.description}</option>
                ))}
              </select>
            </div>
            {error && <p className="msg-err">{error}</p>}
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn btn-primary" onClick={submit}>Create</button>
              <button className="btn btn-ghost" onClick={onClose}>Cancel</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
