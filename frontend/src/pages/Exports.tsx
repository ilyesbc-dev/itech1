import { useTranslation } from "react-i18next";
import { FileDown, ShieldCheck } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import ExportButtons from "../components/ExportButtons";
import { Badge, Card, DataTable, PageHeader, useAsync } from "../components/ui";

export default function Exports() {
  const { t } = useTranslation();
  const { version } = useApp();
  const hist = useAsync(() => api.get("/api/export/history"), [version]);
  return (
    <div className="space-y-6">
      <PageHeader icon={<FileDown className="h-6 w-6" />} title={t("nav.exports")} subtitle={t("exports.subtitle")} />
      <div className="grid gap-4 md:grid-cols-4">
        {[["pdf", "PDF"], ["xlsx", "Excel"], ["docx", "Word"], ["csv", "CSV"]].map(([k, l]) => (
          <Card key={k}><p className="text-lg font-bold">{l}</p><p className="text-xs text-slate-500">{t(`exports.fmt.${k}`)}</p></Card>
        ))}
      </div>
      <Card title={t("exports.quick")} subtitle={t("exports.quickSub")}>
        <div className="grid gap-3 md:grid-cols-2">
          <ExportButtons label={t("reports.fullList")} path="/api/export/timetable?kind=all" />
          <ExportButtons label={t("reports.sectionTt")} path="/api/export/timetable?kind=group" />
          <ExportButtons label={t("reports.teacherTt")} path="/api/export/timetable?kind=teacher" />
          <ExportButtons label={t("reports.optReport")} path="/api/export/report?x=1" />
        </div>
        <p className="mt-3 text-xs text-slate-500">{t("exports.moreInReports")}</p>
      </Card>
      <Card title={t("exports.history")} icon={<ShieldCheck className="h-4 w-4" />} subtitle={t("exports.historySub")}>
        <DataTable rows={hist.data || []} searchKeys={(r: any) => `${r.filename} ${r.kind} ${r.user}`} columns={[
          { key: "ts", label: t("common.date"), render: (r: any) => <span dir="ltr">{r.ts.replace("T", " ")}</span> },
          { key: "filename", label: t("exports.file") },
          { key: "fmt", label: t("exports.format"), render: (r: any) => <Badge>{r.fmt.toUpperCase()}</Badge> },
          { key: "user", label: t("users.user") },
          { key: "sha256", label: "SHA-256", render: (r: any) => <span className="font-mono text-[10px]" dir="ltr">{r.sha256.slice(0, 20)}…</span> }]} />
      </Card>
    </div>
  );
}
