import { useState } from "react";
import { useTranslation } from "react-i18next";
import { BookOpen, FileUp, Plus, Trash2 } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { ImportWizard, MultiCheck } from "../components/Editors";
import { Badge, Card, Confirm, DataTable, errMsg, Field, Loading, Modal, PageHeader, useAsync, useToast } from "../components/ui";

const DEF_REQ = { COURSE: { type: "LECTURE_HALL", equipment: ["projector"] }, TD: { type: "TD_ROOM", equipment: [] }, TP: { type: "TP_ROOM", equipment: ["computers"] } };

export default function Modules() {
  const { t } = useTranslation();
  const { meta, can, version } = useApp();
  const toast = useToast();
  const modules = useAsync(() => api.get("/api/modules"), [version]);
  const programs = useAsync(() => api.get("/api/programs"), [version]);
  const teachers = useAsync(() => api.get("/api/teachers"), [version]);
  const [edit, setEdit] = useState<any>(null);
  const [del, setDel] = useState<any>(null);
  const [imp, setImp] = useState(false);
  const [level, setLevel] = useState("");

  const save = async () => {
    const { id, program, weekly_hours, ...body } = edit;
    body.teachers = (body.teachers || []).map((t: any) => ({ teacher_id: t.teacher_id, session_types: t.session_types }));
    try { if (id) await api.put(`/api/modules/${id}`, body); else await api.post("/api/modules", body); toast("success", t("common.saved")); setEdit(null); modules.reload(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  const setReq = (t: string, k: string, v: any) => setEdit({ ...edit, room_requirements: { ...edit.room_requirements, [t]: { ...(edit.room_requirements[t] || {}), [k]: v } } });
  const setTeacher = (tid: number, types: string[]) => {
    const others = edit.teachers.filter((x: any) => x.teacher_id !== tid);
    setEdit({ ...edit, teachers: types.length ? [...others, { teacher_id: tid, session_types: types }] : others });
  };
  const rows = (modules.data || []).filter((m: any) => !level || m.level === level);
  return (
    <div>
      <PageHeader icon={<BookOpen className="h-6 w-6" />} title={t("nav.modules")} subtitle={t("modules.subtitle")}
        actions={can("planner") && <><button className="btn-outline" onClick={() => setImp(true)}><FileUp className="h-4 w-4" />{t("common.import")}</button>
          <button className="btn-primary" onClick={() => setEdit({ program_id: null, code: "", name: "", level: "L1", semester: "S1", n_course: 1, n_td: 1, n_tp: 0, n_online: 0, room_requirements: DEF_REQ, coefficient: 2, exam_duration_min: 90, teachers: [] })}><Plus className="h-4 w-4" />{t("modules.add")}</button></>} />
      <Card>
        {modules.loading && !modules.data ? <Loading /> : (
          <DataTable rows={rows} onRowClick={(m) => setEdit({ ...m, room_requirements: { ...DEF_REQ, ...m.room_requirements } })} searchKeys={(m: any) => `${m.code} ${m.name} ${m.program}`}
            toolbar={<select className="input w-32" value={level} onChange={(e) => setLevel(e.target.value)}><option value="">{t("common.allLevels")}</option>{meta.levels.map((l: string) => <option key={l}>{l}</option>)}</select>}
            columns={[
              { key: "code", label: t("common.code"), render: (m: any) => <span className="font-mono font-semibold">{m.code}</span> },
              { key: "name", label: t("common.module") },
              { key: "level", label: t("common.level"), render: (m: any) => <Badge tone={m.level.startsWith("M") ? "violet" : "indigo"}>{m.level} · {m.semester}</Badge> },
              { key: "program", label: t("common.program"), render: (m: any) => m.program === "Common" ? t("modules.common") : m.program },
              { key: "weekly_hours", label: t("modules.weekly"), render: (m: any) => <span className="whitespace-nowrap text-xs">{t("modules.weeklyValue", { c: m.n_course, td: m.n_td, tp: m.n_tp, ol: m.n_online, h: m.weekly_hours })}</span> },
              { key: "room_requirements", label: t("modules.rooms"), render: (m: any) => <span className="text-xs text-slate-500">{Object.entries(m.room_requirements).filter(([k]) => m[`n_${k === "COURSE" ? "course" : k.toLowerCase()}`] > 0).map(([k, r]: any) => `${t(`sessionType.${k}`)}: ${t(`roomType.${r.type}`)}${r.equipment?.length ? ` +${r.equipment.map((e: string) => t(`equip.${e}`, { defaultValue: e })).join("/")}` : ""}`).join(" · ")}</span> },
              { key: "teachers", label: t("modules.qualified"), sort: (m: any) => m.teachers.length, render: (m: any) => <Badge tone={m.teachers.length ? "teal" : "red"}>{t("modules.teachersN", { count: m.teachers.length })}</Badge> },
            ]} />
        )}
      </Card>
      {edit && (
        <Modal open wide="xl" onClose={() => setEdit(null)} title={edit.id ? t("common.editX", { x: edit.code }) : t("modules.new")}
          footer={<>{edit.id && can("admin") && <button className="btn-outline me-auto text-rose-600" onClick={() => { setDel(edit); setEdit(null); }}><Trash2 className="h-4 w-4" />{t("common.delete")}</button>}
            <button className="btn-outline" onClick={() => setEdit(null)}>{t("common.cancel")}</button>{can("planner") && <button className="btn-primary" onClick={save}>{t("common.save")}</button>}</>}>
          <div className="grid gap-4 md:grid-cols-4">
            <Field label={t("common.code")}><input className="input" value={edit.code} onChange={(e) => setEdit({ ...edit, code: e.target.value.toUpperCase() })} /></Field>
            <Field label={t("common.name")} className="md:col-span-3"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label={t("common.level")}><select className="input" value={edit.level} onChange={(e) => setEdit({ ...edit, level: e.target.value, semester: meta.level_semesters[e.target.value][0] })}>{meta.levels.map((l: string) => <option key={l}>{l}</option>)}</select></Field>
            <Field label={t("common.semester")}><select className="input" value={edit.semester} onChange={(e) => setEdit({ ...edit, semester: e.target.value })}>{meta.level_semesters[edit.level].map((s: string) => <option key={s}>{s}</option>)}</select></Field>
            <Field label={t("common.program")} className="md:col-span-2"><select className="input" value={edit.program_id ?? ""} onChange={(e) => setEdit({ ...edit, program_id: e.target.value ? +e.target.value : null })}>
              <option value="">{t("modules.commonAll")}</option>{programs.data?.filter((p: any) => p.levels.includes(edit.level)).map((p: any) => <option key={p.id} value={p.id}>{p.code} – {p.name}</option>)}</select></Field>
            {[["n_course", "COURSE"], ["n_td", "TD"], ["n_tp", "TP"], ["n_online", "ONLINE"]].map(([k, l]) => (
              <Field key={k} label={t("modules.perWeek", { type: t(`sessionType.${l}`) })}><input className="input" type="number" min={0} max={6} value={edit[k]} onChange={(e) => setEdit({ ...edit, [k]: +e.target.value })} /></Field>))}
            <Field label={t("modules.coefficient")}><input className="input" type="number" min={1} max={10} value={edit.coefficient} onChange={(e) => setEdit({ ...edit, coefficient: +e.target.value })} /></Field>
            <Field label={t("modules.examDuration")}><input className="input" type="number" min={30} max={240} step={15} value={edit.exam_duration_min} onChange={(e) => setEdit({ ...edit, exam_duration_min: +e.target.value })} /></Field>
            <div className="md:col-span-4 grid gap-3 md:grid-cols-3">
              {["COURSE", "TD", "TP"].map((k) => (
                <div key={k} className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
                  <p className="label">{t("modules.requiredRoom", { type: t(`sessionType.${k}`) })}</p>
                  <select className="input mb-2" value={edit.room_requirements[k]?.type || ""} onChange={(e) => setReq(k, "type", e.target.value)}>
                    {meta.teaching_room_types.map((r: string) => <option key={r} value={r}>{t(`roomType.${r}`)}</option>)}</select>
                  <MultiCheck render={(o) => t(`equip.${o}`)} options={meta.equipment} value={edit.room_requirements[k]?.equipment || []} onChange={(v) => setReq(k, "equipment", v)} />
                </div>))}
            </div>
            <div className="md:col-span-4">
              <span className="label">{t("modules.qualifiedFor", { level: edit.level })}</span>
              <div className="max-h-56 overflow-y-auto rounded-xl border border-slate-200 scrollbar-thin dark:border-white/10"><table className="w-full text-xs"><tbody>
                {(teachers.data || []).filter((x: any) => !x.authorized_levels.length || x.authorized_levels.includes(edit.level)).map((x: any) => (
                  <tr key={x.id} className="border-b border-slate-100 dark:border-white/5"><td className="px-3 py-1.5 font-medium">{x.full_name}</td><td className="text-slate-400">{x.grade} · {x.specialty}</td>
                    <td className="py-1.5 pe-2"><MultiCheck render={(o) => t(`sessionType.${o}`)} options={meta.session_types} value={edit.teachers.find((y: any) => y.teacher_id === x.id)?.session_types || []} onChange={(v) => setTeacher(x.id, v)} /></td></tr>))}
              </tbody></table></div>
            </div>
          </div>
        </Modal>
      )}
      <Confirm open={!!del} onClose={() => setDel(null)} danger title={t("modules.delete")} confirmLabel={t("common.delete")} text={t("modules.deleteText", { x: del?.code })}
        onConfirm={async () => { try { await api.del(`/api/modules/${del.id}`); modules.reload(); toast("success", t("common.deleted")); } catch (e) { toast("error", errMsg(e)); } }} />
      <ImportWizard open={imp} onClose={() => setImp(false)} entity="module" onDone={modules.reload} />
    </div>
  );
}
