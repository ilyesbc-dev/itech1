import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Activity, AlertTriangle, BarChart3, ListChecks, BrainCircuit, CheckCircle2, CircleStop, Cpu, FlaskConical, Gauge, GitCompare, Layers,
  Lightbulb, Play, RotateCcw, Scale, ShieldCheck, Sparkles, Target, Timer, Trash2, XCircle, Zap } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import TimetableView from "../components/TimetableView";
import { Badge, Card, Confirm, cx, Empty, errMsg, Loading, PageHeader, Progress, Stat, statusTone, Tabs, useAsync, useToast } from "../components/ui";

const PHASES = ["loading", "teachers", "baseline", "solving", "validating", "diagnosing", "done"];

export function useVersions() {
  const { version } = useApp();
  const versions = useAsync(() => api.get("/api/timetables"), [version]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  useEffect(() => {
    if (!selectedId && versions.data?.length) {
      const act = versions.data.find((x: any) => x.is_active && x.mode === "normal") || versions.data[0];
      setSelectedId(act.id);
    }
  }, [versions.data]);
  const detail = useAsync(() => selectedId ? api.get(`/api/timetables/${selectedId}`) : Promise.resolve(null), [selectedId, version]);
  return { versions, selectedId, setSelectedId, detail };
}

export function VersionStrip({ versions, selectedId, setSelectedId }: any) {
  const { t } = useTranslation();
  return (
    <Card title={t("generator.versions")} icon={<Layers className="h-4 w-4" />} subtitle={t("generator.versionsSub")}>
      {versions.loading && !versions.data ? <Loading /> : !versions.data?.length ? (
        <Empty title={t("generator.noTimetable")} icon={<BrainCircuit className="h-10 w-10" />}>{t("generator.noTimetableText")}</Empty>
      ) : (
        <div className="flex gap-2 overflow-x-auto pb-1 scrollbar-thin">
          {versions.data.map((v: any) => (
            <button key={v.id} onClick={() => setSelectedId(v.id)}
              className={cx("min-w-[220px] rounded-xl border p-3 text-start text-xs transition",
                v.id === selectedId ? "border-brand-400 bg-brand-50/60 ring-2 ring-brand-500/20 dark:bg-brand-500/10" : "border-slate-200 hover:border-slate-300 dark:border-white/10")}>
              <div className="flex items-center justify-between"><span className="font-bold">#{v.id}</span>
                <span className="flex gap-1">{v.is_active && <Badge tone="green">{t("generator.active")}</Badge>}{v.mode === "ramadan" && <Badge tone="violet">{t("nav.ramadan")}</Badge>}<Badge tone={statusTone(v.status)}>{t(`status.${v.status}`, { defaultValue: v.status })}</Badge></span></div>
              <p className="mt-1 truncate font-medium text-slate-700 dark:text-slate-200">{v.name}</p>
              <p className="mt-1 text-slate-500">{t("generator.versionLine", { s: v.scheduled, r: v.required, o: v.objective ?? "–", time: v.time_s })}</p>
            </button>
          ))}
        </div>
      )}
    </Card>
  );
}

export function KpiRow({ tt, st, dash }: { tt: any; st: any; dash: any }) {
  const { t } = useTranslation();
  const base = st.baseline?.evaluation?.weighted_objective;
  return (
    <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
      <Stat label={t("generator.kStatus")} value={<Badge tone={statusTone(tt.status)} className="text-sm">{t(`status.${tt.status}`, { defaultValue: tt.status })}</Badge>}
        hint={st.proven_optimal ? t("generator.proven") : t("generator.gap", { n: st.gap_pct ?? "–" })} icon={<Target className="h-5 w-5" />} />
      <Stat label={t("dashboard.scheduled")} value={`${st.scheduled_sessions}/${st.required_sessions}`} hint={t("generator.unscheduledN", { n: st.unscheduled_sessions })}
        icon={<CheckCircle2 className="h-5 w-5" />} tone={st.unscheduled_sessions ? "amber" : "green"} />
      <Stat label={t("dashboard.conflicts")} value={st.validation?.conflicts ?? "–"} hint={t("dashboard.conflictsHint")} icon={<ShieldCheck className="h-5 w-5" />} tone={st.validation?.conflicts ? "red" : "green"} />
      <Stat label={t("dashboard.time")} value={`${st.total_time_s}s`} hint={t("generator.cpsat", { s: st.solver?.wall_time_s, w: st.solver?.workers })} icon={<Timer className="h-5 w-5" />} tone="violet" />
      <Stat label={t("dashboard.objective")} value={st.evaluation?.weighted_objective ?? "–"} hint={t("generator.baselineN", { n: base })} icon={<Gauge className="h-5 w-5" />} tone="teal"
        trend={base ? <Badge tone="green">{t("dashboard.vsGreedy", { n: Math.round(100 * (1 - st.evaluation.weighted_objective / base)) })}</Badge> : null} />
      <Stat label={t("dashboard.roomUtil")} value={`${dash?.timetable?.room_utilization_pct ?? "–"}%`} hint={t("dashboard.seatFill", { n: dash?.timetable?.seat_utilization_pct ?? "–" })} icon={<Layers className="h-5 w-5" />} />
      <Stat label={t("generator.variables")} value={st.solver?.decision_variables?.toLocaleString()} hint={t("generator.constraintsN", { n: st.solver?.constraints?.toLocaleString() })} icon={<Cpu className="h-5 w-5" />} tone="indigo" />
      <Stat label={t("generator.hard")} value={`${st.validation?.checks?.filter((c: any) => c.passed).length}/${st.validation?.checks?.length}`}
        hint={t("generator.hardHint")} icon={<ShieldCheck className="h-5 w-5" />} tone={st.validation?.hard_constraints_ok ? "green" : "red"} />
    </div>
  );
}

export default function Generator() {
  const { t } = useTranslation();
  const { meta, settings, can, version } = useApp();
  const toast = useToast();
  const [weights, setWeights] = useState<Record<string, number>>({ ...settings.weights });
  const [period, setPeriod] = useState(settings.institution.current_period || "odd");
  const [timeLimit, setTimeLimit] = useState(30);
  const [workers, setWorkers] = useState(4);
  const [rest, setRest] = useState(settings.rest_day.policy);
  const [restDay, setRestDay] = useState(settings.rest_day.preferred?.[0] || "SAT");
  const [strict, setStrict] = useState(false);
  const [warm, setWarm] = useState(true);
  const [counterfactual, setCounterfactual] = useState(true);
  const [name, setName] = useState("");
  const [job, setJob] = useState<any>(null);
  const { versions, selectedId, setSelectedId, detail } = useVersions();
  const [confirmDel, setConfirmDel] = useState<any>(null);
  const timer = useRef<any>(null);

  const dash = useAsync(() => selectedId ? api.get(`/api/dashboard?timetable_id=${selectedId}`) : Promise.resolve(null), [selectedId, version]);

  const poll = (id: string) => {
    clearInterval(timer.current);
    timer.current = setInterval(async () => {
      try {
        const j = await api.get(`/api/jobs/${id}`);
        setJob(j);
        if (j.state === "done") {
          clearInterval(timer.current);
          toast("success", t("generator.finished", { id: j.timetable_id }));
          setSelectedId(j.timetable_id); versions.reload();
        } else if (j.state === "error") { clearInterval(timer.current); toast("error", j.error); }
      } catch (e) { clearInterval(timer.current); }
    }, 700);
  };
  useEffect(() => () => clearInterval(timer.current), []);

  const start = async () => {
    try {
      const j = await api.post("/api/timetables/generate", {
        name: name || undefined, period, time_limit: timeLimit, workers, weights, rest_policy: rest,
        preferred_rest_days: [restDay], strict, warm_start: warm, counterfactual,
      });
      setJob(j); poll(j.id);
    } catch (e) { toast("error", errMsg(e)); }
  };
  const stop = async () => { if (job) { await api.post(`/api/jobs/${job.id}/stop`); toast("info", t("generator.stopping")); } };
  const running = job && (job.state === "running" || job.state === "queued");
  const phaseIdx = job ? PHASES.indexOf(job.phase) : -1;
  const trace = (job?.trace || []).map((p: any) => ({ ...p, soft: p.soft_objective, sched: p.scheduled }));

  const tt = detail.data;
  const st = tt?.stats;
  const activate = async () => { try { await api.post(`/api/timetables/${tt.id}/activate`); toast("success", t("generator.activated")); versions.reload(); detail.reload(); } catch (e) { toast("error", errMsg(e)); } };
  const del = async (t: any) => { try { await api.del(`/api/timetables/${t.id}`); toast("success", t("common.deleted")); setSelectedId(null); versions.reload(); } catch (e) { toast("error", errMsg(e)); } };

  return (
    <div>
      <PageHeader icon={<BrainCircuit className="h-6 w-6" />} title={t("nav.generator")}
        subtitle={t("generator.subtitle")}
        actions={<><Badge tone="indigo">OR-Tools CP-SAT</Badge><Badge tone="teal">{t("generator.badgeLexico")}</Badge><Badge tone="slate">{t("generator.badgeCpu")}</Badge></>} />

      <div className="grid gap-6 xl:grid-cols-[380px_1fr]">
        {/* ---------------- configuration ---------------- */}
        <div className="space-y-6">
          <Card title={t("generator.controls")} icon={<Play className="h-4 w-4" />} subtitle={t("generator.controlsSub")}>
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <label><span className="label">{t("generator.period")}</span>
                  <select className="input" value={period} onChange={(e) => setPeriod(e.target.value)}>
                    <option value="odd">{t("common.odd")}</option><option value="even">{t("common.even")}</option></select></label>
                <label><span className="label">{t("generator.workers")}</span>
                  <select className="input" value={workers} onChange={(e) => setWorkers(+e.target.value)}>
                    {[1, 2, 4, 6, 8].map((w) => <option key={w} value={w}>{w}</option>)}</select></label>
              </div>
              <label className="block"><span className="label">{t("generator.timeLimit", { n: timeLimit })}</span>
                <input type="range" min={5} max={180} step={5} value={timeLimit} onChange={(e) => setTimeLimit(+e.target.value)} className="w-full accent-brand-600" /></label>
              <div className="grid grid-cols-2 gap-3">
                <label><span className="label">{t("generator.restPolicy")}</span>
                  <select className="input" value={rest} onChange={(e) => setRest(e.target.value)}>
                    <option value="prefer">{t("generator.restPrefer")}</option><option value="fixed">{t("generator.restFixed")}</option><option value="free">{t("generator.restFree")}</option></select></label>
                <label><span className="label">{t("generator.restDay")}</span>
                  <select className="input" value={restDay} onChange={(e) => setRestDay(e.target.value)} disabled={rest === "free"}>
                    {meta.days.map((d: string) => <option key={d} value={d}>{t(`days.${d}`)}</option>)}</select></label>
              </div>
              <div className="space-y-2 text-sm">
                <Toggle checked={warm} onChange={setWarm} label={t("generator.warm")} />
                <Toggle checked={counterfactual} onChange={setCounterfactual} label={t("generator.counterfactual")} />
                <Toggle checked={strict} onChange={setStrict} label={t("generator.strict")} />
              </div>
              <input className="input" placeholder={t("generator.versionName")} value={name} onChange={(e) => setName(e.target.value)} maxLength={160} />
              {running ? (
                <button className="btn-danger w-full py-2.5" onClick={stop}><CircleStop className="h-4 w-4" />{t("generator.stop")}</button>
              ) : (
                <button className="btn-primary w-full py-2.5 text-[15px]" onClick={start} disabled={!can("planner")}>
                  <Sparkles className="h-4 w-4" />{t("generator.generate")}</button>
              )}
              {!can("planner") && <p className="text-xs text-slate-500">{t("generator.viewerNo")}</p>}
            </div>
          </Card>

          <Card title={t("generator.priorities")} icon={<Scale className="h-4 w-4" />} subtitle={t("generator.prioritiesSub")}
            actions={<button className="btn-ghost px-2 py-1 text-xs" onClick={() => setWeights({ ...settings.weights })}><RotateCcw className="h-3.5 w-3.5" />{t("common.reset")}</button>}>
            <div className="space-y-3.5">
              {Object.entries(weights).filter(([k]) => k !== "stability").map(([k, v]) => (
                <div key={k}>
                  <div className="flex items-center justify-between text-xs"><span className="font-semibold text-slate-700 dark:text-slate-200">{t(`weights.${k}.label`)}</span>
                    <span className="tabular-nums text-slate-500">{v}</span></div>
                  <input type="range" min={0} max={30} value={v} onChange={(e) => setWeights({ ...weights, [k]: +e.target.value })} className="w-full accent-teal-600" />
                  <p className="text-[11px] text-slate-400">{t(`weights.${k}.info`)}</p>
                </div>
              ))}
            </div>
          </Card>
        </div>

        {/* ---------------- progress & results ---------------- */}
        <div className="min-w-0 space-y-6">
          {job && (
            <Card title={<span className="flex items-center gap-2">{t("generator.progress")} <Badge tone={statusTone(job.state)}>{t(`jobState.${job.state}`)}</Badge></span>}
              icon={<Activity className="h-4 w-4" />} subtitle={t(`generator.phase.${job.phase}`, { defaultValue: job.message })}>
              <div className="mb-4 flex flex-wrap gap-1.5">
                {PHASES.map((p, i) => (
                  <span key={p} className={cx("chip py-1", i < phaseIdx || job.state === "done" ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300"
                    : i === phaseIdx ? "bg-brand-600 text-white animate-pulseglow" : "bg-slate-100 text-slate-400 dark:bg-white/5")}>{i + 1}. {t(`generator.phase.${p}`)}</span>
                ))}
              </div>
              <div className="mb-1 flex justify-between text-xs text-slate-500"><span>{t("generator.elapsed", { n: job.elapsed_s })}</span><span>{t("generator.limit", { n: job.time_limit })}</span></div>
              <Progress value={job.state === "done" ? 100 : (100 * job.elapsed_s) / ((job.time_limit || 30) * 1.3 + 5)} />
              {trace.length > 0 && (
                <div className="mt-4 grid gap-4 lg:grid-cols-2">
                  <div className="h-48" dir="ltr"><p className="mb-1 text-xs font-semibold text-slate-500">{t("generator.phase1")}</p>
                    <ResponsiveContainer><AreaChart data={trace}><CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                      <XAxis dataKey="t" fontSize={10} tickFormatter={(v: number) => `${Math.round(v)}s`} /><YAxis fontSize={10} domain={["auto", "auto"]} /><Tooltip />
                      <Area type="stepAfter" dataKey="sched" name={t("dashboard.scheduled")} stroke="#0d9488" fill="#0d948833" isAnimationActive={false} /></AreaChart></ResponsiveContainer></div>
                  <div className="h-48" dir="ltr"><p className="mb-1 text-xs font-semibold text-slate-500">{t("generator.phase2")}</p>
                    <ResponsiveContainer><LineChart data={trace.filter((p: any) => p.search_phase === "optimisation")}><CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                      <XAxis dataKey="t" fontSize={10} tickFormatter={(v: number) => `${Math.round(v)}s`} /><YAxis fontSize={10} /><Tooltip /><Legend wrapperStyle={{ fontSize: 11 }} />
                      <Line type="stepAfter" dataKey="objective" name={t("charts.objective")} stroke="#4f46e5" dot={false} strokeWidth={2} isAnimationActive={false} />
                      <Line type="stepAfter" dataKey="bound" name={t("charts.bound")} stroke="#94a3b8" dot={false} strokeDasharray="4 3" isAnimationActive={false} /></LineChart></ResponsiveContainer></div>
                </div>
              )}
            </Card>
          )}

          <VersionStrip versions={versions} selectedId={selectedId} setSelectedId={setSelectedId} />

          {selectedId && detail.loading && !tt ? <Loading /> : tt && st && (
            <>
              <KpiRow tt={tt} st={st} dash={dash.data} />
              <div className="no-print flex flex-wrap items-center gap-2">
                <button className="btn-outline" onClick={() => (window.location.hash = "/results")}><BarChart3 className="h-4 w-4" />{t("nav.results")}</button>
                <button className="btn-outline" onClick={() => (window.location.hash = "/conflicts")}><ListChecks className="h-4 w-4" />{t("nav.conflicts")}</button>
                <div className="flex-1" />
                {can("planner") && !tt.is_active && <button className="btn-teal" onClick={activate} disabled={!st.validation?.hard_constraints_ok}><Zap className="h-4 w-4" />{t("generator.activate")}</button>}
                {can("planner") && !tt.is_active && <button className="btn-outline" onClick={() => setConfirmDel(tt)}><Trash2 className="h-4 w-4" />{t("common.delete")}</button>}
              </div>
              <Card title={tt.name} subtitle={t("generator.ttSummary", { n: tt.sessions.length, d: tt.days.length, s: tt.slots.length })}>
                {tt.sessions.length ? <TimetableView tt={tt} onChanged={() => { detail.reload(); dash.reload(); }} /> : <Empty title={t("generator.noSessions")}>{t("generator.noSessionsText")}</Empty>}
              </Card>
            </>
          )}
        </div>
      </div>
      <Confirm open={!!confirmDel} onClose={() => setConfirmDel(null)} danger title={t("generator.deleteTitle")}
        text={t("generator.deleteText", { id: confirmDel?.id, name: confirmDel?.name })} onConfirm={() => del(confirmDel)} confirmLabel={t("common.delete")} />
    </div>
  );
}

function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <label className="flex cursor-pointer items-center justify-between gap-3">
      <span className="text-slate-600 dark:text-slate-300">{label}</span>
      <button type="button" onClick={() => onChange(!checked)} className={cx("relative h-5 w-9 rounded-full transition", checked ? "bg-teal-600" : "bg-slate-300 dark:bg-white/20")}>
        <span className={cx("absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all", checked ? "left-[18px]" : "left-0.5")} />
      </button>
    </label>
  );
}

export function Validation({ st }: { st: any }) {
  const { t } = useTranslation();
  const v = st.validation;
  if (!v) return <Empty title={t("conflicts.noValidation")} />;
  return (
    <Card title={t("conflicts.verification")} icon={<ShieldCheck className="h-4 w-4" />} subtitle={t("conflicts.verificationSub")}
      actions={<Badge tone={v.hard_constraints_ok ? "green" : "red"}>{v.hard_constraints_ok ? t("conflicts.allOk") : t("conflicts.violations")}</Badge>}>
      <div className="grid gap-2 md:grid-cols-2">
        {v.checks.map((c: any) => (
          <div key={c.code} className={cx("rounded-xl border p-3", c.passed ? "border-emerald-200/70 bg-emerald-50/40 dark:border-emerald-500/20 dark:bg-emerald-500/5" : "border-rose-200 bg-rose-50/60 dark:border-rose-500/20 dark:bg-rose-500/5")}>
            <div className="flex items-start gap-2">
              {c.passed ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />}
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium"><span className="me-1.5 font-mono text-xs text-slate-400">{c.code}</span>{t(`checks.${c.code}`)}</p>
                {!c.passed && <p className="text-xs text-rose-700 dark:text-rose-300">{t("conflicts.nViolations", { n: c.violations })}</p>}
                {c.examples?.slice(0, 3).map((e: string, i: number) => <p key={i} className="truncate text-xs text-slate-500" dir="auto">• {e}</p>)}
              </div>
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

export function Diagnostics({ st }: { st: any }) {
  const { t } = useTranslation();
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title={t("conflicts.feasibility")} icon={<FlaskConical className="h-4 w-4" />} subtitle={t("conflicts.feasibilitySub")}>
        {!st.issues?.length ? <p className="flex items-center gap-2 text-sm text-emerald-600"><CheckCircle2 className="h-4 w-4" />{t("conflicts.noBottleneck")}</p> : (
          <ul className="space-y-2">{st.issues.map((i: any, k: number) => (
            <li key={k} className="rounded-xl border border-amber-200 bg-amber-50/50 p-3 text-sm dark:border-amber-500/20 dark:bg-amber-500/5">
              <div className="flex items-center gap-2"><Badge tone={i.severity === "error" ? "red" : "amber"}>{i.code}</Badge><b>{i.entity}</b></div>
              <p className="mt-1" dir="auto">{i.message}</p>{i.suggestion && <p className="mt-1 flex items-start gap-1 text-xs text-slate-500" dir="auto"><Lightbulb className="mt-0.5 h-3.5 w-3.5 text-amber-500" />{i.suggestion}</p>}
            </li>))}</ul>
        )}
      </Card>
      <Card title={t("conflicts.unscheduled")} icon={<AlertTriangle className="h-4 w-4" />} subtitle={t("conflicts.unscheduledSub")}>
        {!st.unscheduled?.length ? <p className="flex items-center gap-2 text-sm text-emerald-600"><CheckCircle2 className="h-4 w-4" />{t("conflicts.allScheduled")}</p> : (
          <ul className="space-y-2">{st.unscheduled.map((u: any, k: number) => (
            <li key={k} className="rounded-xl bg-slate-50 p-3 text-sm dark:bg-white/5"><p className="font-mono text-xs text-slate-500" dir="ltr">{u.unit_key} · {u.type}</p><p className="mt-1" dir="auto">{u.reason}</p></li>
          ))}</ul>
        )}
        {st.counterfactual?.length > 0 && (
          <div className="mt-4"><p className="label">{t("conflicts.counterfactual")}</p>
            <table className="w-full text-sm"><tbody>{st.counterfactual.map((c: any) => (
              <tr key={c.family} className="border-t border-slate-100 dark:border-white/5"><td className="py-1.5">{t(`conflicts.family.${c.family}`)}</td>
                <td className="py-1.5"><Badge tone={c.verdict === "blocking" ? "red" : "green"}>{t(`conflicts.${c.verdict === "blocking" ? "blocking" : "notBlocking"}`)}</Badge></td>
                <td className="py-1.5 text-end text-slate-500">{t("conflicts.moreSessions", { n: c.additional_sessions })}</td></tr>))}</tbody></table>
          </div>
        )}
      </Card>
    </div>
  );
}

export function Comparison({ st, weights }: { st: any; weights: any }) {
  const { t } = useTranslation();
  const ev = st.evaluation?.terms || {};
  const bt = st.baseline?.evaluation?.terms || {};
  const data = Object.keys({ ...ev, ...bt }).map((k) => ({ term: t(`weights.${k}.label`), CP_SAT: (ev[k] || 0) * (weights?.[k] || 0), Baseline: (bt[k] || 0) * (weights?.[k] || 0) }));
  const rows: [string, any, any][] = [
    [t("dashboard.scheduled"), st.scheduled_sessions, st.baseline.scheduled],
    [t("results.weighted"), st.evaluation?.weighted_objective, st.baseline.evaluation.weighted_objective],
    [t("results.hardOk"), st.validation?.hard_constraints_ok ? t("common.yes") : t("common.no"), st.baseline.hard_constraints_ok ? t("common.yes") : `${t("common.no")} (${st.baseline.failed_checks.join(", ")})`],
    [t("results.time"), `${st.solver.wall_time_s}s`, `${st.baseline.time_s}s`]];
  return (
    <Card title={t("results.comparison")} icon={<GitCompare className="h-4 w-4" />} subtitle={t("results.comparisonSub")}>
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="h-72" dir="ltr"><ResponsiveContainer><BarChart data={data} layout="vertical" margin={{ left: 40 }}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.2} /><XAxis type="number" fontSize={10} /><YAxis type="category" dataKey="term" fontSize={11} width={130} />
          <Tooltip /><Legend wrapperStyle={{ fontSize: 11 }} /><Bar dataKey="Baseline" name={t("results.greedy")} fill="#cbd5e1" radius={[0, 4, 4, 0]} /><Bar dataKey="CP_SAT" name="CP-SAT" fill="#4f46e5" radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer></div>
        <table className="text-sm"><thead><tr><th /><th className="pb-1 text-start text-[10px] uppercase text-slate-400">CP-SAT</th><th className="pb-1 text-start text-[10px] uppercase text-slate-400">{t("results.greedy")}</th></tr></thead>
          <tbody>{rows.map(([l, a, b]) => (
            <tr key={l} className="border-b border-slate-100 dark:border-white/5"><td className="py-2 text-slate-500">{l}</td><td className="py-2 font-semibold text-brand-600">{String(a)}</td><td className="py-2 text-slate-500">{String(b)}</td></tr>))}</tbody></table>
      </div>
    </Card>
  );
}

export function Performance({ st }: { st: any }) {
  const { t } = useTranslation();
  const s = st.solver || {};
  const rows: [string, any][] = [[t("perf.variables"), s.variables], [t("perf.decision"), s.decision_variables], [t("perf.constraints"), s.constraints], [t("perf.sessions"), s.sessions],
    [t("perf.phase1"), `${s.phase1_s}s`], [t("perf.wall"), `${s.wall_time_s}s`], [t("perf.build"), `${s.build_time_s}s`],
    [t("perf.conflicts"), s.conflicts?.toLocaleString()], [t("perf.branches"), s.branches?.toLocaleString()], [t("generator.workers"), s.workers],
    [t("perf.memory"), `${s.peak_rss_mb} MB`], [t("perf.bound"), st.best_bound], [t("perf.gap"), `${st.gap_pct ?? "–"}%`],
    [t("perf.teacherStage"), `${st.teacher_stage?.status} · ${st.teacher_stage?.time_s}s · ${st.teacher_stage?.assigned}/${st.teacher_stage?.units}`]];
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title={t("perf.title")} icon={<Cpu className="h-4 w-4" />} subtitle={t("perf.subtitle")}>
        <table className="w-full text-sm"><tbody>{rows.map(([l, v]) => (
          <tr key={l} className="border-b border-slate-100 dark:border-white/5"><td className="py-2 text-slate-500">{l}</td><td className="py-2 text-end font-medium tabular-nums" dir="ltr">{v ?? "–"}</td></tr>))}</tbody></table>
      </Card>
      <Card title={t("perf.trajectory")} icon={<Activity className="h-4 w-4" />} subtitle={t("perf.trajectorySub")}>
        <div className="h-72" dir="ltr"><ResponsiveContainer><LineChart data={(st.trace || []).filter((p: any) => p.phase === "optimisation")}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.2} /><XAxis dataKey="t" fontSize={10} tickFormatter={(v: number) => `${Math.round(v)}s`} /><YAxis fontSize={10} /><Tooltip /><Legend wrapperStyle={{ fontSize: 11 }} />
          <Line type="stepAfter" dataKey="objective" name={t("charts.objective")} stroke="#4f46e5" strokeWidth={2} dot={false} />
          <Line type="stepAfter" dataKey="bound" name={t("charts.bound")} stroke="#94a3b8" strokeDasharray="4 3" dot={false} /></LineChart></ResponsiveContainer></div>
        <p className="mt-2 text-xs text-slate-500">{t("perf.solutions", { n: (st.trace || []).length, t: (st.trace || []).find((p: any) => p.scheduled === st.required_sessions)?.t ?? "–" })}</p>
      </Card>
    </div>
  );
}
