import React from "react";
import { Link } from "react-router-dom";
import { api, ContentBrief } from "../api";
import { Hero, Loading, Shelf, useFetch } from "../components";
import { useLang } from "../i18n";

interface ShelfData {
  featured: ContentBrief[];
  trending: ContentBrief[];
  most_watched: ContentBrief[];
  recently_added: ContentBrief[];
  tbc_originals: ContentBrief[];
  historical: ContentBrief[];
  premium: ContentBrief[];
  sponsored: ContentBrief[];
  live_now: any[];
  radio_featured: any[];
}

interface PersonalData {
  continue_watching?: { items: Array<ContentBrief & { position_seconds: number }> };
  recommended?: { items: ContentBrief[] };
}

export default function Home() {
  const { t } = useLang();
  const shelves = useFetch<ShelfData>(() => api.get("/catalog/shelves"), []);
  const personal = useFetch<PersonalData>(
    () =>
      api.get<PersonalData>("/catalog/continue-watching")
        .then((cw) => api.get<PersonalData>("/catalog/recommended").then((rec) => ({ ...cw, ...rec })).catch(() => cw))
        .catch(() => ({})),
    []
  );

  if (shelves.loading) return <Loading />;
  if (shelves.error || !shelves.data) return <div className="center-msg">{shelves.error ?? "Error"}</div>;
  const d = shelves.data;
  const hero = d.featured[0] ?? d.recently_added[0] ?? d.trending[0];
  const cw = personal.data?.continue_watching?.items ?? [];
  const rec = personal.data?.recommended?.items ?? [];

  return (
    <>
      {hero && <Hero item={hero} />}
      <div className="container">
        {cw.length > 0 && (
          <Shelf title={t("continueWatching")} items={cw}
            progressMap={Object.fromEntries(cw.map((i) => [i.slug, { position_seconds: i.position_seconds, duration: i.duration_seconds ?? undefined }]))} />
        )}
        <Shelf title={t("trending")} items={d.trending} href="/browse/movie" />
        <Shelf title={t("mostWatched")} items={d.most_watched} />
        <Shelf title={t("recentlyAdded")} items={d.recently_added} />
        <Shelf title={t("tbcOriginals")} items={d.tbc_originals} />
        <Shelf title={t("historicalCollections")} items={d.historical} href="/browse/historical_archive" />
        {rec.length > 0 && <Shelf title={t("recommended")} items={rec} />}
        {d.live_now.length > 0 && (
          <Shelf title={t("liveNow")} items={d.live_now.map((c: any) => ({ ...c, category: "tv_series" }))} href="/live/tv" />
        )}
        {d.radio_featured.length > 0 && (
          <Shelf title={t("featuredRadio")} items={d.radio_featured.map((c: any) => ({ ...c, category: "entertainment" }))} href="/live/radio" />
        )}
        <Shelf title={t("premiumExclusives")} items={d.premium} href="/premium" />
        {d.sponsored.length > 0 && <Shelf title={t("sponsored")} items={d.sponsored} />}
        <div className="notice">
          {t("developmentFixtures")}{" "}
          <Link to="/premium" style={{ color: "var(--accent)" }}>{t("premium")} →</Link>
        </div>
      </div>
    </>
  );
}
