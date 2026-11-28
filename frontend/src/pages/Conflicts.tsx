import { useTranslation } from "react-i18next";
import { ListChecks, RefreshCw } from "lucide-react";
import { api } from "../api";
import { Loading, PageHeader, useToast, errMsg } from "../components/ui";
import { Diagnostics, useVersions, Validation, VersionStrip } from "./Generator";

export default function Conflicts() {
  const { t } = useTranslation();
  const toast = useToast();
  const v = useVersions();
  const tt = v.detail.data;
  const revalidate = async () => { try { const r = await api.post(`/api/timetables/${tt.id}/validate`); toast(r.validation.hard_constraints_ok ? "success" : "warning", t("conflicts.revalidated", { n: r.validation.total_violations })); v.detail.reload(); } catch (e) { toast("error", errMsg(e)); } };
  return (
    <div className="space-y-6">
      <PageHeader icon={<ListChecks className="h-6 w-6" />} title={t("nav.conflicts")} subtitle={t("conflicts.subtitle")}
        actions={tt ? <button className="btn-outline" onClick={revalidate}><RefreshCw className="h-4 w-4" />{t("conflicts.revalidate")}</button> : null} />
      <VersionStrip {...v} />
      {v.detail.loading && !tt ? <Loading /> : tt && tt.stats && (<><Validation st={tt.stats} /><Diagnostics st={tt.stats} /></>)}
    </div>
  );
}
