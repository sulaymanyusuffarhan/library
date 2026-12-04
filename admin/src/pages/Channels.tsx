import React from "react";
import { api, Me } from "../api";

interface ChannelRow {
  id: number; name: string; slug: string; kind: "tv" | "radio"; description?: string;
  is_active: boolean; stream_status: "offline" | "online" | "error";
  hls_url?: string | null; hls_url_configured?: boolean; last_checked_at?: string | null; audio_bitrates: number[];
}

export default function Channels({ me }: { me: Me }) {
  const [rows, setRows] = React.useState<ChannelRow[] | null>(null);
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string } | null>(null);

  const load = React.useCallback(() => {
    api.get<{ items: ChannelRow[] }>("/admin/channels").then((d) => setRows(d.items)).catch((e) => setMsg({ ok: false, text: e.message }));
  }, []);
  React.useEffect(() => { load(); }, [load]);

  async function check(id: number) {
    setMsg(null);
    try {
      const r = await api.post<{ stream_status: string; reason: string }>(`/admin/channels/${id}/check-feed`, {});
      setMsg({ ok: r.stream_status === "online", text: `Feed check: ${r.stream_status} — ${r.reason}` });
      load();
    } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  }

  async function toggle(id: number, active: boolean) {
    try {
      await api.patch(`/admin/channels/${id}`, { is_active: !active });
      load();
    } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  }

  return (
    <>
      <h1 className="page-title">Live Channels &amp; Radio</h1>
      <p className="page-sub">
        Source management: a channel is <strong>never assumed live</strong>. Configure an authorised feed URL,
        run a health check — only then does the channel go online for the public platform.
      </p>
      {msg && <p className={msg.ok ? "msg-ok" : "msg-err"}>{msg.text}</p>}

      <div className="panel" style={{ padding: 0, overflowX: "auto" }}>
        <table>
          <thead><tr><th>Channel</th><th>Kind</th><th>Status</th><th>Feed</th><th>Last check</th><th>Actions</th></tr></thead>
          <tbody>
            {(rows ?? []).map((c) => (
              <tr key={c.id}>
                <td><strong>{c.kind === "radio" ? "📻 " : "📺 "}{c.name}</strong><div className="muted" style={{ fontSize: 11 }}>{c.slug}</div></td>
                <td>{c.kind}</td>
                <td>
                  <span className={`badge ${c.stream_status === "online" ? "badge-green" : c.stream_status === "error" ? "badge-red" : "badge-grey"}`}>
                    {c.is_active ? c.stream_status : "inactive"}
                  </span>
                </td>
                <td className="muted" style={{ fontSize: 12 }}>{c.hls_url_configured ? "configured" : "not configured"}</td>
                <td className="muted">{c.last_checked_at ? new Date(c.last_checked_at).toLocaleString() : "never"}</td>
                <td>
                  <div style={{ display: "flex", gap: 6 }}>
                    <button className="btn btn-ghost btn-sm" onClick={() => check(c.id)}>Check feed</button>
                    <button className={`btn btn-sm ${c.is_active ? "btn-danger" : "btn-primary"}`} onClick={() => toggle(c.id, c.is_active)}>
                      {c.is_active ? "Deactivate" : "Activate"}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="panel">
        <h2>Activating a feed</h2>
        <ol className="muted" style={{ fontSize: 13, lineHeight: 1.8 }}>
          <li>Obtain the authorised ingest/playback URL from TBC Broadcast Ops (never assumed or invented).</li>
          <li>Set it via <code>PATCH /api/v1/admin/channels/&#123;id&#123; &#123;"hls_url": "..."&#125;&#125;</code> — status resets to offline.</li>
          <li>Run <em>Check feed</em>: the platform probes the URL and only marks the channel online on a healthy response.</li>
          <li>Public players receive graceful offline messaging while a source is unavailable.</li>
        </ol>
      </div>
    </>
  );
}
