import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { CalendarClock, CheckCircle2, History, Search, Sparkles } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { Badge, Card, Confirm, cx, DataTable, Empty, errMsg, Field, PageHeader, Progress, Spinner, statusTone, useAsync, useToast } from "../components/ui";

export default function Replacements() {
  const { t } = useTranslation();
  const { meta, can, version } = useApp();
  const toast = useToast();
  const teachers = useAsync(() => api.get("/api/teachers"), []);
  const groups = useAsync(() => api.get("/api/groups"), []);
  const list = useAsync(() => api.get("/api/replacements"), [version]);
  const history = useAsync(() => api.get("/api/history?limit=60"), [version]);
  const tomorrow = new Date(Date.now() + 86400000);
  const [f, setF] = useState<any>({ teacher_id: "", module_id: "", group_id: "", session_type: "TD", preferred_date: tomorrow.toISOString().slice(0, 10), preferred_time: "09:30", duration_min: 90, window_days: 7, reason: "" });
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [pick, setPick] = useState<any>(null);
  const teacher = teachers.data?.find((t: any) => t.id === +f.teacher_id);
  const quals = teacher?.qualifications || [];
  const qual = quals.find((q: any) => q.module_id === +f.module_id);
  const modules = useAsync(() => api.get("/api/modules"), []);
  const mod = modules.data?.find((m: any) => m.id === +f.module_id);
  const eligibleGroups = useMemo(() => (groups.data || []).filter((g: any) => mod && g.level === mod.level && (!mod.program_id || g.program_id === mod.program_id)), [groups.data, mod]);

  const search = async () => {
    setBusy(true); setRes(null);
    try {
      const { reason, ...q } = f;
      const r = await api.post("/api/replacements/search", { ...q, teacher_id: +f.teacher_id, module_id: +f.module_id, group_id: +f.group_id, preferred_time: f.preferred_time || null });
      setRes(r);
      if (r.errors?.length) toast("error", r.errors.join("; "));
    } catch (e) { toast("error", errMsg(e)); } finally { setBusy(false); }
  };
  const confirm = async (a: any) => {
    try {
      await api.post("/api/replacements", { ...f, teacher_id: +f.teacher_id, module_id: +f.module_id, group_id: +f.group_id, preferred_time: f.preferred_time || null, date: a.date, start: a.start, room_id: a.room_id });
      toast("success", t("repl.confirmed", { d: a.date, s: a.start, r: a.room })); setRes(null); list.reload(); history.reload();
    } catch (e) { toast("error", errMsg(e)); }
  };
  return (
    <div>
      <PageHeader icon={<CalendarClock className="h-6 w-6" />} title={t("nav.replacements")} subtitle={t("repl.subtitle")} />
      <div className="grid gap-6 xl:grid-cols-[380px_1fr]">
        <Card title={t("repl.request")} icon={<Search className="h-4 w-4" />}>
          <div className="space-y-3">
            <Field label={t("common.teacher")}><select className="input" value={f.teacher_id} onChange={(e) => setF({ ...f, teacher_id: e.target.value, module_id: "", group_id: "" })}><option value="">{t("common.choose")}</option>
              {teachers.data?.map((t: any) => <option key={t.id} value={t.id}>{t.full_name} · {t.grade}</option>)}</select></Field>
            <Field label={t("repl.module")}><select className="input" value={f.module_id} onChange={(e) => setF({ ...f, module_id: e.target.value, group_id: "" })} disabled={!teacher}><option value="">{t("common.choose")}</option>
              {quals.map((q: any) => <option key={q.module_id} value={q.module_id}>{q.module_code}</option>)}</select></Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label={t("sections.section")}><select className="input" value={f.group_id} onChange={(e) => setF({ ...f, group_id: e.target.value })} disabled={!mod}><option value="">{t("common.choose")}</option>
                {eligibleGroups.map((g: any) => <option key={g.id} value={g.id}>{g.label}</option>)}</select></Field>
              <Field label={t("repl.sessionType")}><select className="input" value={f.session_type} onChange={(e) => setF({ ...f, session_type: e.target.value })}>
                {meta.session_types.map((x: string) => <option key={x} value={x} disabled={qual && !qual.session_types.includes(x)}>{t(`sessionType.${x}`)}</option>)}</select></Field>
              <Field label={t("repl.prefDate")}><input type="date" className="input" value={f.preferred_date} onChange={(e) => setF({ ...f, preferred_date: e.target.value })} /></Field>
              <Field label={t("repl.prefTime")}><input type="time" className="input" value={f.preferred_time} onChange={(e) => setF({ ...f, preferred_time: e.target.value })} /></Field>
              <Field label={t("repl.duration")}><input type="number" className="input" min={30} max={240} step={15} value={f.duration_min} onChange={(e) => setF({ ...f, duration_min: +e.target.value })} /></Field>
              <Field label={t("repl.window")}><input type="number" className="input" min={0} max={30} value={f.window_days} onChange={(e) => setF({ ...f, window_days: +e.target.value })} /></Field>
            </div>
            <Field label={t("repl.reason")}><input className="input" value={f.reason} maxLength={300} onChange={(e) => setF({ ...f, reason: e.target.value })} placeholder={t("repl.reasonPh")} /></Field>
            <button className="btn-primary w-full py-2.5" disabled={busy || !f.teacher_id || !f.module_id || !f.group_id} onClick={search}>{busy ? <Spinner /> : <Sparkles className="h-4 w-4" />}{t("repl.find")}</button>
          </div>
        </Card>
        <div className="min-w-0 space-y-6">
          <Card title={t("repl.ranked")} subtitle={res ? t("repl.found", { n: res.valid_found ?? 0, d: res.evaluated_dates ?? 0, k: res.alternatives?.length ?? 0 }) : t("repl.checks")}>
            {!res ? <Empty title={t("repl.submit")} icon={<CalendarClock className="h-10 w-10" />}>{t("repl.submitText")}</Empty>
              : res.errors?.length ? <div className="space-y-1">{res.errors.map((e: string) => <p key={e} className="text-sm text-rose-600">✖ {e}</p>)}</div>
              : !res.alternatives.length ? <Empty title={t("repl.none")}>{t("repl.noneText")}</Empty> : (
                <div className="grid gap-3 md:grid-cols-2">
                  {res.alternatives.map((a: any, i: number) => (
                    <div key={i} className={cx("rounded-xl border p-4", i === 0 ? "border-teal-300 bg-teal-50/40 dark:border-teal-500/30 dark:bg-teal-500/5" : "border-slate-200 dark:border-white/10")}>
                      <div className="flex items-start justify-between"><div><p className="font-semibold">{t(`days.${a.weekday}`)} {a.date}</p><p className="text-sm text-slate-500">{a.start}–{a.end} · {a.room}{a.room_capacity ? ` (${a.room_capacity})` : ""}</p></div>
                        <div className="text-end"><p className="text-xl font-bold tabular-nums text-teal-600">{a.suitability}</p><p className="text-[10px] uppercase text-slate-400">{t("repl.suitability")}</p></div></div>
                      <Progress value={a.suitability} tone="teal" />
                      <ul className="mt-2 space-y-0.5 text-xs text-slate-500">{a.reasons.map((r: string) => <li key={r}>• {r}</li>)}</ul>
                      <p className="mt-1 text-xs text-slate-400">{t("repl.audience", { a: a.audience.join(", "), n: a.audience_size })}{a.other_rooms.length ? ` · ${t("repl.alsoFree", { r: a.other_rooms.join(", ") })}` : ""}</p>
                      {can("planner") && <button className="btn-teal mt-3 w-full py-1.5 text-xs" onClick={() => setPick(a)}><CheckCircle2 className="h-3.5 w-3.5" />{t("repl.select")}</button>}
                    </div>
                  ))}
                </div>
              )}
          </Card>
          <Card title={t("repl.confirmedList")}>
            <DataTable rows={list.data || []} searchKeys={(r: any) => `${r.teacher} ${r.module} ${r.group} ${r.room}`} columns={[
              { key: "date", label: t("common.date"), render: (r: any) => <span className="whitespace-nowrap">{t(`daysShort.${r.weekday}`)} {r.date}</span> }, { key: "start", label: t("timetable.time"), render: (r: any) => `${r.start}–${r.end}` },
              { key: "module", label: t("repl.session"), render: (r: any) => <span><b>{r.module}</b> {t(`sessionType.${r.type}`)}</span> }, { key: "teacher", label: t("common.teacher") }, { key: "group", label: t("sections.section") }, { key: "room", label: t("common.room") },
              { key: "status", label: t("common.status"), render: (r: any) => <Badge tone={statusTone(r.status)}>{t(`repl.st.${r.status}`)}</Badge> },
              { key: "id", label: "", render: (r: any) => can("planner") && r.status === "confirmed" ? <button className="btn-ghost px-2 py-1 text-xs text-rose-600" onClick={async () => { await api.post(`/api/replacements/${r.id}/cancel`); list.reload(); }}>{t("common.cancel")}</button> : null },
            ]} />
          </Card>
          <Card title={t("repl.history")} icon={<History className="h-4 w-4" />} subtitle={t("repl.historySub")}>
            <div className="max-h-72 space-y-1 overflow-y-auto text-xs scrollbar-thin">
              {(history.data || []).map((h: any) => (
                <div key={h.id} className="flex gap-3 border-b border-slate-100 py-1.5 dark:border-white/5"><span className="w-36 shrink-0 text-slate-400">{h.ts.replace("T", " ").slice(0, 16)}</span>
                  <span className="w-20 shrink-0 font-semibold">{h.user}</span><Badge tone="indigo">{h.action}</Badge><span>{h.entity} #{h.entity_id}</span>
                  <span className="truncate text-slate-400">{Object.entries(h.details || {}).map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ")}</span></div>
              ))}
            </div>
          </Card>
        </div>
      </div>
      <Confirm open={!!pick} onClose={() => setPick(null)} title={t("repl.confirmTitle")} confirmLabel={t("common.confirm")}
        text={pick && t("repl.confirmText", { m: `${mod?.code} ${t(`sessionType.${f.session_type}`)}`, tch: teacher?.full_name, d: pick.date, s: pick.start, e: pick.end, r: pick.room })}
        onConfirm={() => confirm(pick)} />
    </div>
  );
}
