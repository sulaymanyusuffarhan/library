import Hls from "hls.js";
import React, { useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import Icon from "../Icon";
import { api } from "../api";
import { Loading, useFetch } from "../components";
import { localizedTitle, useLang } from "../i18n";

interface TokenResponse {
  token: string;
  expires_at: string;
  playlist_url: string | null;
  access: { can_play: boolean; reason: string; detail: string };
  content_id: number;
}

interface ItemInfo { id: number; title: string; title_sw?: string; access: { can_play: boolean; reason: string } }

export default function Watch() {
  const { slug = "" } = useParams();
  const [params] = useSearchParams();
  const { t, lang } = useLang();
  const item = useFetch<ItemInfo>(() => api.get(`/catalog/items/${slug}`), [slug]);
  const [tokenData, setTokenData] = useState<TokenResponse | null>(null);
  const [tokenError, setTokenError] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<number | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const playlistUrl = tokenData?.playlist_url ?? null;

  // Request a signed, time-limited playback token (entitlement enforced server-side)
  useEffect(() => {
    let alive = true;
    setTokenData(null); setTokenError(null);
    api.post<TokenResponse>("/playback/token", { content_slug: slug })
      .then(async (tok) => {
        if (!alive) return;
        setTokenData(tok);
        try {
          const s = await api.post<{ session_id: number }>("/playback/session/start", { content_id: tok.content_id });
          if (alive) setSessionId(s.session_id);
        } catch { /* analytics optional */ }
      })
      .catch((e) => { if (alive) setTokenError(e instanceof Error ? e.message : String(e)); });
    return () => {
      alive = false;
      if (sessionId) api.post(`/playback/session/${sessionId}/stop`, { errors: 0 }).catch(() => {});
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug]);

  /* attach the stream: native HLS where supported (Safari), Hls.js elsewhere */
  useEffect(() => {
    const video = videoRef.current;
    if (!video || !playlistUrl) return;
    const isHls = playlistUrl.includes(".m3u8");
    if (isHls && video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = playlistUrl;
      return;
    }
    if (isHls && Hls.isSupported()) {
      const hls = new Hls();
      hls.loadSource(playlistUrl);
      hls.attachMedia(video);
      return () => hls.destroy();
    }
    video.src = playlistUrl;
  }, [playlistUrl]);

  if (item.loading) return <Loading />;
  const d = item.data;

  const premiumish = tokenError ? /premium|subscription|purchase|package/i.test(tokenError) : false;

  return (
    <div className="container" style={{ paddingTop: 24 }}>
      <h1 style={{ fontSize: 22, margin: "0 0 4px" }}>{d ? localizedTitle(d, lang) : slug}</h1>
      <p style={{ color: "var(--text-dim)", fontSize: 13, margin: "0 0 18px" }}>
        <Link to={`/title/${slug}`} style={{ color: "var(--accent)" }}>← {t("availability")}</Link>
      </p>

      <div className="player-frame">
        {tokenError ? (
          <>
            <Icon name="lock" size={44} />
            <div className="player-note" style={{ fontWeight: 600 }}>{tokenError}</div>
            <div className="player-note">{t("playbackDeniedHint")}</div>
            <div style={{ display: "flex", gap: 10 }}>
              {premiumish && <Link className="btn btn-primary btn-sm" to="/premium">{t("subscribe")}</Link>}
              <Link className="btn btn-ghost btn-sm" to={`/title/${slug}`}>{t("backHome")}</Link>
            </div>
          </>
        ) : tokenData?.playlist_url ? (
          <video key={tokenData.playlist_url} ref={videoRef} controls poster="" preload="metadata" playsInline />
        ) : tokenData ? (
          <>
            <Icon name="signal_disconnected" size={44} />
            <div className="player-note" style={{ fontWeight: 600 }}>{t("playbackUnavailableTitle")}</div>
            <div className="player-note">{t("playbackUnavailableHint")}</div>
          </>
        ) : (
          <Icon name="hourglass_top" size={44} />
        )}
      </div>

      <div className="notice playback-notice" role="note">
        <Icon name="verified_user" size={18} />
        <span>
          <strong>{t("playbackNoticeTitle")}.</strong> {t("playbackNotice")}
          {params.get("ep") ? ` — Episode ${params.get("ep")}.` : ""}
        </span>
      </div>
    </div>
  );
}
