import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertCircle, CheckCircle2, FileSearch, FileUp, RefreshCw, Upload, Wand2 } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { Badge, cx, errMsg, Modal, Spinner, useToast } from "./ui";

type Intervals = Record<string, [string, string][]>;

/** Day x slot toggle grid stored as time intervals (robust to slot reconfiguration, e.g. Ramadan). */
export function AvailabilityGrid({ value, onChange, tone = "red", label }: { value: Intervals; onChange: (v: Intervals) => void; tone?: "red" | "amber"; label: string }) {
  const { t } = useTranslation();
  const { settings, meta } = useApp();
  const slots = settings.timeslots_normal.slots as { start: string; end: string }[];
  const isOn = (d: string, s: any) => (value[d] || []).some(([a, b]) => a < s.end && s.start < b);
  const toggle = (d: string, s: any) => {
    const cur = (value[d] || []).filter(([a, b]) => !(a < s.end && s.start < b));
    const next = { ...value };
    if (!isOn(d, s)) cur.push([s.start, s.end]);
    if (cur.length) next[d] = cur.sort(); else delete next[d];
    onChange(next);
  };
  const on = tone === "red" ? "bg-rose-500 text-white" : "bg-amber-400 text-white";
  return (
    <div>
      <span className="label">{label}</span>
      <div className="overflow-x-auto">
        <table className="text-[11px]"><thead><tr><th />{meta.days.map((d: string) => <th key={d} className="px-1 py-1 font-semibold text-slate-500">{t(`daysShort.${d}`)}</th>)}</tr></thead>
          <tbody>{slots.map((s) => (
            <tr key={s.start}><td className="pe-2 text-slate-400" dir="ltr">{s.start}</td>
              {meta.days.map((d: string) => (
                <td key={d} className="p-0.5"><button type="button" onClick={() => toggle(d, s)}
                  className={cx("h-7 w-14 rounded-md border text-[10px] font-semibold transition", isOn(d, s) ? on + " border-transparent" : "border-slate-200 bg-slate-50 text-slate-400 hover:bg-slate-100 dark:border-white/10 dark:bg-white/5")}>
                  {isOn(d, s) ? (tone === "red" ? t("avail.busy") : t("avail.avoid")) : t("avail.free")}</button></td>
              ))}</tr>
          ))}</tbody></table>
      </div>
    </div>
  );
}

export function MultiCheck({ options, value, onChange, render }: { options: string[]; value: string[]; onChange: (v: string[]) => void; render?: (o: string) => string }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map((o) => {
        const on = value.includes(o);
        return <button key={o} type="button" onClick={() => onChange(on ? value.filter((x) => x !== o) : [...value, o])}
          className={cx("chip cursor-pointer py-1", on ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-500 hover:bg-slate-200 dark:bg-white/10")}>{render ? render(o) : o}</button>;
      })}
    </div>
  );
}

/** Universal smart import: detection → structure → semantic mapping → validation → preview → safe import. */
export function ImportCenter({ entity: forced, onDone, embedded = false }: { entity?: string; onDone?: () => void; embedded?: boolean }) {
  const { t } = useTranslation();
  const toast = useToast();
  const { can } = useApp();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<any>(null);
  const [tableIdx, setTableIdx] = useState(0);
  const [rows, setRows] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const [overwrite, setOverwrite] = useState(false);
  const [entity, setEntity] = useState<string>(forced || "");
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [headerRow, setHeaderRow] = useState(0);
  const [sections, setSections] = useState<any[]>([]);
  const [defSection, setDefSection] = useState<string>("");
  const [report, setReport] = useState<any>(null);

  useEffect(() => {
    api.get("/api/sections/tree").then((tree) => setSections(tree.flatMap((p: any) => p.groups.flatMap((g: any) =>
      g.sections.map((s: any) => ({ id: s.id, label: `${p.level}-${p.program} ${s.label}` })))))).catch(() => {});
  }, []);

  const run = async (f: File, opts: { mapping?: Record<string, string>; entity?: string; header?: number; table?: number; section?: string } = {}) => {
    const fd = new FormData();
    fd.append("file", f);
    const ent = opts.entity ?? entity;
    if (ent) fd.append("entity", ent);
    if (opts.mapping) { fd.append("mapping", JSON.stringify(opts.mapping)); fd.append("header_row", String(opts.header ?? 0)); fd.append("table_index", String(opts.table ?? 0)); }
    const sec = opts.section ?? defSection;
    if (sec) fd.append("default_section_id", sec);
    setBusy(true);
    try {
      const p = await api.upload("/api/import/preview", fd);
      setPreview(p);
      const idx = opts.table ?? Math.max(0, p.tables.findIndex((x: any) => x.entity));
      setTableIdx(idx);
      const tb = p.tables[idx];
      setRows((tb?.rows || []).map((r: any) => ({ ...r, include: r.status !== "error" })));
      setMapping(tb?.mapping || {});
      setHeaderRow(tb?.header_row || 0);
      if (tb?.entity && !forced) setEntity(tb.entity);
    } catch (e) { toast("error", errMsg(e)); } finally { setBusy(false); }
  };
  const table = preview?.tables?.[tableIdx];
  const fields = rows.length ? Object.keys(rows[0]?.data || {}) : [];
  const edit = (i: number, k: string, v: string) => setRows(rows.map((r, j) => j === i ? { ...r, data: { ...r.data, [k]: Array.isArray(r.data[k]) ? v.split(/[,;]\s*/).filter(Boolean) : typeof r.data[k] === "number" ? Number(v) : v }, edited: true } : r));
  const commit = async () => {
    setBusy(true);
    try {
      const sel = rows.filter((r) => r.include).map((r) => r.data);
      const res = await api.post("/api/import/commit", { entity: table.entity || entity, rows: sel, authorize_overwrite: overwrite, default_section_id: defSection ? +defSection : null });
      toast("success", t("import.saved", { created: res.created, updated: res.updated, skipped: res.skipped }));
      setReport(res);
      onDone?.();
    } catch (e) { toast("error", errMsg(e)); } finally { setBusy(false); }
  };
  const reset = () => { setPreview(null); setRows([]); setOverwrite(false); setFile(null); setReport(null); setMapping({}); };
  const tableFields: string[] = table?.fields || [];

  return (
    <div>
      {!preview ? (
        <label className="flex cursor-pointer flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed border-slate-200 p-12 text-center hover:border-brand-300 hover:bg-brand-50/30 dark:border-white/10">
          {busy ? <Spinner className="h-8 w-8" /> : <Upload className="h-10 w-10 text-brand-400" />}
          <p className="font-semibold">{t("import.drop")}</p>
          <p className="max-w-xl text-sm text-slate-500">{t("import.dropHint")}</p>
          <div className="flex flex-wrap justify-center gap-1">{["XLSX", "XLS", "ODS", "CSV", "TSV", "TXT", "DOCX", "PDF", "JSON", "XML", "PNG/JPG (OCR)"].map((f) => <Badge key={f}>{f}</Badge>)}</div>
          <input type="file" className="hidden" accept=".xlsx,.xls,.ods,.csv,.tsv,.txt,.docx,.doc,.pdf,.json,.xml,.png,.jpg,.jpeg"
            onChange={(e) => { const f = e.target.files?.[0]; if (f) { setFile(f); run(f); } }} />
        </label>
      ) : report ? (
        <div className="space-y-3">
          <p className="flex items-center gap-2 text-sm font-semibold text-emerald-700"><CheckCircle2 className="h-5 w-5" />{t("import.reportTitle")}</p>
          <div className="flex gap-2"><Badge tone="green">{t("import.created", { n: report.created })}</Badge><Badge tone="indigo">{t("import.updated", { n: report.updated })}</Badge><Badge tone="amber">{t("import.skipped", { n: report.skipped })}</Badge></div>
          <div className="max-h-48 overflow-y-auto rounded-xl border border-slate-200 p-2 text-xs scrollbar-thin dark:border-white/10">
            {report.report.map((r: any) => <div key={r.row}>{t("common.row")} {r.row}: {t(`import.result.${r.result.split(" ")[0]}`, { defaultValue: r.result })}</div>)}</div>
          <button className="btn-outline" onClick={reset}><RefreshCw className="h-4 w-4" />{t("import.another")}</button>
        </div>
      ) : (
        <div>
          <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
            <FileSearch className="h-4 w-4 text-brand-500" /><Badge tone="indigo">{t("import.detected")}: {preview.format_label}</Badge><span className="font-medium">{preview.filename}</span>
            {table && <Badge>{t("import.structure", { name: table.name, rows: table.n_rows, cols: table.headers.length })}</Badge>}
            <span className="font-mono text-[10px] text-slate-400" dir="ltr">SHA-256 {preview.sha256?.slice(0, 16)}…</span>
            {preview.tables.length > 1 && (
              <select className="input ms-auto w-56" value={tableIdx} onChange={(e) => { const i = +e.target.value; setTableIdx(i); const tb = preview.tables[i]; setRows((tb.rows || []).map((r: any) => ({ ...r, include: r.status !== "error" }))); setMapping(tb.mapping || {}); setHeaderRow(tb.header_row || 0); }}>
                {preview.tables.map((x: any, i: number) => <option key={i} value={i}>{x.name} – {x.entity ? t(`entity.${x.entity}`) : t("import.unrecognised")}</option>)}
              </select>
            )}
          </div>

          <div className="mb-3 grid gap-3 rounded-xl border border-slate-200 p-3 dark:border-white/10 lg:grid-cols-[220px_1fr]">
            <div className="space-y-2">
              <label className="block"><span className="label">{t("import.entity")}</span>
                <select className="input" value={entity} disabled={!!forced} onChange={(e) => { setEntity(e.target.value); if (file) run(file, { entity: e.target.value }); }}>
                  <option value="">{t("import.auto")}</option>{preview.entities.map((x: string) => <option key={x} value={x}>{t(`entity.${x}`)}</option>)}</select></label>
              {(table?.entity || entity) === "student" && (
                <label className="block"><span className="label">{t("import.defaultSection")}</span>
                  <select className="input" value={defSection} onChange={(e) => { setDefSection(e.target.value); if (file) run(file, { section: e.target.value, ...(table?.mapping ? {} : {}) }); }}>
                    <option value="">—</option>{sections.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select></label>
              )}
              <label className="block"><span className="label">{t("import.headerRow")}</span>
                <input type="number" min={1} max={10} className="input" value={headerRow + 1} onChange={(e) => setHeaderRow(Math.max(0, +e.target.value - 1))} /></label>
            </div>
            <div>
              <span className="label">{t("import.mapping")}</span>
              {table?.message && <p className="mb-2 flex items-center gap-2 text-xs text-amber-700"><AlertCircle className="h-4 w-4" />{t("import.noHeader")}</p>}
              {table?.missing_required && <p className="mb-2 text-xs text-rose-600">{t("import.missingRequired", { f: table.missing_required.map((f: string) => t(`field.${f}`, { defaultValue: f })).join(", ") })}</p>}
              <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                {(table?.profile || []).map((c: any) => (
                  <div key={c.index} className="rounded-lg bg-slate-50 p-2 text-xs dark:bg-white/5">
                    <div className="flex items-center justify-between gap-2"><b className="truncate">{c.header || `#${c.index + 1}`}</b><Badge>{t(`import.type.${c.type}`)}</Badge></div>
                    <p className="truncate text-slate-400">{c.samples.join(" · ")}</p>
                    <select className="input mt-1 py-1 text-xs" value={mapping[String(c.index)] || ""} onChange={(e) => setMapping({ ...mapping, [String(c.index)]: e.target.value })}>
                      <option value="">{t("import.ignore")}</option>
                      {(tableFields.length ? tableFields : []).map((f: string) => <option key={f} value={f}>{t(`field.${f}`, { defaultValue: f })}</option>)}
                    </select>
                  </div>
                ))}
              </div>
              <button className="btn-outline mt-2 px-3 py-1.5 text-xs" disabled={!file || !(table?.entity || entity) || busy}
                onClick={() => file && run(file, { mapping, entity: table?.entity || entity, header: headerRow, table: tableIdx })}><Wand2 className="h-3.5 w-3.5" />{t("import.applyMapping")}</button>
            </div>
          </div>

          {table?.entity && rows.length > 0 && (
            <>
              <div className="mb-2 flex flex-wrap gap-2 text-xs">
                <Badge tone="teal">{t(`entity.${table.entity}`)} · {Math.round((table.confidence || 0) * 100)}%</Badge>
                <Badge tone="green">{t("import.new", { n: table.summary.new })}</Badge><Badge tone="amber">{t("import.exists", { n: table.summary.exists })}</Badge><Badge tone="red">{t("import.errors", { n: table.summary.error })}</Badge>
              </div>
              <div className="max-h-[45vh] overflow-auto rounded-xl border border-slate-200 scrollbar-thin dark:border-white/10">
                <table className="min-w-full text-xs">
                  <thead className="sticky top-0 bg-slate-50 dark:bg-navy-900"><tr><th className="th">{t("import.save")}</th><th className="th text-start">{t("common.status")}</th>{fields.map((f) => <th key={f} className="th text-start">{t(`field.${f}`, { defaultValue: f })}</th>)}</tr></thead>
                  <tbody>{rows.map((r, i) => (
                    <tr key={i} className={cx("border-t border-slate-100 dark:border-white/5", r.status === "error" && "bg-rose-50/50 dark:bg-rose-500/5")}>
                      <td className="px-2"><input type="checkbox" checked={r.include} onChange={(e) => setRows(rows.map((x, j) => j === i ? { ...x, include: e.target.checked } : x))} /></td>
                      <td className="px-2 py-1"><Badge tone={r.status === "new" ? "green" : r.status === "exists" ? "amber" : "red"}>{r.edited ? t("import.edited") : t(`import.status.${r.status}`)}</Badge>
                        {r.errors?.map((e: string, k: number) => <div key={k} className="mt-0.5 max-w-[240px] text-[10px] text-rose-600">{e}</div>)}</td>
                      {fields.map((f) => <td key={f} className="px-1 py-1"><input className="input min-w-[90px] px-2 py-1 text-xs" value={Array.isArray(r.data[f]) ? r.data[f].join(", ") : r.data[f] ?? ""} onChange={(e) => edit(i, f, e.target.value)} /></td>)}
                    </tr>))}</tbody>
                </table>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <label className="me-auto flex items-center gap-2 text-sm"><input type="checkbox" checked={overwrite} onChange={(e) => setOverwrite(e.target.checked)} disabled={!can("planner")} />{t("import.overwrite")}</label>
                <button className="btn-outline" onClick={reset}><RefreshCw className="h-4 w-4" />{t("import.another")}</button>
                <button className="btn-primary" onClick={commit} disabled={busy || !rows.some((r) => r.include) || !can("planner")}>{busy ? <Spinner /> : <CheckCircle2 className="h-4 w-4" />}{t("import.validateSave", { n: rows.filter((r) => r.include).length })}</button>
              </div>
              <p className="mt-2 text-xs text-slate-500">{t("import.safety")}</p>
            </>
          )}
          {!table?.entity && <button className="btn-outline mt-2" onClick={reset}><RefreshCw className="h-4 w-4" />{t("import.another")}</button>}
        </div>
      )}
    </div>
  );
}

export function ImportWizard({ open, onClose, entity, onDone }: { open: boolean; onClose: () => void; entity?: string; onDone?: () => void }) {
  const { t } = useTranslation();
  if (!open) return null;
  return (
    <Modal open onClose={onClose} wide="xl" title={<span className="flex items-center gap-2"><FileUp className="h-4 w-4" />{t("import.title")} {entity && `– ${t(`entity.${entity}`)}`}</span>}>
      <ImportCenter entity={entity} onDone={onDone} embedded />
    </Modal>
  );
}
