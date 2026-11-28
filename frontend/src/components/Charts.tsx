import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useTranslation } from "react-i18next";
import { CheckCircle2, XCircle } from "lucide-react";
import { Card } from "./ui";

export const PALETTE = ["#4f46e5", "#0d9488", "#d97706", "#7c3aed", "#0ea5e9", "#e11d48"];
const TYPE_FILL: Record<string, string> = { LECTURE_HALL: "#4f46e5", TD_ROOM: "#0d9488", TP_ROOM: "#d97706", LAB: "#7c3aed" };
const ax = { fontSize: 10 };

export function RoomUtilChart({ t: tt, className }: { t: any; className?: string }) {
  const { t } = useTranslation();
  return (
    <Card title={t("charts.roomUtil")} subtitle={t("charts.roomUtilSub")} className={className}>
      <div className="h-72" dir="ltr"><ResponsiveContainer><BarChart data={tt.room_utilization}>
        <CartesianGrid strokeDasharray="3 3" opacity={0.2} /><XAxis dataKey="room" {...ax} angle={-40} textAnchor="end" height={55} interval={0} /><YAxis unit="%" {...ax} />
        <Tooltip formatter={(v: any, _n: any, p: any) => [`${v}% (${p.payload.used}/${p.payload.slots})`, t("charts.utilisation")]} />
        <Bar dataKey="pct" radius={[4, 4, 0, 0]}>{tt.room_utilization.map((r: any, i: number) => <Cell key={i} fill={TYPE_FILL[r.type] || "#64748b"} />)}</Bar>
      </BarChart></ResponsiveContainer></div>
    </Card>
  );
}

export function RoomTypeChart({ t: tt }: { t: any }) {
  const { t } = useTranslation();
  return (
    <Card title={t("charts.byType")}>
      <div className="h-72" dir="ltr"><ResponsiveContainer><PieChart>
        <Pie data={tt.room_type_utilization.map((x: any) => ({ ...x, name: t(`roomType.${x.type}`) }))} dataKey="used" nameKey="name" innerRadius={55} outerRadius={90} paddingAngle={3}>
          {tt.room_type_utilization.map((_: any, i: number) => <Cell key={i} fill={PALETTE[i]} />)}</Pie>
        <Tooltip formatter={(v: any, n: any, p: any) => [`${v} · ${p.payload.pct}%`, n]} /><Legend wrapperStyle={{ fontSize: 11 }} />
      </PieChart></ResponsiveContainer></div>
    </Card>
  );
}

export function TeacherLoadChart({ t: tt, className }: { t: any; className?: string }) {
  const { t } = useTranslation();
  return (
    <Card title={t("charts.teacherLoad")} subtitle={t("charts.teacherLoadSub")} className={className}>
      <div className="h-72" dir="ltr"><ResponsiveContainer><BarChart data={tt.teacher_workload}>
        <CartesianGrid strokeDasharray="3 3" opacity={0.2} /><XAxis dataKey="short" fontSize={9} angle={-50} textAnchor="end" height={70} interval={0} /><YAxis unit="h" {...ax} />
        <Tooltip labelFormatter={(_, p: any) => p?.[0]?.payload?.teacher} /><Legend wrapperStyle={{ fontSize: 11 }} />
        <Bar dataKey="hours" name={t("charts.assigned")} fill="#4f46e5" radius={[4, 4, 0, 0]} /><Bar dataKey="capacity_hours" name={t("charts.capacity")} fill="#cbd5e1" radius={[4, 4, 0, 0]} />
      </BarChart></ResponsiveContainer></div>
    </Card>
  );
}

export function DailyChart({ t: tt }: { t: any }) {
  const { t } = useTranslation();
  return (
    <Card title={t("charts.daily")}>
      <div className="h-72" dir="ltr"><ResponsiveContainer><BarChart data={tt.daily.map((d: any) => ({ ...d, day: t(`daysShort.${d.day}`) }))}>
        <CartesianGrid strokeDasharray="3 3" opacity={0.2} /><XAxis dataKey="day" fontSize={11} /><YAxis {...ax} /><Tooltip /><Legend wrapperStyle={{ fontSize: 11 }} />
        {tt.by_slot.map((s: any, i: number) => <Bar key={i} dataKey={`slot${i}`} name={s.slot} stackId="a" fill={PALETTE[i % PALETTE.length]} />)}
      </BarChart></ResponsiveContainer></div>
    </Card>
  );
}

export function GroupLoadChart({ t: tt, className }: { t: any; className?: string }) {
  const { t } = useTranslation();
  return (
    <Card title={t("charts.groupLoad")} subtitle={t("charts.groupLoadSub")} className={className}>
      <div className="h-72" dir="ltr"><ResponsiveContainer><BarChart data={tt.group_workload}>
        <CartesianGrid strokeDasharray="3 3" opacity={0.2} /><XAxis dataKey="group" fontSize={9} angle={-40} textAnchor="end" height={70} interval={0} /><YAxis {...ax} />
        <Tooltip formatter={(v: any, _n: any, p: any) => [t("charts.groupTip", { h: v, d: p.payload.days, rest: p.payload.rest_day ? t(`days.${p.payload.rest_day}`) : "—" }), ""]} />
        <Bar dataKey="hours" fill="#0d9488" radius={[4, 4, 0, 0]} />
      </BarChart></ResponsiveContainer></div>
    </Card>
  );
}

export function PerfChart({ trace, className }: { trace: any[]; className?: string }) {
  const { t } = useTranslation();
  return (
    <Card title={t("charts.perf")} subtitle={t("charts.perfSub")} className={className}>
      <div className="h-72" dir="ltr"><ResponsiveContainer><LineChart data={(trace || []).filter((p: any) => p.phase === "optimisation")}>
        <CartesianGrid strokeDasharray="3 3" opacity={0.2} /><XAxis dataKey="t" {...ax} tickFormatter={(v: number) => `${Math.round(v)}s`} /><YAxis {...ax} /><Tooltip /><Legend wrapperStyle={{ fontSize: 11 }} />
        <Line type="stepAfter" dataKey="objective" name={t("charts.objective")} stroke="#4f46e5" strokeWidth={2} dot={false} />
        <Line type="stepAfter" dataKey="bound" name={t("charts.bound")} stroke="#94a3b8" strokeDasharray="4 3" dot={false} />
      </LineChart></ResponsiveContainer></div>
    </Card>
  );
}

export function ConstraintChips({ checks }: { checks: any[] }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap gap-2">
      {(checks || []).map((ch: any) => (
        <span key={ch.code} title={t(`checks.${ch.code}`)} className={`chip py-1 ${ch.passed ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300" : "bg-rose-50 text-rose-700"}`}>
          {ch.passed ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}{ch.code} {t(`checks.${ch.code}`)}</span>
      ))}
    </div>
  );
}
