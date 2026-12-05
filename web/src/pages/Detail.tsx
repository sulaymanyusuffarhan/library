import React, { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ContentBrief, isAuthenticated } from "../api";
import { AccessNotice, Loading, PosterCard, useFetch } from "../components";
import { localizedTitle, useLang } from "../i18n";
import Icon from "../Icon";

interface DetailData extends ContentBrief {
  title_display?: string;
  synopsis?: string;
  collection?: { code: string; name: string; historical_period?: string } | null;
  contributors?: Array<{ name: string; role_type: string; credit?: string }>;
  subtitles?: Array<{ language_code: string; label: string; kind: string }>;
  seasons?: Array<{ season_number: number; title: string; episodes: Array<{ episode_number: number; title: string; synopsis: string; duration_seconds?: number | null }> }>;
  rights?: { status_public: string; territory?: string; licence_end?: string | null; commercial_use: boolean };
  availability?: string;
  ppv_price_minor?: number | null;
  related?: ContentBrief[];
}

export default function Detail() {
  const { slug = "" } = useParams();
  const nav = useNavigate();
  const { t, lang } = useLang();
  const [fav, setFav] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const { data: item, error, loading } = useFetch<DetailData>(
    () => api.get(`/catalog/items/${slug}?lang=${lang}`), [slug, lang]
  );

  if (loading) return <Loading />;
  if (error || !item) return <div className="center-msg">{error ?? t("notFound")} · <Link to="/" style={{ color: "var(--accent)" }}>{t("backHome")}</Link></div>;

  const isFav = fav ?? !!item.is_favourited;
  const canPlay = item.access?.can_play ?? false;

  async function toggleFavourite() {
    if (!isAuthenticated()) { nav("/login"); return; }
    setBusy(true);
    try {
      if (isFav) { await api.del(`/catalog/favourites/${slug}`); setFav(false); }
      else { await api.post(`/catalog/favourites/${slug}`); setFav(true); }
    } catch { /* surfaced by UI state */ } finally { setBusy(false); }
  }

  async function share() {
    const url = window.location.href;
    if (navigator.share) { try { await navigator.share({ title: item!.title, url }); } catch { /* cancelled */ } }
    else { await navigator.clipboard.writeText(url); alert("Link copied / Link imenakiliwa"); }
  }

  const fmtDuration = (s?: number | null) => {
    if (!s) return "—";
    const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
    return h ? `${h}h ${m}m` : `${m}m`;
  };

  return (
    <>
      <div className="detail-hero">
        <div className="container">
          <div className="detail-grid">
            <div className="detail-poster">
              <div className="poster" style={{ aspectRatio: "2/3" }}>
                {item.poster_url && <img className="poster-img" src={item.poster_url} alt={item.title} />}
                <div className="poster-art" {...(item.poster_url ? { hidden: true } : {})}><Icon name={item.access_type === "ppv" ? "confirmation_number" : "movie"} size={54} /></div>
              </div>
            </div>
            <div>
              <div className="detail-meta">
                {item.is_tbc_original && <span className="chip chip-accent">TBC ORIGINAL</span>}
                {item.collection && <span className="chip">{item.collection.name}</span>}
                <span className="chip">{item.category}</span>
              </div>
              <h1 className="detail-title">{localizedTitle(item, lang)}</h1>
              <div className="detail-meta">
                {item.year && <span className="chip">{item.year}</span>}
                <span className="chip">{item.content_rating}</span>
                <span className="chip">{fmtDuration(item.duration_seconds)}</span>
                <span className="chip">{item.language_code === "sw" ? "Kiswahili" : item.language_code === "en" ? "English" : "SW/EN"}</span>
                {(item.genres ?? []).map((g) => <span key={g} className="chip">{g}</span>)}
              </div>
              <p className="detail-synopsis">{item.synopsis || (lang === "sw" ? "Hakuna maelezo." : "No description.")}</p>

              {item.access && !canPlay && <AccessNotice reason={item.access.reason} />}

              <div className="detail-actions">
                {canPlay ? (
                  <button className="btn btn-primary" onClick={() => nav(`/watch/${slug}`)}>
                    <Icon name="play_arrow" size={19} filled /> {item.category === "tv_series" || item.category === "movie" || item.category === "documentary" ? t("watch") : t("listen")}
                  </button>
                ) : item.access_type === "premium" ? (
                  <Link className="btn btn-primary" to="/premium">{t("subscribe")}</Link>
                ) : item.access_type === "ppv" ? (
                  <Link className="btn btn-primary" to="/premium">{t("buy")} {item.ppv_price_minor ? `· ${(item.ppv_price_minor / 100).toLocaleString()} TZS` : ""}</Link>
                ) : null}
                <button className="btn btn-ghost" onClick={toggleFavourite} disabled={busy}>
                  <Icon name="star" size={17} filled={isFav} /> {isFav ? t("favourited") : t("favourite")}
                </button>
                <button className="btn btn-ghost" onClick={share}><Icon name="share" size={17} /> {t("share")}</button>
              </div>

              <table className="info-table">
                <tbody>
                  <tr><td>{t("access")}</td><td>
                    <span className={`chip ${item.access_type === "free" ? "chip-ok" : "chip-accent"}`}>
                      {item.access_type === "free" ? t("freeWithAds") : item.access_type === "premium" ? t("premiumRequired") : t("purchaseRequired")}
                    </span></td></tr>
                  <tr><td>{t("availability")}</td><td>{item.availability === "available" ? <span className="chip chip-ok">{t("online")}</span> : <span className="chip chip-warn">{t("offline")}</span>}</td></tr>
                  {item.rights && <tr><td>Rights</td><td>{item.rights.status_public}{item.rights.territory ? ` · ${item.rights.territory}` : ""}{item.rights.licence_end ? ` · until ${item.rights.licence_end.slice(0, 10)}` : ""}</td></tr>}
                  {item.contributors && item.contributors.length > 0 && (
                    <tr><td>{t("cast")}</td><td>{item.contributors.map((c) => `${c.name}${c.credit ? ` (${c.credit})` : ""}`).join(", ")}</td></tr>
                  )}
                  {item.subtitles && item.subtitles.length > 0 && (
                    <tr><td>{t("subtitles")}</td><td>{item.subtitles.map((s) => s.label || s.language_code).join(", ")}</td></tr>
                  )}
                  {item.collection && <tr><td>Collection</td><td>{item.collection.name}{item.collection.historical_period ? ` · ${item.collection.historical_period}` : ""}</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <div className="container">
        {item.seasons && item.seasons.length > 0 && (
          <section className="shelf">
            <h2 className="shelf-title">Episodes</h2>
            {item.seasons.map((s) => (
              <div key={s.season_number} style={{ marginBottom: 18 }}>
                <h3 style={{ fontSize: 14, color: "var(--text-dim)" }}>Season {s.season_number}{s.title ? ` — ${s.title}` : ""}</h3>
                {s.episodes.map((e) => (
                  <div className="list-row" key={e.episode_number}>
                    <span><strong>{e.episode_number}.</strong> {e.title} {e.duration_seconds ? <span style={{ color: "var(--text-dim)" }}>· {fmtDuration(e.duration_seconds)}</span> : null}</span>
                    {canPlay && <Link className="btn btn-sm btn-ghost btn-icon" aria-label={`${t("watch")} episode ${e.episode_number}`} to={`/watch/${slug}?ep=${e.episode_number}`}><Icon name="play_arrow" size={18} /></Link>}
                  </div>
                ))}
              </div>
            ))}
          </section>
        )}
        {item.related && item.related.length > 0 && (
          <ShelfRelated items={item.related} title={t("related")} />
        )}
      </div>
    </>
  );
}

function ShelfRelated({ items, title }: { items: ContentBrief[]; title: string }) {
  return (
    <section className="shelf">
      <div className="shelf-head"><h2 className="shelf-title">{title}</h2></div>
      <div className="shelf-row">
        {items.map((i) => <PosterCard key={i.id} item={i} />)}
      </div>
    </section>
  );
}
