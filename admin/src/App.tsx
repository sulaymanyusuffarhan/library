import React, { useEffect, useState } from "react";
import { NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { api, getTokens, Me, setTokens } from "./api";
import { currentTheme, ThemeMode, toggleTheme } from "./theme";
import Icon from "./Icon";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Content from "./pages/Content";
import ContentEditor from "./pages/ContentEditor";
import Users from "./pages/Users";
import Billing from "./pages/Billing";
import Audit from "./pages/Audit";
import Channels from "./pages/Channels";

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const a = parts[0]?.[0] ?? "?";
  const b = parts.length > 1 ? parts[parts.length - 1][0] : "";
  return (a + b).toUpperCase();
}

export default function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(!!getTokens().access);
  const [theme, setThemeState] = useState<ThemeMode>(() => currentTheme());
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

  function onToggleTheme() {
    setThemeState(toggleTheme());
  }

  async function logout() {
    try { await api.post("/auth/logout", {}); } catch { /* ignore */ }
    setTokens(null, null);
    setMe(null);
    nav("/login");
  }

  if (loading) {
    return (
      <div className="login-wrap">
        <p className="muted" style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <Icon name="progress_activity" size={20} className="spin" /> Loading staff portal…
        </p>
      </div>
    );
  }
  if (!me) return <Routes><Route path="*" element={<Login onLogin={setMe} />} /></Routes>;

  const perm = (c: string) => me.permissions.includes(c);
  const themeIcon = theme === "dark" ? "light_mode" : "dark_mode";
  const themeLabel = theme === "dark" ? "Switch to light mode" : "Switch to dark mode";

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-badge">TBC</div>
          <div className="brand-text">
            <strong>TBC <span className="max">MAX</span></strong>
            <small>Staff Portal · internal</small>
          </div>
        </div>

        <nav aria-label="Portal modules" style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <NavLink to="/" end className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>
            <Icon name="dashboard" /> Dashboard
          </NavLink>
          {perm("content.view") && (
            <NavLink to="/content" className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>
              <Icon name="movie" /> Content &amp; Archive
            </NavLink>
          )}
          {perm("user.view") && (
            <NavLink to="/users" className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>
              <Icon name="group" /> Users &amp; Roles
            </NavLink>
          )}
          {(perm("transaction.view") || perm("package.manage")) && (
            <NavLink to="/billing" className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>
              <Icon name="credit_card" /> Billing
            </NavLink>
          )}
          {perm("channel.manage") && (
            <NavLink to="/channels" className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>
              <Icon name="live_tv" /> Live Channels
            </NavLink>
          )}
          {perm("audit.view") && (
            <NavLink to="/audit" className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>
              <Icon name="fact_check" /> Audit Logs
            </NavLink>
          )}
        </nav>

        <div className="side-footer">
          <div className="side-user">
            <div className="side-avatar" aria-hidden>{initials(me.full_name)}</div>
            <div className="side-user-meta">
              <div className="name" title={me.full_name}>{me.full_name}</div>
              <div className="roles" title={me.roles.join(", ")}>{me.roles.join(", ")}</div>
            </div>
          </div>
          <div className="side-actions">
            <button className="btn btn-ghost btn-sm" onClick={onToggleTheme} title={themeLabel} aria-label={themeLabel}>
              <Icon name={themeIcon} size={18} /> {theme === "dark" ? "Light" : "Dark"}
            </button>
            <button className="btn btn-ghost btn-sm" onClick={logout}>
              <Icon name="logout" size={18} /> Sign out
            </button>
          </div>
          <p className="side-note">Data residency: Tanzania (e-GA approved infrastructure)</p>
        </div>
      </aside>

      <main className="content">
        <Routes>
          <Route path="/" element={<Dashboard me={me} />} />
          {perm("content.view") && <Route path="/content" element={<Content me={me} />} />}
          {perm("content.create") && <Route path="/content/new" element={<ContentEditor me={me} />} />}
          {perm("content.view") && <Route path="/content/:id/edit" element={<ContentEditor me={me} />} />}
          {perm("user.view") && <Route path="/users" element={<Users me={me} />} />}
          {(perm("transaction.view") || perm("package.manage")) && <Route path="/billing" element={<Billing me={me} />} />}
          {perm("channel.manage") && <Route path="/channels" element={<Channels me={me} />} />}
          {perm("audit.view") && <Route path="/audit" element={<Audit me={me} />} />}
          <Route path="*" element={<Dashboard me={me} />} />
        </Routes>
      </main>
    </div>
  );
}
