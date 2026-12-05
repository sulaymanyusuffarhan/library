import React from "react";
import { api, Me } from "../api";
import Icon from "../Icon";

interface ChannelRow {
  id: number; name: string; slug: string; kind: "tv" | "radio"; description?: string;
  is_active: boolean; stream_status: "offline" | "online" | "error";
  hls_url?: string | null; hls_url_configured?: boolean; last_checked_at?: string | null; audio_bitrates: number[];
}

interface HealthItem {
  channel_id: number; name: string; slug: string; kind: "tv" | "radio";
  stream_status: "offline" | "online" | "error"; last_checked_at: string | null;
  active_viewers: number; feed_url_configured: boolean; recent_checks: Array<{ status: string; reason: string; latency_ms: number | null; checked_at: string }>;
  availability_last_20: number | null;
}

interface HealthResponse { generated_at: string; active_live_sessions: number; items: HealthItem[] }
interface EpgEntry {
  id: number; title: string; description: string; start_at: string; end_at: string;
}

function toLocalInput(d: Date) {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export default function Channels({ me }: { me: Me }) {
  const [rows, setRows] = React.useState<ChannelRow[] | null>(null);
  const [health, setHealth] = React.useState<{ generated_at: string; active_live_sessions: number; items: HealthItem[] } | null>(null);
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string } | null>(null);
  const [feedDrafts, setFeedDrafts] = React.useState<Record<number, string>>({});
  const [epgChannelId, setEpgChannelId] = React.useState<number | null>(null);
  const [epg, setEpg] = React.useState<EpgEntry[]>([]);
  const [title, setTitle] = React.useState("");
  const [description, setDescription] = React.useState("");
  const [startAt, setStartAt] = React.useState(() => toLocalInput(new Date(Date.now() + 3600_000)));
  const [endAt, setEndAt] = React.useState(() => toLocalInput(new Date(Date.now() + 7200_000)));

  const load = React.useCallback(() => {
    api.get<{ items: ChannelRow[] }>("/admin/channels").then((d) => setRows(d.items)).catch((e) => setMsg({ ok: false, text: e.message }));
    api.get<HealthResponse>("/admin/channels/health").then(setHealth).catch(() => setHealth(null));
  }, []);
  React.useEffect(() => { load(); const t = window.setInterval(load, 15_000); return () => window.clearInterval(t); }, [load]);

  const loadEpg = React.useCallback((channelId: number) => {
    api.get<{ items: EpgEntry[] }>(`/admin/channels/${channelId}/schedule`).then((d) => setEpg(d.items)).catch((e) => setMsg({ ok: false, text: e.message }));
  }, []);
  React.useEffect(() => { if (epgChannelId) loadEpg(epgChannelId); }, [epgChannelId, loadEpg]);

  async function check(id: number) {
    setMsg(null);
    try {
      const r = await api.post<{ stream_status: string; reason: string; latency_ms?: number | null }>(`/admin/channels/${id}/check-feed`, {});
      setMsg({ ok: r.stream_status === "online", text: `Feed check: ${r.stream_status} — ${r.reason}${r.latency_ms != null ? ` (${Math.round(r.latency_ms)}ms)` : ""}` });
      load();
    } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  }

  async function saveFeed(id: number) {
    const url = (feedDrafts[id] ?? "").trim();
    if (!url) { setMsg({ ok: false, text: "Enter the authorised feed URL first." }); return; }
    try {
      await api.patch(`/admin/channels/${id}`, { hls_url: url });
      setFeedDrafts((d) => ({ ...d, [id]: "" }));
      setMsg({ ok: true, text: "Feed URL saved. Status reset to offline — run Check feed to bring it online." });
      load();
    } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  }

  async function toggle(id: number, active: boolean) {
    try {
      await api.patch(`/admin/channels/${id}`, { is_active: !active });
      load();
    } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  }

  async function addEpg(e: React.FormEvent) {
    e.preventDefault();
    if (!epgChannelId) { setMsg({ ok: false, text: "Choose a channel." }); return; }
    try {
      await api.post(`/admin/channels/${epgChannelId}/schedule`, {
        title, description, start_at: new Date(startAt).toISOString(), end_at: new Date(endAt).toISOString(),
      });
      setTitle(""); setDescription("");
      setMsg({ ok: true, text: "Programme block added." });
      loadEpg(epgChannelId);
    } catch (e2) { setMsg({ ok: false, text: e2 instanceof Error ? e2.message : String(e2) }); }
  }

  async function deleteEpg(id: number) {
    if (!epgChannelId) return;
    try {
      await api.del(`/admin/channels/${epgChannelId}/schedule/${id}`);
      setMsg({ ok: true, text: "Programme block deleted." });
      loadEpg(epgChannelId);
    } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  }

  const healthFor = (id: number) => health?.items.find((h) => h.channel_id === id);

  return (
    <>
      <h1 className="page-title">Live Channels &amp; Radio</h1>
      <p className="page-sub">
        Source management: a channel is <strong>never assumed live</strong>. Configure an authorised feed URL,
        run a health check — only then does the channel go online for the public platform.
      </p>
      {msg && <p className={msg.ok ? "msg-ok" : "msg-err"}>{msg.text}</p>}

      <div className="panel">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div>
            <h2 style={{ marginBottom: 4 }}>Live monitoring</h2>
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              {health ? <>Active live sessions (90s heartbeat window): <strong>{health.active_live_sessions}</strong> · generated {new Date(health.generated_at).toLocaleTimeString()}</> : "Health feed unavailable."}
            </p>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={load}>Refresh</button>
        </div>
        {health && (
          <div style={{ overflowX: "auto", marginTop: 12 }}>
            <table>
              <thead><tr><th>Channel</th><th>Status</th><th>Viewers</th><th>Availability (20 checks)</th><th>Last latency</th></tr></thead>
              <tbody>
                {health.items.map((h) => (
                  <tr key={h.channel_id}>
                    <td><span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><Icon name={h.kind === "radio" ? "radio" : "live_tv"} size={18} />{h.name}</span></td>
                    <td><span className={`badge ${h.stream_status === "online" ? "badge-green" : h.stream_status === "error" ? "badge-red" : "badge-grey"}`}>{h.stream_status}</span></td>
                    <td>{h.active_viewers}</td>
                    <td>{h.availability_last_20 == null ? "—" : `${h.availability_last_20}%`}</td>
                    <td>{h.recent_checks[0]?.latency_ms != null ? `${Math.round(h.recent_checks[0].latency_ms!)}ms` : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="panel" style={{ padding: 0, overflowX: "auto" }}>
        <table>
          <thead><tr><th>Channel</th><th>Kind</th><th>Status</th><th>Feed configuration</th><th>Last check</th><th>Actions</th></tr></thead>
          <tbody>
            {(rows ?? []).map((c) => {
              const h = healthFor(c.id);
              return (
                <tr key={c.id}>
                  <td><span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><Icon name={c.kind === "radio" ? "radio" : "live_tv"} size={18} /><strong>{c.name}</strong></span><div className="muted" style={{ fontSize: 11 }}>{c.slug}</div></td>
                  <td>{c.kind}</td>
                  <td>
                    <span className={`badge ${c.stream_status === "online" ? "badge-green" : c.stream_status === "error" ? "badge-red" : "badge-grey"}`}>
                      {c.is_active ? c.stream_status : "inactive"}
                    </span>
                    {h && <div className="muted" style={{ fontSize: 11 }}>{h.active_viewers} watching · {h.availability_last_20 == null ? "no checks" : `${h.availability_last_20}% uptime`}</div>}
                  </td>
                  <td>
                    <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>{c.hls_url_configured ? "configured (hidden)" : "not configured"}</div>
                    <div style={{ display: "flex", gap: 6 }}>
                      <input className="input" style={{ minWidth: 220, fontSize: 12 }} placeholder="https://… authorised feed" value={feedDrafts[c.id] ?? ""} onChange={(e) => setFeedDrafts((d) => ({ ...d, [c.id]: e.target.value }))} aria-label={`Feed URL for ${c.name}`} />
                      <button className="btn btn-ghost btn-sm" onClick={() => saveFeed(c.id)}>Set feed</button>
                    </div>
                  </td>
                  <td className="muted">{c.last_checked_at ? new Date(c.last_checked_at).toLocaleString() : "never"}</td>
                  <td>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      <button className="btn btn-ghost btn-sm" onClick={() => check(c.id)}>Check feed</button>
                      <button className={`btn btn-sm ${c.is_active ? "btn-danger" : "btn-primary"}`} onClick={() => toggle(c.id, c.is_active)}>
                        {c.is_active ? "Deactivate" : "Activate"}
                      </button>
                      <button className="btn btn-sm btn-ghost" onClick={() => setEpgChannelId(c.id)}>Schedule</button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="panel">
        <h2>Programme schedule (EPG) editor</h2>
        <p className="muted" style={{ fontSize: 13 }}>Blocks cannot overlap on the same channel. Times are stored in UTC and shown in the public schedule (EAT).</p>
        <div className="filters" style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 12 }}>
          <select className="input" value={epgChannelId ?? ""} onChange={(e) => setEpgChannelId(e.target.value ? Number(e.target.value) : null)} aria-label="Channel">
            <option value="">Select channel…</option>
            {(rows ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </div>
        <form onSubmit={addEpg} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))", gap: 10, marginBottom: 14 }}>
          <input className="input" required placeholder="Programme title" value={title} onChange={(e) => setTitle(e.target.value)} />
          <input className="input" placeholder="Description (optional)" value={description} onChange={(e) => setDescription(e.target.value)} />
          <input className="input" required type="datetime-local" value={startAt} onChange={(e) => setStartAt(e.target.value)} aria-label="Start time" />
          <input className="input" required type="datetime-local" value={endAt} onChange={(e) => setEndAt(e.target.value)} aria-label="End time" />
          <button className="btn btn-primary" type="submit">Add block</button>
        </form>
        {epgChannelId && (
          <div style={{ overflowX: "auto" }}>
            <table>
              <thead><tr><th>Start</th><th>End</th><th>Programme</th><th></th></tr></thead>
              <tbody>
                {epg.length === 0 && <tr><td colSpan={4} className="muted">No blocks recorded for this channel.</td></tr>}
                {epg.map((e) => (
                  <tr key={e.id}>
                    <td className="muted">{new Date(e.start_at).toLocaleString()}</td>
                    <td className="muted">{new Date(e.end_at).toLocaleString()}</td>
                    <td><strong>{e.title}</strong>{e.description && <div className="muted" style={{ fontSize: 12 }}>{e.description}</div>}</td>
                    <td><button className="btn btn-danger btn-sm" onClick={() => deleteEpg(e.id)}>Delete</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="panel">
        <h2>Activating a feed</h2>
        <ol className="muted" style={{ fontSize: 13, lineHeight: 1.8 }}>
          <li>Obtain the authorised ingest/playback URL from TBC Broadcast Ops (never assumed or invented).</li>
          <li>Enter it above and select <em>Set feed</em> — status resets to offline.</li>
          <li>Run <em>Check feed</em>: the platform probes the URL and only marks the channel online on a healthy response; every probe is recorded.</li>
          <li>Public players receive graceful offline messaging while a source is unavailable.</li>
        </ol>
      </div>
    </>
  );
}
