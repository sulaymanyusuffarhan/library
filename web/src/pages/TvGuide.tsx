import React, { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useLang } from "../i18n";

interface EpgBlock {
  id: number;
  title: string;
  description: string;
  start_at: string;
  end_at: string;
}

interface EpgChannel {
  id: number;
  slug: string;
  name: string;
  kind: string;
  logo_url?: string | null;
  stream_status: string;
  hls_url?: string | null;
  epg: EpgBlock[];
  now: EpgBlock | null;
}

const WINDOW_HOURS = 4;

function localISODate(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function windowStartDefault(dateISO: string): number {
  const today = localISODate(new Date());
  if (dateISO !== today) return 0;
  return Math.max(0, Math.min(24 - WINDOW_HOURS, new Date().getHours() - 1));
}

function fmtTick(d: Date): string {
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export default function TvGuide() {
  const { t } = useLang();
  const [dateISO, setDateISO] = useState(() => localISODate(new Date()));
  const [windowStartHour, setWindowStartHour] = useState(() => windowStartDefault(localISODate(new Date())));
  const [kind, setKind] = useState<"all" | "tv" | "radio">("all");
  const [data, setData] = useState<{ date: string; channels: EpgChannel[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 60_000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    setData(null);
    setError(null);
    api.get<{ date: string; channels: EpgChannel[] }>(`/catalog/epg?date=${dateISO}`)
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [dateISO]);

  const dayStart = useMemo(() => new Date(`${dateISO}T00:00:00`), [dateISO]);
  const windowStart = useMemo(() => new Date(dayStart.getTime() + windowStartHour * 3600_000), [dayStart, windowStartHour]);
  const windowEnd = useMemo(() => new Date(windowStart.getTime() + WINDOW_HOURS * 3600_000), [windowStart]);
  const windowMs = windowEnd.getTime() - windowStart.getTime();

  const ticks = useMemo(() => {
    const out: Date[] = [];
    for (let tms = windowStart.getTime(); tms < windowEnd.getTime(); tms += 30 * 60_000) out.push(new Date(tms));
    return out;
  }, [windowStart, windowEnd]);

  const isToday = dateISO === localISODate(now);
  const nowPct = isToday && now >= windowStart && now <= windowEnd ? ((now.getTime() - windowStart.getTime()) / windowMs) * 100 : null;

  const channels = useMemo(
    () => (data?.channels ?? []).filter((c) => kind === "all" || c.kind === kind),
    [data, kind]
  );

  function shiftWindow(hours: number) {
    setWindowStartHour((h) => Math.max(0, Math.min(24 - WINDOW_HOURS, h + hours)));
  }

  function jumpToNow() {
    setDateISO(localISODate(new Date()));
    const h = new Date().getHours();
    setWindowStartHour(Math.max(0, Math.min(24 - WINDOW_HOURS, h - 1)));
  }

  return (
    <div className="container" style={{ paddingTop: 28 }}>
      <div className="epg-toolbar">
        <h1 style={{ margin: 0, fontSize: 26, marginRight: "auto" }}>{t("tvGuide")}</h1>
        <label className="epg-datenav">
          <input type="date" value={dateISO} onChange={(e) => setDateISO(e.target.value)} className="epg-date" />
        </label>
        <div className="epg-pills" role="group" aria-label="Channel type filter">
          {([["all", t("allChannels")], ["tv", t("live_tv")], ["radio", t("live_radio")]] as const).map(([value, label]) => (
            <button key={value} className={`pill ${kind === value ? "pill-active" : ""}`} onClick={() => setKind(value)}>
              {label}
            </button>
          ))}
        </div>
        <button className="btn btn-sm btn-ghost" onClick={jumpToNow}>{t("nowPlaying")}</button>
        <button className="btn btn-sm btn-ghost" aria-label="Earlier" onClick={() => shiftWindow(-2)}>‹</button>
        <button className="btn btn-sm btn-ghost" aria-label="Later" onClick={() => shiftWindow(2)}>›</button>
      </div>

      <div className="notice" style={{ marginTop: 0 }}>
        {t("devEpgNote")}{" "}
        <Link to="/live/tv" style={{ color: "inherit", textDecoration: "underline" }}>{t("live_tv")} →</Link>
      </div>

      {error && <div className="form-error">{error}</div>}

      {!data && !error && <div className="center-msg">{t("loading")}</div>}

      {data && (
        <div className="epg-scroll">
          <div className="epg-inner">
            <div className="epg-ruler" aria-hidden="true">
              {ticks.map((tick) => (
                <div className="epg-tick" key={tick.getTime()}>{fmtTick(tick)}</div>
              ))}
            </div>
            {channels.length === 0 && <div className="center-msg" style={{ padding: 40 }}>{t("noResults")}</div>}
            {channels.map((ch) => (
              <div className="epg-row" key={ch.slug}>
                <div className="epg-rail">
                  <span className="epg-rail-name">{ch.name}</span>
                  <span className="epg-kind">{ch.kind}{ch.stream_status === "online" ? " · ●" : " · offline"}</span>
                </div>
                <div className="epg-track">
                  {nowPct !== null && <div className="epg-now-line" style={{ left: `${nowPct}%` }} />}
                  {ch.epg.map((block) => {
                    const bStart = new Date(block.start_at).getTime();
                    const bEnd = new Date(block.end_at).getTime();
                    const s = Math.max(bStart, windowStart.getTime());
                    const e = Math.min(bEnd, windowEnd.getTime());
                    if (e <= s) return null;
                    const left = ((s - windowStart.getTime()) / windowMs) * 100;
                    const width = ((e - s) / windowMs) * 100;
                    return (
                      <div className="epg-block" key={block.id} style={{ left: `${left}%`, width: `calc(${width}% - 4px)` }}
                           title={`${block.title} · ${fmtTick(new Date(block.start_at))}–${fmtTick(new Date(block.end_at))}`}>
                        <span className="epg-block-title">{block.title}</span>
                        <small>{fmtTick(new Date(block.start_at))}–{fmtTick(new Date(block.end_at))}</small>
                      </div>
                    );
                  })}
                  {ch.epg.length === 0 && <div className="epg-empty">{t("schedule")} —</div>}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
      <p className="epg-footnote">{dateISO} · {fmtTick(windowStart)}–{fmtTick(windowEnd)}</p>
    </div>
  );
}
