import { useTranslation } from "react-i18next";
import { BarChart3, Zap } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { Loading, PageHeader, useAsync, useToast, errMsg } from "../components/ui";
import { Comparison, KpiRow, Performance, useVersions, VersionStrip } from "./Generator";

export default function Results() {
  const { t } = useTranslation();
  const { can } = useApp();
  const toast = useToast();
  const v = useVersions();
  const dash = useAsync(() => v.selectedId ? api.get(`/api/dashboard?timetable_id=${v.selectedId}`) : Promise.resolve(null), [v.selectedId]);
  const tt = v.detail.data;
  const activate = async () => { try { await api.post(`/api/timetables/${tt.id}/activate`); toast("success", t("generator.activated")); v.versions.reload(); v.detail.reload(); } catch (e) { toast("error", errMsg(e)); } };
  return (
    <div className="space-y-6">
      <PageHeader icon={<BarChart3 className="h-6 w-6" />} title={t("nav.results")} subtitle={t("results.subtitle")}
        actions={tt && can("planner") && !tt.is_active ? <button className="btn-teal" onClick={activate} disabled={!tt.stats?.validation?.hard_constraints_ok}><Zap className="h-4 w-4" />{t("generator.activate")}</button> : null} />
      <VersionStrip {...v} />
      {v.detail.loading && !tt ? <Loading /> : tt && tt.stats && (
        <>
          <KpiRow tt={tt} st={tt.stats} dash={dash.data} />
          {tt.stats.baseline && <Comparison st={tt.stats} weights={tt.weights} />}
          {tt.stats.solver && <Performance st={tt.stats} />}
        </>
      )}
    </div>
  );
}
