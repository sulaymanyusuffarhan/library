/** Staff portal API client. Relative URLs only; dev server proxies /api. */

const API = "/api/v1";

let accessToken: string | null = localStorage.getItem("tbcmax_admin_access");
let refreshToken: string | null = localStorage.getItem("tbcmax_admin_refresh");

export interface Me {
  id: number;
  email: string;
  full_name: string;
  is_staff: boolean;
  roles: string[];
  permissions: string[];
}

export function setTokens(access: string | null, refresh: string | null) {
  accessToken = access;
  refreshToken = refresh;
  if (access) localStorage.setItem("tbcmax_admin_access", access);
  else localStorage.removeItem("tbcmax_admin_access");
  if (refresh) localStorage.setItem("tbcmax_admin_refresh", refresh);
  else localStorage.removeItem("tbcmax_admin_refresh");
}

export function getTokens() {
  return { access: accessToken, refresh: refreshToken };
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function tryRefresh(): Promise<boolean> {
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
    if (await tryRefresh()) return request<T>(path, options, false);
  }
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.error?.message) message = body.error.message;
    } catch { /* ignore */ }
    throw new ApiError(res.status, message);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

async function upload<T>(path: string, form: FormData, retry = true): Promise<T> {
  const headers: Record<string, string> = {};
  if (accessToken) headers["Authorization"] = `Bearer ${accessToken}`;
  // NOTE: no Content-Type header — the browser sets the multipart boundary.
  const res = await fetch(`${API}${path}`, { method: "POST", headers, body: form });
  if (res.status === 401 && retry && refreshToken) {
    if (await tryRefresh()) return upload<T>(path, form, false);
  }
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.error?.message) message = body.error.message;
      else if (typeof body?.detail === "string") message = body.detail;
    } catch { /* ignore */ }
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

/** Fetch an authed binary resource (staff artwork preview) as an object URL. */
export async function fetchAuthedObjectUrl(path: string): Promise<string> {
  const res = await fetch(`${API}${path}`, { headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {} });
  if (!res.ok) throw new ApiError(res.status, `HTTP ${res.status}`);
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) }),
  patch: <T>(path: string, body: unknown) => request<T>(path, { method: "PATCH", body: JSON.stringify(body) }),
  put: <T>(path: string, body: unknown) => request<T>(path, { method: "PUT", body: JSON.stringify(body) }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
  upload,
};

export function hasPerm(me: Me | null, codename: string): boolean {
  return !!me && (me.permissions?.includes(codename) ?? false);
}
