import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Plus, Save, Settings as Cog } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { LanguageSwitcher } from "../components/Layout";
import { Card, cx, errMsg, Field, PageHeader, Tabs, useToast } from "../components/ui";

export default function SettingsPage() {
  const { t } = useTranslation();
  const [tab, setTab] = useState<"institution" | "schedule">("institution");
  return (
    <div>
      <PageHeader icon={<Cog className="h-6 w-6" />} title={t("nav.settings")} subtitle={t("settings.subtitle")}
        actions={<Tabs value={tab} onChange={setTab} items={[{ value: "institution", label: t("settings.institution") }, { value: "schedule", label: t("settings.slots") }]} />} />
      {tab === "institution" ? <Institution /> : <Schedule />}
    </div>
  );
}

function Institution() {
  const { t } = useTranslation();
  const { settings, can, refreshSettings } = useApp();
  const toast = useToast();
  const [f, setF] = useState({ ...settings.institution });
  const [rest, setRest] = useState({ ...settings.rest_day });
  const save = async () => {
    try { await api.put("/api/settings/institution", f); await api.put("/api/settings/rest_day", rest); toast("success", t("common.saved")); refreshSettings(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <Card title={t("settings.institutionTitle")} subtitle={t("settings.institutionSub")}>
        <div className="grid gap-4 md:grid-cols-2">
          <Field label={t("settings.university")}><input className="input" value={f.university} onChange={(e) => setF({ ...f, university: e.target.value })} /></Field>
          <Field label={t("settings.faculty")}><input className="input" value={f.faculty} onChange={(e) => setF({ ...f, faculty: e.target.value })} /></Field>
          <Field label={t("settings.department")}><input className="input" value={f.department} onChange={(e) => setF({ ...f, department: e.target.value })} /></Field>
          <Field label={t("common.academicYear")}><input className="input" value={f.academic_year} onChange={(e) => setF({ ...f, academic_year: e.target.value })} /></Field>
          <Field label={t("settings.period")}><select className="input" value={f.current_period} onChange={(e) => setF({ ...f, current_period: e.target.value })}><option value="odd">{t("common.odd")}</option><option value="even">{t("common.even")}</option></select></Field>
          <Field label={t("settings.semesterStart")}><input type="date" className="input" value={f.semester_start} onChange={(e) => setF({ ...f, semester_start: e.target.value })} /></Field>
          <Field label={t("generator.restPolicy")}><select className="input" value={rest.policy} onChange={(e) => setRest({ ...rest, policy: e.target.value })}><option value="prefer">{t("generator.restPrefer")}</option><option value="fixed">{t("generator.restFixed")}</option><option value="free">{t("generator.restFree")}</option></select></Field>
          <Field label={t("generator.restDay")}><select className="input" value={rest.preferred[0]} onChange={(e) => setRest({ ...rest, preferred: [e.target.value] })}>{["SAT", "SUN", "MON", "TUE", "WED", "THU"].map((d) => <option key={d} value={d}>{t(`days.${d}`)}</option>)}</select></Field>
        </div>
        {can("admin") && <button className="btn-primary mt-4" onClick={save}><Save className="h-4 w-4" />{t("common.save")}</button>}
      </Card>
      <Card title={t("common.language")} subtitle={t("settings.languageSub")}><LanguageSwitcher /></Card>
    </div>
  );
}

function Schedule() {
  const { t } = useTranslation();
  const { settings, can, refreshSettings } = useApp();
  const toast = useToast();
  const [ts, setTs] = useState<any>(JSON.parse(JSON.stringify(settings.timeslots_normal)));
  const save = async () => {
    try { await api.put("/api/settings/timeslots_normal", ts); toast("success", t("settings.slotsSaved")); refreshSettings(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  const days = ["SAT", "SUN", "MON", "TUE", "WED", "THU"];
  return (
    <Card title={t("settings.slotsTitle")} subtitle={t("settings.slotsSub")}>
      <div className="grid gap-4 md:grid-cols-3">
        <Field label={t("settings.opening")}><input type="time" className="input" value={ts.opening} onChange={(e) => setTs({ ...ts, opening: e.target.value })} /></Field>
        <Field label={t("settings.closing")}><input type="time" className="input" value={ts.closing} onChange={(e) => setTs({ ...ts, closing: e.target.value })} /></Field>
        <Field label={t("settings.studyDays")}><div className="flex flex-wrap gap-1">{days.map((d) => <button key={d} type="button" onClick={() => setTs({ ...ts, days: ts.days.includes(d) ? ts.days.filter((x: string) => x !== d) : days.filter((x) => [...ts.days, d].includes(x)) })}
          className={cx("chip cursor-pointer py-1", ts.days.includes(d) ? "bg-brand-600 text-white" : "bg-slate-100 dark:bg-white/10")}>{t(`daysShort.${d}`)}</button>)}<span className="chip bg-rose-100 py-1 text-rose-700">{t("settings.fridayOff")}</span></div></Field>
      </div>
      <div className="mt-4 space-y-2">
        {ts.slots.map((s: any, i: number) => (
          <div key={i} className="flex flex-wrap items-center gap-2">
            <span className="w-20 text-xs text-slate-400">{t("settings.slotN", { n: i + 1 })}</span>
            <input type="time" className="input w-32" value={s.start} onChange={(e) => { const x = [...ts.slots]; x[i] = { ...s, start: e.target.value }; setTs({ ...ts, slots: x }); }} />
            <span>–</span>
            <input type="time" className="input w-32" value={s.end} onChange={(e) => { const x = [...ts.slots]; x[i] = { ...s, end: e.target.value }; setTs({ ...ts, slots: x }); }} />
            <input type="number" className="input w-20" title={t("settings.penalty")} value={ts.slot_penalty?.[i] ?? 0} onChange={(e) => { const p = [...(ts.slot_penalty || ts.slots.map(() => 0))]; p[i] = +e.target.value; setTs({ ...ts, slot_penalty: p }); }} />
            <span className="text-xs text-slate-400">{t("settings.penalty")}</span>
            <button className="btn-ghost text-xs text-rose-600" onClick={() => setTs({ ...ts, slots: ts.slots.filter((_: any, j: number) => j !== i), slot_penalty: (ts.slot_penalty || []).filter((_: any, j: number) => j !== i) })}>{t("common.remove")}</button>
          </div>
        ))}
        <button className="btn-outline text-xs" onClick={() => setTs({ ...ts, slots: [...ts.slots, { start: "17:00", end: "18:30" }], slot_penalty: [...(ts.slot_penalty || []), 3] })}><Plus className="h-3.5 w-3.5" />{t("settings.addSlot")}</button>
      </div>
      {can("admin") && <button className="btn-primary mt-4" onClick={save}><Save className="h-4 w-4" />{t("settings.saveSlots")}</button>}
    </Card>
  );
}
