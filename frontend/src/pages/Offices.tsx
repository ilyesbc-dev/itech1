import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DoorClosed, UserMinus, UserPlus } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { Badge, Card, errMsg, Loading, PageHeader, Progress, useAsync, useToast } from "../components/ui";

const MAX = 3; // a teacher office accommodates at most three teachers (enforced by the backend too)

export default function Offices() {
  const { t } = useTranslation();
  const { can, version } = useApp();
  const toast = useToast();
  const rooms = useAsync(() => api.get("/api/rooms"), [version]);
  const teachers = useAsync(() => api.get("/api/teachers"), [version]);
  const [pick, setPick] = useState<Record<number, string>>({});
  const offices = (rooms.data || []).filter((r: any) => r.type === "TEACHER_OFFICE" && r.own);
  const unassigned = (teachers.data || []).filter((x: any) => !x.office_id);
  const assign = async (teacher: any, office_id: number | null) => {
    const body = { ...teacher, office_id };
    for (const k of ["id", "full_name", "qualifications"]) delete body[k];
    try { await api.put(`/api/teachers/${teacher.id}`, body); toast("success", t("common.saved")); teachers.reload(); rooms.reload(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  if (rooms.loading && !rooms.data) return <Loading />;
  return (
    <div>
      <PageHeader icon={<DoorClosed className="h-6 w-6" />} title={t("nav.offices")} subtitle={t("offices.subtitle", { n: offices.length, u: unassigned.length })} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {offices.map((o: any) => {
          const occ = (teachers.data || []).filter((x: any) => x.office_id === o.id);
          return (
            <Card key={o.id} title={o.code} subtitle={t("rooms.locationValue", { b: o.building, f: o.floor })}>
              <div className="mb-2 flex items-center justify-between text-xs"><span>{t("offices.occupancy", { n: occ.length })}</span><Badge tone={occ.length >= MAX ? "amber" : "green"}>{occ.length >= MAX ? t("offices.full") : t("offices.free", { n: MAX - occ.length })}</Badge></div>
              <Progress value={(100 * occ.length) / MAX} tone={occ.length >= MAX ? "amber" : "teal"} />
              <ul className="mt-3 space-y-1 text-sm">{occ.map((x: any) => (
                <li key={x.id} className="flex items-center justify-between gap-2"><span className="truncate">{x.full_name}</span>
                  {can("planner") && <button className="btn-ghost p-1 text-rose-600" title={t("offices.remove")} onClick={() => assign(x, null)}><UserMinus className="h-3.5 w-3.5" /></button>}</li>))}</ul>
              {can("planner") && occ.length < MAX && (
                <div className="mt-3 flex gap-1.5">
                  <select className="input py-1 text-xs" value={pick[o.id] || ""} onChange={(e) => setPick({ ...pick, [o.id]: e.target.value })}>
                    <option value="">{t("offices.assign")}</option>{unassigned.map((x: any) => <option key={x.id} value={x.id}>{x.full_name}</option>)}</select>
                  <button className="btn-outline px-2 py-1" disabled={!pick[o.id]} onClick={() => assign(teachers.data.find((x: any) => x.id === +pick[o.id]), o.id)}><UserPlus className="h-3.5 w-3.5" /></button>
                </div>
              )}
            </Card>
          );
        })}
      </div>
    </div>
  );
}
