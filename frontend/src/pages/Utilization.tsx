import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Activity, Map, Table2 } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { DailyChart, GroupLoadChart, RoomTypeChart, RoomUtilChart, TeacherLoadChart } from "../components/Charts";
import { Empty, Loading, PageHeader, Tabs, useAsync } from "../components/ui";
import { Matrix, OccupancyMap } from "./Rooms";

export default function Utilization() {
  const { t } = useTranslation();
  const { version } = useApp();
  const [tab, setTab] = useState<"map" | "matrix" | "charts">("map");
  const dash = useAsync(() => api.get("/api/dashboard"), [version]);
  return (
    <div>
      <PageHeader icon={<Activity className="h-6 w-6" />} title={t("nav.utilization")} subtitle={t("util.subtitle")}
        actions={<Tabs value={tab} onChange={setTab} items={[
          { value: "map", label: <span className="inline-flex items-center gap-1"><Map className="h-3.5 w-3.5" />{t("util.map")}</span> },
          { value: "matrix", label: <span className="inline-flex items-center gap-1"><Table2 className="h-3.5 w-3.5" />{t("util.matrix")}</span> },
          { value: "charts", label: t("util.charts") }]} />} />
      {tab === "map" && <OccupancyMap />}
      {tab === "matrix" && <Matrix />}
      {tab === "charts" && (dash.loading && !dash.data ? <Loading /> : !dash.data?.timetable ? <Empty title={t("common.generateFirst")} /> : (
        <div className="grid gap-6 xl:grid-cols-3">
          <RoomUtilChart t={dash.data.timetable} className="xl:col-span-2" /><RoomTypeChart t={dash.data.timetable} />
          <TeacherLoadChart t={dash.data.timetable} className="xl:col-span-2" /><DailyChart t={dash.data.timetable} />
          <GroupLoadChart t={dash.data.timetable} className="xl:col-span-3" />
        </div>
      ))}
    </div>
  );
}
