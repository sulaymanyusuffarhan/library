import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ContentBrief, setTokens } from "../api";
import { Loading, PosterCard } from "../components";
import { useLang } from "../i18n";

type Tab = "favourites" | "history" | "subscriptions";

interface Sub {
  id: number; status: string; expires_at: string; auto_renew: boolean;
  package?: { name: string; price_minor: number; currency: string; billing_cycle: string } | null;
}

export default function Account() {
  const { t } = useLang();
  const nav = useNavigate();
  const [tab, setTab] = useState<Tab>("favourites");
  const [me, setMe] = useState<{ full_name: string; email: string; roles: string[] } | null>(null);
  const [favs, setFavs] = useState<ContentBrief[] | null>(null);
  const [history, setHistory] = useState<any[] | null>(null);
  const [subs, setSubs] = useState<Sub[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  React.useEffect(() => {
    api.get<{ full_name: string; email: string; roles: string[] }>("/auth/me").then((d) => setMe(d)).catch(() => nav("/login"));
  }, [nav]);

  React.useEffect(() => {
    setError(null);
    if (tab === "favourites") api.get<{ items: ContentBrief[] }>("/catalog/favourites").then((d) => setFavs(d.items)).catch((e) => setError(e.message));
    if (tab === "history") api.get<{ items: any[] }>("/catalog/history").then((d) => setHistory(d.items)).catch((e) => setError(e.message));
    if (tab === "subscriptions") api.get<{ items: Sub[] }>("/billing/subscriptions/me").then((d) => setSubs(d.items)).catch((e) => setError(e.message));
  }, [tab]);

  async function logout() {
    try { await api.post("/auth/logout", {}); } catch { /* ignore */ }
    setTokens(null, null);
    nav("/");
  }

  async function cancelSub(id: number) {
    await api.post(`/billing/subscriptions/${id}/cancel`, {});
    const d = await api.get<{ items: Sub[] }>("/billing/subscriptions/me");
    setSubs(d.items);
  }

  if (!me) return <Loading />;

  return (
    <div className="container" style={{ paddingTop: 28 }}>
      <h1 style={{ margin: "0 0 4px" }}>{t("account")}</h1>
      <p style={{ color: "var(--text-dim)", fontSize: 13.5, margin: "0 0 10px" }}>
        {me.full_name} · {me.email} · {me.roles.join(", ")}
      </p>
      <button className="btn btn-ghost btn-sm" onClick={logout}>{t("signOut")}</button>

      <div className="account-grid">
        <nav className="account-nav">
          <button className={tab === "favourites" ? "active" : ""} onClick={() => setTab("favourites")}>☆ {t("favourites")}</button>
          <button className={tab === "history" ? "active" : ""} onClick={() => setTab("history")}>🕘 {t("history")}</button>
          <button className={tab === "subscriptions" ? "active" : ""} onClick={() => setTab("subscriptions")}>💳 {t("mySubscriptions")}</button>
        </nav>
        <div>
          {error && <div className="form-error">{error}</div>}
          {tab === "favourites" && (
            favs === null ? <Loading /> :
            favs.length === 0 ? <div className="center-msg" style={{ padding: 40 }}>{t("noResults")}</div> :
            <div className="grid">{favs.map((i) => <PosterCard key={i.id} item={i} />)}</div>
          )}
          {tab === "history" && (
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
          {tab === "subscriptions" && (
            subs === null ? <Loading /> :
            subs.length === 0 ? <div className="center-msg" style={{ padding: 40 }}>No subscriptions yet.</div> :
            subs.map((s) => (
              <div className="list-row" key={s.id}>
                <span>
                  <strong>{s.package?.name ?? "Package"}</strong>
                  <span style={{ color: "var(--text-dim)" }}>
                    {" · "}
                    {s.status === "active" ? t("active") : s.status}
                    {" · "}{t("expires")}: {s.expires_at?.slice(0, 10)}
                    {s.package ? ` · ${(s.package.price_minor / 100).toLocaleString()} ${s.package.currency}${s.package.billing_cycle === "annual" ? t("perYear") : t("perMonth")}` : ""}
                  </span>
                </span>
                {s.status === "active" && (
                  <button className="btn btn-sm btn-danger" onClick={() => cancelSub(s.id)}>{t("cancel")}</button>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
