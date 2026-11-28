// Thin, typed fetch wrapper for the local UniPlan AI API (127.0.0.1 only).
let token: string | null = null;
try { token = sessionStorage.getItem("uniplan_token"); } catch { token = null; }

export function setToken(t: string | null) {
  token = t;
  try { t ? sessionStorage.setItem("uniplan_token", t) : sessionStorage.removeItem("uniplan_token"); } catch { /* ignore */ }
}
export const getToken = () => token;

export class ApiError extends Error {
  status: number; detail: any;
  constructor(status: number, detail: any) {
    super(typeof detail === "string" ? detail : detail?.message || detail?.detail || `HTTP ${status}`);
    this.status = status; this.detail = detail;
  }
}

let onUnauthorized: () => void = () => {};
export const setUnauthorizedHandler = (f: () => void) => { onUnauthorized = f; };

async function request<T>(method: string, path: string, body?: any, isForm = false): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  const r = await fetch(path, { method, headers, body: isForm ? body : body !== undefined ? JSON.stringify(body) : undefined });
  if (r.status === 401 && !path.endsWith("/auth/login")) onUnauthorized();
  const ct = r.headers.get("content-type") || "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) {
    let detail = (data as any)?.detail ?? data;
    if ((data as any)?.errors) detail = { message: "Invalid input: " + (data as any).errors.map((e: any) => `${e.field} – ${e.message}`).join("; ") };
    throw new ApiError(r.status, detail);
  }
  return data as T;
}

export const api = {
  get: <T = any>(p: string) => request<T>("GET", p),
  post: <T = any>(p: string, b?: any) => request<T>("POST", p, b ?? {}),
  put: <T = any>(p: string, b?: any) => request<T>("PUT", p, b),
  patch: <T = any>(p: string, b?: any) => request<T>("PATCH", p, b),
  del: <T = any>(p: string) => request<T>("DELETE", p),
  upload: <T = any>(p: string, form: FormData) => request<T>("POST", p, form, true),
};

export async function download(path: string): Promise<{ name: string; sha: string }> {
  const r = await fetch(path, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!r.ok) {
    let msg = `HTTP ${r.status}`;
    try { msg = (await r.json()).detail; } catch { /* ignore */ }
    throw new ApiError(r.status, msg);
  }
  const blob = await r.blob();
  const cd = r.headers.get("content-disposition") || "";
  const name = /filename="([^"]+)"/.exec(cd)?.[1] || "export";
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
  return { name, sha: r.headers.get("x-content-sha256") || "" };
}

export async function printPdf(path: string) {
  const r = await fetch(path, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!r.ok) throw new ApiError(r.status, "Print failed");
  const url = URL.createObjectURL(await r.blob());
  const frame = document.createElement("iframe");
  frame.style.position = "fixed"; frame.style.right = "0"; frame.style.bottom = "0";
  frame.style.width = "0"; frame.style.height = "0"; frame.style.border = "0";
  frame.src = url;
  document.body.appendChild(frame);
  frame.onload = () => {
    try { frame.contentWindow?.focus(); frame.contentWindow?.print(); }
    catch { window.open(url, "_blank"); }
    setTimeout(() => { frame.remove(); URL.revokeObjectURL(url); }, 60000);
  };
}

export const DAY_LABEL: Record<string, string> = { SAT: "Saturday", SUN: "Sunday", MON: "Monday", TUE: "Tuesday", WED: "Wednesday", THU: "Thursday", FRI: "Friday" };
export const DAY_SHORT: Record<string, string> = { SAT: "Sat", SUN: "Sun", MON: "Mon", TUE: "Tue", WED: "Wed", THU: "Thu", FRI: "Fri" };
export const TYPE_COLOR: Record<string, string> = { COURSE: "#4f46e5", TD: "#0d9488", TP: "#d97706", ONLINE: "#7c3aed" };
export const ROOM_TYPE_LABEL: Record<string, string> = { LECTURE_HALL: "Lecture hall", TD_ROOM: "TD classroom", TP_ROOM: "TP classroom", LAB: "Laboratory", TEACHER_OFFICE: "Teacher office", ADMIN_OFFICE: "Admin office" };
