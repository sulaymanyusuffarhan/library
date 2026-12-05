import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, Me, fetchAuthedObjectUrl, hasPerm } from "../api";
import Icon from "../Icon";

/* ------------------------------------------------------------ types */
interface AssetItem {
  id: number; asset_uid: string; kind: string; storage_class: string;
  filename: string; size_bytes: number | null; sha256: string | null;
  mime: string | null; width: number | null; height: number | null;
  is_master: boolean; created_at: string;
}
interface ContentDetail {
  id: number; slug: string; title: string; title_sw: string | null;
  alternative_title: string | null; synopsis: string; synopsis_sw: string;
  category: string; year: number | null; duration_seconds: number | null;
  language_code: string; genres: string[]; content_rating: string; access_type: string;
  is_tbc_original: boolean; is_featured: boolean; status: string;
  ppv_price_minor: number | null; ppv_window_hours: number;
  poster_url: string | null; backdrop_url: string | null;
  collection_code?: string;
  poster_asset_id?: number | null; backdrop_asset_id?: number | null;
  rights: { status: string; publicly_permitted?: boolean } | null;
}
interface JobItem { id: number; asset_id: number; profile: string; status: string; error: string | null }
interface FormState {
  slug: string; title: string; title_sw: string; alternative_title: string;
  synopsis: string; synopsis_sw: string; category: string; year: string;
  duration_seconds: string; language_code: string; genres: string;
  content_rating: string; access_type: string; collection_code: string;
  is_tbc_original: boolean; is_featured: boolean;
  ppv_price_minor: string; ppv_window_hours: string;
}
const EMPTY: FormState = {
  slug: "", title: "", title_sw: "", alternative_title: "",
  synopsis: "", synopsis_sw: "", category: "movie", year: "",
  duration_seconds: "", language_code: "sw", genres: "",
  content_rating: "PG", access_type: "free", collection_code: "",
  is_tbc_original: false, is_featured: false,
  ppv_price_minor: "", ppv_window_hours: "72",
};
const CATEGORIES = ["movie", "tv_series", "documentary", "news", "entertainment", "sports", "kids_education", "classics", "historical_archive"];
const RATINGS = ["G", "PG", "13+", "16+", "18+"];
const KINDS: Record<string, string> = { video: "movie", audio: "audio_file", image: "image", subtitle: "subtitles" };

function fmtBytes(n: number | null): string {
  if (n == null) return "—";
  if (n >= 1e9) return (n / 1e9).toFixed(2) + " GB";
  if (n >= 1e6) return (n / 1e6).toFixed(1) + " MB";
  if (n >= 1e3) return (n / 1e3).toFixed(0) + " KB";
  return `${n} B`;
}

/* ------------------------------------------------------------ dropzone */
function Dropzone({ icon, title, hint, accept, disabled, busy, onFile }: {
  icon: string; title: string; hint: string; accept: string;
  disabled?: boolean; busy?: boolean; onFile: (f: File) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  return (
    <div
      className={`dropzone ${drag ? "drag" : ""} ${disabled ? "disabled" : ""}`}
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-disabled={disabled}
      onClick={() => !disabled && inputRef.current?.click()}
      onKeyDown={(e) => { if (!disabled && (e.key === "Enter" || e.key === " ")) inputRef.current?.click(); }}
      onDragOver={(e) => { if (disabled) return; e.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        if (disabled) return;
        e.preventDefault(); setDrag(false);
        const f = e.dataTransfer.files?.[0];
        if (f) onFile(f);
      }}
    >
      <Icon name={busy ? "progress_activity" : icon} size={34} className={busy ? "spin" : ""} />
      <div style={{ fontWeight: 600, marginTop: 8, fontSize: 13 }}>{title}</div>
      <div className="hint">{hint}</div>
      <small>{disabled ? "Save the title first" : "Click or drag & drop"}</small>
      <input ref={inputRef} type="file" accept={accept} style={{ display: "none" }}
        onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ""; }} />
    </div>
  );
}

/* ============================================================ editor */
export default function ContentEditor({ me }: { me: Me }) {
  const params = useParams<{ id?: string }>();
  const editId = params.id ? Number(params.id) : null;
  const isNew = editId === null;
  const navigate = useNavigate();

  const [form, setForm] = useState<FormState>(EMPTY);
  const [status, setStatus] = useState<string>("draft");
  const [itemId, setItemId] = useState<number | null>(editId);
  const [rights, setRights] = useState<ContentDetail["rights"]>(null);
  const [posterId, setPosterId] = useState<number | null>(null);
  const [backdropId, setBackdropId] = useState<number | null>(null);
  const [assets, setAssets] = useState<AssetItem[]>([]);
  const [collections, setCollections] = useState<Array<{ code: string; name: string }>>([]);
  const [posterPreview, setPosterPreview] = useState<string | null>(null);
  const [backdropPreview, setBackdropPreview] = useState<string | null>(null);
  const [loading, setLoading] = useState(!isNew);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState<string | null>(null);
  const [videoClass, setVideoClass] = useState<"masters" | "derivatives">("masters");
  const [jobs, setJobs] = useState<Record<number, JobItem[]>>({});
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const flash = useCallback((ok: boolean, text: string) => {
    setMsg({ ok, text });
    window.setTimeout(() => setMsg(null), 4200);
  }, []);

  const set = <K extends keyof FormState>(k: K, v: FormState[K]) => setForm((f) => ({ ...f, [k]: v }));

  const loadJobs = useCallback(async (list: AssetItem[]) => {
    const videos = list.filter((a) => a.kind === "video");
    const entries = await Promise.all(videos.map(async (a) => {
      try {
        const res = await api.get<{ items: JobItem[] }>(`/media/jobs?asset_id=${a.id}&page_size=5`);
        return [a.id, res.items] as const;
      } catch {
        return [a.id, [] as JobItem[]] as const;
      }
    }));
    setJobs(Object.fromEntries(entries));
  }, []);

  const loadAssets = useCallback(async (id: number) => {
    try {
      const res = await api.get<{ items: AssetItem[] }>(`/media/assets?content_id=${id}&page_size=50`);
      setAssets(res.items);
      loadJobs(res.items);
    } catch { /* asset list is advisory */ }
  }, [loadJobs]);

  useEffect(() => { api.get<Array<{ code: string; name: string }>>("/admin/collections").then(setCollections).catch(() => {}); }, []);

  /* load item on edit */
  useEffect(() => {
    if (isNew) return;
    setLoading(true);
    api.get<ContentDetail>(`/admin/content/${editId}`).then((d) => {
      setForm({
        slug: d.slug, title: d.title, title_sw: d.title_sw ?? "", alternative_title: d.alternative_title ?? "",
        synopsis: d.synopsis ?? "", synopsis_sw: d.synopsis_sw ?? "", category: d.category,
        year: d.year != null ? String(d.year) : "",
        duration_seconds: d.duration_seconds != null ? String(d.duration_seconds) : "",
        language_code: d.language_code, genres: (d.genres ?? []).join(", "),
        content_rating: d.content_rating, access_type: d.access_type,
        collection_code: d.collection_code ?? "",
        is_tbc_original: d.is_tbc_original, is_featured: d.is_featured,
        ppv_price_minor: d.ppv_price_minor != null ? String(d.ppv_price_minor) : "",
        ppv_window_hours: d.ppv_window_hours != null ? String(d.ppv_window_hours) : "72",
      });
      setStatus(d.status);
      setRights(d.rights);
      setPosterId(d.poster_asset_id ?? null);
      setBackdropId(d.backdrop_asset_id ?? null);
      setItemId(d.id);
      loadAssets(d.id);
    }).catch((e) => flash(false, e.message)).finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editId]);

  /* artwork previews (authed fetch → object URL) */
  useEffect(() => {
    let url: string | null = null;
    setPosterPreview(null);
    if (posterId) {
      fetchAuthedObjectUrl(`/media/admin/preview/${posterId}`)
        .then((u) => { url = u; setPosterPreview(u); })
        .catch(() => setPosterPreview(null));
    }
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [posterId]);
  useEffect(() => {
    let url: string | null = null;
    setBackdropPreview(null);
    if (backdropId) {
      fetchAuthedObjectUrl(`/media/admin/preview/${backdropId}`)
        .then((u) => { url = u; setBackdropPreview(u); })
        .catch(() => setBackdropPreview(null));
    }
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [backdropId]);

  const canUpload = hasPerm(me, "asset.upload");

  async function uploadAsset(file: File, kind: "poster" | "backdrop" | "video") {
    if (!itemId) { flash(false, "Save the title first, then add media."); return; }
    const isVideo = kind === "video";
    setUploading(kind);
    try {
      const classFor = isVideo ? videoClass : "artifacts";
      const isMaster = isVideo && videoClass === "masters";
      const formData = new FormData();
      formData.append("file", file);
      formData.append("content_id", String(itemId));
      formData.append("is_master", String(isMaster));
      formData.append("storage_class", classFor);
      const asset = await api.upload<AssetItem>("/media/assets", formData);
      if (kind === "poster" || kind === "backdrop") {
        const patch = kind === "poster" ? { poster_asset_id: asset.id } : { backdrop_asset_id: asset.id };
        await api.patch(`/admin/content/${itemId}`, patch);
        if (kind === "poster") setPosterId(asset.id); else setBackdropId(asset.id);
      }
      await loadAssets(itemId);
      flash(true, `${isVideo ? (videoClass === "masters" ? "Master" : "Web playback copy") : kind === "poster" ? "Poster" : "Backdrop"} uploaded: ${asset.filename}`);
    } catch (e) {
      flash(false, e instanceof Error ? e.message : String(e));
    } finally {
      setUploading(null);
    }
  }

  async function enqueueTranscode(a: AssetItem) {
    try {
      const res = await api.post<{ enqueued: Array<{ id: number; profile: string; status: string }> }>(
        `/media/assets/${a.id}/transcode`, {});
      flash(true, `Enqueued ${res.enqueued.length} transcode job(s): ${res.enqueued.map((j) => j.profile).join(", ")}`);
      await loadAssets(itemId!);
    } catch (e) {
      flash(false, e instanceof Error ? e.message : String(e));
    }
  }

  async function removeAsset(a: AssetItem) {
    if (!itemId) return;
    if (!window.confirm(`Delete asset "${a.filename}"? Masters are protected and cannot be deleted.`)) return;
    try {
      await api.del(`/media/assets/${a.id}`);
      if (a.id === posterId) setPosterId(null);
      if (a.id === backdropId) setBackdropId(null);
      await loadAssets(itemId);
      flash(true, "Asset deleted.");
    } catch (e) {
      flash(false, e instanceof Error ? e.message : String(e));
    }
  }

  function buildPayload() {
    const genres = form.genres.split(",").map((s) => s.trim()).filter(Boolean);
    const payload: Record<string, unknown> = {
      title: form.title.trim(),
      title_sw: form.title_sw.trim(),
      alternative_title: form.alternative_title.trim(),
      synopsis: form.synopsis,
      synopsis_sw: form.synopsis_sw,
      category: form.category,
      year: form.year ? Number(form.year) : null,
      duration_seconds: form.duration_seconds ? Number(form.duration_seconds) : null,
      language_code: form.language_code,
      genres,
      content_rating: form.content_rating,
      access_type: form.access_type,
      is_tbc_original: form.is_tbc_original,
      is_featured: form.is_featured,
      collection_code: form.collection_code.trim(),
      ppv_price_minor: form.access_type === "ppv" && form.ppv_price_minor ? Number(form.ppv_price_minor) : null,
      ppv_window_hours: form.access_type === "ppv" && form.ppv_window_hours ? Number(form.ppv_window_hours) : 72,
    };
    return payload;
  }

  async function save(submitAfter: boolean) {
    if (!form.title.trim()) { flash(false, "Title is required."); return; }
    setSaving(true);
    try {
      const payload = buildPayload();
      if (isNew) {
        const slugOk = /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(form.slug.trim());
        if (!slugOk) { flash(false, "Slug must be lowercase words separated by hyphens, e.g. dar-city-stories."); setSaving(false); return; }
        payload.slug = form.slug.trim();
        const created = await api.post<{ id: number }>("/admin/content", payload);
        flash(true, "Title created as draft. You can now attach artwork and a master file.");
        navigate(`/content/${created.id}/edit`, { replace: true });
        return;
      }
      await api.patch(`/admin/content/${itemId}`, payload);
      if (submitAfter && status === "draft") {
        await api.post(`/admin/content/${itemId}/workflow`, { action: "submit", comment: "Submitted from editor" });
        setStatus("metadata_review");
      }
      flash(true, submitAfter ? "Saved and submitted for review." : "Saved.");
    } catch (e) {
      flash(false, e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  }

  const slugPreview = form.slug || "new-title-slug";

  if (loading) {
    return <p className="muted" style={{ display: "flex", gap: 10, alignItems: "center" }}><Icon name="progress_activity" className="spin" /> Loading title…</p>;
  }

  return (
    <>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16, flexWrap: "wrap", marginBottom: 6 }}>
        <div>
          <Link to="/content" className="muted" style={{ fontSize: 12.5, display: "inline-flex", alignItems: "center", gap: 6, marginBottom: 6 }}>
            <Icon name="arrow_back" size={16} /> Content &amp; Archive
          </Link>
          <h1 className="page-title">
            <Icon name={isNew ? "add_circle" : "edit_square"} />
            {isNew ? "New title" : `Edit — ${form.title || form.slug}`}
          </h1>
          <p className="page-sub" style={{ marginBottom: 0 }}>
            {isNew ? "Create a draft title, then attach poster artwork and the master file." : (
              <>Workflow status: <span className={`badge ${status === "published" ? "badge-green" : status === "restricted" ? "badge-red" : "badge-grey"}`}>{status}</span></>
            )}
          </p>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          {!isNew && status === "draft" && hasPerm(me, "content.edit") && (
            <button className="btn btn-ghost" onClick={() => save(true)} disabled={saving}>
              <Icon name="send" size={18} /> Save &amp; submit
            </button>
          )}
          <button className="btn btn-primary" onClick={() => save(false)} disabled={saving || !hasPerm(me, isNew ? "content.create" : "content.edit")}>
            <Icon name={saving ? "progress_activity" : "save"} size={18} className={saving ? "spin" : ""} /> Save
          </button>
        </div>
      </div>

      <div className="editor-grid" style={{ marginTop: 16 }}>
        {/* ============ form column ============ */}
        <div>
          <section className="editor-section" aria-labelledby="sec-identity">
            <h3 id="sec-identity"><Icon name="badge" size={18} /> Identity</h3>
            {isNew && (
              <div className="field">
                <label htmlFor="slug">Slug <span aria-hidden>*</span></label>
                <input id="slug" className="input" placeholder="dar-city-stories" value={form.slug}
                  onChange={(e) => set("slug", e.target.value)} autoComplete="off" spellCheck={false} />
                <div className="muted" style={{ fontSize: 10.5, marginTop: 5 }}>Public URL: /title/{slugPreview}/ — lowercase words with hyphens.</div>
              </div>
            )}
            <div className="field-row">
              <div className="field"><label htmlFor="title">Title (EN) <span aria-hidden>*</span></label>
                <input id="title" className="input" value={form.title} onChange={(e) => set("title", e.target.value)} /></div>
              <div className="field"><label htmlFor="title_sw">Title (SW)</label>
                <input id="title_sw" className="input" value={form.title_sw} onChange={(e) => set("title_sw", e.target.value)} /></div>
            </div>
            <div className="field"><label htmlFor="alt">Alternative title</label>
              <input id="alt" className="input" value={form.alternative_title} onChange={(e) => set("alternative_title", e.target.value)} /></div>
            <div className="field-row-3">
              <div className="field"><label htmlFor="cat">Category</label>
                <select id="cat" className="input" value={form.category} onChange={(e) => set("category", e.target.value)}>
                  {CATEGORIES.map((c) => <option key={c} value={c}>{c.replace(/_/g, " ")}</option>)}
                </select></div>
              <div className="field"><label htmlFor="year">Year</label>
                <input id="year" className="input" type="number" min={1880} max={2100} placeholder="1964" value={form.year} onChange={(e) => set("year", e.target.value)} /></div>
              <div className="field"><label htmlFor="dur">Duration (sec)</label>
                <input id="dur" className="input" type="number" min={0} placeholder="5400" value={form.duration_seconds} onChange={(e) => set("duration_seconds", e.target.value)} /></div>
            </div>
            <div className="field-row-3">
              <div className="field"><label htmlFor="lang">Language</label>
                <select id="lang" className="input" value={form.language_code} onChange={(e) => set("language_code", e.target.value)}>
                  <option value="sw">Kiswahili</option>
                  <option value="en">English</option>
                  <option value="mixed">Mixed</option>
                </select></div>
              <div className="field"><label htmlFor="rating">Content rating</label>
                <select id="rating" className="input" value={form.content_rating} onChange={(e) => set("content_rating", e.target.value)}>
                  {RATINGS.map((r) => <option key={r} value={r}>{r}</option>)}
                </select></div>
              <div className="field"><label htmlFor="access">Access</label>
                <select id="access" className="input" value={form.access_type} onChange={(e) => set("access_type", e.target.value)}>
                  <option value="free">Free</option>
                  <option value="premium">Premium</option>
                  <option value="ppv">Pay-per-view</option>
                </select></div>
            </div>
            <div className="field"><label htmlFor="genres">Genres <span className="muted" style={{ fontWeight: 400 }}>(comma separated)</span></label>
              <input id="genres" className="input" placeholder="drama, archival, national" value={form.genres} onChange={(e) => set("genres", e.target.value)} autoComplete="off" /></div>
            <div className="field"><label htmlFor="collection">Collection code</label>
              <input id="collection" className="input" list="collections-list" placeholder="e.g. TBC-ARCHIVE" value={form.collection_code} onChange={(e) => set("collection_code", e.target.value)} autoComplete="off" />
              <datalist id="collections-list">
                {collections.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
              </datalist></div>
            {form.access_type === "ppv" && (
              <div className="field-row">
                <div className="field"><label htmlFor="ppvprice">PPV price (minor units, e.g. senti/TZS)</label>
                  <input id="ppvprice" className="input" type="number" min={0} value={form.ppv_price_minor} onChange={(e) => set("ppv_price_minor", e.target.value)} /></div>
                <div className="field"><label htmlFor="ppvwin">PPV window (hours)</label>
                  <input id="ppvwin" className="input" type="number" min={1} max={8760} value={form.ppv_window_hours} onChange={(e) => set("ppv_window_hours", e.target.value)} /></div>
              </div>
            )}
            <label className="switch" style={{ marginBottom: 8 }}>
              <input type="checkbox" checked={form.is_tbc_original} onChange={(e) => set("is_tbc_original", e.target.checked)} />
              <span><Icon name="auto_awesome" size={16} /> TBC Original</span>
            </label>
            <label className="switch">
              <input type="checkbox" checked={form.is_featured} onChange={(e) => set("is_featured", e.target.checked)} />
              <span><Icon name="featured_play_list" size={16} /> Feature on home rails</span>
            </label>
          </section>

          <section className="editor-section" aria-labelledby="sec-story">
            <h3 id="sec-story"><Icon name="notes" size={18} /> Story &amp; description</h3>
            <div className="field"><label htmlFor="syn">Synopsis (EN)</label>
              <textarea id="syn" className="input" rows={4} value={form.synopsis} onChange={(e) => set("synopsis", e.target.value)} /></div>
            <div className="field" style={{ marginBottom: 0 }}><label htmlFor="synsw">Synopsis (SW)</label>
              <textarea id="synsw" className="input" rows={4} value={form.synopsis_sw} onChange={(e) => set("synopsis_sw", e.target.value)} /></div>
          </section>

          {rights && (
            <section className="editor-section" aria-labelledby="sec-rights">
              <h3 id="sec-rights"><Icon name="gavel" size={18} /> Rights status</h3>
              <p className="muted" style={{ margin: 0, fontSize: 12.5, display: "flex", gap: 8, alignItems: "center" }}>
                <Icon name={rights.publicly_permitted ? "verified" : "block"} size={18} />
                {rights.status}{rights.publicly_permitted === false ? " — NOT cleared for public use" : ""}. Publication is blocked until a rights officer clears this title.
              </p>
            </section>
          )}
        </div>

        {/* ============ artwork & media rail ============ */}
        <div>
          <section className="editor-section" aria-labelledby="sec-art">
            <h3 id="sec-art"><Icon name="image" size={18} /> Cover artwork</h3>

            <div className="field">
              <label>Poster · 2:3 (portrait)</label>
              {posterId ? (
                <div>
                  <div className="artwork-preview poster">
                    {posterPreview ? <img src={posterPreview} alt="Poster preview" /> : (
                      <div style={{ display: "grid", placeItems: "center", height: "100%" }}>
                        <Icon name="progress_activity" className="spin" />
                      </div>
                    )}
                  </div>
                  <div className="artwork-actions">
                    {canUpload && <label className="btn btn-ghost btn-sm" style={{ cursor: "pointer" }}>
                      <Icon name="swap_horiz" size={17} /> Replace
                      <input type="file" accept=".jpg,.jpeg,.png,.webp,.tiff,image/*" style={{ display: "none" }}
                        onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadAsset(f, "poster"); e.target.value = ""; }} />
                    </label>}
                  </div>
                </div>
              ) : (
                <Dropzone icon="add_photo_alternate" title="Poster image" hint="JPG, PNG, WebP or TIFF · 2:3 recommended"
                  accept=".jpg,.jpeg,.png,.webp,.tiff,image/*" disabled={!itemId || !canUpload}
                  busy={uploading === "poster"} onFile={(f) => uploadAsset(f, "poster")} />
              )}
            </div>

            <div className="field" style={{ marginBottom: 0 }}>
              <label>Backdrop · 16:9 (hero)</label>
              {backdropId ? (
                <div>
                  <div className="artwork-preview backdrop">
                    {backdropPreview ? <img src={backdropPreview} alt="Backdrop preview" /> : (
                      <div style={{ display: "grid", placeItems: "center", height: "100%" }}>
                        <Icon name="progress_activity" className="spin" />
                      </div>
                    )}
                  </div>
                  <div className="artwork-actions">
                    {canUpload && <label className="btn btn-ghost btn-sm" style={{ cursor: "pointer" }}>
                      <Icon name="swap_horiz" size={17} /> Replace
                      <input type="file" accept=".jpg,.jpeg,.png,.webp,.tiff,image/*" style={{ display: "none" }}
                        onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadAsset(f, "backdrop"); e.target.value = ""; }} />
                    </label>}
                  </div>
                </div>
              ) : (
                <Dropzone icon="panorama" title="Backdrop image" hint="JPG, PNG, WebP or TIFF · 16:9 recommended"
                  accept=".jpg,.jpeg,.png,.webp,.tiff,image/*" disabled={!itemId || !canUpload}
                  busy={uploading === "backdrop"} onFile={(f) => uploadAsset(f, "backdrop")} />
              )}
            </div>
          </section>

          <section className="editor-section" aria-labelledby="sec-master">
            <h3 id="sec-master"><Icon name="video_file" size={18} /> Video files</h3>

            <div className="field" style={{ marginBottom: 10 }}>
              <label htmlFor="videoclass">Upload as</label>
              <select id="videoclass" className="input" value={videoClass} onChange={(e) => setVideoClass(e.target.value as "masters" | "derivatives")}>
                <option value="masters">Master — immutable archive (preservation storage)</option>
                <option value="derivatives">Web playback copy — H.264 MP4 (derivatives storage)</option>
              </select>
              <div className="muted" style={{ fontSize: 11, marginTop: 6, lineHeight: 1.5 }}>
                {videoClass === "masters"
                  ? "Archive master. Never served to viewers. Use Transcode to generate playable HLS once FFmpeg is available on the media worker."
                  : "A separate, browser-playable copy (derivatives storage). Viewers can watch it once the title is published and rights are cleared — useful until transcode runs. Not a replacement for the archive master."}
              </div>
            </div>
            <Dropzone icon="upload_file" title={videoClass === "masters" ? "Upload master video" : "Upload web playback copy"}
              hint="MP4, MOV, MKV, MXF, TS, AVI, WebM"
              accept=".mp4,.mov,.mkv,.ts,.m2ts,.mxf,.avi,.webm,video/*" disabled={!itemId || !canUpload}
              busy={uploading === "video"} onFile={(f) => uploadAsset(f, "video")} />

            <div className="asset-list" style={{ marginTop: 12 }}>
              {assets.length === 0 && <p className="muted" style={{ fontSize: 12, margin: "6px 2px" }}>No assets linked to this title yet.</p>}
              {assets.map((a) => (
                <div key={a.id}>
                  <div className="asset-item">
                    <div className="asset-kind"><Icon name={KINDS[a.kind] ?? "draft"} size={20} /></div>
                    <div className="asset-meta">
                      <div className="asset-name" title={a.filename}>{a.filename}</div>
                      <div className="asset-sub">
                        {a.kind} · {a.storage_class}{a.is_master ? " · master" : ""} · {fmtBytes(a.size_bytes)}
                        {a.width && a.height ? ` · ${a.width}×${a.height}` : ""}
                        {a.kind === "video" && a.storage_class === "derivatives" && <span className="badge badge-green" style={{ marginLeft: 6 }}>watchable</span>}
                        {a.kind === "video" && a.storage_class === "masters" && <span className="badge badge-grey" style={{ marginLeft: 6 }}>archive</span>}
                      </div>
                    </div>
                    {a.kind === "video" && hasPerm(me, "asset.process") && (
                      <button className="btn btn-ghost btn-icon btn-sm" title="Enqueue HLS transcode" aria-label={`Transcode ${a.filename} to HLS`} onClick={() => enqueueTranscode(a)}>
                        <Icon name="settings_input_component" size={18} />
                      </button>
                    )}
                    {hasPerm(me, "asset.delete") && (
                      <button className="btn btn-ghost btn-icon btn-sm" title="Delete asset" aria-label={`Delete ${a.filename}`} onClick={() => removeAsset(a)}>
                        <Icon name="delete" size={18} />
                      </button>
                    )}
                  </div>
                  {(jobs[a.id] ?? []).length > 0 && (
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap", padding: "6px 8px 2px" }}>
                      {(jobs[a.id] ?? []).slice(0, 4).map((j) => (
                        <span key={j.id} className={`badge ${j.status === "succeeded" ? "badge-green" : j.status === "failed" || j.status === "blocked" ? "badge-red" : "badge-blue"}`}
                          title={j.error ?? ""}>{j.profile}: {j.status}</span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
            <p className="audit-note"><Icon name="info" size={16} /> Masters are immutable once ingested. Viewers never stream the master — they get HLS renditions produced by transcode jobs (needs FFmpeg on the media worker) or a web playback copy you upload here.</p>
          </section>
        </div>
      </div>

      {msg && <div className={`snackbar`} role="status">{msg.text}</div>}
    </>
  );
}
