import React from "react";
import { useSearchParams } from "react-router-dom";
import { api, ContentBrief } from "../api";
import { Loading, PosterCard, useFetch } from "../components";
import { useLang } from "../i18n";

interface SearchResponse {
  items: ContentBrief[];
  channels?: any[];
  total: number;
}

export default function SearchPage() {
  const [params] = useSearchParams();
  const q = params.get("q") ?? "";
  const { t } = useLang();
  const data = useFetch<SearchResponse>(
    () => api.get(`/catalog/search?q=${encodeURIComponent(q)}&page_size=36`),
    [q]
  );

  return (
    <div className="container" style={{ paddingTop: 28 }}>
      <h1 style={{ margin: "0 0 6px" }}>{t("search")}: “{q}”</h1>
      <p style={{ color: "var(--text-dim)", fontSize: 13 }}>{data.data ? `${data.data.total} ${t("noResults") === "" ? "" : "results"}` : ""}</p>
      {data.loading && <Loading />}
      {data.error && <div className="center-msg">{data.error}</div>}
      {data.data && data.data.items.length === 0 && !data.data.channels?.length && (
        <div className="center-msg">{t("noResults")}</div>
      )}
      {data.data && (
        <>
          {data.data.channels && data.data.channels.length > 0 && (
            <section className="shelf">
              <h2 className="shelf-title">{t("live_tv")} / {t("live_radio")}</h2>
              <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fill,minmax(220px,1fr))" }}>
                {data.data.channels.map((c: any) => (
                  <div key={c.id} className="channel-card">
                    <div className="channel-name">{c.name}</div>
                    <span className={`chip ${c.stream_status === "online" ? "chip-ok" : ""}`}>
                      <span className={`dot ${c.stream_status === "online" ? "dot-ok" : c.stream_status === "error" ? "dot-err" : "dot-off"}`} />
                      {t(c.stream_status as any)}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          )}
          <div className="grid">
            {data.data.items.map((item) => <PosterCard key={item.id} item={item} />)}
          </div>
        </>
      )}
    </div>
  );
}
