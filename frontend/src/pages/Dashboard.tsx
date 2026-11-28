import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, BookOpen, BrainCircuit, Building2, CalendarCheck2, CheckCircle2, DoorOpen, GraduationCap, ShieldCheck, Timer, Users, XCircle } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import Assistant from "../components/Assistant";
import { ConstraintChips, DailyChart, GroupLoadChart, PerfChart, RoomTypeChart, RoomUtilChart, TeacherLoadChart } from "../components/Charts";
import { Badge, Card, Empty, Loading, Stat, statusTone, useAsync } from "../components/ui";

export default function Dashboard() {
  const { t } = useTranslation();
  const { version, user } = useApp();
  const { data, loading } = useAsync(() => api.get("/api/dashboard"), [version]);
  const tree = useAsync(() => api.get("/api/sections/tree"), [version]);
  const suggestions = useMemo(() => {
    const out: string[] = [];
    const tt = data?.timetable;
    if (data && !tt) out.push(t("assistant.sugg.generate"));
    if (tt && (tt.stats.unscheduled_sessions || tt.conflicts)) out.push(t("assistant.sugg.conflicts"));
    const empty = (tree.data || []).find((p: any) => p.groups.some((g: any) => g.sections.some((s: any) => s.enrolled === 0)) && p.students > 0);
    if (empty) out.push(t("assistant.sugg.distribute", { level: empty.level, program: empty.program, n: empty.groups.reduce((a: number, g: any) => a + g.sections.length, 0) }));
    return out.slice(0, 2);
  }, [data, tree.data, t]);

  if (loading && !data) return <Loading />;
  if (!data) return null;
  const c = data.counts;
  const tt = data.timetable;
  const improvement = tt?.stats?.baseline?.evaluation?.weighted_objective
    ? Math.round(100 * (1 - tt.stats.evaluation.weighted_objective / Math.max(1, tt.stats.baseline.evaluation.weighted_objective))) : null;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">{t("dashboard.hello", { name: user?.full_name || user?.username })}</h1>
          <p className="mt-1 text-sm text-slate-500">{t("dashboard.subtitle")}</p>
        </div>
        <button className="btn-primary" onClick={() => (window.location.hash = "/generator")}><BrainCircuit className="h-4 w-4" />{t("nav.generator")}</button>
      </div>

      <Assistant suggestions={suggestions} />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Stat label={t("dashboard.groups")} value={c.groups} hint={t("dashboard.studentsCount", { n: c.students })} icon={<Users className="h-5 w-5" />} />
        <Stat label={t("dashboard.teachers")} value={c.teachers} hint={t("dashboard.staff")} icon={<GraduationCap className="h-5 w-5" />} tone="teal" />
        <Stat label={t("dashboard.modules")} value={c.modules} hint={t("dashboard.programsCount", { n: c.programs })} icon={<BookOpen className="h-5 w-5" />} tone="violet" />
        <Stat label={t("dashboard.rooms")} value={c.rooms} hint={t("dashboard.teachingRooms", { n: c.teaching_rooms })} icon={<Building2 className="h-5 w-5" />} tone="amber" />
        <Stat label={t("dashboard.occupied")} value={tt ? tt.rooms_used : "–"} hint={tt ? t("dashboard.unusedRooms", { n: tt.rooms_unused, total: tt.rooms_in_pool }) : t("dashboard.noTimetable")} icon={<DoorOpen className="h-5 w-5" />} />
        <Stat label={t("dashboard.roomUtil")} value={tt ? `${tt.room_utilization_pct}%` : "–"} hint={tt ? t("dashboard.seatFill", { n: tt.seat_utilization_pct }) : ""} icon={<CalendarCheck2 className="h-5 w-5" />} tone="green" />
      </div>
      {!tt ? (
        <Empty title={t("dashboard.emptyTitle")} icon={<BrainCircuit className="h-10 w-10" />}>{t("dashboard.emptyText")}</Empty>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
            <Stat label={t("dashboard.status")} value={<Badge tone={statusTone(tt.status)} className="text-sm">{t(`status.${tt.status}`, { defaultValue: tt.status })}</Badge>} hint={tt.name} icon={<BrainCircuit className="h-5 w-5" />} />
            <Stat label={t("dashboard.scheduled")} value={tt.stats.scheduled_sessions} hint={t("dashboard.ofRequired", { n: tt.stats.required_sessions })} icon={<CheckCircle2 className="h-5 w-5" />} tone="green" />
            <Stat label={t("dashboard.unscheduled")} value={tt.stats.unscheduled_sessions} hint={t("dashboard.explained")} icon={<AlertTriangle className="h-5 w-5" />} tone={tt.stats.unscheduled_sessions ? "amber" : "green"} />
            <Stat label={t("dashboard.conflicts")} value={tt.conflicts} hint={t("dashboard.conflictsHint")} icon={tt.conflicts ? <XCircle className="h-5 w-5" /> : <ShieldCheck className="h-5 w-5" />} tone={tt.conflicts ? "red" : "green"} />
            <Stat label={t("dashboard.time")} value={`${tt.stats.total_time_s}s`} hint={`CP-SAT ${tt.stats.solver?.wall_time_s}s`} icon={<Timer className="h-5 w-5" />} tone="violet" />
            <Stat label={t("dashboard.objective")} value={tt.stats.evaluation?.weighted_objective} hint={improvement !== null ? t("dashboard.vsGreedy", { n: improvement }) : ""} icon={<BrainCircuit className="h-5 w-5" />} tone="teal" />
          </div>
          <div className="grid gap-6 xl:grid-cols-3">
            <RoomUtilChart t={tt} className="xl:col-span-2" />
            <RoomTypeChart t={tt} />
            <TeacherLoadChart t={tt} className="xl:col-span-2" />
            <DailyChart t={tt} />
            <GroupLoadChart t={tt} className="xl:col-span-2" />
            <PerfChart trace={tt.stats.trace} />
          </div>
          <Card title={t("dashboard.constraints")} subtitle={t("dashboard.constraintsSub")}><ConstraintChips checks={tt.validation?.checks} /></Card>
        </>
      )}
    </div>
  );
}
