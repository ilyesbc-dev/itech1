import { useState } from "react";
import { useTranslation } from "react-i18next";
import { FileUp, GraduationCap, Plus, Trash2 } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { AvailabilityGrid, ImportWizard, MultiCheck } from "../components/Editors";
import { Badge, Card, Confirm, DataTable, errMsg, Field, Loading, Modal, PageHeader, useAsync, useToast } from "../components/ui";

const EMPTY = { first_name: "", last_name: "", email: "", phone: "", grade: "MAA", specialty: "", authorized_levels: ["L1", "L2", "L3"],
  max_groups: 6, weekly_hours: 12, unavailability: {}, avoid: {}, office_id: null as number | null, qualifications: [] as any[] };

export default function Teachers() {
  const { t } = useTranslation();
  const { meta, can, version } = useApp();
  const toast = useToast();
  const teachers = useAsync(() => api.get("/api/teachers"), [version]);
  const modules = useAsync(() => api.get("/api/modules"), []);
  const rooms = useAsync(() => api.get("/api/rooms"), [version]);
  const [edit, setEdit] = useState<any>(null);
  const [del, setDel] = useState<any>(null);
  const [imp, setImp] = useState(false);
  const offices = (rooms.data || []).filter((r: any) => r.type === "TEACHER_OFFICE");

  const save = async () => {
    const { id, full_name, ...body } = edit;
    body.qualifications = (body.qualifications || []).map((q: any) => ({ module_id: q.module_id, session_types: q.session_types }));
    try {
      if (id) await api.put(`/api/teachers/${id}`, body); else await api.post("/api/teachers", body);
      toast("success", t("common.saved")); setEdit(null); teachers.reload();
    } catch (e) { toast("error", errMsg(e)); }
  };
  const remove = async (x: any) => { try { await api.del(`/api/teachers/${x.id}`); toast("success", t("common.deleted")); teachers.reload(); } catch (e) { toast("error", errMsg(e)); } };
  const setQual = (mid: number, types: string[]) => {
    const others = edit.qualifications.filter((q: any) => q.module_id !== mid);
    setEdit({ ...edit, qualifications: types.length ? [...others, { module_id: mid, session_types: types }] : others });
  };

  return (
    <div>
      <PageHeader icon={<GraduationCap className="h-6 w-6" />} title={t("nav.teachers")} subtitle={t("teachers.subtitle")}
        actions={can("planner") && <><button className="btn-outline" onClick={() => setImp(true)}><FileUp className="h-4 w-4" />{t("common.import")}</button>
          <button className="btn-primary" onClick={() => setEdit({ ...EMPTY })}><Plus className="h-4 w-4" />{t("teachers.add")}</button></>} />
      <Card>
        {teachers.loading && !teachers.data ? <Loading /> : (
          <DataTable rows={teachers.data || []} onRowClick={(x) => setEdit({ ...x })} searchKeys={(x: any) => `${x.full_name} ${x.email} ${x.specialty} ${x.grade}`}
            columns={[
              { key: "full_name", label: t("common.name"), render: (x: any) => <div><p className="font-semibold">{x.full_name}</p><p className="text-xs text-slate-400" dir="ltr">{x.email}</p></div> },
              { key: "grade", label: t("field.grade"), render: (x: any) => <Badge tone="indigo">{x.grade}</Badge> },
              { key: "specialty", label: t("field.specialty") },
              { key: "authorized_levels", label: t("teachers.levels"), render: (x: any) => x.authorized_levels.join(" · ") || t("common.all") },
              { key: "qualifications", label: t("teachers.qualified"), sort: (x: any) => x.qualifications.length,
                render: (x: any) => <div className="flex max-w-xs flex-wrap gap-1">{x.qualifications.slice(0, 6).map((q: any) => <Badge key={q.module_id} tone="teal">{q.module_code}</Badge>)}{x.qualifications.length > 6 && <Badge>+{x.qualifications.length - 6}</Badge>}</div> },
              { key: "weekly_hours", label: t("teachers.capacity"), render: (x: any) => t("teachers.capacityValue", { h: x.weekly_hours, g: x.max_groups }) },
              { key: "unavailability", label: t("teachers.availability"), sort: (x: any) => Object.keys(x.unavailability).length,
                render: (x: any) => Object.keys(x.unavailability).length ? <Badge tone="red">{Object.entries(x.unavailability).map(([d, iv]: any) => `${t(`daysShort.${d}`)} ${iv.map((y: any) => y[0]).join(",")}`).join(" · ")}</Badge> : <Badge tone="green">{t("teachers.fullWeek")}</Badge> },
              { key: "office_id", label: t("teachers.office"), render: (x: any) => offices.find((o: any) => o.id === x.office_id)?.code || "–" },
            ]} />
        )}
      </Card>
      {edit && (
        <Modal open wide="xl" onClose={() => setEdit(null)} title={edit.id ? t("common.editX", { x: edit.full_name }) : t("teachers.new")}
          footer={<>{edit.id && can("admin") && <button className="btn-outline me-auto text-rose-600" onClick={() => { setDel(edit); setEdit(null); }}><Trash2 className="h-4 w-4" />{t("common.delete")}</button>}
            <button className="btn-outline" onClick={() => setEdit(null)}>{t("common.cancel")}</button>{can("planner") && <button className="btn-primary" onClick={save}>{t("common.save")}</button>}</>}>
          <div className="grid gap-4 md:grid-cols-3">
            <Field label={t("field.first_name")}><input className="input" value={edit.first_name} onChange={(e) => setEdit({ ...edit, first_name: e.target.value })} /></Field>
            <Field label={t("field.last_name")}><input className="input" value={edit.last_name} onChange={(e) => setEdit({ ...edit, last_name: e.target.value })} /></Field>
            <Field label={t("field.email")}><input className="input" type="email" value={edit.email} onChange={(e) => setEdit({ ...edit, email: e.target.value })} /></Field>
            <Field label={t("field.phone")}><input className="input" value={edit.phone} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} /></Field>
            <Field label={t("field.grade")}><select className="input" value={edit.grade} onChange={(e) => setEdit({ ...edit, grade: e.target.value })}>{meta.grades.map((g: string) => <option key={g}>{g}</option>)}</select></Field>
            <Field label={t("field.specialty")}><input className="input" value={edit.specialty} onChange={(e) => setEdit({ ...edit, specialty: e.target.value })} /></Field>
            <Field label={t("teachers.weeklyHours")}><input className="input" type="number" step="1.5" min={0} max={40} value={edit.weekly_hours} onChange={(e) => setEdit({ ...edit, weekly_hours: +e.target.value })} /></Field>
            <Field label={t("teachers.maxGroups")}><input className="input" type="number" min={0} max={50} value={edit.max_groups} onChange={(e) => setEdit({ ...edit, max_groups: +e.target.value })} /></Field>
            <Field label={t("teachers.officeMax")}><select className="input" value={edit.office_id ?? ""} onChange={(e) => setEdit({ ...edit, office_id: e.target.value ? +e.target.value : null })}>
              <option value="">{t("common.none")}</option>{offices.map((o: any) => <option key={o.id} value={o.id} disabled={o.occupants.length >= 3 && o.id !== edit.office_id}>{o.code} ({o.occupants.length}/3)</option>)}</select></Field>
            <Field label={t("teachers.authorised")} className="md:col-span-3"><MultiCheck options={meta.levels} value={edit.authorized_levels} onChange={(v) => setEdit({ ...edit, authorized_levels: v })} /></Field>
            <div className="md:col-span-1"><AvailabilityGrid label={t("teachers.unavailableHard")} value={edit.unavailability} onChange={(v) => setEdit({ ...edit, unavailability: v })} /></div>
            <div className="md:col-span-1"><AvailabilityGrid tone="amber" label={t("teachers.avoidSoft")} value={edit.avoid} onChange={(v) => setEdit({ ...edit, avoid: v })} /></div>
            <div className="md:col-span-3">
              <span className="label">{t("teachers.qualifiedTypes")}</span>
              <div className="max-h-64 overflow-y-auto rounded-xl border border-slate-200 scrollbar-thin dark:border-white/10">
                <table className="w-full text-xs"><tbody>
                  {(modules.data || []).filter((m: any) => !edit.authorized_levels.length || edit.authorized_levels.includes(m.level)).map((m: any) => {
                    const q = edit.qualifications.find((x: any) => x.module_id === m.id);
                    return (
                      <tr key={m.id} className="border-b border-slate-100 dark:border-white/5">
                        <td className="px-3 py-1.5 font-mono" dir="ltr">{m.code}</td><td className="py-1.5">{m.name}</td><td className="py-1.5 text-slate-400">{m.level} {m.semester}</td>
                        <td className="py-1.5 pe-2"><MultiCheck render={(o) => t(`sessionType.${o}`)} options={meta.session_types} value={q?.session_types || []} onChange={(v) => setQual(m.id, v)} /></td>
                      </tr>);
                  })}
                </tbody></table>
              </div>
            </div>
          </div>
        </Modal>
      )}
      <Confirm open={!!del} onClose={() => setDel(null)} danger title={t("teachers.delete")} confirmLabel={t("common.delete")}
        text={t("teachers.deleteText", { x: del?.full_name })} onConfirm={() => remove(del)} />
      <ImportWizard open={imp} onClose={() => setImp(false)} entity="teacher" onDone={teachers.reload} />
    </div>
  );
}
