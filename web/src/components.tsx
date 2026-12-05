import React, { useEffect, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { api, ContentBrief, isAuthenticated, setTokens } from "./api";
import { localizedTitle, useLang } from "./i18n";
import { currentTheme, toggleTheme, ThemeMode } from "./theme";
import Icon from "./Icon";

/* ------------------------------------------------------------------ header */

const NAV_SECTIONS: Array<{ to: string; key: any }> = [
  { to: "/", key: "home" },
  { to: "/browse/movie", key: "movies" },
  { to: "/browse/tv_series", key: "tv_series" },
  { to: "/live/tv", key: "live_tv" },
  { to: "/tv-guide", key: "tvGuide" },
  { to: "/live/radio", key: "live_radio" },
  { to: "/browse/sports", key: "sports" },
  { to: "/browse/entertainment", key: "entertainment" },
  { to: "/browse/news", key: "news" },
  { to: "/browse/documentary", key: "documentaries" },
  { to: "/browse/classics", key: "classics" },
  { to: "/browse/historical_archive", key: "historical" },
  { to: "/browse/kids_education", key: "kids" },
  { to: "/premium", key: "premium" },
];

export function Header() {
  const { t, lang, setLang } = useLang();
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const authed = isAuthenticated();
  const [theme, setTheme] = React.useState<ThemeMode>(() => currentTheme());

  return (
    <header className="header">
      <button className="menu-btn" aria-label="Menu" onClick={() => setOpen(!open)}><Icon name={open ? "close" : "menu"} size={20} /></button>
      <Link to="/" className="brand" onClick={() => setOpen(false)}>
        <span className="tbc">TBC</span>
        <span className="max">MAX</span>
        <span className="tag">TZ</span>
      </Link>
      <nav className={`nav ${open ? "open" : ""}`}>
        {NAV_SECTIONS.map((s) => (
          <NavLink key={s.to} to={s.to} end={s.to === "/"} onClick={() => setOpen(false)}
            className={({ isActive }) => (isActive ? "active" : "")}>
            {t(s.key)}
          </NavLink>
        ))}
      </nav>
      <div className="header-actions">
        <form className="search-box" role="search" onSubmit={(e) => { e.preventDefault(); if (q.trim()) nav(`/search?q=${encodeURIComponent(q.trim())}`); }}>
          <Icon name="search" size={19} />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search")} aria-label={t("search")} />
        </form>
        <button className="lang-toggle theme-toggle" onClick={() => setTheme(toggleTheme())}
          title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}>
          <Icon name={theme === "dark" ? "light_mode" : "dark_mode"} size={17} />
        </button>
        <button className="lang-toggle" onClick={() => setLang(lang === "sw" ? "en" : "sw")} title="Swahili / English">
          {lang === "sw" ? "EN" : "SW"}
        </button>
        {authed ? (
          <Link className="btn btn-ghost btn-sm" to="/account">{t("account")}</Link>
        ) : (
          <>
            <Link className="btn btn-ghost btn-sm" to="/login">{t("signIn")}</Link>
            <Link className="btn btn-primary btn-sm" to="/register">{t("register")}</Link>
          </>
        )}
      </div>
    </header>
  );
}

export function Footer() {
  const { t } = useLang();
  return (
    <footer className="footer">
      <div className="footer-inner">
        <div>
          <strong>TBC MAX</strong> — Tanzania Broadcasting Corporation
          <div style={{ marginTop: 4 }}>
            Streaming ya taifa · National streaming &amp; digital archive · {t("developmentFixtures")}
          </div>
        </div>
        <div style={{ textAlign: "right" }}>
          Hosted in Tanzania · e-GA approved infrastructure (deployment pending approval)
          <div style={{ marginTop: 4 }}>© {new Date().getFullYear()} TBC. All rights reserved.</div>
        </div>
      </div>
    </footer>
  );
}

/* ------------------------------------------------------------------ posters */

const CATEGORY_ICON: Record<string, string> = {
  movie: "movie", tv_series: "live_tv", documentary: "public", news: "newspaper",
  entertainment: "theater_comedy", sports: "sports_soccer", kids_education: "school",
  classics: "video_library", historical_archive: "account_balance",
};

export function PosterCard({ item, progress }: { item: ContentBrief; progress?: number }) {
  const { t, lang } = useLang();
  const badge =
    item.access_type === "premium" ? "PREMIUM" :
    item.access_type === "ppv" ? "TVOD" :
    item.is_tbc_original ? "TBC ORIGINAL" : null;
  return (
    <Link to={`/title/${item.slug}`} className="poster-card" aria-label={localizedTitle(item, lang)}>
      <div className="poster">
        {badge && <span className="poster-badge">{badge}</span>}
        {item.poster_url ? (
          <img className="poster-img" src={item.poster_url} alt="" loading="lazy" onError={(e) => {
            const img = e.currentTarget;
            img.style.display = "none";
            img.nextElementSibling?.removeAttribute("hidden");
          }} />
        ) : null}
        <div className="poster-art" role="img" aria-label={item.category} {...(item.poster_url ? { hidden: true } : {})}>
          <Icon name={CATEGORY_ICON[item.category] ?? "movie"} size={54} />
        </div>
        <div className="poster-overlay">
          <div className="poster-title">{localizedTitle(item, lang)}</div>
          <div className="poster-sub">{[item.year, t(item.access_type === "free" ? "freeWithAds" : item.access_type === "premium" ? "premiumRequired" : "purchaseRequired")].filter(Boolean).join(" · ")}</div>
        </div>
        {progress !== undefined && progress > 0 && (
          <div className="poster-progress"><div style={{ width: `${Math.min(100, progress)}%` }} /></div>
        )}
      </div>
    </Link>
  );
}

/* ------------------------------------------------------------------ shelf */

export function Shelf({ title, items, href, progressMap }: {
  title: string; items: ContentBrief[]; href?: string;
  progressMap?: Record<string, { position_seconds: number; duration?: number }>;
}) {
  const { t } = useLang();
  if (!items || items.length === 0) return null;
  return (
    <section className="shelf">
      <div className="shelf-head">
        <h2 className="shelf-title">{title}</h2>
        {href && <Link className="shelf-link" to={href}>{t("noResults") !== "" ? "›" : ""}</Link>}
      </div>
      <div className="shelf-row">
        {items.map((item) => {
          const p = progressMap?.[item.slug];
          const pct = p && p.duration ? (p.position_seconds / p.duration) * 100 : 0;
          return <PosterCard key={item.id} item={item} progress={pct} />;
        })}
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ hero */

export function Hero({ item }: { item: ContentBrief }) {
  const { t, lang } = useLang();
  const nav = useNavigate();
  const canPlay = item.access?.can_play ?? item.access_type === "free";
  return (
    <div className="hero">
      <div className="hero-backdrop" />
      <div className="hero-inner">
        <span className="hero-kicker"><Icon name="star" size={15} filled /> {item.is_tbc_original ? t("tbcOriginals") : t("home")}</span>
        <h1>{localizedTitle(item, lang)}</h1>
        <div className="hero-meta">
          {item.year && <span className="chip">{item.year}</span>}
          <span className="chip">{item.content_rating}</span>
          <span className={`chip ${item.access_type === "free" ? "chip-ok" : "chip-accent"}`}>
            {item.access_type === "free" ? t("freeWithAds") : item.access_type === "premium" ? t("premiumRequired") : t("purchaseRequired")}
          </span>
          {item.duration_seconds ? <span className="chip">{Math.round(item.duration_seconds / 60)} min</span> : null}
        </div>
        <div className="hero-actions">
          <button className="btn btn-primary btn-hero" onClick={() => nav(canPlay ? `/watch/${item.slug}` : `/title/${item.slug}`)}>
            <Icon name="play_arrow" size={20} filled /> {t("watch")}
          </button>
          <button className="btn btn-outline" onClick={() => nav(`/title/${item.slug}`)}>
            <Icon name="info" size={18} /> {t("availability")}
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ misc */

export function Loading() {
  const { t } = useLang();
  return <div className="center-msg">{t("loading")}</div>;
}

export function AccessNotice({ reason }: { reason: string }) {
  const { t } = useLang();
  const map: Record<string, string> = {
    requires_premium: t("premiumRequired"),
    requires_purchase: t("purchaseRequired"),
    rights_restricted: t("rightsRestricted"),
    device_limit: t("deviceLimit"),
    not_published: t("notFound"),
  };
  return <div className="notice">{map[reason] ?? reason}</div>;
}

export function useFetch<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    fn()
      .then((d) => { if (alive) { setData(d); setError(null); } })
      .catch((e) => { if (alive) setError(e instanceof Error ? e.message : String(e)); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return { data, error, loading };
}
