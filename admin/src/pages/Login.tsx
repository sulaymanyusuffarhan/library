import React, { useState } from "react";
import { api, Me, setTokens } from "../api";

export default function Login({ onLogin }: { onLogin: (me: Me) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<{ access_token: string; refresh_token: string }>("/auth/login", { email, password });
      setTokens(res.access_token, res.refresh_token);
      const me = await api.get<Me>("/auth/me");
      if (!me.is_staff) {
        setTokens(null, null);
        setError("This portal is for TBC staff only. Use the public platform for viewer accounts.");
        return;
      }
      onLogin(me);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={submit}>
        <h1>TBC <span className="max">MAX</span></h1>
        <p>Staff Portal — archive administration &amp; business operations. MFA enforcement for privileged roles lands in Phase 6.</p>
        <div className="field">
          <label htmlFor="email">Email</label>
          <input id="email" className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input id="password" className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
        </div>
        {error && <p className="msg-err">{error}</p>}
        <button className="btn btn-primary" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}
