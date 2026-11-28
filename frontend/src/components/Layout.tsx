import React, { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  Activity, BarChart3, BookOpen, BrainCircuit, Building2, CalendarClock, ChevronDown, ClipboardList, DoorClosed, FileDown,
  FileOutput, FileUp, GraduationCap, Languages, Layers, LayoutDashboard, ListChecks, LogOut, Moon, MoonStar, Network,
  Projector, Settings, ShieldAlert, ShieldCheck, Sun, UserCog, Users, UsersRound,
} from "lucide-react";
import { useApp, useTheme } from "../context";
import { LANGS } from "../i18n";
import { Logo } from "./Logo";
import { cx } from "./ui";

export const NAV_GROUPS: { id: string; items: { id: string; icon: any; admin?: boolean }[] }[] = [
  { id: "overview", items: [{ id: "dashboard", icon: LayoutDashboard }] },
  { id: "academic", items: [{ id: "structure", icon: Network }, { id: "programs", icon: GraduationCap }, { id: "sections", icon: Layers },
    { id: "students", icon: UsersRound }, { id: "teachers", icon: Users }, { id: "modules", icon: BookOpen }] },
  { id: "resources", items: [{ id: "rooms", icon: Building2 }, { id: "equipment", icon: Projector }, { id: "offices", icon: DoorClosed }] },
  { id: "ai", items: [{ id: "generator", icon: BrainCircuit }, { id: "results", icon: BarChart3 }, { id: "conflicts", icon: ListChecks },
    { id: "utilization", icon: Activity }] },
  { id: "planning", items: [{ id: "exams", icon: ClipboardList }, { id: "replacements", icon: CalendarClock }, { id: "ramadan", icon: MoonStar }] },
  { id: "documents", items: [{ id: "imports", icon: FileUp }, { id: "reports", icon: FileOutput }, { id: "exports", icon: FileDown }] },
  { id: "system", items: [{ id: "settings", icon: Settings }, { id: "security", icon: ShieldCheck }, { id: "users", icon: UserCog, admin: true }] },
];

export function LanguageSwitcher({ compact = false }: { compact?: boolean }) {
  const { i18n, t } = useTranslation();
  return (
    <div className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white p-1 dark:border-white/10 dark:bg-white/5"
      role="group" aria-label={t("common.language")}>
      {!compact && <Languages className="mx-1 h-4 w-4 text-slate-400" />}
      {LANGS.map((l) => (
        <button key={l.code} onClick={() => i18n.changeLanguage(l.code)} title={l.label}
          className={cx("rounded-lg px-2.5 py-1 text-xs font-bold transition",
            i18n.language === l.code ? "bg-navy-800 text-white shadow-sm" : "text-slate-500 hover:bg-slate-100 dark:hover:bg-white/10")}>
          {l.short}<span className="ms-1 hidden font-medium xl:inline">{l.label}</span>
        </button>
      ))}
    </div>
  );
}

export default function Layout({ route, go, children }: { route: string; go: (r: string) => void; children: React.ReactNode }) {
  const { t } = useTranslation();
  const { user, logout, integrity, settings, can } = useApp();
  const [theme, setTheme] = useTheme();
  const [menu, setMenu] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);
  const groups = NAV_GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => !i.admin || can("admin")) }));
  const current = groups.flatMap((g) => g.items).find((i) => i.id === route);
  return (
    <div className="flex min-h-screen">
      <aside className="no-print sticky top-0 hidden h-screen w-[260px] shrink-0 flex-col border-e border-white/5 bg-navy-900 text-slate-300 lg:flex">
        <div className="px-5 pb-4 pt-5"><Logo light /></div>
        <nav className="flex-1 overflow-y-auto px-3 pb-4 scrollbar-thin">
          {groups.map((g) => (
            <div key={g.id} className="mb-3">
              <p className="px-3 pb-1.5 pt-2 text-[10px] font-semibold uppercase tracking-[.14em] text-slate-500">{t(`navGroup.${g.id}`)}</p>
              {g.items.map((n) => {
                const Icon = n.icon;
                const active = route === n.id;
                return (
                  <button key={n.id} onClick={() => go(n.id)}
                    className={cx("group relative flex w-full items-center gap-3 rounded-lg px-3 py-[7px] text-start text-[13px] font-medium transition",
                      active ? "bg-white/[.08] text-white" : "hover:bg-white/[.04] hover:text-white")}>
                    {active && <span className="absolute inset-y-1.5 start-0 w-[3px] rounded-full bg-teal-400" />}
                    <Icon className={cx("h-4 w-4 shrink-0", active ? "text-teal-300" : "text-slate-500 group-hover:text-slate-300")} />
                    <span className="flex-1 truncate">{t(`nav.${n.id}`)}</span>
                    {n.id === "generator" && <span className="rounded bg-teal-400/10 px-1.5 py-0.5 text-[9px] font-bold text-teal-300">{t("brand.ai")}</span>}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="no-print sticky top-0 z-30 flex items-center gap-3 border-b border-slate-200/70 bg-white/85 px-6 py-2.5 backdrop-blur dark:border-white/5 dark:bg-navy-950/85">
          <select className="input w-auto lg:hidden" value={route} onChange={(e) => go(e.target.value)} aria-label={t("common.navigation")}>
            {groups.flatMap((g) => g.items).map((n) => <option key={n.id} value={n.id}>{t(`nav.${n.id}`)}</option>)}
          </select>
          <div className="hidden min-w-0 lg:block">
            <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">{settings?.institution?.department} · {settings?.institution?.academic_year} · {t(settings?.institution?.current_period === "even" ? "common.evenSemesters" : "common.oddSemesters")}</p>
            <p className="truncate text-sm font-semibold text-slate-800 dark:text-slate-100">{current ? t(`nav.${current.id}`) : ""}</p>
          </div>
          <div className="flex-1" />
          <LanguageSwitcher />
          <button onClick={() => go("security")} title={t("security.integrity")}
            className={cx("chip cursor-pointer py-1.5", integrity === "ok" ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300" : "bg-rose-50 text-rose-700 animate-pulseglow")}>
            {integrity === "ok" ? <ShieldCheck className="h-3.5 w-3.5" /> : <ShieldAlert className="h-3.5 w-3.5" />}
            <span className="hidden md:inline">{integrity === "ok" ? t("security.verified") : integrity === "unclean" ? t("security.unclean") : t("security.alert")}</span>
          </button>
          <button className="btn-ghost p-2" onClick={() => setTheme(theme === "dark" ? "light" : "dark")} title={t("common.theme")} aria-label={t("common.theme")}>
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
          <div className="relative" ref={menuRef}>
            <button className="flex items-center gap-2 rounded-xl px-2 py-1.5 hover:bg-slate-100 dark:hover:bg-white/5" onClick={() => setMenu(!menu)}>
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-navy-800 text-xs font-bold text-white">{(user?.full_name || user?.username || "?").slice(0, 1).toUpperCase()}</span>
              <span className="hidden text-start md:block"><span className="block text-xs font-semibold">{user?.full_name || user?.username}</span>
                <span className="block text-[10px] text-slate-500">{t(`roles.${user?.role}`)}</span></span>
              <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
            </button>
            {menu && (
              <div className="card absolute end-0 top-12 z-40 w-52 p-1.5 shadow-lift animate-fadein">
                <button className="btn-ghost w-full justify-start" onClick={() => { setMenu(false); go("security"); }}><ShieldCheck className="h-4 w-4" />{t("nav.security")}</button>
                <button className="btn-ghost w-full justify-start text-rose-600" onClick={logout}><LogOut className="h-4 w-4" />{t("auth.logout")}</button>
              </div>
            )}
          </div>
        </header>
        {integrity !== "ok" && (
          <div className="no-print border-b border-rose-200 bg-rose-50 px-6 py-2 text-sm text-rose-700 dark:border-rose-500/20 dark:bg-rose-500/10 dark:text-rose-300">
            {t("security.banner")}
          </div>
        )}
        <main className="mx-auto w-full max-w-[1500px] flex-1 p-6 print-full">{children}</main>
      </div>
    </div>
  );
}
