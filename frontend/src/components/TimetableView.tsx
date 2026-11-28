import { useEffect, useMemo, useRef, useState } from "react";
import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import dayGridPlugin from "@fullcalendar/daygrid";
import interactionPlugin from "@fullcalendar/interaction";
import { ArrowRightLeft, CalendarDays, Grid3x3, MousePointerClick, Printer, Search, Sparkles, UserRoundCog } from "lucide-react";
import { useTranslation } from "react-i18next";
import frLocale from "@fullcalendar/core/locales/fr";
import arLocale from "@fullcalendar/core/locales/ar";
import { api, TYPE_COLOR } from "../api";
import { useApp } from "../context";
import { Badge, cx, errMsg, Loading, Modal, Tabs, useToast } from "./ui";

// A fixed reference week (Saturday → Thursday; Friday hidden) used to display the weekly pattern.
const REF: Record<string, string> = { SAT: "2026-11-28", SUN: "2026-11-29", MON: "2026-11-30", TUE: "2026-12-01", WED: "2026-12-02", THU: "2026-12-03", FRI: "2026-12-04" };
const REV: Record<string, string> = Object.fromEntries(Object.entries(REF).map(([k, v]) => [v, k]));

const localIso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export type Kind = "all" | "group" | "teacher" | "room" | "level";

export default function TimetableView({ tt, onChanged, initialKind = "group" }: { tt: any; onChanged?: () => void; initialKind?: Kind }) {
  const { t, i18n } = useTranslation();
  const DAY_LABEL = (d: string) => t(`days.${d}`);
  const { can } = useApp();
  const toast = useToast();
  const [kind, setKind] = useState<Kind>(initialKind);
  const [entity, setEntity] = useState<string>("");
  const [q, setQ] = useState("");
  const [view, setView] = useState<"week" | "day" | "grid">("week");
  const [day, setDay] = useState("SUN");
  const [selected, setSelected] = useState<any>(null);
  const cal = useRef<FullCalendar>(null);

  const entities = useMemo(() => {
    const map = new Map<string, string>();
    for (const s of tt.sessions) {
      if (kind === "group") s.groups.forEach((g: any) => map.set(String(g.id), g.label));
      if (kind === "teacher") map.set(String(s.teacher_id), s.teacher);
      if (kind === "room") map.set(String(s.room_id ?? "online"), s.room);
      if (kind === "level") map.set(s.level, s.level);
    }
    return [...map.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [tt, kind]);

  useEffect(() => { if (kind !== "all" && entities.length && !entities.find(([k]) => k === entity)) setEntity(entities[0][0]); }, [entities, kind]);

  const sessions = useMemo(() => tt.sessions.filter((s: any) => {
    if (kind === "group" && !s.groups.some((g: any) => String(g.id) === entity)) return false;
    if (kind === "teacher" && String(s.teacher_id) !== entity) return false;
    if (kind === "room" && String(s.room_id ?? "online") !== entity) return false;
    if (kind === "level" && s.level !== entity) return false;
    if (q) {
      const t = `${s.module_code} ${s.module_name} ${s.teacher} ${s.room} ${s.groups.map((g: any) => g.label).join(" ")}`.toLowerCase();
      if (!t.includes(q.toLowerCase())) return false;
    }
    return true;
  }), [tt, kind, entity, q]);

  const minT = tt.slots[0]?.start || "08:00";
  const maxT = tt.slots[tt.slots.length - 1]?.end || "17:00";
  const events = sessions.map((s: any) => {
    const sl = tt.slots[s.slot];
    return {
      id: String(s.id), start: `${REF[s.day]}T${sl.start}`, end: `${REF[s.day]}T${sl.end}`,
      title: `${s.module_code} · ${s.type}`, backgroundColor: TYPE_COLOR[s.type], borderColor: TYPE_COLOR[s.type],
      extendedProps: s,
    };
  });

  const onDrop = async (info: any) => {
    const s = info.event.extendedProps;
    const d = REV[info.event.startStr.slice(0, 10)];
    const hm = info.event.startStr.slice(11, 16);
    const toMin = (x: string) => +x.slice(0, 2) * 60 + +x.slice(3, 5);
    const slot = tt.slots.reduce((best: number, sl: any, i: number) =>
      Math.abs(toMin(sl.start) - toMin(hm)) < Math.abs(toMin(tt.slots[best].start) - toMin(hm)) ? i : best, 0);
    if (!d || d === "FRI") { info.revert(); toast("error", t("timetable.friday")); return; }
    try {
      const r = await api.patch(`/api/timetables/${tt.id}/sessions/${s.id}`, { day: d, slot });
      toast("success", t("timetable.moved", { module: s.module_code, day: DAY_LABEL(d), time: tt.slots[slot].start, obj: r.evaluation.weighted_objective }));
      onChanged?.();
    } catch (e) { info.revert(); toast("error", errMsg(e)); }
  };

  const shownDays: string[] = tt.days;
  return (
    <div>
      <div className="no-print mb-4 flex flex-wrap items-center gap-2">
        <Tabs value={kind} onChange={(v) => { setKind(v); setEntity(""); }} items={[
          { value: "group", label: t("timetable.bySection") }, { value: "teacher", label: t("timetable.byTeacher") }, { value: "room", label: t("timetable.byRoom") },
          { value: "level", label: t("timetable.byLevel") }, { value: "all", label: t("timetable.all") }]} />
        {kind !== "all" && (
          <select className="input w-56" value={entity} onChange={(e) => setEntity(e.target.value)}>
            {entities.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        )}
        <div className="relative">
          <Search className="pointer-events-none absolute start-3 top-2.5 h-4 w-4 text-slate-400" />
          <input className="input w-52 ps-9" placeholder={t("timetable.filter")} value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div className="flex-1" />
        <Tabs value={view} onChange={setView} items={[
          { value: "week", label: <span className="inline-flex items-center gap-1"><CalendarDays className="h-3.5 w-3.5" />{t("timetable.week")}</span> },
          { value: "day", label: t("timetable.day") },
          { value: "grid", label: <span className="inline-flex items-center gap-1"><Grid3x3 className="h-3.5 w-3.5" />{t("timetable.grid")}</span> }]} />
        {view === "day" && (
          <select className="input w-36" value={day} onChange={(e) => setDay(e.target.value)}>
            {shownDays.map((d) => <option key={d} value={d}>{DAY_LABEL(d)}</option>)}
          </select>
        )}
        <button className="btn-outline" onClick={() => window.print()}><Printer className="h-4 w-4" />{t("common.print")}</button>
      </div>
      <div className="no-print mb-3 flex flex-wrap items-center gap-3 text-xs text-slate-500">
        {Object.entries(TYPE_COLOR).map(([k, c]) => <span key={k} className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: c }} />{t(`sessionType.${k}`)}</span>)}
        <span className="ms-auto inline-flex items-center gap-1"><MousePointerClick className="h-3.5 w-3.5" />
          {can("planner") ? t("timetable.hintPlanner") : t("timetable.hintViewer")}</span>
      </div>
      {view === "grid" ? (
        <GridTable tt={tt} sessions={sessions} onClick={setSelected} kind={kind} />
      ) : (
        <div className="rounded-xl border border-slate-200/80 p-2 dark:border-white/10">
          <FullCalendar
            key={`${view}-${day}`}
            ref={cal}
            plugins={[timeGridPlugin, dayGridPlugin, interactionPlugin]}
            initialView={view === "week" ? "timeGridWeek" : "timeGridDay"}
            initialDate={view === "day" ? REF[day] : REF.SAT}
            firstDay={6}
            hiddenDays={[5]}
            headerToolbar={false}
            locales={[frLocale, arLocale]}
            locale={i18n.language === "en" ? "en" : i18n.language}
            direction={i18n.language === "ar" ? "rtl" : "ltr"}
            allDaySlot={false}
            dayHeaderContent={(a) => (REV[localIso(a.date)] ? DAY_LABEL(REV[localIso(a.date)]) : a.text)}
            slotMinTime={minT}
            slotMaxTime={maxT}
            slotDuration="00:30:00"
            height="auto"
            expandRows
            nowIndicator={false}
            events={events}
            editable={can("planner")}
            eventDurationEditable={false}
            eventDrop={onDrop}
            eventClick={(i) => setSelected(i.event.extendedProps)}
            eventContent={(arg) => {
              const s: any = arg.event.extendedProps;
              return (
                <div className="overflow-hidden leading-tight text-white">
                  <div className="truncate text-[11px] font-bold">{s.module_code} <span className="font-medium opacity-80">{t(`sessionType.${s.type}`)}</span></div>
                  <div className="truncate text-[10px] opacity-90">{kind === "room" ? s.groups.map((g: any) => g.label).join(", ") : s.room}</div>
                  <div className="truncate text-[10px] opacity-80">{kind === "teacher" ? s.groups.map((g: any) => g.label).join(", ") : s.teacher}</div>
                </div>
              );
            }}
          />
        </div>
      )}
      {selected && <SessionModal tt={tt} s={selected} onClose={() => setSelected(null)} onChanged={() => { setSelected(null); onChanged?.(); }} />}
    </div>
  );
}

function GridTable({ tt, sessions, onClick, kind }: { tt: any; sessions: any[]; onClick: (s: any) => void; kind: Kind }) {
  const { t } = useTranslation();
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200/80 dark:border-white/10">
      <table className="w-full min-w-[900px] table-fixed border-collapse text-xs">
        <thead><tr className="bg-navy-800 text-white">
          <th className="w-24 p-2 text-start">{t("timetable.time")}</th>
          {tt.days.map((d: string) => <th key={d} className="p-2 text-start">{t(`days.${d}`)}</th>)}
        </tr></thead>
        <tbody>
          {tt.slots.map((sl: any, i: number) => (
            <tr key={i} className="border-t border-slate-100 align-top dark:border-white/5">
              <td className="bg-brand-50/60 p-2 font-semibold text-navy-800 dark:bg-white/5 dark:text-slate-200">{sl.start}<br />{sl.end}</td>
              {tt.days.map((d: string) => (
                <td key={d} className="space-y-1 p-1.5">
                  {sessions.filter((s) => s.day === d && s.slot === i).map((s) => (
                    <button key={s.id} onClick={() => onClick(s)} className="block w-full rounded-lg p-1.5 text-start text-white shadow-sm"
                      style={{ background: TYPE_COLOR[s.type] }}>
                      <div className="font-bold">{s.module_code} · {t(`sessionType.${s.type}`)}</div>
                      <div className="opacity-90">{s.room} · {kind === "teacher" ? s.groups.map((g: any) => g.label).join(", ") : s.teacher}</div>
                      {kind !== "group" && kind !== "teacher" && <div className="opacity-80">{s.groups.map((g: any) => g.label).join(", ")}</div>}
                    </button>
                  ))}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SessionModal({ tt, s, onClose, onChanged }: { tt: any; s: any; onClose: () => void; onChanged: () => void }) {
  const { t } = useTranslation();
  const { can } = useApp();
  const toast = useToast();
  const [alts, setAlts] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get(`/api/timetables/${tt.id}/sessions/${s.id}/alternatives`).then(setAlts).catch((e) => toast("error", errMsg(e))); }, [s.id]);
  const apply = async (body: any) => {
    setBusy(true);
    try {
      const r = await api.patch(`/api/timetables/${tt.id}/sessions/${s.id}`, { day: s.day, slot: s.slot, ...body });
      toast("success", t("timetable.applied", { c: r.validation.conflicts, obj: r.evaluation.weighted_objective }));
      onChanged();
    } catch (e) { toast("error", errMsg(e)); } finally { setBusy(false); }
  };
  const sl = tt.slots[s.slot];
  return (
    <Modal open onClose={onClose} wide title={<span className="flex items-center gap-2">{s.module_code} <Badge tone="indigo">{t(`sessionType.${s.type}`)}</Badge> {s.origin === "manual" && <Badge tone="amber">{t("timetable.manual")}</Badge>}</span>}>
      <div className="grid gap-3 text-sm sm:grid-cols-2">
        <Info label={t("common.module")} value={s.module_name} />
        <Info label={t("timetable.when")} value={`${t(`days.${s.day}`)} ${sl.start}–${sl.end}`} />
        <Info label={t("common.teacher")} value={s.teacher} />
        <Info label={t("common.room")} value={s.room === "Online" ? t("sessionType.ONLINE") : s.room} />
        <Info label={t("timetable.audience")} value={s.groups.map((g: any) => `${g.label} (${g.size})`).join(", ")} />
        <Info label={t("timetable.unit")} value={<span className="font-mono text-xs" dir="ltr">{s.unit_key} #{s.occurrence + 1}</span>} />
      </div>
      <div className="mt-5">
        <h4 className="mb-2 flex items-center gap-2 text-sm font-semibold"><Sparkles className="h-4 w-4 text-brand-500" />{t("timetable.alternatives")}</h4>
        {!alts ? <Loading label={t("timetable.evaluating")} /> : alts.moves.length === 0 ? (
          <p className="text-sm text-slate-500">{t("timetable.noAlternative")}</p>
        ) : (
          <div className="max-h-64 overflow-y-auto rounded-xl border border-slate-100 scrollbar-thin dark:border-white/10">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-slate-50 dark:bg-navy-900"><tr><th className="th text-start">{t("timetable.day")}</th><th className="th text-start">{t("timetable.time")}</th><th className="th text-start">{t("common.room")}</th><th className="th text-start">{t("timetable.delta")}</th><th className="th" /></tr></thead>
              <tbody>
                {alts.moves.map((m: any, i: number) => (
                  <tr key={i} className="border-t border-slate-100 dark:border-white/5">
                    <td className="td">{t(`daysShort.${m.day}`)}</td><td className="td" dir="ltr">{m.time}</td>
                    <td className="td">{m.room}{m.capacity ? <span className="text-slate-400"> · {m.capacity}</span> : null}{m.same_time && <Badge tone="teal" className="ms-1">{t("timetable.sameTime")}</Badge>}</td>
                    <td className={cx("td font-semibold tabular-nums", m.delta_objective < 0 ? "text-emerald-600" : m.delta_objective > 0 ? "text-amber-600" : "text-slate-500")}>
                      {m.delta_objective > 0 ? "+" : ""}{m.delta_objective}</td>
                    <td className="td text-end">{can("planner") && <button className="btn-outline px-2 py-1 text-xs" disabled={busy}
                      onClick={() => apply({ day: m.day, slot: m.slot, room_id: m.room_id })}><ArrowRightLeft className="h-3.5 w-3.5" />{t("common.apply")}</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {alts && (
        <div className="mt-5">
          <h4 className="mb-2 flex items-center gap-2 text-sm font-semibold"><UserRoundCog className="h-4 w-4 text-teal-500" />{t("timetable.altTeachers")}</h4>
          {alts.teachers.length === 0 ? <p className="text-sm text-slate-500">{t("timetable.noAltTeacher")}</p> : (
            <div className="flex flex-wrap gap-2">
              {alts.teachers.map((t: any) => (
                <button key={t.teacher_id} disabled={busy || !can("planner")} onClick={() => apply({ teacher_id: t.teacher_id })}
                  className="btn-outline text-xs">{t.teacher}<span className="text-slate-400">{t.load_after}/{t.capacity}</span></button>
              ))}
            </div>
          )}
        </div>
      )}
    </Modal>
  );
}

function Info({ label, value }: { label: string; value: React.ReactNode }) {
  return <div className="rounded-xl bg-slate-50 p-3 dark:bg-white/5"><p className="label">{label}</p><p className="font-medium">{value}</p></div>;
}
