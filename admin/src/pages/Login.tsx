import React, { useState } from "react";
import { api, Me, setTokens } from "../api";
import { currentTheme, ThemeMode, toggleTheme } from "../theme";
import Icon from "../Icon";

type MfaMode = "challenge" | "enroll" | null;

function ThemeButton() {
  const [theme, setTheme] = useState<ThemeMode>(() => currentTheme());
  const icon = theme === "dark" ? "light_mode" : "dark_mode";
  return (
    <button
      type="button"
      className="btn btn-ghost btn-icon login-theme"
      title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
      aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
      onClick={() => setTheme(toggleTheme())}
    >
      <Icon name={icon} size={20} />
    </button>
  );
}

function BrandBlock() {
  return (
    <div className="login-brand">
      <div className="brand-badge" style={{ width: 48, height: 48, fontSize: 17 }}>TBC</div>
      <div>
        <h1 style={{ margin: 0 }}>TBC <span style={{ color: "var(--primary)" }}>MAX</span></h1>
        <div className="muted" style={{ fontSize: 11, letterSpacing: ".6px", textTransform: "uppercase", fontWeight: 700 }}>Staff Portal</div>
      </div>
    </div>
  );
}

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
        <ThemeButton />
        <form className="login-card" onSubmit={completeMfa}>
          <BrandBlock />
          <p className="tagline">{mfaMode === "enroll" ? "Staff MFA enrolment is mandatory before the portal opens." : "Enter your authenticator code to continue."}</p>
          {mfaMode === "enroll" && otpauthUrl && (
            <div className="login-notice" style={{ flexDirection: "column", wordBreak: "break-word" }}>
              <span style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
                <Icon name="phonelink_lock" size={18} />
                Add this <code>otpauth://</code> URL to your approved authenticator app (Google Authenticator, Microsoft Authenticator or the platform-approved equivalent), then enter the 6-digit code.
              </span>
              <code style={{ fontSize: 10.5, marginTop: 8, wordBreak: "break-all" }}>{otpauthUrl}</code>
            </div>
          )}
          <div className="field">
            <label htmlFor="totp">Authenticator code</label>
            <input id="totp" className="input" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required value={totpCode} onChange={(e) => setTotpCode(e.target.value)} autoComplete="one-time-code" autoFocus style={{ letterSpacing: ".35em", textAlign: "center", fontSize: 18 }} />
          </div>
          {error && <p className="msg-err" role="alert"><Icon name="error" size={17} /> {error}</p>}
          <button className="btn btn-primary" style={{ width: "100%" }} disabled={busy}>
            <Icon name={busy ? "progress_activity" : "verified_user"} size={19} className={busy ? "spin" : ""} />
            {busy ? "Verifying…" : "Verify & sign in"}
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="login-wrap">
      <ThemeButton />
      <form className="login-card" onSubmit={submit}>
        <BrandBlock />
        <p className="tagline">Staff Portal — archive administration &amp; business operations. MFA is enforced for staff roles.</p>
        <div className="login-notice">
          <Icon name="security" size={18} />
          <span>Authorised TBC personnel only. All activity is logged and audited.</span>
        </div>
        <div className="field">
          <label htmlFor="email">Email</label>
          <input id="email" className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" placeholder="name@tbcmax.co.tz" />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input id="password" className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" placeholder="••••••••••••" />
        </div>
        {error && <p className="msg-err" role="alert"><Icon name="error" size={17} /> {error}</p>}
        <button className="btn btn-primary" style={{ width: "100%" }} disabled={busy}>
          <Icon name={busy ? "progress_activity" : "login"} size={19} className={busy ? "spin" : ""} />
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}
