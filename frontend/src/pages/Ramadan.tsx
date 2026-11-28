import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { ArrowRight, Clock, MoonStar, RefreshCcw, Save, Sparkles } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import TimetableView from "../components/TimetableView";
import { Badge, Card, Empty, errMsg, Field, Loading, PageHeader, Progress, Spinner, statusTone, useAsync, useToast } from "../components/ui";

export default function Ramadan() {
  const { t } = useTranslation();
  const { can, version, refreshSettings } = useApp();
  const toast = useToast();
  const info = useAsync(() => api.get("/api/ramadan"), [version]);
  const [cfg, setCfg] = useState<any>(null);
  const [preview, setPreview] = useState<any[]>([]);
  const [job, setJob] = useState<any>(null);
  const [sel, setSel] = useState<number | null>(null);
  const [limit, setLimit] = useState(30);
  const timer = useRef<any>(null);
  useEffect(() => { if (info.data && !cfg) setCfg({ ...info.data.config }); if (info.data?.ramadan_timetables?.length && !sel) setSel(info.data.ramadan_timetables[0].id); }, [info.data]);
  useEffect(() => {
    if (!cfg) return;
    api.post("/api/settings/compute-slots", { opening: cfg.opening, closing: cfg.closing, session_minutes: cfg.session_minutes, break_minutes: cfg.break_minutes })
      .then(setPreview).catch(() => setPreview([]));
  }, [cfg?.opening, cfg?.closing, cfg?.session_minutes, cfg?.break_minutes]);
  useEffect(() => () => clearInterval(timer.current), []);
  const tt = useAsync(() => sel ? api.get(`/api/timetables/${sel}`) : Promise.resolve(null), [sel, version]);

  const saveCfg = async () => {
    try { await api.put("/api/ramadan/config", { opening: cfg.opening, closing: cfg.closing, session_minutes: +cfg.session_minutes, break_minutes: +cfg.break_minutes, start_date: cfg.start_date, end_date: cfg.end_date });
      toast("success", t("ramadan.saved", { n: preview.length })); info.reload(); refreshSettings(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  const generate = async () => {
    try {
      const j = await api.post(`/api/ramadan/generate?time_limit=${limit}`);
      setJob(j);
      timer.current = setInterval(async () => {
        const s = await api.get(`/api/jobs/${j.id}`); setJob(s);
        if (s.state === "done") { clearInterval(timer.current); toast("success", t("ramadan.generated")); info.reload(); setSel(s.timetable_id); }
        if (s.state === "error") { clearInterval(timer.current); toast("error", s.error); }
      }, 800);
    } catch (e) { toast("error", errMsg(e)); }
  };
  if (!info.data || !cfg) return <Loading />;
  const st = tt.data?.stats;
  return (
    <div>
      <PageHeader icon={<MoonStar className="h-6 w-6" />} title={t("nav.ramadan")} subtitle={t("ramadan.subtitle")} />
      <div className="grid gap-6 xl:grid-cols-[400px_1fr]">
        <div className="space-y-6">
          <Card title={t("ramadan.config")} icon={<Clock className="h-4 w-4" />}>
            <div className="grid grid-cols-2 gap-3">
              <Field label={t("settings.opening")}><input type="time" className="input" value={cfg.opening} onChange={(e) => setCfg({ ...cfg, opening: e.target.value })} /></Field>
              <Field label={t("settings.closing")}><input type="time" className="input" value={cfg.closing} onChange={(e) => setCfg({ ...cfg, closing: e.target.value })} /></Field>
              <Field label={t("ramadan.session")}><input type="number" className="input" min={30} max={180} step={5} value={cfg.session_minutes} onChange={(e) => setCfg({ ...cfg, session_minutes: +e.target.value })} /></Field>
              <Field label={t("ramadan.break")}><input type="number" className="input" min={0} max={60} step={5} value={cfg.break_minutes} onChange={(e) => setCfg({ ...cfg, break_minutes: +e.target.value })} /></Field>
              <Field label={t("ramadan.starts")}><input type="date" className="input" value={cfg.start_date} onChange={(e) => setCfg({ ...cfg, start_date: e.target.value })} /></Field>
              <Field label={t("ramadan.ends")}><input type="date" className="input" value={cfg.end_date} onChange={(e) => setCfg({ ...cfg, end_date: e.target.value })} /></Field>
            </div>
            <div className="mt-4 grid grid-cols-[1fr_auto_1fr] items-start gap-2 text-xs">
              <div><p className="label">{t("ramadan.normal")}</p>{info.data.normal_slots.map((s: any) => <div key={s.start} className="mb-1 rounded-lg bg-slate-100 px-2 py-1 dark:bg-white/5">{s.start}–{s.end}</div>)}</div>
              <ArrowRight className="mt-6 h-4 w-4 text-slate-400 rtl:rotate-180" />
              <div><p className="label">{t("ramadan.recalculated")}</p>{preview.map((s: any) => <div key={s.start} className="mb-1 rounded-lg bg-violet-100 px-2 py-1 text-violet-800 dark:bg-violet-500/15 dark:text-violet-200">{s.start}–{s.end}</div>)}
                {!preview.length && <p className="text-rose-600">{t("ramadan.noSlot")}</p>}</div>
            </div>
            {can("planner") && <button className="btn-outline mt-4 w-full" onClick={saveCfg}><Save className="h-4 w-4" />{t("ramadan.saveConfig")}</button>}
          </Card>
          <Card title={t("ramadan.generate")} icon={<Sparkles className="h-4 w-4" />} subtitle={t("ramadan.derived")}>
            {!info.data.normal_active ? <p className="text-sm text-amber-600">{t("ramadan.activateFirst")}</p> : (
              <div className="space-y-3 text-sm">
                <p>{t("ramadan.source")} <b>#{info.data.normal_active.id}</b> {info.data.normal_active.name}</p>
                <p className="text-xs text-slate-500">{t("ramadan.explain")}</p>
                <Field label={t("generator.timeLimit", { n: limit })}><input type="range" min={5} max={120} step={5} value={limit} onChange={(e) => setLimit(+e.target.value)} className="w-full accent-violet-600" /></Field>
                <button className="btn-primary w-full" disabled={!can("planner") || job?.state === "running"} onClick={generate}>
                  {job?.state === "running" ? <><Spinner />{t(`generator.phase.${job.phase}`, { defaultValue: job.message })}</> : <><RefreshCcw className="h-4 w-4" />{t("ramadan.recalc")}</>}</button>
                {job?.state === "running" && <Progress value={(100 * job.elapsed_s) / (limit * 1.3 + 5)} />}
              </div>
            )}
          </Card>
        </div>
        <div className="min-w-0 space-y-6">
          {info.data.ramadan_timetables.length === 0 ? <Empty title={t("ramadan.empty")} icon={<MoonStar className="h-10 w-10" />}>{t("ramadan.emptyText")}</Empty> : (
            <>
              <div className="flex flex-wrap gap-2">{info.data.ramadan_timetables.map((x: any) => (
                <button key={x.id} onClick={() => setSel(x.id)} className={`rounded-xl border px-3 py-2 text-start text-xs ${x.id === sel ? "border-violet-400 bg-violet-50 dark:bg-violet-500/10" : "border-slate-200 dark:border-white/10"}`}>
                  <b>#{x.id}</b> {x.name} <Badge tone={statusTone(x.status)}>{t(`status.${x.status}`, { defaultValue: x.status })}</Badge> {x.is_active && <Badge tone="green">{t("generator.active")}</Badge>}</button>))}</div>
              {tt.data && st && (
                <>
                  <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
                    {[[t("ramadan.sessions"), `${st.scheduled_sessions}/${st.required_sessions}`], [t("ramadan.preserved"), `${st.teacher_stage?.preserved_from_reference ?? "–"}/${st.teacher_stage?.units}`],
                      [t("ramadan.changes"), st.evaluation?.terms?.stability ?? 0], [t("generator.hard"), st.validation?.hard_constraints_ok ? t("conflicts.allOk") : t("conflicts.violations")]].map(([l, v]) => (
                      <div key={l as string} className="card p-4"><p className="label">{l}</p><p className="text-xl font-bold">{v}</p></div>))}
                  </div>
                  <Card title={tt.data.name} subtitle={tt.data.slots.map((s: any) => `${s.start}–${s.end}`).join(" · ")}><TimetableView tt={tt.data} onChanged={tt.reload} /></Card>
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
