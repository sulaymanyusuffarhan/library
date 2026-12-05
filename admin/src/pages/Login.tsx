import React, { useState } from "react";
import { api, Me, setTokens } from "../api";

type MfaMode = "challenge" | "enroll" | null;

export default function Login({ onLogin }: { onLogin: (me: Me) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [mfaMode, setMfaMode] = useState<MfaMode>(null);
  const [totpCode, setTotpCode] = useState("");
  const [otpauthUrl, setOtpauthUrl] = useState<string | null>(null);

  async function finishLogin(tokens: { access_token: string; refresh_token: string }) {
    setTokens(tokens.access_token, tokens.refresh_token);
    const me = await api.get<Me>("/auth/me");
    if (!me.is_staff) {
      setTokens(null, null);
      throw new Error("This portal is for TBC staff only. Use the public platform for viewer accounts.");
    }
    onLogin(me);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<any>("/auth/login", { email, password });
      if (res.mfa_enrollment_required) {
        const enrol = await api.post<{ otpauth_url: string; secret: string }>("/auth/mfa/enroll", { mfa_token: res.mfa_token });
        setMfaToken(res.mfa_token);
        setMfaMode("enroll");
        setOtpauthUrl(enrol.otpauth_url);
        return;
      }
      if (res.mfa_required) {
        setMfaToken(res.mfa_token);
        setMfaMode("challenge");
        return;
      }
      await finishLogin(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function completeMfa(e: React.FormEvent) {
    e.preventDefault();
    if (!mfaToken || !/^[0-9]{6}$/.test(totpCode)) {
      setError("Enter the 6-digit code from your authenticator app.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const path = mfaMode === "enroll" ? "/auth/mfa/enable" : "/auth/mfa/challenge";
      const res = await api.post<{ access_token: string; refresh_token: string }>(path, { mfa_token: mfaToken, totp_code: totpCode });
      await finishLogin(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (mfaMode) {
    return (
      <div className="login-wrap">
        <form className="login-card" onSubmit={completeMfa}>
          <h1>TBC <span className="max">MAX</span></h1>
          <p>{mfaMode === "enroll" ? "Staff MFA enrolment is mandatory before the portal opens." : "Enter your authenticator code to continue."}</p>
          {mfaMode === "enroll" && otpauthUrl && (
            <div className="notice" style={{ wordBreak: "break-all", width: "100%" }}>
              Add this <code>otpauth://</code> URL to your approved authenticator app (Google Authenticator, Microsoft Authenticator or platform-approved equivalent), then enter the 6-digit code.
              <div style={{ marginTop: 8 }}><code>{otpauthUrl}</code></div>
            </div>
          )}
          <div className="field">
            <label htmlFor="totp">Authenticator code</label>
            <input id="totp" className="input" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required value={totpCode} onChange={(e) => setTotpCode(e.target.value)} autoComplete="one-time-code" autoFocus />
          </div>
          {error && <p className="msg-err">{error}</p>}
          <button className="btn btn-primary" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
            {busy ? "Verifying…" : "Verify & sign in"}
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={submit}>
        <h1>TBC <span className="max">MAX</span></h1>
        <p>Staff Portal — archive administration &amp; business operations. MFA is enforced for staff roles.</p>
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
