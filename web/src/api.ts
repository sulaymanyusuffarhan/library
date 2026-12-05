/** API client — relative URLs only (dev server proxies /api to the backend). */

const API = "/api/v1";

export interface ApiUser {
  id: number;
  email: string;
  full_name: string;
  is_staff: boolean;
  roles: string[];
  permissions?: string[];
}

let accessToken: string | null = localStorage.getItem("tbcmax_access");
let refreshToken: string | null = localStorage.getItem("tbcmax_refresh");

export function setTokens(access: string | null, refresh: string | null) {
  accessToken = access;
  refreshToken = refresh;
  if (access) localStorage.setItem("tbcmax_access", access);
  else localStorage.removeItem("tbcmax_access");
  if (refresh) localStorage.setItem("tbcmax_refresh", refresh);
  else localStorage.removeItem("tbcmax_refresh");
}

export function isAuthenticated(): boolean {
  return !!accessToken;
}

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function refreshSession(): Promise<boolean> {
  if (!refreshToken) return false;
  try {
    const res = await fetch(`${API}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) return false;
    const data = await res.json();
    setTokens(data.access_token, data.refresh_token);
    return true;
  } catch {
    return false;
  }
}

async function request<T>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((options.headers as Record<string, string>) || {}),
  };
  if (accessToken) headers["Authorization"] = `Bearer ${accessToken}`;
  const res = await fetch(`${API}${path}`, { ...options, headers });

  if (res.status === 401 && retry && refreshToken) {
    const ok = await refreshSession();
    if (ok) return request<T>(path, options, false);
    setTokens(null, null);
  }
  if (!res.ok) {
    let code = "error";
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.error) {
        code = body.error.code || code;
        message = body.error.message || message;
        if (body.error.details) message += ` (${JSON.stringify(body.error.details).slice(0, 200)})`;
      }
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, code, message);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) }),
  patch: <T>(path: string, body: unknown) =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(body) }),
  put: <T>(path: string, body: unknown) =>
    request<T>(path, { method: "PUT", body: JSON.stringify(body) }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};

// ---------- domain helpers ----------

export interface ContentBrief {
  id: number;
  slug: string;
  title: string;
  title_sw?: string | null;
  category: string;
  year?: number | null;
  duration_seconds?: number | null;
  language_code: string;
  genres: string[];
  content_rating: string;
  access_type: "free" | "premium" | "ppv";
  is_tbc_original: boolean;
  poster_url?: string | null;
  backdrop_url?: string | null;
  access?: { can_play: boolean; reason: string; detail: string };
  is_favourited?: boolean;
}

export interface ShelfPayload {
  key: string;
  items: ContentBrief[];
}

export interface Channel {
  id: number;
  name: string;
  slug: string;
  kind: "tv" | "radio";
  logo_url?: string | null;
  description?: string;
  stream_status: "offline" | "online" | "error";
  hls_url?: string | null;
  audio_bitrates: number[];
  now_playing?: { title: string; description: string; start_at: string; end_at: string } | null;
}
