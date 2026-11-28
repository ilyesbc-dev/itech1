import React, { createContext, useContext, useEffect, useState } from "react";
import { api, setToken, setUnauthorizedHandler } from "./api";

export interface User { id: number; username: string; full_name: string; role: "admin" | "planner" | "viewer" }
interface AppCtx {
  user: User | null; meta: any; settings: any; version: number; integrity: string;
  login: (u: string, p: string) => Promise<void>; logout: () => void; refreshSettings: () => void;
  can: (role: "planner" | "admin") => boolean;
}
const Ctx = createContext<AppCtx>(null as any);
export const useApp = () => useContext(Ctx);
const RANK = { viewer: 0, planner: 1, admin: 2 };

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [meta, setMeta] = useState<any>(null);
  const [settings, setSettings] = useState<any>(null);
  const [version, setVersion] = useState(0);
  const [integrity, setIntegrity] = useState("ok");
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    setUnauthorizedHandler(() => { setToken(null); setUser(null); });
    api.get<User>("/api/auth/me").then(setUser).catch(() => setUser(null)).finally(() => setChecked(true));
  }, []);
  useEffect(() => {
    if (!user) return;
    api.get("/api/meta").then(setMeta);
    api.get("/api/settings").then(setSettings);
  }, [user]);
  // live updates: the server pushes a counter after every committed DB change
  useEffect(() => {
    if (!user) return;
    let es: EventSource | null = null;
    try {
      es = new EventSource("/api/events");
      es.addEventListener("db", (e: MessageEvent) => setVersion(Number(e.data)));
    } catch { /* ignore */ }
    const t = setInterval(() => api.get("/api/health").then((h) => setIntegrity(h.integrity)).catch(() => {}), 10000);
    api.get("/api/health").then((h) => setIntegrity(h.integrity)).catch(() => {});
    return () => { es?.close(); clearInterval(t); };
  }, [user]);

  const value: AppCtx = {
    user, meta, settings, version, integrity,
    login: async (u, p) => { const r = await api.post("/api/auth/login", { username: u, password: p }); setToken(r.token); setUser(r.user); },
    logout: () => { api.post("/api/auth/logout").catch(() => {}); setToken(null); setUser(null); },
    refreshSettings: () => api.get("/api/settings").then(setSettings),
    can: (role) => !!user && RANK[user.role] >= RANK[role],
  };
  if (!checked) return null;
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useTheme(): [string, (t: string) => void] {
  const [theme, setTheme] = useState<string>(() => { try { return localStorage.getItem("uniplan_theme") || "light"; } catch { return "light"; } });
  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    try { localStorage.setItem("uniplan_theme", theme); } catch { /* ignore */ }
  }, [theme]);
  return [theme, setTheme];
}

export function useHashRoute(): [string, (r: string) => void] {
  const get = () => (window.location.hash.replace(/^#\/?/, "") || "dashboard").split("?")[0];
  const [route, setRoute] = useState(get());
  useEffect(() => { const h = () => setRoute(get()); window.addEventListener("hashchange", h); return () => window.removeEventListener("hashchange", h); }, []);
  return [route, (r) => { window.location.hash = `/${r}`; }];
}
