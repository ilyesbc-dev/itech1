import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import frLocale from "@fullcalendar/core/locales/fr";
import arLocale from "@fullcalendar/core/locales/ar";
import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/daygrid";
import { CheckCircle2, ClipboardList, Sparkles, Trash2, XCircle } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { MultiCheck } from "../components/Editors";
import ExportButtons from "../components/ExportButtons";
import { Badge, Card, Confirm, cx, DataTable, Empty, errMsg, Field, Loading, PageHeader, Spinner, Stat, statusTone, Tabs, useAsync, useToast } from "../components/ui";

const LEVEL_COLOR: Record<string, string> = { L1: "#4f46e5", L2: "#0d9488", L3: "#d97706", M1: "#7c3aed", M2: "#db2777" };

export default function Exams() {
  const { t, i18n } = useTranslation();
  const { meta, settings, can, version } = useApp();
  const toast = useToast();
  const plans = useAsync(() => api.get("/api/exams/plans"), [version]);
  const modules = useAsync(() => api.get("/api/modules"), []);
  const [sel, setSel] = useState<number | null>(null);
  const plan = useAsync(() => sel ? api.get(`/api/exams/plans/${sel}`) : Promise.resolve(null), [sel]);
  const inv = useAsync(() => sel ? api.get(`/api/exams/plans/${sel}/invigilators`) : Promise.resolve([]), [sel]);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<"calendar" | "list" | "invigilators">("calendar");
  const [del, setDel] = useState<any>(null);
  const [f, setF] = useState<any>({ name: t("exams.defaultName"), academic_year: settings.institution.academic_year, period: settings.institution.current_period || "odd",
    levels: [...meta.levels], module_ids: [] as number[], start_date: "2027-01-09", end_date: "2027-01-21", excluded_dates: "", duration_min: "",
    seat_ratio: settings.exam.seat_ratio, invigilators_per_room: settings.exam.invigilators_per_room, max_exams_per_day: settings.exam.max_exams_per_day, max_invigilations_per_day: 2, time_limit: 20 });
  useEffect(() => { if (!sel && plans.data?.length) setSel(plans.data[0].id); }, [plans.data]);
  const parity = (s: string) => (+s.slice(1) % 2 ? "odd" : "even");
  const available = (modules.data || []).filter((m: any) => parity(m.semester) === f.period && f.levels.includes(m.level));

  const generate = async () => {
    setBusy(true);
    try {
      const body = { ...f, excluded_dates: f.excluded_dates.split(/[,\s]+/).filter(Boolean), duration_min: f.duration_min ? +f.duration_min : null,
        module_ids: f.module_ids.length ? f.module_ids : null };
      const p = await api.post("/api/exams/plans", body);
      toast(p.validation.passed ? "success" : "warning", t("exams.generated", { s: t(`status.${p.status}`, { defaultValue: p.status }), a: p.stats.exams_scheduled, b: p.stats.exams_total, i: p.stats.invigilations }));
      plans.reload(); setSel(p.id);
    } catch (e) { toast("error", errMsg(e)); } finally { setBusy(false); }
  };
  const p = plan.data;
  return (
    <div>
      <PageHeader icon={<ClipboardList className="h-6 w-6" />} title={t("nav.exams")} subtitle={t("exams.subtitle")} />
      <div className="grid gap-6 xl:grid-cols-[380px_1fr]">
        <Card title={t("exams.params")} icon={<Sparkles className="h-4 w-4" />}>
          <div className="space-y-3">
            <Field label={t("common.name")}><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label={t("common.academicYear")}><input className="input" value={f.academic_year} onChange={(e) => setF({ ...f, academic_year: e.target.value })} /></Field>
              <Field label={t("common.semester")}><select className="input" value={f.period} onChange={(e) => setF({ ...f, period: e.target.value, module_ids: [] })}><option value="odd">{t("common.odd")}</option><option value="even">{t("common.even")}</option></select></Field>
              <Field label={t("exams.firstDay")}><input type="date" className="input" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></Field>
              <Field label={t("exams.lastDay")}><input type="date" className="input" value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} /></Field>
            </div>
            <Field label={t("exams.levels")}><MultiCheck options={meta.levels} value={f.levels} onChange={(v) => setF({ ...f, levels: v, module_ids: [] })} /></Field>
            <Field label={t("exams.modules", { n: f.module_ids.length || t("common.all"), total: available.length })}>
              <div className="max-h-36 overflow-y-auto rounded-xl border border-slate-200 p-2 scrollbar-thin dark:border-white/10">
                <MultiCheck options={available.map((m: any) => m.code)} value={available.filter((m: any) => f.module_ids.includes(m.id)).map((m: any) => m.code)}
                  onChange={(codes) => setF({ ...f, module_ids: available.filter((m: any) => codes.includes(m.code)).map((m: any) => m.id) })} />
              </div></Field>
            <Field label={t("exams.excluded")} hint={t("exams.excludedHint")}><input className="input" value={f.excluded_dates} onChange={(e) => setF({ ...f, excluded_dates: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label={t("exams.duration")}><input className="input" type="number" placeholder={t("exams.perModule")} value={f.duration_min} onChange={(e) => setF({ ...f, duration_min: e.target.value })} /></Field>
              <Field label={t("exams.seatRatio")}><input className="input" type="number" step="0.05" min={0.2} max={1} value={f.seat_ratio} onChange={(e) => setF({ ...f, seat_ratio: +e.target.value })} /></Field>
              <Field label={t("exams.invPerRoom")}><input className="input" type="number" min={1} max={5} value={f.invigilators_per_room} onChange={(e) => setF({ ...f, invigilators_per_room: +e.target.value })} /></Field>
              <Field label={t("exams.maxPerDay")}><input className="input" type="number" min={1} max={3} value={f.max_exams_per_day} onChange={(e) => setF({ ...f, max_exams_per_day: +e.target.value })} /></Field>
              <Field label={t("exams.maxDuties")}><input className="input" type="number" min={1} max={4} value={f.max_invigilations_per_day} onChange={(e) => setF({ ...f, max_invigilations_per_day: +e.target.value })} /></Field>
              <Field label={t("exams.timeLimit")}><input className="input" type="number" min={5} max={300} value={f.time_limit} onChange={(e) => setF({ ...f, time_limit: +e.target.value })} /></Field>
            </div>
            <button className="btn-primary w-full py-2.5" disabled={busy || !can("planner")} onClick={generate}>{busy ? <><Spinner />{t("exams.optimising")}</> : <><Sparkles className="h-4 w-4" />{t("exams.generate")}</>}</button>
          </div>
        </Card>
        <div className="min-w-0 space-y-6">
          {plans.data?.length ? (
            <div className="flex gap-2 overflow-x-auto pb-1 scrollbar-thin">
              {plans.data.map((x: any) => <button key={x.id} onClick={() => setSel(x.id)} className={cx("min-w-[220px] rounded-xl border p-3 text-start text-xs", x.id === sel ? "border-brand-400 bg-brand-50/60 dark:bg-brand-500/10" : "border-slate-200 dark:border-white/10")}>
                <div className="flex justify-between"><b>#{x.id}</b><Badge tone={statusTone(x.status)}>{t(`status.${x.status}`, { defaultValue: x.status })}</Badge></div><p className="mt-1 truncate font-medium">{x.name}</p>
                <p className="text-slate-500">{x.start_date} → {x.end_date} · {t("exams.examsN", { a: x.stats.exams_scheduled, b: x.stats.exams_total })}</p></button>)}
            </div>
          ) : <Empty title={t("exams.empty")} icon={<ClipboardList className="h-10 w-10" />}>{t("exams.emptyText")}</Empty>}
          {plan.loading && sel && !p ? <Loading /> : p && (
            <>
              <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
                <Stat label={t("exams.scheduled")} value={`${p.stats.exams_scheduled}/${p.stats.exams_total}`} hint={t("exams.daysPeriods", { d: p.stats.dates, p: p.stats.periods })} tone={p.stats.exams_scheduled === p.stats.exams_total ? "green" : "amber"} />
                <Stat label={t("exams.sittings")} value={p.stats.room_sittings} hint={t("exams.roomsPool", { n: p.stats.rooms_pool })} />
                <Stat label={t("exams.duties")} value={p.stats.invigilations} hint={t("exams.dutiesHint", { n: p.stats.invigilators_used, m: p.stats.max_invigilator_load })} tone="teal" />
                <Stat label={t("exams.backToBack")} value={p.stats.consecutive_day_pairs} hint={t("exams.solvedIn", { n: (p.stats.stage_a_s + p.stats.stage_b_s).toFixed(1) })} tone="violet" />
              </div>
              <Card title={t("exams.validation")} subtitle={t("exams.validationSub")} actions={<Badge tone={p.validation.passed ? "green" : "red"}>{p.validation.passed ? t("exams.noCollision") : t("exams.problems")}</Badge>}>
                <div className="flex flex-wrap gap-2">{p.validation.checks.map((c: any) => <span key={c.code} className={cx("chip py-1", c.passed ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300" : "bg-rose-50 text-rose-700")}>
                  {c.passed ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}{t(`exams.check.${c.code}`)}</span>)}</div>
                {p.stats.issues?.map((i: any, k: number) => <p key={k} className="mt-2 text-sm text-amber-700">⚠ {i.message} {i.suggestion && <span className="text-slate-500">– {i.suggestion}</span>}</p>)}
              </Card>
              <Card title={p.name} actions={<><Tabs value={tab} onChange={setTab} items={[{ value: "calendar", label: t("exams.calendar") }, { value: "list", label: t("exams.scheduleRooms") }, { value: "invigilators", label: t("exams.invigilators") }]} />
                {can("planner") && <button className="btn-ghost p-2" onClick={() => setDel(p)}><Trash2 className="h-4 w-4" /></button>}</>}>
                <div className="no-print mb-4 flex flex-wrap gap-3">
                  <ExportButtons label={t("exams.schedule")} path={`/api/export/exam_schedule?plan_id=${p.id}`} />
                  <ExportButtons label={t("nav.rooms")} path={`/api/export/exam_rooms?plan_id=${p.id}`} formats={["pdf", "xlsx"]} print={false} />
                  <ExportButtons label={t("exams.invigilators")} path={`/api/export/invigilators?plan_id=${p.id}`} formats={["pdf", "xlsx"]} print={false} />
                  <ExportButtons label={t("exams.attendance")} path={`/api/export/attendance?plan_id=${p.id}`} formats={["pdf", "docx", "xlsx"]} />
                </div>
                {tab === "calendar" && (
                  <FullCalendar plugins={[dayGridPlugin]} locales={[frLocale, arLocale]} locale={i18n.language === "en" ? "en" : i18n.language} direction={i18n.language === "ar" ? "rtl" : "ltr"} initialView="dayGridMonth" initialDate={p.start_date} firstDay={6} height="auto"
                    headerToolbar={{ left: "prev,next", center: "title", right: "" }} hiddenDays={[5]}
                    events={p.exams.map((e: any) => ({ title: `${e.start} ${e.module_code}`, start: e.date, backgroundColor: LEVEL_COLOR[e.level], borderColor: LEVEL_COLOR[e.level] }))} />
                )}
                {tab === "list" && (
                  <DataTable rows={p.exams} searchKeys={(e: any) => `${e.module_code} ${e.module_name} ${e.rooms.map((r: any) => r.room).join(" ")}`} columns={[
                    { key: "date", label: t("common.date"), render: (e: any) => <span className="whitespace-nowrap">{t(`daysShort.${e.weekday}`)} {e.date}</span> },
                    { key: "start", label: t("timetable.time"), render: (e: any) => `${e.start}–${e.end}` },
                    { key: "module_code", label: t("exams.exam"), render: (e: any) => <div><Badge tone="indigo">{e.level}</Badge> <b>{e.module_code}</b> <span className="text-xs text-slate-500">{e.module_name}</span></div> },
                    { key: "students", label: t("sections.students") },
                    { key: "rooms", label: t("exams.roomsInv"), render: (e: any) => <div className="space-y-0.5 text-xs">{e.rooms.map((r: any) => <div key={r.room}><b>{r.room}</b> ({r.students}/{r.capacity}) – {r.invigilators.map((i: any) => i.name).join(", ")}</div>)}</div> },
                  ]} />
                )}
                {tab === "invigilators" && (
                  <DataTable rows={inv.data || []} searchKeys={(t: any) => t.teacher} columns={[
                    { key: "teacher", label: t("exams.invigilator"), render: (t: any) => <b>{t.teacher}</b> },
                    { key: "count", label: t("exams.dutiesCol") },
                    { key: "duties", label: t("exams.schedule"), render: (t: any) => <div className="flex flex-wrap gap-1">{t.duties.map((d: any, i: number) => <Badge key={i} tone={d.role === "chief" ? "teal" : "slate"}>{d.date.slice(5)} {d.start} {d.module} · {d.room}</Badge>)}</div> },
                  ]} />
                )}
              </Card>
            </>
          )}
        </div>
      </div>
      <Confirm open={!!del} onClose={() => setDel(null)} danger title={t("exams.delete")} confirmLabel={t("common.delete")} text={t("exams.deleteText", { x: del?.name })}
        onConfirm={async () => { await api.del(`/api/exams/plans/${del.id}`); setSel(null); plans.reload(); }} />
    </div>
  );
}
