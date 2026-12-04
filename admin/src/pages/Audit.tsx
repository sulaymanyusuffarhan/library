import React from "react";
import { api, Me } from "../api";

interface LogRow {
  id: number; user_id?: number | null; action: string; entity_type: string; entity_id: string;
  detail: Record<string, unknown>; ip_address: string; created_at: string;
}
interface LogList { items: LogRow[]; total: number; pages: number }

export default function Audit({ me }: { me: Me }) {
  const [data, setData] = React.useState<LogList | null>(null);
  const [action, setAction] = React.useState("");
  const [entity, setEntity] = React.useState("");
  const [page, setPage] = React.useState(1);
  const [open, setOpen] = React.useState<number | null>(null);

  const load = React.useCallback(() => {
    const p = new URLSearchParams({ page: String(page), page_size: "50" });
    if (action) p.set("action", action);
    if (entity) p.set("entity_type", entity);
    api.get<LogList>(`/admin/audit-logs?${p}`).then(setData).catch(() => {});
  }, [page, action, entity]);
  React.useEffect(() => { load(); }, [load]);

  return (
    <>
      <h1 className="page-title">Audit Logs</h1>
      <p className="page-sub">Append-only trail of administrative operations. Retained 7 years. Read-only — this portal cannot modify or delete entries.</p>

      <div className="toolbar">
        <input className="input" placeholder="Filter action (e.g. content.publish)" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} />
        <input className="input" placeholder="Entity type (e.g. user)" value={entity} onChange={(e) => { setEntity(e.target.value); setPage(1); }} style={{ width: 160 }} />
        <span className="muted">{data?.total ?? 0} entries</span>
      </div>

      <div className="panel" style={{ padding: 0, overflowX: "auto" }}>
        <table>
          <thead><tr><th>When (UTC)</th><th>User</th><th>Action</th><th>Entity</th><th>IP</th><th /></tr></thead>
          <tbody>
            {(data?.items ?? []).map((l) => (
              <React.Fragment key={l.id}>
                <tr>
                  <td className="muted">{new Date(l.created_at).toLocaleString()}</td>
                  <td>{l.user_id ?? "system"}</td>
                  <td><code style={{ fontSize: 12 }}>{l.action}</code></td>
                  <td className="muted">{l.entity_type}{l.entity_id ? `#${l.entity_id}` : ""}</td>
                  <td className="muted">{l.ip_address || "—"}</td>
                  <td><button className="btn btn-ghost btn-sm" onClick={() => setOpen(open === l.id ? null : l.id)}>{open === l.id ? "Hide" : "Detail"}</button></td>
                </tr>
                {open === l.id && (
                  <tr><td colSpan={6}><pre style={{ margin: 0, fontSize: 12, color: "var(--dim)", whiteSpace: "pre-wrap" }}>{JSON.stringify(l.detail, null, 2)}</pre></td></tr>
                )}
              </React.Fragment>
            ))}
          </tbody>
        </table>
      </div>

      {data && data.pages > 1 && (
        <div style={{ display: "flex", gap: 6 }}>
          {Array.from({ length: Math.min(data.pages, 20) }, (_, i) => i + 1).map((p) => (
            <button key={p} className={`btn btn-sm ${p === page ? "btn-primary" : "btn-ghost"}`} onClick={() => setPage(p)}>{p}</button>
          ))}
        </div>
      )}
    </>
  );
}
