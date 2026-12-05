import React, { useEffect, useState } from "react";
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

  if (item.loading) return <Loading />;
  const d = item.data;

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
            <div className="player-note">{tokenError}</div>
            <Link className="btn btn-primary btn-sm" to="/premium">{t("subscribe")}</Link>
          </>
        ) : tokenData?.playlist_url ? (
          <video controls poster="" src={tokenData.playlist_url} />
        ) : tokenData ? (
          <>
            <Icon name="signal_disconnected" size={44} />
            <div className="player-note">{t("playError")}</div>
          </>
        ) : (
          <Icon name="hourglass_top" size={44} />
        )}
      </div>

      <div className="notice" style={{ marginTop: 16 }}>
        Playback is authorised by a signed, time-limited token issued only after a server-side
        entitlement check (publication status + rights + subscription/purchase + device limits).
        {params.get("ep") ? ` Episode ${params.get("ep")}.` : ""}
      </div>
    </div>
  );
}
