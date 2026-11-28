import { useState } from "react";
import { useTranslation } from "react-i18next";
import { FileBarChart2, FileOutput, FileSpreadsheet, Users } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import ExportButtons from "../components/ExportButtons";
import { Card, Field, PageHeader, useAsync } from "../components/ui";

export default function Reports() {
  const { t } = useTranslation();
  const { version } = useApp();
  const tts = useAsync(() => api.get("/api/timetables"), [version]);
  const groups = useAsync(() => api.get("/api/groups"), []);
  const teachers = useAsync(() => api.get("/api/teachers"), []);
  const rooms = useAsync(() => api.get("/api/rooms"), []);
  const plans = useAsync(() => api.get("/api/exams/plans"), [version]);
  const [tid, setTid] = useState("");
  const [gid, setGid] = useState("");
  const [tch, setTch] = useState("");
  const [rid, setRid] = useState("");
  const [pid, setPid] = useState("");
  const tq = tid ? `&timetable_id=${tid}` : "";
  const plan = pid || plans.data?.[0]?.id;
  return (
    <div>
      <PageHeader icon={<FileOutput className="h-6 w-6" />} title={t("nav.reports")} subtitle={t("reports.subtitle")} />
      <Card className="mb-6">
        <Field label={t("reports.version")}><select className="input max-w-lg" value={tid} onChange={(e) => setTid(e.target.value)}>
          <option value="">{t("reports.activeTt")}</option>{tts.data?.map((x: any) => <option key={x.id} value={x.id}>#{x.id} {x.name} ({t(`status.${x.status}`, { defaultValue: x.status })}{x.is_active ? `, ${t("generator.active")}` : ""})</option>)}</select></Field>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={t("reports.sectionTt")} icon={<Users className="h-4 w-4" />}>
          <div className="space-y-3"><select className="input" value={gid} onChange={(e) => setGid(e.target.value)}><option value="">{t("reports.allSections")}</option>{groups.data?.map((g: any) => <option key={g.id} value={g.id}>{g.label}</option>)}</select>
            <ExportButtons path={`/api/export/timetable?kind=group${gid ? `&entity_id=${gid}` : ""}${tq}`} /></div>
        </Card>
        <Card title={t("reports.teacherTt")} icon={<Users className="h-4 w-4" />}>
          <div className="space-y-3"><select className="input" value={tch} onChange={(e) => setTch(e.target.value)}><option value="">{t("reports.allTeachers")}</option>{teachers.data?.map((x: any) => <option key={x.id} value={x.id}>{x.full_name}</option>)}</select>
            <ExportButtons path={`/api/export/timetable?kind=teacher${tch ? `&entity_id=${tch}` : ""}${tq}`} /></div>
        </Card>
        <Card title={t("reports.roomTt")} icon={<FileSpreadsheet className="h-4 w-4" />}>
          <div className="space-y-3"><select className="input" value={rid} onChange={(e) => setRid(e.target.value)}><option value="">{t("reports.allRooms")}</option>{rooms.data?.filter((r: any) => !r.type.includes("OFFICE")).map((r: any) => <option key={r.id} value={r.id}>{r.code}</option>)}</select>
            <ExportButtons path={`/api/export/timetable?kind=room${rid ? `&entity_id=${rid}` : ""}${tq}`} /></div>
        </Card>
        <Card title={t("reports.department")} icon={<FileBarChart2 className="h-4 w-4" />}>
          <div className="space-y-3">
            <ExportButtons label={t("reports.fullList")} path={`/api/export/timetable?kind=all${tq}`} />
            <ExportButtons label={t("reports.optReport")} path={`/api/export/report?x=1${tq}`} />
            <ExportButtons label={t("reports.moduleList")} path="/api/export/modules" />
            <div className="flex flex-wrap items-center gap-2"><select className="input w-56" value={gid} onChange={(e) => setGid(e.target.value)}><option value="">{t("reports.studentList")}</option>{groups.data?.map((g: any) => <option key={g.id} value={g.id}>{g.label}</option>)}</select>
              {gid && <ExportButtons path={`/api/export/students?group_id=${gid}`} />}</div>
          </div>
        </Card>
        <Card title={t("reports.examDocs")} icon={<FileOutput className="h-4 w-4" />} className="lg:col-span-2">
          {!plans.data?.length ? <p className="text-sm text-slate-500">{t("reports.examFirst")}</p> : (
            <div className="space-y-3">
              <select className="input max-w-lg" value={plan} onChange={(e) => setPid(e.target.value)}>{plans.data.map((p: any) => <option key={p.id} value={p.id}>#{p.id} {p.name}</option>)}</select>
              <div className="grid gap-3 md:grid-cols-2">
                <ExportButtons label={t("exams.schedule")} path={`/api/export/exam_schedule?plan_id=${plan}`} />
                <ExportButtons label={t("exams.invigilators")} path={`/api/export/invigilators?plan_id=${plan}`} />
                <ExportButtons label={t("reports.roomAlloc")} path={`/api/export/exam_rooms?plan_id=${plan}`} />
                <ExportButtons label={t("exams.attendance")} path={`/api/export/attendance?plan_id=${plan}`} />
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
