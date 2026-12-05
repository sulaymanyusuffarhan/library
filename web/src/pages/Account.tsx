import React, { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import Icon from "../Icon";
import { api, ContentBrief, setTokens, isAuthenticated } from "../api";
import { Loading, PosterCard } from "../components";
import { useLang } from "../i18n";

type Section = "details" | "manage" | "transactions" | "devices" | "settings" | "favourites" | "history" | "help";

interface Me {
  full_name: string;
  email: string;
  roles: string[];
  date_of_birth?: string | null;
  mobile?: string | null;
  pin_set?: boolean;
}

interface Sub {
  id: number; status: string; expires_at: string; auto_renew: boolean;
  package?: { name: string; price_minor: number; currency: string; billing_cycle: string } | null;
}

interface DeviceRow { id: number; name: string; platform: string; last_seen_at: string | null }

interface Tx {
  reference: string; kind: string; status: string; amount_minor: number;
  currency: string; provider: string; created_at: string;
}

const TX_STATUS: Record<string, string> = { succeeded: "ok", pending: "", initiated: "", failed: "bad", refunded: "" };

function maskEmail(email: string) {
  const [local, domain] = email.split("@");
  if (!domain) return email;
  return `${local.slice(0, 2)}****@${domain}`;
}

export default function Account() {
  const { t, lang, setLang } = useLang();
  const nav = useNavigate();
  const [section, setSection] = useState<Section>("details");
  const [me, setMe] = useState<Me | null>(null);

  const [fullName, setFullName] = useState("");
  const [dob, setDob] = useState("");
  const [mobile, setMobile] = useState("");
  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [pin, setPin] = useState("");
  const [pinCheck, setPinCheck] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [favs, setFavs] = useState<ContentBrief[] | null>(null);
  const [history, setHistory] = useState<any[] | null>(null);
  const [subs, setSubs] = useState<Sub[] | null>(null);
  const [devices, setDevices] = useState<DeviceRow[] | null>(null);
  const [txs, setTxs] = useState<Tx[] | null>(null);

  // preferences are stored on this device only
  const [subtitleLang, setSubtitleLang] = useState(() => localStorage.getItem("tbcmax_subtitle") || "none");
  const [audioLang, setAudioLang] = useState(() => localStorage.getItem("tbcmax_audio") || "none");
  const [quality, setQuality] = useState(() => localStorage.getItem("tbcmax_quality") || "auto");

  React.useEffect(() => {
    api.get<Me>("/auth/me").then((d) => {
      setMe(d);
      setFullName(d.full_name);
      setDob(d.date_of_birth ?? "");
      setMobile(d.mobile ?? "");
    }).catch(() => nav("/login"));
  }, [nav]);

  React.useEffect(() => {
    setErr(null);
    if (section === "favourites") api.get<{ items: ContentBrief[] }>("/catalog/favourites").then((d) => setFavs(d.items)).catch((e) => setErr(e.message));
    if (section === "history") api.get<{ items: any[] }>("/catalog/history").then((d) => setHistory(d.items)).catch((e) => setErr(e.message));
    if (section === "manage") api.get<{ items: Sub[] }>("/billing/subscriptions/me").then((d) => setSubs(d.items)).catch((e) => setErr(e.message));
    if (section === "devices") api.get<{ items: DeviceRow[] }>("/auth/devices").then((d) => setDevices(d.items)).catch((e) => setErr(e.message));
    if (section === "transactions") api.get<{ items: Tx[] }>("/billing/transactions/me").then((d) => setTxs(d.items)).catch((e) => setErr(e.message));
  }, [section]);

  React.useEffect(() => { localStorage.setItem("tbcmax_subtitle", subtitleLang); }, [subtitleLang]);
  React.useEffect(() => { localStorage.setItem("tbcmax_audio", audioLang); }, [audioLang]);
  React.useEffect(() => { localStorage.setItem("tbcmax_quality", quality); }, [quality]);

  async function logout() {
    try { await api.post("/auth/logout", {}); } catch { /* ignore */ }
    setTokens(null, null);
    nav("/");
  }

  async function saveProfile() {
    setErr(null); setMsg(null); setBusy(true);
    try {
      const body: Record<string, string> = { full_name: fullName, mobile };
      if (dob) body.date_of_birth = dob;
      const d = await api.patch<Me>("/auth/me", body);
      setMe(d);
      setMsg("Saved.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally { setBusy(false); }
  }

  async function savePassword() {
    setErr(null); setMsg(null); setBusy(true);
    try {
      await api.patch("/auth/me", { current_password: curPw, new_password: newPw });
      setCurPw(""); setNewPw("");
      setMsg("Password changed. All sessions were signed out — please sign in again.");
      setTokens(null, null);
      window.setTimeout(() => nav("/login"), 1200);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally { setBusy(false); }
  }

  async function setPinNow() {
    setErr(null); setMsg(null); setBusy(true);
    try {
      await api.post("/auth/pin", { pin });
      setPin("");
      setMe((m) => (m ? { ...m, pin_set: true } : m));
      setMsg("Profile PIN set.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally { setBusy(false); }
  }

  async function checkPin() {
    setErr(null); setMsg(null);
    try {
      const r = await api.post<{ ok: boolean }>("/auth/pin/verify", { pin: pinCheck });
      setMsg(r.ok ? "PIN correct." : "PIN incorrect.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  async function clearPin() {
    setErr(null); setMsg(null);
    try { await api.del("/auth/pin"); setMe((m) => (m ? { ...m, pin_set: false } : m)); setMsg("Profile PIN removed."); }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  }

  async function removeDevice(id: number) {
    if (!window.confirm("Remove this device from your account?")) return;
    try {
      await api.del(`/auth/devices/${id}`);
      setDevices((d) => (d ?? []).filter((x) => x.id !== id));
    } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  }

  async function cancelSub(id: number) {
    await api.post(`/billing/subscriptions/${id}/cancel`, {});
    const d = await api.get<{ items: Sub[] }>("/billing/subscriptions/me");
    setSubs(d.items);
  }

  if (!me) return <Loading />;
  if (!isAuthenticated()) return null;

  const navItem = (key: Section, label: React.ReactNode) => (
    <button className={section === key ? "active" : ""} onClick={() => setSection(key)}>{label}</button>
  );

  return (
    <div className="container" style={{ paddingTop: 20 }}>
      {/* profile header */}
      <div className="profile-header">
        <div className="profile-avatar" aria-hidden="true">{me.full_name.trim().charAt(0).toUpperCase() || "?"}</div>
        <div className="profile-meta">
          <h2>{me.full_name}</h2>
          <p>{maskEmail(me.email)} · {me.roles.join(", ")}</p>
        </div>
        <Link className="btn btn-primary btn-sm" to="/premium">{t("subscribe")}</Link>
        <button className="btn btn-ghost btn-sm" onClick={() => setSection("transactions")}>{t("transactionHistory")}</button>
        <button className="btn btn-ghost btn-sm" onClick={logout}>{t("signOut")}</button>
      </div>
      {err && <div className="form-error">{err}</div>}
      {msg && <div className="notice" style={{ marginTop: 8 }}>{msg}</div>}

      <div className="account-grid">
        <nav className="account-nav" aria-label="Account sections">
          {navItem("details", t("accountDetails"))}
          {navItem("manage", t("manageSubscription"))}
          {navItem("transactions", t("transactionHistory"))}
          {navItem("devices", t("manageDevices"))}
          {navItem("settings", t("appSettings"))}
          {navItem("favourites", <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><Icon name="star" size={18} /> {t("favourites")}</span>)}
          {navItem("history", <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><Icon name="history" size={18} /> {t("history")}</span>)}
          {navItem("help", t("helpCentre"))}
        </nav>

        <div>
          {section === "details" && (
            <section>
              <h3 style={{ marginTop: 0 }}>{t("accountDetails")}</h3>
              <div className="settings-row"><label htmlFor="acct-name">{t("fullName")}</label><input id="acct-name" value={fullName} onChange={(e) => setFullName(e.target.value)} /></div>
              <div className="settings-row"><label htmlFor="acct-dob">{t("dateOfBirth")}</label><input id="acct-dob" type="date" value={dob} onChange={(e) => setDob(e.target.value)} /></div>
              <div className="settings-row"><label htmlFor="acct-email">{t("email")}</label><input id="acct-email" value={me.email} disabled /></div>
              <div className="settings-row"><label htmlFor="acct-mobile">{t("mobileNumber")}</label><input id="acct-mobile" value={mobile} onChange={(e) => setMobile(e.target.value)} placeholder="+255 7xx xxx xxx" /></div>
              <div className="settings-row"><span /><button className="btn btn-primary btn-sm" disabled={busy} onClick={saveProfile}>{t("saveChanges")}</button></div>

              <h3>{t("changePassword")}</h3>
              <div className="settings-row"><label htmlFor="acct-curpw">Current password</label><input id="acct-curpw" type="password" value={curPw} onChange={(e) => setCurPw(e.target.value)} autoComplete="current-password" /></div>
              <div className="settings-row"><label htmlFor="acct-newpw">New password</label><input id="acct-newpw" type="password" value={newPw} onChange={(e) => setNewPw(e.target.value)} autoComplete="new-password" minLength={10} /></div>
              <div className="settings-row"><span /><button className="btn btn-primary btn-sm" disabled={busy || !curPw || newPw.length < 10} onClick={savePassword}>{t("saveChanges")}</button></div>

              <h3>{t("profilePin")}</h3>
              {me.pin_set ? (
                <>
                  <div className="settings-row"><label htmlFor="pin-verify">Verify PIN</label><input id="pin-verify" type="password" inputMode="numeric" maxLength={6} value={pinCheck} onChange={(e) => setPinCheck(e.target.value)} placeholder="••••" /></div>
                  <div className="settings-row"><span /><span style={{ display: "flex", gap: 8 }}>
                    <button className="btn btn-ghost btn-sm" onClick={checkPin} disabled={pinCheck.length < 4}>Check</button>
                    <button className="btn btn-danger btn-sm" onClick={clearPin}>Remove PIN</button>
                  </span></div>
                </>
              ) : (
                <div className="settings-row"><label htmlFor="pin-set">Set 4–6 digit PIN</label><input id="pin-set" type="password" inputMode="numeric" maxLength={6} value={pin} onChange={(e) => setPin(e.target.value)} placeholder="••••" /></div>
              )}
              {!me.pin_set && <div className="settings-row"><span /><button className="btn btn-primary btn-sm" disabled={pin.length < 4} onClick={setPinNow}>Set PIN</button></div>}

              <h3>{t("linkedAccounts")}</h3>
              {["Google", "Facebook", "Apple"].map((p) => (
                <div className="settings-row" key={p}>
                  <label>{p}</label>
                  <button className="btn btn-ghost btn-sm" disabled title="Requires TBC OAuth credentials — not configured in this build">Link — unavailable</button>
                </div>
              ))}
              <p className="account-note">Linked sign-in requires TBC's own OAuth client credentials from each provider and is intentionally disabled until configured at deployment. Account deletion requests must be made in writing to TBC customer care per data-governance policy (docs/12).</p>
            </section>
          )}

          {section === "manage" && (
            <section>
              <h3 style={{ marginTop: 0 }}>{t("manageSubscription")}</h3>
              {subs === null ? <Loading /> : subs.length === 0 ? (
                <div className="center-msg" style={{ padding: 40 }}>No subscriptions yet. <Link className="btn btn-primary btn-sm" to="/premium" style={{ marginLeft: 8 }}>{t("subscribe")}</Link></div>
              ) : subs.map((s) => (
                <div className="list-row" key={s.id}>
                  <span>
                    <strong>{s.package?.name ?? "Package"}</strong>
                    <span style={{ color: "var(--text-dim)" }}> · {s.status} · {t("expires")}: {s.expires_at?.slice(0, 10)}
                      {s.package ? ` · ${(s.package.price_minor / 100).toLocaleString()} ${s.package.currency}/${s.package.billing_cycle === "weekly" ? "week" : s.package.billing_cycle === "annual" ? "year" : "month"}` : ""}
                    </span>
                  </span>
                  {s.status === "active" && <button className="btn btn-sm btn-danger" onClick={() => cancelSub(s.id)}>{t("cancel")}</button>}
                </div>
              ))}
              <div className="notice">{t("giftSubscription")}. {t("paymentNote")}</div>
              <Link className="btn btn-ghost btn-sm" to="/premium">Browse plans</Link>
            </section>
          )}

          {section === "transactions" && (
            <section>
              <h3 style={{ marginTop: 0 }}>{t("transactionHistory")}</h3>
              {txs === null ? <Loading /> : txs.length === 0 ? (
                <div className="center-msg" style={{ padding: 40 }}>{t("noTransactions")}</div>
              ) : txs.map((tx) => (
                <div className="list-row" key={tx.reference}>
                  <span>
                    <strong>{tx.reference}</strong>
                    <span style={{ color: "var(--text-dim)" }}> · {tx.kind} · {(tx.amount_minor / 100).toLocaleString()} {tx.currency} · {new Date(tx.created_at).toLocaleString()}</span>
                  </span>
                  <span className={`status-chip ${TX_STATUS[tx.status] ?? ""}`}>{tx.status}</span>
                </div>
              ))}
            </section>
          )}

          {section === "devices" && (
            <section>
              <h3 style={{ marginTop: 0 }}>{t("manageDevices")}</h3>
              {devices === null ? <Loading /> : devices.length === 0 ? (
                <div className="center-msg" style={{ padding: 40 }}>No devices registered.</div>
              ) : devices.map((d) => (
                <div className="list-row" key={d.id}>
                  <span>
                    <strong>{d.name || "Unnamed device"}</strong>
                    <span style={{ color: "var(--text-dim)" }}> · {d.platform || "unknown platform"} · last active {d.last_seen_at ? new Date(d.last_seen_at).toLocaleString() : "—"}</span>
                  </span>
                  <button className="btn btn-sm btn-danger" onClick={() => removeDevice(d.id)}>Remove</button>
                </div>
              ))}
              <p className="account-note">Removing a device signs it out of streaming entitlement limits. It does not delete viewing history.</p>
            </section>
          )}

          {section === "settings" && (
            <section>
              <h3 style={{ marginTop: 0 }}>{t("appSettings")}</h3>
              <div className="settings-row"><label>App language</label>
                <span style={{ display: "flex", gap: 8 }}>
                  <button className={`pill ${lang === "sw" ? "pill-active" : ""}`} onClick={() => setLang("sw")}>Kiswahili</button>
                  <button className={`pill ${lang === "en" ? "pill-active" : ""}`} onClick={() => setLang("en")}>English</button>
                </span>
              </div>
              <div className="settings-row"><label htmlFor="set-sub">Subtitle language</label>
                <select id="set-sub" value={subtitleLang} onChange={(e) => setSubtitleLang(e.target.value)}>
                  <option value="none">None</option><option value="sw">Kiswahili</option><option value="en">English</option>
                </select>
              </div>
              <div className="settings-row"><label htmlFor="set-aud">Audio language</label>
                <select id="set-aud" value={audioLang} onChange={(e) => setAudioLang(e.target.value)}>
                  <option value="none">Original</option><option value="sw">Kiswahili</option><option value="en">English</option>
                </select>
              </div>
              <div className="settings-row"><label htmlFor="set-q">Video quality</label>
                <select id="set-q" value={quality} onChange={(e) => setQuality(e.target.value)}>
                  <option value="auto">Auto</option><option value="480p">480p</option><option value="720p">720p</option><option value="1080p">1080p</option>
                </select>
              </div>
              <p className="account-note">Playback preferences are stored on this device only. App language switches immediately across the interface.</p>
            </section>
          )}

          {section === "favourites" && (
            favs === null ? <Loading /> :
            favs.length === 0 ? <div className="center-msg" style={{ padding: 40 }}>{t("noResults")}</div> :
            <div className="grid">{favs.map((i) => <PosterCard key={i.id} item={i} />)}</div>
          )}

          {section === "history" && (
            history === null ? <Loading /> :
            history.length === 0 ? <div className="center-msg" style={{ padding: 40 }}>{t("noResults")}</div> :
            history.map((h) => (
              <div className="list-row" key={h.slug}>
                <span>
                  <strong>{h.title}</strong>
                  <span style={{ color: "var(--text-dim)" }}> · {Math.floor((h.position_seconds ?? 0) / 60)} min watched · {h.completed ? "completed" : "in progress"}</span>
                </span>
                <button className="btn btn-sm btn-ghost" onClick={() => nav(`/watch/${h.slug}`)}>▶ {t("watch")}</button>
              </div>
            ))
          )}

          {section === "help" && (
            <section>
              <h3 style={{ marginTop: 0 }}>{t("helpCentre")}</h3>
              <div className="field"><label>Email</label><input value={me.email} disabled /></div>
              <div className="field"><label>Subject</label><input placeholder="What do you need help with?" disabled /></div>
              <div className="field"><label>Message</label><textarea rows={4} placeholder="Describe your issue" disabled /></div>
              <button className="btn btn-primary btn-sm" disabled>Send</button>
              <p className="account-note">The support form is not connected in development builds. In production it opens a case with TBC customer care (mailbox and SLAs are configured at deployment). Until then, contact TBC through the official channels published at tbc.go.tz.</p>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
