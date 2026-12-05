import React from "react";
import { useParams } from "react-router-dom";
import { api, Channel } from "../api";
import { Loading, useFetch } from "../components";
import { useLang } from "../i18n";

interface ChannelsResponse { items: Channel[] }
interface ScheduleResponse { channel: Channel; schedule: Array<{ title: string; description: string; start_at: string; end_at: string }> }

export default function Live() {
  const { kind = "tv" } = useParams();
  const { t } = useLang();
  const data = useFetch<ChannelsResponse>(() => api.get(`/catalog/channels?kind=${kind === "radio" ? "radio" : "tv"}`), [kind]);
  const [selected, setSelected] = React.useState<number | null>(null);
  const schedule = useFetch<ScheduleResponse>(
    () => selected ? api.get(`/catalog/channels/${data.data?.items.find((c) => c.id === selected)?.slug ?? ""}/schedule`) : Promise.reject(new Error("")),
    [selected, data.data]
  );

  const channels = data.data?.items ?? [];
  const active = channels.find((c) => c.id === selected) ?? channels.find((c) => c.stream_status === "online") ?? null;

  return (
    <div className="container" style={{ paddingTop: 28 }}>
      <h1 style={{ margin: "0 0 6px" }}>{kind === "radio" ? t("live_radio") : t("live_tv")}</h1>
      <p style={{ color: "var(--text-dim)", fontSize: 13, margin: "0 0 22px" }}>
        Channels go live only when an authorised TBC feed is configured and health-checked — no feeds are assumed.
      </p>
      {data.loading && <Loading />}
      {data.error && <div className="center-msg">{data.error}</div>}
      {channels.length === 0 && !data.loading && <div className="center-msg">{t("noResults")}</div>}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(260px,1fr))", gap: 16 }}>
        {channels.map((c) => (
          <div key={c.id} className="channel-card" style={c.id === active?.id ? { borderColor: "rgba(232,179,60,0.6)" } : undefined}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span className="channel-name">{c.kind === "radio" ? "📻 " : "📺 "}{c.name}</span>
              <span className={`chip ${c.stream_status === "online" ? "chip-ok" : c.stream_status === "error" ? "chip-danger" : ""}`}>
                <span className={`dot ${c.stream_status === "online" ? "dot-ok" : c.stream_status === "error" ? "dot-err" : "dot-off"}`} />
                {t(c.stream_status as any)}
              </span>
            </div>
            <div className="channel-desc">{c.description}</div>
            {c.now_playing && (
              <div className="channel-desc" style={{ color: "var(--accent)" }}>
                {t("nowPlaying")}: {c.now_playing.title}
              </div>
            )}
            {c.audio_bitrates.length > 0 && (
              <div className="channel-desc">Audio: {c.audio_bitrates.map((b) => `${b}kbps`).join(" / ")}</div>
            )}
            <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
              <button className="btn btn-sm btn-primary" disabled={c.stream_status !== "online"}
                onClick={() => setSelected(c.id)}>
                {c.kind === "radio" ? `▶ ${t("listen")}` : `▶ ${t("watch")}`}
              </button>
              <button className="btn btn-sm btn-ghost" onClick={() => setSelected(c.id)}>{t("schedule")}</button>
            </div>
          </div>
        ))}
      </div>

      {active && active.stream_status === "online" && active.hls_url && (
        <div className="player-frame" style={{ marginTop: 22 }}>
          <video controls src={active.hls_url} style={{ width: "100%", height: "100%" }} />
        </div>
      )}

      {selected && schedule.loading === false && schedule.data && (
        <section className="shelf" style={{ marginTop: 26 }}>
          <h2 className="shelf-title">{schedule.data.channel.name} — {t("schedule")}</h2>
          {schedule.data.schedule.length === 0 && <div className="center-msg" style={{ padding: 24 }}>{t("noResults")}</div>}
          {schedule.data.schedule.map((s, i) => (
            <div className="schedule-item" key={i}>
              <span className="schedule-time">{new Date(s.start_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} – {new Date(s.end_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
              <span>
                <strong>{s.title}</strong>
                {s.description && <div style={{ color: "var(--text-dim)", fontSize: 12.5 }}>{s.description}</div>}
              </span>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
