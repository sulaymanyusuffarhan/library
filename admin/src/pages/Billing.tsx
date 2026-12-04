import React from "react";
import { api, Me, hasPerm } from "../api";

interface Pkg { id: number; code: string; name: string; price_minor: number; currency: string; billing_cycle: string; device_limit: number; is_active: boolean }
interface Tx { reference: string; kind: string; status: string; amount_minor: number; currency: string; provider: string; user_id?: number | null; created_at: string; succeeded_at?: string | null; failure_reason?: string }
interface TxList { items: Tx[]; total: number; status_summary: Record<string, { count: number; amount_minor: number }> }

const tz = (minor: number, cur = "TZS") => `${(minor / 100).toLocaleString()} ${cur}`;
const STATUS_BADGE: Record<string, string> = { succeeded: "badge-green", failed: "badge-red", refunded: "badge-gold", initiated: "badge-blue", pending: "badge-blue" };

export default function Billing({ me }: { me: Me }) {
  const [tab, setTab] = React.useState<"transactions" | "packages" | "reconciliation">("transactions");
  const [txs, setTxs] = React.useState<TxList | null>(null);
  const [kindFilter, setKindFilter] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState("");
  const [pkgs, setPkgs] = React.useState<Pkg[] | null>(null);
  const [recon, setRecon] = React.useState<{ stuck_transactions: Tx[]; ppv_without_entitlement: string[] } | null>(null);
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string } | null>(null);

  const loadTxs = React.useCallback(() => {
    const p = new URLSearchParams({ page_size: "50" });
    if (kindFilter) p.set("kind", kindFilter);
    if (statusFilter) p.set("status_filter", statusFilter);
    api.get<TxList>(`/billing/transactions?${p}`).then(setTxs).catch((e) => setMsg({ ok: false, text: e.message }));
  }, [kindFilter, statusFilter]);

  React.useEffect(() => {
    if (tab === "transactions" && hasPerm(me, "transaction.view")) loadTxs();
    if (tab === "packages") api.get<{ items: Pkg[] }>("/billing/packages").then((d) => setPkgs(d.items)).catch(() => {});
    if (tab === "reconciliation" && hasPerm(me, "transaction.view")) api.get<{ stuck_transactions: Tx[]; ppv_without_entitlement: string[] }>("/billing/reconciliation").then(setRecon).catch((e) => setMsg({ ok: false, text: e.message }));
  }, [tab, loadTxs, me]);

  async function refund(reference: string) {
    const reason = window.prompt("Refund reason:") ?? "";
    try {
      await api.post(`/billing/transactions/${reference}/refund`, { reason });
      setMsg({ ok: true, text: `Refunded ${reference}` });
      loadTxs();
    } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  }

  return (
    <>
      <h1 className="page-title">Billing</h1>
      <p className="page-sub">Transactions, refunds and reconciliation. Financial records are immutable — corrections happen via refunds.</p>
      {msg && <p className={msg.ok ? "msg-ok" : "msg-err"}>{msg.text}</p>}

      <div className="toolbar">
        {hasPerm(me, "transaction.view") && (
          <>
            <button className={`btn btn-sm ${tab === "transactions" ? "btn-primary" : "btn-ghost"}`} onClick={() => setTab("transactions")}>Transactions</button>
            <button className={`btn btn-sm ${tab === "reconciliation" ? "btn-primary" : "btn-ghost"}`} onClick={() => setTab("reconciliation")}>Reconciliation</button>
          </>
        )}
        <button className={`btn btn-sm ${tab === "packages" ? "btn-primary" : "btn-ghost"}`} onClick={() => setTab("packages")}>Packages</button>
      </div>

      {tab === "transactions" && hasPerm(me, "transaction.view") && (
        <>
          <div className="toolbar">
            <select className="input" style={{ width: 180 }} value={kindFilter} onChange={(e) => setKindFilter(e.target.value)}>
              <option value="">All kinds</option>
              {["subscription", "ppv", "institutional", "advertising", "licensing"].map((k) => <option key={k} value={k}>{k}</option>)}
            </select>
            <select className="input" style={{ width: 180 }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">All statuses</option>
              {["initiated", "pending", "succeeded", "failed", "refunded"].map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
          {txs && (
            <div className="cards">
              {Object.entries(txs.status_summary).map(([s, v]) => (
                <div className="card" key={s}>
                  <div className="label">{s}</div>
                  <div className="value">{v.count}</div>
                  <div className="hint">{tz(v.amount_minor)}</div>
                </div>
              ))}
            </div>
          )}
          <div className="panel" style={{ padding: 0, overflowX: "auto" }}>
            <table>
              <thead><tr><th>Reference</th><th>Kind</th><th>Amount</th><th>Status</th><th>Provider</th><th>Created</th><th>Actions</th></tr></thead>
              <tbody>
                {(txs?.items ?? []).map((t) => (
                  <tr key={t.reference}>
                    <td><code>{t.reference}</code></td>
                    <td>{t.kind}</td>
                    <td>{tz(t.amount_minor, t.currency)}</td>
                    <td><span className={`badge ${STATUS_BADGE[t.status] ?? "badge-grey"}`}>{t.status}</span>
                      {t.failure_reason ? <div className="muted" style={{ fontSize: 11 }}>{t.failure_reason}</div> : null}</td>
                    <td className="muted">{t.provider}</td>
                    <td className="muted">{new Date(t.created_at).toLocaleString()}</td>
                    <td>
                      {t.status === "succeeded" && hasPerm(me, "refund.process") && (
                        <button className="btn btn-sm btn-danger" onClick={() => refund(t.reference)}>Refund</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === "packages" && (
        <div className="panel" style={{ padding: 0, overflowX: "auto" }}>
          <table>
            <thead><tr><th>Code</th><th>Name</th><th>Price</th><th>Cycle</th><th>Devices</th><th>Active</th></tr></thead>
            <tbody>
              {(pkgs ?? []).map((p) => (
                <tr key={p.id}>
                  <td><code>{p.code}</code></td>
                  <td>{p.name}</td>
                  <td>{tz(p.price_minor, p.currency)}</td>
                  <td>{p.billing_cycle}</td>
                  <td>{p.device_limit}</td>
                  <td>{p.is_active ? <span className="badge badge-green">yes</span> : <span className="badge badge-grey">no</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {hasPerm(me, "package.manage") && (
            <p className="muted" style={{ padding: 14 }}>
              Package creation/pricing UI lands with Phase 4 depth — pricing is managed via <code>POST /api/v1/billing/packages</code>.
              Prices shown are development fixtures, not approved TBC pricing.
            </p>
          )}
        </div>
      )}

      {tab === "reconciliation" && recon && (
        <>
          <div className="panel">
            <h2>Stuck payments (initiated/pending &gt; 24h)</h2>
            {recon.stuck_transactions.length === 0 ? <p className="msg-ok">None.</p> : (
              <table><thead><tr><th>Reference</th><th>Kind</th><th>Amount</th><th>Status</th><th>Age</th></tr></thead>
                <tbody>{recon.stuck_transactions.map((t) => (
                  <tr key={t.reference}><td><code>{t.reference}</code></td><td>{t.kind}</td><td>{tz(t.amount_minor)}</td>
                    <td><span className="badge badge-blue">{t.status}</span></td>
                    <td className="muted">{new Date(t.created_at).toLocaleString()}</td></tr>
                ))}</tbody></table>
            )}
          </div>
          <div className="panel">
            <h2>TVOD purchases without entitlement</h2>
            {recon.ppv_without_entitlement.length === 0 ? <p className="msg-ok">None.</p> : (
              <ul>{recon.ppv_without_entitlement.map((r) => <li key={r}><code>{r}</code></li>)}</ul>
            )}
          </div>
        </>
      )}
    </>
  );
}
