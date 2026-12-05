import React from "react";
import { useParams } from "react-router-dom";
import Icon from "../Icon";
import { api, Channel, isAuthenticated } from "../api";
import { Loading, useFetch } from "../components";
import { useLang } from "../i18n";

const HlsPlayer = React.lazy(() => import("../components/HlsPlayer"));

interface ChannelsResponse { items: Channel[] }
interface ScheduleResponse { channel: Channel; schedule: Array<{ title: string; description: string; start_at: string; end_at: string }> }

export default function Live() {
  const { kind = "tv" } = useParams();
  const { t } = useLang();
  const [selected, setSelected] = React.useState<number | null>(null);
  const [playingId, setPlayingId] = React.useState<number | null>(null);
  const [sessionId, setSessionId] = React.useState<number | null>(null);
  const [errors, setErrors] = React.useState(0);
  const [message, setMessage] = React.useState<{ ok: boolean; text: string } | null>(null);
  const errorsRef = React.useRef(0);
  const sessionRef = React.useRef<number | null>(null);
  React.useEffect(() => { errorsRef.current = errors; }, [errors]);
  React.useEffect(() => { sessionRef.current = sessionId; }, [sessionId]);

  const data = useFetch<ChannelsResponse>(() => api.get(`/catalog/channels?kind=${kind === "radio" ? "radio" : "tv"}`), [kind]);
  const schedule = useFetch<ScheduleResponse>(
    () => selected ? api.get(`/catalog/channels/${data.data?.items.find((c) => c.id === selected)?.slug ?? ""}/schedule`) : Promise.reject(new Error("")),
    [selected, data.data]
  );

  const channels = data.data?.items ?? [];
  const active = channels.find((c) => c.id === (playingId ?? selected)) ?? channels.find((c) => c.stream_status === "online") ?? null;
  const playing = channels.find((c) => c.id === playingId) ?? null;

  const stopSession = React.useCallback(() => {
    const id = sessionRef.current;
    if (id) {
      api.post(`/playback/session/${id}/stop`, { errors: errorsRef.current, rebuffer_seconds: 0 }).catch(() => undefined);
    }
    sessionRef.current = null;
    setSessionId(null);
    setPlayingId(null);
    setErrors(0);
  }, []);

  React.useEffect(() => () => stopSession(), [stopSession]);
  React.useEffect(() => { stopSession(); }, [kind, stopSession]);

  // heartbeat keeps live-viewer monitoring accurate and detects dead sessions
  React.useEffect(() => {
    if (!sessionId) return;
    const tick = () => api.post(`/playback/session/${sessionId}/heartbeat`, { errors: 0, rebuffer_seconds: 0 }).catch(() => setErrors((n) => n + 1));
    tick();
    const timer = window.setInterval(tick, 30_000);
    return () => window.clearInterval(timer);
  }, [sessionId]);

  async function togglePlay(c: Channel) {
    setMessage(null);
    if (playingId === c.id) {
      stopSession();
      return;
    }
    if (!isAuthenticated()) {
      setMessage({ ok: false, text: "Please sign in to watch live TBC streams and report playback errors." });
      return;
    }
    stopSession();
    try {
      const res = await api.post<{ session_id: number }>("/playback/session/start", { channel_id: c.id, quality: "auto", country: "TZ" });
      setSessionId(res.session_id);
      setPlayingId(c.id);
      setSelected(c.id);
      setErrors(0);
    } catch (e) {
      setMessage({ ok: false, text: e instanceof Error ? e.message : String(e) });
    }
  }

  return (
    <div className="container" style={{ paddingTop: 28 }}>
      <h1 style={{ margin: "0 0 6px" }}>{kind === "radio" ? t("live_radio") : t("live_tv")}</h1>
      <p style={{ color: "var(--text-dim)", fontSize: 13, margin: "0 0 22px" }}>
        Channels go live only when an authorised TBC feed is configured and health-checked — no feeds are assumed.
      </p>
      {message && <p className={message.ok ? "msg-ok" : "msg-err"}>{message.text}</p>}
      {data.loading && <Loading />}
      {data.error && <div className="center-msg">{data.error}</div>}
      {channels.length === 0 && !data.loading && <div className="center-msg">{t("noResults")}</div>}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(260px,1fr))", gap: 16 }}>
        {channels.map((c) => (
          <div key={c.id} className="channel-card" style={c.id === active?.id ? { borderColor: "rgba(232,179,60,0.6)" } : undefined}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span className="channel-name" style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><Icon name={c.kind === "radio" ? "radio" : "live_tv"} size={20} /> {c.name}</span>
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
                onClick={() => togglePlay(c)}>
                {playingId === c.id ? <><Icon name="stop_circle" size={17} /> Stop</> : c.kind === "radio" ? <><Icon name="play_arrow" size={17} filled /> {t("listen")}</> : <><Icon name="play_arrow" size={17} filled /> {t("watch")}</>}
              </button>
              <button className="btn btn-sm btn-ghost" onClick={() => setSelected(c.id)}>{t("schedule")}</button>
            </div>
          </div>
        ))}
      </div>

      {playing && playing.stream_status === "online" && playing.hls_url && (
        <div style={{ marginTop: 22 }}>
          <React.Suspense fallback={<Loading />}>
            <HlsPlayer src={playing.hls_url} kind={playing.kind} onError={() => setErrors((n) => n + 1)} />
          </React.Suspense>
          {playing.kind === "radio" && <p className="player-note">Live radio stream — audio only. Monitoring reports {errors} error{errors === 1 ? "" : "s"} this session.</p>}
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
