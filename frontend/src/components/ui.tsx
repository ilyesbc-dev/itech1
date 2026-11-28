import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, Info, Loader2, Search, X, XCircle } from "lucide-react";
import i18n from "../i18n";
import { useTranslation } from "react-i18next";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

export function Card({ className, children, title, subtitle, actions, icon }: {
  className?: string; children?: React.ReactNode; title?: React.ReactNode; subtitle?: React.ReactNode;
  actions?: React.ReactNode; icon?: React.ReactNode;
}) {
  return (
    <section className={cx("card animate-fadein", className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4 dark:border-white/5">
          <div className="flex items-start gap-3">
            {icon && <div className="mt-0.5 rounded-lg bg-brand-50 p-2 text-brand-600 dark:bg-brand-500/10 dark:text-brand-300">{icon}</div>}
            <div>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white">{title}</h3>
              {subtitle && <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{subtitle}</p>}
            </div>
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function PageHeader({ title, subtitle, actions, icon }: { title: string; subtitle?: string; actions?: React.ReactNode; icon?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="flex items-center gap-3">
        {icon && <div className="rounded-2xl bg-gradient-to-br from-brand-600 to-teal-600 p-2.5 text-white shadow-lift">{icon}</div>}
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="no-print flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

const TONES: Record<string, string> = {
  slate: "bg-slate-100 text-slate-700 dark:bg-white/10 dark:text-slate-300",
  green: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-600/10 dark:bg-emerald-500/10 dark:text-emerald-300",
  red: "bg-rose-50 text-rose-700 ring-1 ring-rose-600/10 dark:bg-rose-500/10 dark:text-rose-300",
  amber: "bg-amber-50 text-amber-700 ring-1 ring-amber-600/10 dark:bg-amber-500/10 dark:text-amber-300",
  indigo: "bg-brand-50 text-brand-700 ring-1 ring-brand-600/10 dark:bg-brand-500/10 dark:text-brand-300",
  teal: "bg-teal-50 text-teal-700 ring-1 ring-teal-600/10 dark:bg-teal-500/10 dark:text-teal-300",
  violet: "bg-violet-50 text-violet-700 ring-1 ring-violet-600/10 dark:bg-violet-500/10 dark:text-violet-300",
};
export function Badge({ tone = "slate", children, className }: { tone?: string; children: React.ReactNode; className?: string }) {
  return <span className={cx("chip", TONES[tone] || TONES.slate, className)}>{children}</span>;
}

export function statusTone(s?: string) {
  if (!s) return "slate";
  if (["OPTIMAL", "FEASIBLE", "ok", "done", "confirmed", "PASS"].includes(s)) return "green";
  if (["PARTIAL", "warning", "unclean", "running"].includes(s)) return "amber";
  if (["INFEASIBLE", "NO_SOLUTION", "error", "tampered", "FAIL", "cancelled"].includes(s)) return "red";
  return "indigo";
}

export function Stat({ label, value, hint, icon, tone = "indigo", trend }: {
  label: string; value: React.ReactNode; hint?: React.ReactNode; icon?: React.ReactNode; tone?: string; trend?: React.ReactNode;
}) {
  const ring: Record<string, string> = {
    indigo: "from-brand-500/15 to-brand-500/0 text-brand-600 dark:text-brand-300",
    teal: "from-teal-500/15 to-teal-500/0 text-teal-600 dark:text-teal-300",
    amber: "from-amber-500/15 to-amber-500/0 text-amber-600 dark:text-amber-300",
    red: "from-rose-500/15 to-rose-500/0 text-rose-600 dark:text-rose-300",
    green: "from-emerald-500/15 to-emerald-500/0 text-emerald-600 dark:text-emerald-300",
    violet: "from-violet-500/15 to-violet-500/0 text-violet-600 dark:text-violet-300",
  };
  return (
    <div className="card relative overflow-hidden p-4 animate-fadein">
      <div className={cx("pointer-events-none absolute -end-6 -top-6 h-24 w-24 rounded-full bg-gradient-to-br", ring[tone])} />
      <div className="flex items-start justify-between">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">{label}</p>
          <p className="mt-1.5 text-2xl font-bold tabular-nums text-slate-900 dark:text-white">{value}</p>
          {hint && <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{hint}</p>}
        </div>
        {icon && <div className={cx("rounded-xl bg-gradient-to-br p-2", ring[tone])}>{icon}</div>}
      </div>
      {trend && <div className="mt-2">{trend}</div>}
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cx("h-4 w-4 animate-spin", className)} />;
}

export function Loading({ label }: { label?: string }) {
  return <div className="flex items-center gap-2 p-8 text-sm text-slate-500"><Spinner /> {label || i18n.t("common.loading")}</div>;
}

export function Empty({ title, children, icon }: { title: string; children?: React.ReactNode; icon?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-slate-200 p-10 text-center dark:border-white/10">
      {icon && <div className="text-slate-300 dark:text-slate-600">{icon}</div>}
      <p className="font-semibold text-slate-700 dark:text-slate-200">{title}</p>
      {children && <div className="max-w-md text-sm text-slate-500">{children}</div>}
    </div>
  );
}

export function Modal({ open, onClose, title, children, footer, wide }: {
  open: boolean; onClose: () => void; title: React.ReactNode; children: React.ReactNode; footer?: React.ReactNode; wide?: boolean | "xl";
}) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    if (open) window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="no-print fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-navy-950/50 p-4 backdrop-blur-sm" onMouseDown={onClose}>
      <div onMouseDown={(e) => e.stopPropagation()}
        className={cx("card my-8 w-full animate-fadein", wide === "xl" ? "max-w-6xl" : wide ? "max-w-3xl" : "max-w-lg")}>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5 dark:border-white/5">
          <h3 className="font-semibold text-slate-900 dark:text-white">{title}</h3>
          <button className="btn-ghost p-1.5" onClick={onClose} aria-label={i18n.t("common.close")}><X className="h-4 w-4" /></button>
        </div>
        <div className="max-h-[70vh] overflow-y-auto p-5 scrollbar-thin">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-slate-100 px-5 py-3 dark:border-white/5">{footer}</div>}
      </div>
    </div>
  );
}

export function Field({ label, children, hint, className }: { label: string; children: React.ReactNode; hint?: string; className?: string }) {
  return (
    <label className={cx("block", className)}>
      <span className="label">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-400">{hint}</span>}
    </label>
  );
}

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: { value: T; label: React.ReactNode }[] }) {
  return (
    <div className="no-print inline-flex rounded-xl border border-slate-200 bg-slate-100/70 p-1 dark:border-white/10 dark:bg-white/5">
      {items.map((i) => (
        <button key={i.value} onClick={() => onChange(i.value)}
          className={cx("rounded-lg px-3 py-1.5 text-xs font-semibold transition",
            value === i.value ? "bg-white text-slate-900 shadow-sm dark:bg-navy-800 dark:text-white" : "text-slate-500 hover:text-slate-800 dark:text-slate-400")}>
          {i.label}
        </button>
      ))}
    </div>
  );
}

export interface Column<T> { key: string; label: string; render?: (row: T) => React.ReactNode; sort?: (row: T) => any; className?: string }

export function DataTable<T extends { id?: any }>({ rows, columns, searchKeys, onRowClick, pageSize = 25, toolbar, empty }: {
  rows: T[]; columns: Column<T>[]; searchKeys?: (row: T) => string; onRowClick?: (row: T) => void; pageSize?: number;
  toolbar?: React.ReactNode; empty?: string;
}) {
  const { t } = useTranslation();
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const [page, setPage] = useState(0);
  const filtered = useMemo(() => {
    let r = rows;
    if (q && searchKeys) { const lq = q.toLowerCase(); r = r.filter((x) => searchKeys(x).toLowerCase().includes(lq)); }
    if (sort) {
      const col = columns.find((c) => c.key === sort.key);
      const get = col?.sort || ((x: any) => x[sort.key]);
      r = [...r].sort((a, b) => { const va = get(a), vb = get(b); return (va > vb ? 1 : va < vb ? -1 : 0) * sort.dir; });
    }
    return r;
  }, [rows, q, sort, columns, searchKeys]);
  useEffect(() => setPage(0), [q, rows.length]);
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const shown = filtered.slice(page * pageSize, (page + 1) * pageSize);
  return (
    <div>
      <div className="no-print mb-3 flex flex-wrap items-center gap-2">
        {searchKeys && (
          <div className="relative w-full max-w-xs">
            <Search className="pointer-events-none absolute start-3 top-2.5 h-4 w-4 text-slate-400" />
            <input className="input ps-9" placeholder={t("common.search")} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        )}
        <div className="flex-1" />
        {toolbar}
        <span className="text-xs text-slate-400">{t("common.records", { count: filtered.length })}</span>
      </div>
      <div className="overflow-x-auto rounded-xl border border-slate-200/80 scrollbar-thin dark:border-white/10">
        <table className="min-w-full divide-y divide-slate-100 dark:divide-white/5">
          <thead className="bg-slate-50/80 dark:bg-white/[.03]">
            <tr>
              {columns.map((c) => (
                <th key={c.key} className={cx("th cursor-pointer select-none text-start", c.className)}
                  onClick={() => setSort((s) => (s?.key === c.key ? { key: c.key, dir: (s.dir * -1) as 1 | -1 } : { key: c.key, dir: 1 }))}>
                  <span className="inline-flex items-center gap-1">{c.label}
                    {sort?.key === c.key && (sort.dir === 1 ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />)}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 bg-white dark:divide-white/5 dark:bg-transparent">
            {shown.map((r, i) => (
              <tr key={(r as any).id ?? i} onClick={() => onRowClick?.(r)}
                className={cx("transition-colors", onRowClick && "cursor-pointer hover:bg-brand-50/50 dark:hover:bg-white/[.03]")}>
                {columns.map((c) => <td key={c.key} className={cx("td", c.className)}>{c.render ? c.render(r) : (r as any)[c.key]}</td>)}
              </tr>
            ))}
            {!shown.length && <tr><td className="td py-10 text-center text-slate-400" colSpan={columns.length}>{empty || t("common.noRecords")}</td></tr>}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="no-print mt-3 flex items-center justify-end gap-2 text-xs">
          <button className="btn-outline px-2 py-1" disabled={page === 0} onClick={() => setPage(page - 1)}>{t("common.previous")}</button>
          <span className="text-slate-500">{t("common.page", { page: page + 1, pages })}</span>
          <button className="btn-outline px-2 py-1" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>{t("common.next")}</button>
        </div>
      )}
    </div>
  );
}

type Toast = { id: number; kind: "success" | "error" | "info" | "warning"; text: string };
const ToastCtx = createContext<(kind: Toast["kind"], text: string) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((kind: Toast["kind"], text: string) => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, kind, text }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), kind === "error" ? 8000 : 4500);
  }, []);
  const icon = { success: <CheckCircle2 className="h-4 w-4 text-emerald-500" />, error: <XCircle className="h-4 w-4 text-rose-500" />,
    info: <Info className="h-4 w-4 text-brand-500" />, warning: <AlertTriangle className="h-4 w-4 text-amber-500" /> };
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="no-print fixed bottom-4 end-4 z-[60] flex w-96 max-w-[90vw] flex-col gap-2">
        {items.map((t) => (
          <div key={t.id} className="card flex items-start gap-2.5 p-3 text-sm shadow-lift animate-fadein">
            {icon[t.kind]}<span className="flex-1 break-words">{t.text}</span>
            <button onClick={() => setItems((x) => x.filter((y) => y.id !== t.id))}><X className="h-3.5 w-3.5 text-slate-400" /></button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export function errMsg(e: any): string {
  if (!e) return i18n.t("errors.unknown");
  const d = e.detail;
  const prefix = e.status && i18n.exists(`errors.http${e.status}`) ? i18n.t(`errors.http${e.status}`) + " — " : "";
  if (d && typeof d === "object" && d.violations) {
    return prefix + `${d.message}: ` + d.violations.map((v: any) => typeof v === "string" ? v : `${v.code} ${i18n.exists(`checks.${v.code}`) ? i18n.t(`checks.${v.code}`) : v.name}${v.examples?.[0] ? ` (${v.examples[0]})` : ""}`).join("; ");
  }
  if (d && typeof d === "object" && d.rows) return prefix + `${d.message}: ` + d.rows.map((r: any) => `${i18n.t("common.row")} ${r.row}: ${r.errors.join(", ")}`).join("; ");
  if (e instanceof TypeError) return i18n.t("errors.network");
  return prefix + (e.message || String(e));
}

export function Progress({ value, tone = "brand" }: { value: number; tone?: "brand" | "teal" | "amber" | "red" }) {
  const c = { brand: "from-brand-500 to-brand-700", teal: "from-teal-400 to-teal-600", amber: "from-amber-400 to-amber-600", red: "from-rose-400 to-rose-600" }[tone];
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-white/10">
      <div className={cx("h-full rounded-full bg-gradient-to-r transition-all duration-500", c)} style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}

export function useAsync<T>(fn: () => Promise<T>, deps: any[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const run = useCallback(() => {
    setLoading(true);
    return fn().then((d) => { setData(d); setError(null); return d; }).catch((e) => { setError(e); return null; }).finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { run(); }, [run]);
  return { data, error, loading, reload: run, setData };
}

export function Confirm({ open, title, text, onConfirm, onClose, danger, confirmLabel }: {
  open: boolean; title: string; text: React.ReactNode; onConfirm: () => void; onClose: () => void; danger?: boolean; confirmLabel?: string;
}) {
  return (
    <Modal open={open} onClose={onClose} title={title}
      footer={<><button className="btn-outline" onClick={onClose}>{i18n.t("common.cancel")}</button>
        <button className={danger ? "btn-danger" : "btn-primary"} onClick={() => { onConfirm(); onClose(); }}>{confirmLabel || i18n.t("common.confirm")}</button></>}>
      <div className="text-sm text-slate-600 dark:text-slate-300">{text}</div>
    </Modal>
  );
}
