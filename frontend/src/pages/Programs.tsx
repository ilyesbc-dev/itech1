import { useState } from "react";
import { useTranslation } from "react-i18next";
import { GraduationCap, Plus, Trash2 } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { MultiCheck } from "../components/Editors";
import { Badge, Card, Confirm, errMsg, Field, Modal, PageHeader, useAsync, useToast } from "../components/ui";

export default function Programs() {
  const { t } = useTranslation();
  const { meta, can, version } = useApp();
  const toast = useToast();
  const programs = useAsync(() => api.get("/api/programs"), [version]);
  const tree = useAsync(() => api.get("/api/sections/tree"), [version]);
  const modules = useAsync(() => api.get("/api/modules"), [version]);
  const [edit, setEdit] = useState<any>(null);
  const [del, setDel] = useState<any>(null);
  const save = async () => {
    const { id, department_id, ...body } = edit;
    try { if (id) await api.put(`/api/programs/${id}`, body); else await api.post("/api/programs", body); toast("success", t("common.saved")); setEdit(null); programs.reload(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  return (
    <div>
      <PageHeader icon={<GraduationCap className="h-6 w-6" />} title={t("nav.programs")} subtitle={t("programs.subtitle")}
        actions={can("planner") && <button className="btn-primary" onClick={() => setEdit({ code: "", name: "", cycle: "LICENCE", levels: ["L1"] })}><Plus className="h-4 w-4" />{t("programs.new")}</button>} />
      <div className="grid gap-6 lg:grid-cols-2">
        {["LICENCE", "MASTER"].map((cycle) => (
          <Card key={cycle} title={t(`programs.${cycle}`)} icon={<GraduationCap className="h-4 w-4" />} subtitle={t(`programs.${cycle}_levels`)}>
            <div className="space-y-3">
              {(programs.data || []).filter((p: any) => p.cycle === cycle).map((p: any) => {
                const students = (tree.data || []).filter((x: any) => x.program_id === p.id).reduce((a: number, x: any) => a + (x.students || x.declared), 0);
                const sections = (tree.data || []).filter((x: any) => x.program_id === p.id).reduce((a: number, x: any) => a + x.groups.reduce((b: number, g: any) => b + g.sections.length, 0), 0);
                const ms = (modules.data || []).filter((m: any) => m.program_id === p.id).length;
                return (
                  <button key={p.id} onClick={() => can("planner") && setEdit({ ...p })} className="w-full rounded-xl border border-slate-200 p-4 text-start transition hover:border-brand-300 hover:shadow-card dark:border-white/10">
                    <div className="flex items-center justify-between gap-2"><p className="font-semibold"><span className="me-2 font-mono text-brand-600">{p.code}</span>{p.name}</p>
                      <div className="flex gap-1">{p.levels.map((l: string) => <Badge key={l} tone={cycle === "MASTER" ? "violet" : "indigo"}>{l}</Badge>)}</div></div>
                    <p className="mt-1 text-xs text-slate-500">{t("programs.summary", { s: sections, n: students, m: ms, sem: p.levels.flatMap((l: string) => meta.level_semesters[l]).join(", ") })}</p>
                  </button>
                );
              })}
            </div>
          </Card>
        ))}
      </div>
      {edit && (
        <Modal open onClose={() => setEdit(null)} title={edit.id ? t("common.editX", { x: edit.code }) : t("programs.new")}
          footer={<>{edit.id && can("admin") && <button className="btn-outline me-auto text-rose-600" onClick={() => { setDel(edit); setEdit(null); }}><Trash2 className="h-4 w-4" />{t("common.delete")}</button>}
            <button className="btn-outline" onClick={() => setEdit(null)}>{t("common.cancel")}</button><button className="btn-primary" onClick={save}>{t("common.save")}</button></>}>
          <div className="grid grid-cols-2 gap-4">
            <Field label={t("common.code")}><input className="input" value={edit.code} onChange={(e) => setEdit({ ...edit, code: e.target.value.toUpperCase() })} /></Field>
            <Field label={t("programs.cycle")}><select className="input" value={edit.cycle} onChange={(e) => setEdit({ ...edit, cycle: e.target.value, levels: e.target.value === "MASTER" ? ["M1", "M2"] : ["L1"] })}><option value="LICENCE">{t("programs.LICENCE")}</option><option value="MASTER">{t("programs.MASTER")}</option></select></Field>
            <Field label={t("common.name")} className="col-span-2"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label={t("programs.levels")} className="col-span-2"><MultiCheck options={edit.cycle === "MASTER" ? ["M1", "M2"] : ["L1", "L2", "L3"]} value={edit.levels} onChange={(v) => setEdit({ ...edit, levels: v })} /></Field>
          </div>
        </Modal>
      )}
      <Confirm open={!!del} onClose={() => setDel(null)} danger title={t("programs.delete")} confirmLabel={t("common.delete")} text={t("programs.deleteText", { x: del?.code })}
        onConfirm={async () => { try { await api.del(`/api/programs/${del.id}`); programs.reload(); toast("success", t("common.deleted")); } catch (e) { toast("error", errMsg(e)); } }} />
    </div>
  );
}
