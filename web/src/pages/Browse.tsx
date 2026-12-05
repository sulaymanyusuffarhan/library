import React, { useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { api, ContentBrief } from "../api";
import { Loading, PosterCard, useFetch } from "../components";
import { useLang, type DictKey } from "../i18n";

interface ItemsResponse {
  items: ContentBrief[];
  total: number;
  page: number;
  pages: number;
}

const CATEGORY_KEYS: Record<string, DictKey> = {
  movie: "movies", tv_series: "tv_series", documentary: "documentaries", news: "news",
  entertainment: "entertainment", sports: "sports", kids_education: "kids",
  classics: "classics", historical_archive: "historical",
};

export default function Browse() {
  const { category = "" } = useParams();
  const { t } = useLang();
  const [params, setParams] = useSearchParams();
  const year = params.get("year") ?? "";
  const language = params.get("language") ?? "";
  const sort = params.get("sort") ?? "recent";
  const page = Number(params.get("page") ?? 1);

  const qs = new URLSearchParams();
  if (year) qs.set("year", year);
  if (language) qs.set("language", language);
  if (sort) qs.set("sort", sort);
  qs.set("page", String(page));
  qs.set("page_size", "24");

  const data = useFetch<ItemsResponse>(
    () => api.get(`/catalog/items?category=${encodeURIComponent(category)}&${qs.toString()}`),
    [category, year, language, sort, page]
  );

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    next.set("page", "1");
    setParams(next);
  };

  return (
    <div className="container" style={{ paddingTop: 28 }}>
      <h1 style={{ margin: "0 0 18px" }}>{t(CATEGORY_KEYS[category] ?? ("home" as DictKey))}</h1>
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 22 }}>
        <select value={year} onChange={(e) => setParam("year", e.target.value)} aria-label={t("year")}
          style={selectStyle}>
          <option value="">{t("year")}: —</option>
          {[2026, 2025, 2024, 2023, 2020, 2000, 1995, 1990, 1980, 1970, 1968, 1965].map((y) => (
            <option key={y} value={y}>{y}</option>
          ))}
        </select>
        <select value={language} onChange={(e) => setParam("language", e.target.value)} aria-label={t("language")}
          style={selectStyle}>
          <option value="">{t("language")}: —</option>
          <option value="sw">Kiswahili</option>
          <option value="en">English</option>
        </select>
        <select value={sort} onChange={(e) => setParam("sort", e.target.value)} style={selectStyle} aria-label="sort">
          <option value="recent">Recent</option>
          <option value="popular">Popular</option>
          <option value="year">Year</option>
          <option value="title">A–Z</option>
        </select>
      </div>

      {data.loading && <Loading />}
      {data.error && <div className="center-msg">{data.error}</div>}
      {data.data && data.data.items.length === 0 && <div className="center-msg">{t("noResults")}</div>}
      {data.data && (
        <>
          <div className="grid">
            {data.data.items.map((item) => <PosterCard key={item.id} item={item} />)}
          </div>
          {data.data.pages > 1 && (
            <div style={{ display: "flex", gap: 8, justifyContent: "center", margin: "26px 0" }}>
              {Array.from({ length: data.data.pages }, (_, i) => i + 1).map((p) => (
                <button key={p} className={`btn btn-sm ${p === page ? "btn-primary" : "btn-ghost"}`}
                  onClick={() => setParam("page", String(p))}>{p}</button>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

const selectStyle: React.CSSProperties = {
  background: "var(--bg-3)", color: "var(--text)", border: "1px solid rgba(255,255,255,0.12)",
  borderRadius: 8, padding: "8px 12px", fontSize: 13,
};
