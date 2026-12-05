import React from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, Me, hasPerm, fetchAuthedObjectUrl } from "../api";
import Icon from "../Icon";

interface Item {
  id: number; slug: string; title: string; title_sw?: string | null; category: string;
  year?: number | null; access_type: string; status: string; is_tbc_original: boolean;
  poster_url?: string | null; poster_asset_id?: number | null;
}
interface ListResp { items: Item[]; total: number; page: number; pages: number }
interface RightsView { status: string; owner?: string; territory?: string; publicly_permitted?: boolean; note?: string }

const STATUS_COLORS: Record<string, string> = {
  draft: "badge-grey", metadata_review: "badge-blue", rights_review: "badge-blue",
  technical_review: "badge-blue", approved: "badge-gold", published: "badge-green",
  unpublished: "badge-grey", restricted: "badge-red",
};

const NEXT_ACTIONS: Record<string, Array<{ action: string; label: string; perm: string }>> = {
  draft: [{ action: "submit", label: "Submit for review", perm: "content.edit" }],
  metadata_review: [
    { action: "advance", label: "Pass metadata review", perm: "content.review" },
    { action: "reject", label: "Return to draft", perm: "content.review" },
  ],
  rights_review: [
    { action: "advance", label: "Pass rights review", perm: "content.review" },
    { action: "reject", label: "Return to draft", perm: "content.review" },
  ],
  technical_review: [
    { action: "advance", label: "Pass technical review", perm: "content.review" },
    { action: "approve", label: "Approve", perm: "content.approve" },
    { action: "reject", label: "Return to draft", perm: "content.review" },
  ],
  approved: [{ action: "publish", label: "Publish", perm: "content.publish" }],
  published: [
    { action: "unpublish", label: "Unpublish", perm: "content.publish" },
    { action: "restrict", label: "Restrict (takedown)", perm: "rights.manage" },
  ],
  unpublished: [{ action: "submit", label: "Re-submit", perm: "content.edit" }],
};

function Thumb({ assetId }: { assetId?: number | null }) {
  const [url, setUrl] = React.useState<string | null>(null);
  const [failed, setFailed] = React.useState(!assetId);
  React.useEffect(() => {
    let objectUrl: string | null = null;
    setFailed(!assetId);
    setUrl(null);
    if (assetId) {
      fetchAuthedObjectUrl(`/media/admin/preview/${assetId}`)
        .then((u) => { objectUrl = u; setUrl(u); })
        .catch(() => setFailed(true));
    }
    return () => { if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [assetId]);
  if (failed || !url) {
    return <div className="row-thumb-fallback" aria-hidden><Icon name="movie" size={20} /></div>;
  }
  return <img className="row-thumb" src={url} alt="" loading="lazy" onError={() => setFailed(true)} />;
}

export default function Content({ me }: { me: Me }) {
  const [data, setData] = React.useState<ListResp | null>(null);
  const [statusFilter, setStatusFilter] = React.useState("");
  const [q, setQ] = React.useState("");
  const [page, setPage] = React.useState(1);
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string } | null>(null);
  const [busyId, setBusyId] = React.useState<number | null>(null);
  const [rightsFor, setRightsFor] = React.useState<Item | null>(null);

  const navigate = useNavigate();
  const load = React.useCallback(() => {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (statusFilter) params.set("status_filter", statusFilter);
    if (q) params.set("q", q);
    api.get<ListResp>(`/admin/content?${params}`).then(setData).catch((e) => setMsg({ ok: false, text: e.message }));
  }, [page, statusFilter, q]);

  React.useEffect(() => { load(); }, [load]);

  async function workflow(item: Item, action: string) {
    const comment = action === "publish" || action === "restrict" || action === "unpublish"
      ? window.prompt(`Comment for '${action}' (optional):`) ?? ""
      : "";
    setBusyId(item.id);
    try {
      await api.post(`/admin/content/${item.id}/workflow`, { action, comment });
      setMsg({ ok: true, text: `${item.slug}: ${action} → done` });
      load();
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally { setBusyId(null); }
  }

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <h1 className="page-title" style={{ marginBottom: 4 }}><Icon name="movie" /> Content &amp; Archive</h1>
        {hasPerm(me, "content.create") && (
          <button className="btn btn-primary" onClick={() => navigate("/content/new")}>
            <Icon name="add" size={19} /> New title
          </button>
        )}
      </div>
      <p className="page-sub">
        Publication workflow: draft → metadata review → rights review → technical review → approval → publication.
        Publishing is blocked server-side unless rights are cleared.
      </p>

      {msg && <p className={msg.ok ? "msg-ok" : "msg-err"}>{msg.text}</p>}

      <div className="toolbar">
        <input className="input" placeholder="Search title…" value={q}
          onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <select className="input" style={{ width: 200 }} value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          {["draft", "metadata_review", "rights_review", "technical_review", "approved", "published", "unpublished", "restricted"].map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
        <span className="muted">{data?.total ?? 0} items</span>
      </div>

      <div className="panel" style={{ padding: 0, overflowX: "auto" }}>
        <table>
          <thead>
            <tr><th>Item</th><th>Category</th><th>Year</th><th>Access</th><th>Status</th><th>Rights</th><th>Workflow</th><th><span className="muted" style={{ textTransform: "none", letterSpacing: 0 }}>Edit</span></th></tr>
          </thead>
          <tbody>
            {(data?.items ?? []).map((item) => (
              <tr key={item.id}>
                <td>
                  <div className="row-title">
                    <Thumb assetId={item.poster_asset_id} />
                    <div>
                      <Link to={`/content/${item.id}/edit`} style={{ fontWeight: 600 }}>{item.title}</Link>
                      {item.is_tbc_original && <span className="badge badge-gold" style={{ marginLeft: 8 }}>ORIGINAL</span>}
                      <div className="muted" style={{ fontSize: 11 }}>{item.slug}</div>
                    </div>
                  </div>
                </td>
                <td>{item.category}</td>
                <td>{item.year ?? "—"}</td>
                <td><span className={`badge ${item.access_type === "free" ? "badge-grey" : item.access_type === "premium" ? "badge-gold" : "badge-blue"}`}>{item.access_type}</span></td>
                <td><span className={`badge ${STATUS_COLORS[item.status] ?? "badge-grey"}`}>{item.status}</span></td>
                <td>
                  <button className="btn btn-ghost btn-sm" onClick={async () => {
                    setRightsFor(item);
                    try {
                      const r = await api.get<RightsView>(`/admin/content/${item.id}/rights`);
                      setRightsFor({ ...item, title: `${item.title} — rights: ${r.status}${r.publicly_permitted === false ? " (NOT public)" : ""}` });
                    } catch { /* keep base title */ }
                  }}>Rights</button>
                </td>
                <td>
                  <div className="workflow-btns">
                    {(NEXT_ACTIONS[item.status] ?? [])
                      .filter((a) => hasPerm(me, a.perm))
                      .map((a) => (
                        <button key={a.action}
                          className={`btn btn-sm ${a.action === "publish" ? "btn-primary" : a.action === "restrict" ? "btn-danger" : "btn-ghost"}`}
                          disabled={busyId === item.id}
                          onClick={() => workflow(item, a.action)}>
                          {a.label}
                        </button>
                      ))}
                    {(NEXT_ACTIONS[item.status] ?? []).length === 0 && <span className="muted">—</span>}
                  </div>
                </td>
                <td>
                  <Link className="btn btn-ghost btn-sm" to={`/content/${item.id}/edit`} aria-label={`Edit ${item.title}`}>
                    <Icon name="edit" size={16} /> Edit
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {data && data.pages > 1 && (
        <div style={{ display: "flex", gap: 6 }}>
          {Array.from({ length: data.pages }, (_, i) => i + 1).map((p) => (
            <button key={p} className={`btn btn-sm ${p === page ? "btn-primary" : "btn-ghost"}`} onClick={() => setPage(p)}>{p}</button>
          ))}
        </div>
      )}

      {rightsFor && <RightsModal item={rightsFor} me={me} onClose={() => setRightsFor(null)} onSaved={() => { setRightsFor(null); load(); }} />}
    </>
  );
}

function RightsModal({ item, me, onClose, onSaved }: { item: Item; me: Me; onClose: () => void; onSaved: () => void }) {
  const [view, setView] = React.useState<RightsView | null>(null);
  const [status, setStatus] = React.useState("tbc_owned");
  const [owner, setOwner] = React.useState("");
  const [territory, setTerritory] = React.useState("TZ");
  const [notes, setNotes] = React.useState("");
  const [commercial, setCommercial] = React.useState(false);
  const [msg, setMsg] = React.useState<string | null>(null);

  React.useEffect(() => {
    api.get<RightsView>(`/admin/content/${item.id}/rights`).then((r) => {
      setView(r);
      if (r.status) setStatus(r.status);
    }).catch(() => {});
  }, [item.id]);

  async function save() {
    if (!hasPerm(me, "rights.manage")) { setMsg("Permission denied: rights.manage"); return; }
    try {
      await api.put(`/admin/content/${item.id}/rights`, { status, owner, territory, commercial_use: commercial, notes, permitted_use: ["streaming"] });
      setMsg(null);
      onSaved();
    } catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
  }

  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.6)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100 }} onClick={onClose}>
      <div className="panel" style={{ width: 480, maxWidth: "92vw" }} onClick={(e) => e.stopPropagation()}>
        <h2>Rights — {item.slug}</h2>
        {view && (
          <p className="muted" style={{ fontSize: 12.5 }}>
            Current: <strong>{view.status}</strong>
            {view.publicly_permitted !== undefined && (view.publicly_permitted ? " · publicly permitted" : " · NOT publicly permitted")}
            {view.note ? ` · ${view.note}` : ""}
          </p>
        )}
        <div className="field">
          <label>Rights status</label>
          <select className="input" value={status} onChange={(e) => setStatus(e.target.value)} disabled={!hasPerm(me, "rights.manage")}>
            {["tbc_owned", "licensed", "third_party", "public_domain_verified", "restricted", "under_review", "unknown"].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>
        <div className="field"><label>Owner</label><input className="input" value={owner} onChange={(e) => setOwner(e.target.value)} disabled={!hasPerm(me, "rights.manage")} /></div>
        <div className="field"><label>Territory</label><input className="input" value={territory} onChange={(e) => setTerritory(e.target.value)} disabled={!hasPerm(me, "rights.manage")} /></div>
        <div className="field"><label>Notes (provenance, licence references)</label><input className="input" value={notes} onChange={(e) => setNotes(e.target.value)} disabled={!hasPerm(me, "rights.manage")} /></div>
        <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13 }}>
          <input type="checkbox" checked={commercial} onChange={(e) => setCommercial(e.target.checked)} disabled={!hasPerm(me, "rights.manage")} />
          Commercial use permitted
        </label>
        {msg && <p className="msg-err">{msg}</p>}
        <div style={{ display: "flex", gap: 8, marginTop: 16 }}>
          <button className="btn btn-primary" onClick={save} disabled={!hasPerm(me, "rights.manage")}>Save rights record</button>
          <button className="btn btn-ghost" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  );
}
