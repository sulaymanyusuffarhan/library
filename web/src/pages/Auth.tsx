import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, setTokens } from "../api";
import { useLang } from "../i18n";

export default function Auth({ mode }: { mode: "login" | "register" }) {
  const { t } = useLang();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      const res = mode === "login"
        ? await api.post<{ access_token: string; refresh_token: string }>("/auth/login", { email, password })
        : await api.post<{ access_token: string; refresh_token: string }>("/auth/register", { email, password, full_name: fullName });
      setTokens(res.access_token, res.refresh_token);
      nav("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally { setBusy(false); }
  }

  return (
    <div className="auth-card">
      <h1>{mode === "login" ? t("signIn") : t("register")}</h1>
      <p className="sub">
        {mode === "login" ? "Karibu tena — welcome back to TBC MAX." : "Fungua akaunti bure — create a free account."}
      </p>
      <form onSubmit={submit}>
        {mode === "register" && (
          <div className="field">
            <label htmlFor="fullName">{t("fullName")}</label>
            <input id="fullName" required minLength={2} value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </div>
        )}
        <div className="field">
          <label htmlFor="email">{t("email")}</label>
          <input id="email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
        </div>
        <div className="field">
          <label htmlFor="password">{t("password")}</label>
          <input id="password" type="password" required minLength={10} value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "login" ? "current-password" : "new-password"} />
          {mode === "register" && (
            <div style={{ color: "var(--text-dim)", fontSize: 11.5, marginTop: 6 }}>
              Min 10 characters, letters and numbers. / Herufi 10+, herufi na namba.
            </div>
          )}
        </div>
        {error && <div className="form-error">{error}</div>}
        <button className="btn btn-primary" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
          {busy ? "…" : mode === "login" ? t("signIn") : t("createAccount")}
        </button>
      </form>
      <p style={{ color: "var(--text-dim)", fontSize: 13, marginTop: 18, textAlign: "center" }}>
        {mode === "login" ? (
          <>New to TBC MAX? <Link to="/register" style={{ color: "var(--accent)" }}>{t("register")}</Link></>
        ) : (
          <>Already have an account? <Link to="/login" style={{ color: "var(--accent)" }}>{t("signIn")}</Link></>
        )}
      </p>
    </div>
  );
}
