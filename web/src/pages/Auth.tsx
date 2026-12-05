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
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [mfaMode, setMfaMode] = useState<"challenge" | "enroll" | null>(null);
  const [totpCode, setTotpCode] = useState("");
  const [otpauthUrl, setOtpauthUrl] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      const res = mode === "login"
        ? await api.post<any>("/auth/login", { email, password })
        : await api.post<{ access_token: string; refresh_token: string }>("/auth/register", { email, password, full_name: fullName });
      if (res.mfa_enrollment_required) {
        const enrol = await api.post<{ otpauth_url: string }>("/auth/mfa/enroll", { mfa_token: res.mfa_token });
        setMfaToken(res.mfa_token); setMfaMode("enroll"); setOtpauthUrl(enrol.otpauth_url); return;
      }
      if (res.mfa_required) { setMfaToken(res.mfa_token); setMfaMode("challenge"); return; }
      setTokens(res.access_token, res.refresh_token);
      nav("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally { setBusy(false); }
  }

  async function completeMfa(e: React.FormEvent) {
    e.preventDefault();
    if (!mfaToken || !/^[0-9]{6}$/.test(totpCode)) { setError("Enter the 6-digit authenticator code."); return; }
    setBusy(true); setError(null);
    try {
      const path = mfaMode === "enroll" ? "/auth/mfa/enable" : "/auth/mfa/challenge";
      const res = await api.post<{ access_token: string; refresh_token: string }>(path, { mfa_token: mfaToken, totp_code: totpCode });
      setTokens(res.access_token, res.refresh_token);
      nav("/");
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
    finally { setBusy(false); }
  }

  if (mfaMode) {
    return (
      <div className="auth-card">
        <h1>{mfaMode === "enroll" ? "Set up MFA" : "Authenticator code"}</h1>
        <p className="sub">Staff accounts must complete MFA before a session is issued.</p>
        {mfaMode === "enroll" && otpauthUrl && <div className="notice" style={{ wordBreak: "break-all" }}>Add this otpauth:// URL to an authenticator app, then enter the 6-digit code below.<br /><code>{otpauthUrl}</code></div>}
        <form onSubmit={completeMfa}>
          <div className="field"><label htmlFor="totp">Authenticator code</label>
            <input id="totp" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required value={totpCode} onChange={(e) => setTotpCode(e.target.value)} autoComplete="one-time-code" />
          </div>
          {error && <div className="form-error">{error}</div>}
          <button className="btn btn-primary" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>{busy ? "Verifying…" : "Verify & continue"}</button>
        </form>
      </div>
    );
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
