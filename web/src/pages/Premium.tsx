import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import Icon from "../Icon";
import { api, isAuthenticated } from "../api";
import { Loading, useFetch } from "../components";
import { useLang } from "../i18n";

interface Pkg {
  id: number; code: string; name: string; description: string;
  price_minor: number; currency: string; billing_cycle: string;
  device_limit: number; entitlements: { access_types?: string[] }; is_active: boolean;
}

type Cycle = "weekly" | "monthly" | "annual";

const CYCLE_LABEL: Record<Cycle, "weekly" | "monthly" | "annual"> = { weekly: "weekly", monthly: "monthly", annual: "annual" };

export default function Premium() {
  const { t } = useLang();
  const nav = useNavigate();
  const authed = isAuthenticated();
  const data = useFetch<{ items: Pkg[] }>(() => api.get("/billing/packages"), []);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [cycle, setCycle] = useState<Cycle>("monthly");

  async function subscribe(pkg: Pkg) {
    if (!authed) { nav("/login"); return; }
    setBusy(pkg.code); setMsg(null);
    try {
      const idem = `web-${pkg.code}-${Date.now()}`;
      const co = await api.post<{ reference: string; instructions: any }>("/billing/checkout", {
        kind: "subscription", package_id: pkg.id, idempotency_key: idem,
      });
      // Sandbox settlement (development/staging only — disabled in production).
      await api.post(`/payments/simulate/${co.reference}`, { outcome: "succeeded" });
      setMsg(`Subscribed — ${pkg.name}. Sandbox payment ${co.reference} settled.`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e));
    } finally { setBusy(null); }
  }

  const fmt = (minor: number, currency: string) =>
    `${(minor / 100).toLocaleString()} ${currency}`;

  const suffix = (cyc: string) => (cyc === "weekly" ? "/week" : cyc === "annual" ? t("perYear") : t("perMonth"));

  if (data.loading) return <Loading />;
  const all = (data.data?.items ?? []).filter((p) => p.billing_cycle !== "one_time");
  const packages = all.filter((p) => p.billing_cycle === cycle);

  return (
    <div className="container" style={{ paddingTop: 32 }}>
      <h1 style={{ margin: 0, fontSize: 30 }}>TBC MAX {t("premium")}</h1>
      <p style={{ color: "var(--text-dim)", maxWidth: 640, lineHeight: 1.6 }}>
        Ad-free premium streaming, family sharing and international access. Prices shown are development
        fixture pricing configured by TBC finance at deployment — checkout uses sandbox payments only.
      </p>
      {msg && <div className="notice">{msg}</div>}

      <div className="epg-pills" role="tablist" aria-label="Billing cycle" style={{ margin: "14px 0 4px" }}>
        {(["weekly", "monthly", "annual"] as Cycle[]).map((c) => (
          <button key={c} role="tab" aria-selected={cycle === c}
                  className={`pill ${cycle === c ? "pill-active" : ""}`}
                  onClick={() => setCycle(c)}>
            {t(CYCLE_LABEL[c])}
          </button>
        ))}
      </div>

      {packages.length === 0 && <div className="center-msg" style={{ padding: 40 }}>No {cycle} plans are configured yet.</div>}

      <div className="pkg-grid">
        {packages.map((p) => (
          <div key={p.id} className={`pkg-card ${p.code.startsWith("premium") ? "featured" : ""}`}>
            {p.code.startsWith("premium") && <span className="poster-badge" style={{ position: "static", alignSelf: "flex-start" }}>POPULAR</span>}
            <div className="pkg-name">{p.name}</div>
            <div className="pkg-price">
              {p.price_minor === 0 ? "Free" : fmt(p.price_minor, p.currency)}
              {p.price_minor > 0 && <span>{suffix(p.billing_cycle)}</span>}
            </div>
            <div className="pkg-desc">{p.description}</div>
            <ul className="pkg-feats">
              {(p.entitlements?.access_types ?? []).includes("premium") && <li>Ad-free premium catalogue</li>}
              <li>{p.device_limit} device{p.device_limit > 1 ? "s" : ""} simultaneously</li>
              <li>Live TV &amp; radio included</li>
            </ul>
            <button className="btn btn-primary" disabled={busy === p.code || p.price_minor === 0}
              onClick={() => subscribe(p)}>
              {busy === p.code ? "…" : p.price_minor === 0 ? t("freeWithAds") : t("payNow")}
            </button>
          </div>
        ))}
      </div>
      <div className="notice" style={{ marginTop: 20 }}>
        {t("paymentNote")} Production payment providers (M-Pesa, Airtel Money, Mixx by Yas, HaloPesa,
        bank gateways) activate only with provider credentials, sandbox certification and approvals —
        see <code>backend/app/payments/README.md</code>.
      </div>
    </div>
  );
}
