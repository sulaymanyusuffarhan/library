import React, { useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api, getTokens, Me, setTokens } from "./api";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Content from "./pages/Content";
import Users from "./pages/Users";
import Billing from "./pages/Billing";
import Audit from "./pages/Audit";
import Channels from "./pages/Channels";

export default function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(!!getTokens().access);
  const nav = useNavigate();

  useEffect(() => {
    if (!getTokens().access) { setLoading(false); return; }
    api.get<Me>("/auth/me")
      .then((d) => {
        if (!d.is_staff) { setTokens(null, null); setMe(null); return; }
        setMe(d);
      })
      .catch(() => setTokens(null, null))
      .finally(() => setLoading(false));
  }, []);

  async function logout() {
    try { await api.post("/auth/logout", {}); } catch { /* ignore */ }
    setTokens(null, null);
    setMe(null);
    nav("/login");
  }

  if (loading) return <div className="login-wrap"><p className="muted">Loading…</p></div>;
  if (!me) return <Routes><Route path="*" element={<Login onLogin={setMe} />} /></Routes>;

  const perm = (c: string) => me.permissions.includes(c);

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">TBC <span className="max">MAX</span><small>Staff Portal · internal</small></div>
        <NavLink to="/" end className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>📊 Dashboard</NavLink>
        {perm("content.view") && <NavLink to="/content" className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>🎞️ Content & Archive</NavLink>}
        {perm("user.view") && <NavLink to="/users" className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>👥 Users & Roles</NavLink>}
        {(perm("transaction.view") || perm("package.manage")) && <NavLink to="/billing" className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>💳 Billing</NavLink>}
        {perm("channel.manage") && <NavLink to="/channels" className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>📡 Live Channels</NavLink>}
        {perm("audit.view") && <NavLink to="/audit" className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>🧾 Audit Logs</NavLink>}
        <div className="side-footer">
          {me.full_name}<br />
          <span className="muted">{me.roles.join(", ")}</span><br /><br />
          <button className="btn btn-ghost btn-sm" onClick={logout}>Sign out</button>
          <div style={{ marginTop: 10 }}>Data residency: Tanzania (e-GA approved infrastructure)</div>
        </div>
      </aside>
      <main className="content">
        <Routes>
          <Route path="/" element={<Dashboard me={me} />} />
          {perm("content.view") && <Route path="/content" element={<Content me={me} />} />}
          {perm("user.view") && <Route path="/users" element={<Users me={me} />} />}
          {(perm("transaction.view") || perm("package.manage")) && <Route path="/billing" element={<Billing me={me} />} />}
          {perm("channel.manage") && <Route path="/channels" element={<Channels me={me} />} />}
          {perm("audit.view") && <Route path="/audit" element={<Audit me={me} />} />}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
