import React from "react";
import { api, Me } from "../api";
import Icon from "../Icon";

interface Dash {
  generated_at: string;
  users: { total: number; active_subscribers: number; free_users: number; institutional_subscriptions: number };
  revenue_minor: { total: number; subscriptions: number; ppv: number; advertising: number; licensing: number; institutional: number; mrr: number; currency: string };
  conversion_rate_pct: number | null;
  payments: { succeeded: number; failed: number; success_rate_pct: number | null };
  consumption: { playback_sessions: number; avg_watch_seconds: number | null; total_watch_hours: number; stream_failures: number };
  top_programmes: Array<{ title: string; plays: number }>;
  top_radio_stations: Array<{ name: string; plays: number }>;
  geo_distribution: Array<{ country: string; sessions: number }>;
  ads: { active_campaigns: number };
}

const tz = (minor: number) => `${(minor / 100).toLocaleString()} TZS`;

export default function Dashboard({ me }: { me: Me }) {
  const [dash, setDash] = React.useState<Dash | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    api.get<Dash>("/admin/dashboard").then(setDash).catch((e) => setError(e.message));
  }, []);

  if (error) return <p className="msg-err">{error}</p>;
  if (!dash) return <p className="muted">Loading…</p>;

  return (
    <>
      <h1 className="page-title"><Icon name="dashboard" /> Dashboard</h1>
      <p className="page-sub">
        All figures are computed from real recorded transactions and events — never sample data.
        Generated {new Date(dash.generated_at).toLocaleString()} UTC.
      </p>

      <div className="cards">
        <div className="card"><div className="card-icon"><Icon name="group" /></div><div className="label">Registered users</div><div className="value">{dash.users.total.toLocaleString()}</div><div className="hint">{dash.users.free_users.toLocaleString()} free · {dash.users.active_subscribers.toLocaleString()} subscribers</div></div>
        <div className="card"><div className="card-icon"><Icon name="groups" /></div><div className="label">Active subscribers</div><div className="value">{dash.users.active_subscribers.toLocaleString()}</div><div className="hint">{dash.users.institutional_subscriptions} institutional</div></div>
        <div className="card"><div className="card-icon"><Icon name="autorenew" /></div><div className="label">Monthly recurring revenue</div><div className="value">{tz(dash.revenue_minor.mrr)}</div><div className="hint">from active subscriptions</div></div>
        <div className="card"><div className="card-icon"><Icon name="payments" /></div><div className="label">Total revenue</div><div className="value">{tz(dash.revenue_minor.total)}</div><div className="hint">subscriptions {tz(dash.revenue_minor.subscriptions)} · TVOD {tz(dash.revenue_minor.ppv)}</div></div>
        <div className="card"><div className="card-icon"><Icon name="campaign" /></div><div className="label">Advertising revenue</div><div className="value">{tz(dash.revenue_minor.advertising)}</div><div className="hint">{dash.ads.active_campaigns} active campaigns</div></div>
        <div className="card"><div className="card-icon"><Icon name="confirmation_number" /></div><div className="label">Pay-per-view revenue</div><div className="value">{tz(dash.revenue_minor.ppv)}</div><div className="hint">TVOD events &amp; films</div></div>
        <div className="card"><div className="card-icon"><Icon name="trending_up" /></div><div className="label">Subscription conversion</div><div className="value">{dash.conversion_rate_pct === null ? "—" : `${dash.conversion_rate_pct}%`}</div><div className="hint">subscribers ÷ users</div></div>
        <div className="card"><div className="card-icon"><Icon name="task_alt" /></div><div className="label">Payment success rate</div><div className="value">{dash.payments.success_rate_pct === null ? "—" : `${dash.payments.success_rate_pct}%`}</div><div className="hint">{dash.payments.succeeded} succeeded · {dash.payments.failed} failed</div></div>
        <div className="card"><div className="card-icon"><Icon name="play_circle" /></div><div className="label">Playback sessions</div><div className="value">{dash.consumption.playback_sessions.toLocaleString()}</div><div className="hint">{dash.consumption.total_watch_hours} h watched</div></div>
        <div className="card"><div className="card-icon"><Icon name="schedule" /></div><div className="label">Avg watch time</div><div className="value">{dash.consumption.avg_watch_seconds === null ? "—" : `${Math.round(dash.consumption.avg_watch_seconds / 60)} min`}</div><div className="hint">per completed session</div></div>
        <div className="card"><div className="card-icon"><Icon name="error" /></div><div className="label">Streaming failures</div><div className="value">{dash.consumption.stream_failures}</div><div className="hint">sessions reporting errors</div></div>
        <div className="card"><div className="card-icon"><Icon name="gavel" /></div><div className="label">Licensing revenue</div><div className="value">{tz(dash.revenue_minor.licensing)}</div><div className="hint">historical &amp; footage contracts</div></div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 20 }}>
        <div className="panel">
          <h2><Icon name="trophy" size={19} /> Most watched programmes</h2>
          {dash.top_programmes.length === 0 ? <p className="muted">No playback recorded yet.</p> : (
            <table><tbody>
              {dash.top_programmes.map((p) => <tr key={p.title}><td>{p.title}</td><td style={{ textAlign: "right" }}>{p.plays}</td></tr>)}
            </tbody></table>
          )}
        </div>
        <div className="panel">
          <h2><Icon name="radio" size={19} /> Most listened radio stations</h2>
          {dash.top_radio_stations.length === 0 ? <p className="muted">No radio playback recorded yet.</p> : (
            <table><tbody>
              {dash.top_radio_stations.map((r) => <tr key={r.name}><td>{r.name}</td><td style={{ textAlign: "right" }}>{r.plays}</td></tr>)}
            </tbody></table>
          )}
        </div>
      </div>

      <div className="panel">
        <h2><Icon name="public" size={19} /> Geographic audience distribution</h2>
        {dash.geo_distribution.length === 0 ? <p className="muted">No geo-tagged sessions yet (collected at playback start, aggregate only).</p> : (
          <table><thead><tr><th>Country</th><th>Sessions</th></tr></thead><tbody>
            {dash.geo_distribution.map((g) => <tr key={g.country}><td>{g.country.toUpperCase()}</td><td>{g.sessions}</td></tr>)}
          </tbody></table>
        )}
      </div>
    </>
  );
}
