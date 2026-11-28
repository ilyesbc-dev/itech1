import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { ArrowRightLeft, Download, FileUp, Layers, Pencil, Plus, Shuffle, Trash2, Users } from "lucide-react";
import { api, download } from "../api";
import { useApp } from "../context";
import { ImportWizard } from "../components/Editors";
import { Badge, Card, cx, Empty, errMsg, Field, Loading, Modal, PageHeader, Progress, Spinner, useAsync, useToast } from "../components/ui";

export default function Sections() {
  const { t } = useTranslation();
  const { meta, settings, can, version } = useApp();
  const toast = useToast();
  const tree = useAsync(() => api.get("/api/sections/tree"), [version]);
  const programs = useAsync(() => api.get("/api/programs"), [version]);
  const [sel, setSel] = useState<string>("");
  const [edit, setEdit] = useState<any>(null);
  const [dist, setDist] = useState<any>(null);
  const [view, setView] = useState<any>(null);
  const [del, setDel] = useState<any>(null);
  const [imp, setImp] = useState(false);
  const promos = tree.data || [];
  const key = (p: any) => `${p.academic_year}|${p.level}|${p.program_id}`;
  useEffect(() => { if (!sel && promos.length) setSel(key(promos[0])); }, [promos]);
  const promo = promos.find((p: any) => key(p) === sel);

  const saveSection = async () => {
    const body = { program_id: edit.program_id, level: edit.level, semester: edit.semester, section: edit.group, code: edit.code,
      size: edit.size ?? 0, capacity: edit.capacity || null, academic_year: edit.academic_year };
    try { if (edit.id) await api.put(`/api/groups/${edit.id}`, body); else await api.post("/api/groups", body); toast("success", t("common.saved")); setEdit(null); tree.reload(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  const newSection = (group?: string) => {
    const base = promo || { level: "L1", program_id: programs.data?.[0]?.id, academic_year: settings.institution.academic_year, semester: "S1", groups: [] };
    const g = group || String((base.groups.length || 0) + 1);
    const used = (base.groups.find((x: any) => x.group === g)?.sections || []).map((s: any) => s.code);
    setEdit({ program_id: base.program_id, level: base.level, semester: base.semester || meta.level_semesters[base.level][0], group: g,
      code: "ABCDEFGHIJKLMNOP".split("").find((c) => !used.includes(c)) || "A", size: 0, capacity: 40, academic_year: base.academic_year });
  };
  return (
    <div>
      <PageHeader icon={<Layers className="h-6 w-6" />} title={t("nav.sections")} subtitle={t("sections.subtitle")}
        actions={can("planner") && <>
          <button className="btn-outline" onClick={() => setImp(true)}><FileUp className="h-4 w-4" />{t("sections.importStudents")}</button>
          <button className="btn-outline" onClick={() => newSection()}><Plus className="h-4 w-4" />{t("sections.newGroup")}</button>
          {promo && <button className="btn-primary" onClick={() => setDist({ level: promo.level, program_id: promo.program_id, academic_year: promo.academic_year, n_groups: promo.groups.length || 1, n_sections: Math.max(1, Math.round(promo.groups.reduce((a: number, g: any) => a + g.sections.length, 0) / Math.max(1, promo.groups.length))), max_capacity: Math.max(...promo.groups.flatMap((g: any) => g.sections.map((s: any) => s.capacity || 40)), 40), order: "alphabetical" })}><Shuffle className="h-4 w-4" />{t("sections.autoDistribute")}</button>}
        </>} />
      {tree.loading && !tree.data ? <Loading /> : !promos.length ? <Empty title={t("sections.empty")} icon={<Layers className="h-10 w-10" />} /> : (
        <div className="grid gap-6 xl:grid-cols-[280px_1fr]">
          <Card title={t("sections.promotions")}>
            <div className="space-y-1">
              {promos.map((p: any) => (
                <button key={key(p)} onClick={() => setSel(key(p))} className={cx("flex w-full items-center justify-between rounded-lg px-3 py-2 text-start text-sm transition",
                  sel === key(p) ? "bg-brand-50 font-semibold text-brand-700 dark:bg-brand-500/10 dark:text-brand-200" : "hover:bg-slate-50 dark:hover:bg-white/5")}>
                  <span>{p.level} · {p.program}</span><Badge>{p.students || p.declared}</Badge>
                </button>
              ))}
            </div>
          </Card>
          {promo && (
            <div className="space-y-4">
              <Card title={`${promo.level} · ${promo.program_name}`} subtitle={t("sections.promoSummary", { year: promo.academic_year, sem: promo.semester, n: promo.students, g: promo.groups.length })}>
                <p className="text-xs text-slate-500">{t("sections.sharedHint")}</p>
              </Card>
              {promo.groups.map((g: any) => (
                <Card key={g.group} title={`${t("sections.group")} ${g.group}`} icon={<Users className="h-4 w-4" />} subtitle={t("sections.groupSummary", { n: g.students, s: g.sections.length })}
                  actions={can("planner") && <button className="btn-outline px-2.5 py-1.5 text-xs" onClick={() => newSection(g.group)}><Plus className="h-3.5 w-3.5" />{t("sections.addSection")}</button>}>
                  <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                    {g.sections.map((s: any) => {
                      const cap = s.capacity || 0;
                      const pct = cap ? (100 * s.enrolled) / cap : 0;
                      return (
                        <div key={s.id} className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
                          <div className="flex items-center justify-between"><p className="text-lg font-bold">{t("sections.section")} {s.code}</p>
                            {can("planner") && <div className="flex gap-1">
                              <button className="btn-ghost p-1" title={t("common.edit")} onClick={() => setEdit({ id: s.id, program_id: promo.program_id, level: promo.level, semester: promo.semester, group: g.group, code: s.code, size: s.size, capacity: s.capacity, academic_year: promo.academic_year })}><Pencil className="h-3.5 w-3.5" /></button>
                              {can("admin") && <button className="btn-ghost p-1 text-rose-600" title={t("common.delete")} onClick={() => setDel({ ...s, group: g.group })}><Trash2 className="h-3.5 w-3.5" /></button>}
                            </div>}</div>
                          <p className="mt-1 text-xs text-slate-500">{t("sections.enrolled", { n: s.enrolled, cap: cap || "∞" })}</p>
                          <div className="mt-2"><Progress value={pct} tone={pct > 100 ? "red" : pct > 90 ? "amber" : "teal"} /></div>
                          <div className="mt-3 flex gap-1.5">
                            <button className="btn-outline flex-1 px-2 py-1 text-xs" onClick={() => setView({ ...s, group: g.group })}><Users className="h-3.5 w-3.5" />{t("sections.students")}</button>
                            <button className="btn-outline px-2 py-1 text-xs" title={t("common.export")} onClick={() => download(`/api/export/students?fmt=xlsx&group_id=${s.id}`).catch((e) => toast("error", errMsg(e)))}><Download className="h-3.5 w-3.5" /></button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}
      {edit && (
        <Modal open onClose={() => setEdit(null)} title={edit.id ? t("sections.editSection") : t("sections.newSection")}
          footer={<><button className="btn-outline" onClick={() => setEdit(null)}>{t("common.cancel")}</button><button className="btn-primary" onClick={saveSection}>{t("common.save")}</button></>}>
          <div className="grid grid-cols-2 gap-4">
            <Field label={t("common.program")} className="col-span-2"><select className="input" value={edit.program_id} disabled={!!edit.id} onChange={(e) => { const p = programs.data.find((x: any) => x.id === +e.target.value); setEdit({ ...edit, program_id: +e.target.value, level: p.levels[0], semester: meta.level_semesters[p.levels[0]][0] }); }}>
              {programs.data?.map((p: any) => <option key={p.id} value={p.id}>{p.code} – {p.name}</option>)}</select></Field>
            <Field label={t("common.level")}><select className="input" value={edit.level} disabled={!!edit.id} onChange={(e) => setEdit({ ...edit, level: e.target.value, semester: meta.level_semesters[e.target.value][0] })}>
              {(programs.data?.find((p: any) => p.id === edit.program_id)?.levels || meta.levels).map((l: string) => <option key={l}>{l}</option>)}</select></Field>
            <Field label={t("common.semester")}><select className="input" value={edit.semester} onChange={(e) => setEdit({ ...edit, semester: e.target.value })}>{meta.level_semesters[edit.level].map((s: string) => <option key={s}>{s}</option>)}</select></Field>
            <Field label={t("sections.group")}><input className="input" value={edit.group} onChange={(e) => setEdit({ ...edit, group: e.target.value.replace(/[^A-Za-z0-9]/g, "") })} /></Field>
            <Field label={t("sections.sectionName")}><input className="input" value={edit.code} onChange={(e) => setEdit({ ...edit, code: e.target.value.replace(/[^A-Za-z0-9_-]/g, "").toUpperCase() })} /></Field>
            <Field label={t("sections.capacity")}><input type="number" min={1} className="input" value={edit.capacity ?? ""} onChange={(e) => setEdit({ ...edit, capacity: e.target.value ? +e.target.value : null })} /></Field>
            <Field label={t("sections.declaredSize")} hint={t("sections.declaredHint")}><input type="number" min={0} className="input" value={edit.size} onChange={(e) => setEdit({ ...edit, size: +e.target.value })} /></Field>
          </div>
        </Modal>
      )}
      {dist && <DistributeModal dist={dist} setDist={setDist} onDone={() => { setDist(null); tree.reload(); }} />}
      {view && promo && <StudentsModal section={view} promo={promo} onClose={() => setView(null)} onChanged={tree.reload} />}
      {del && <DeleteSection sec={del} promo={promo} onClose={() => setDel(null)} onDone={tree.reload} />}
      <ImportWizard open={imp} onClose={() => setImp(false)} entity="student" onDone={tree.reload} />
    </div>
  );
}

function DistributeModal({ dist, setDist, onDone }: { dist: any; setDist: (d: any) => void; onDone: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [prev, setPrev] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const compute = async () => { setBusy(true); try { setPrev(await api.post("/api/sections/distribute/preview", dist)); } catch (e) { setPrev(null); toast("error", errMsg(e)); } finally { setBusy(false); } };
  useEffect(() => { compute(); }, [dist.n_groups, dist.n_sections, dist.max_capacity, dist.order]);
  const apply = async () => { setBusy(true); try { const r = await api.post("/api/sections/distribute/apply", dist); toast("success", t("sections.distributed", { n: r.total_students, m: r.moved_students })); onDone(); } catch (e) { toast("error", errMsg(e)); } finally { setBusy(false); } };
  return (
    <Modal open wide onClose={() => setDist(null)} title={t("sections.autoDistribute")}
      footer={<><button className="btn-outline" onClick={() => setDist(null)}>{t("common.cancel")}</button><button className="btn-primary" disabled={!prev || busy} onClick={apply}>{busy ? <Spinner /> : <Shuffle className="h-4 w-4" />}{t("sections.applyDistribution")}</button></>}>
      <div className="grid gap-3 sm:grid-cols-4">
        <Field label={t("sections.nGroups")}><input type="number" min={1} max={20} className="input" value={dist.n_groups} onChange={(e) => setDist({ ...dist, n_groups: Math.max(1, +e.target.value) })} /></Field>
        <Field label={t("sections.nSections")}><input type="number" min={1} max={26} className="input" value={dist.n_sections} onChange={(e) => setDist({ ...dist, n_sections: Math.max(1, +e.target.value) })} /></Field>
        <Field label={t("sections.capacity")}><input type="number" min={1} className="input" value={dist.max_capacity} onChange={(e) => setDist({ ...dist, max_capacity: Math.max(1, +e.target.value) })} /></Field>
        <Field label={t("sections.order")}><select className="input" value={dist.order} onChange={(e) => setDist({ ...dist, order: e.target.value })}><option value="alphabetical">{t("sections.alphabetical")}</option><option value="matricule">{t("sections.byMatricule")}</option></select></Field>
      </div>
      {busy && !prev ? <div className="p-6"><Spinner /></div> : prev && (
        <div className="mt-4">
          <p className="mb-2 text-sm">{t("sections.previewText", { n: prev.total_students, k: prev.sections.length, m: prev.moved_students })}</p>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {prev.sections.map((s: any) => (
              <div key={s.group + s.section} className="rounded-xl bg-slate-50 p-3 text-xs dark:bg-white/5">
                <div className="flex justify-between"><b>{t("sections.group")} {s.group} · {t("sections.section")} {s.section}</b>{!s.exists && <Badge tone="teal">{t("common.new")}</Badge>}</div>
                <p className="mt-1">{t("sections.studentsN", { n: s.students })} / {s.capacity}</p><p className="truncate text-slate-400">{s.first} → {s.last}</p>
              </div>
            ))}
          </div>
          {prev.removed_sections.length > 0 && <p className="mt-2 text-xs text-amber-700">{t("sections.removedHint", { list: prev.removed_sections.join(", ") })}</p>}
          {prev.warnings.map((w: string) => <p key={w} className="mt-1 text-xs text-amber-700">⚠ {t("sections.regenWarning")}</p>)}
        </div>
      )}
    </Modal>
  );
}

function StudentsModal({ section, promo, onClose, onChanged }: { section: any; promo: any; onClose: () => void; onChanged: () => void }) {
  const { t } = useTranslation();
  const { can } = useApp();
  const toast = useToast();
  const list = useAsync(() => api.get(`/api/students?section_id=${section.id}`), [section.id]);
  const [picked, setPicked] = useState<number[]>([]);
  const [target, setTarget] = useState<string>("");
  const [stu, setStu] = useState({ matricule: "", first_name: "", last_name: "" });
  const others = promo.groups.flatMap((g: any) => g.sections.filter((s: any) => s.id !== section.id).map((s: any) => ({ ...s, group: g.group })));
  const move = async () => {
    try { const r = await api.post("/api/sections/move", { student_ids: picked, target_section_id: +target }); toast("success", t("sections.moved", { n: r.moved })); setPicked([]); list.reload(); onChanged(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  const add = async () => {
    try { await api.post("/api/students", { group_id: section.id, ...stu }); setStu({ matricule: "", first_name: "", last_name: "" }); list.reload(); onChanged(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  const rows = list.data?.students || [];
  return (
    <Modal open wide onClose={onClose} title={`${promo.level}-${promo.program} · ${t("sections.group")} ${section.group} · ${t("sections.section")} ${section.code}`}>
      {can("planner") && (
        <div className="mb-3 grid grid-cols-4 gap-2">
          <input className="input" placeholder={t("field.matricule")} value={stu.matricule} onChange={(e) => setStu({ ...stu, matricule: e.target.value })} />
          <input className="input" placeholder={t("field.last_name")} value={stu.last_name} onChange={(e) => setStu({ ...stu, last_name: e.target.value })} />
          <input className="input" placeholder={t("field.first_name")} value={stu.first_name} onChange={(e) => setStu({ ...stu, first_name: e.target.value })} />
          <button className="btn-primary" onClick={add} disabled={!stu.matricule || !stu.last_name}><Plus className="h-4 w-4" />{t("common.add")}</button>
        </div>
      )}
      {can("planner") && picked.length > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl bg-brand-50 p-2 text-sm dark:bg-brand-500/10">
          <span>{t("sections.selected", { n: picked.length })}</span>
          <select className="input w-56" value={target} onChange={(e) => setTarget(e.target.value)}><option value="">{t("sections.moveTo")}</option>
            {others.map((s: any) => <option key={s.id} value={s.id}>{t("sections.group")} {s.group} · {s.code} ({s.enrolled}/{s.capacity || "∞"})</option>)}</select>
          <button className="btn-primary px-3 py-1.5 text-xs" disabled={!target} onClick={move}><ArrowRightLeft className="h-3.5 w-3.5" />{t("sections.move")}</button>
        </div>
      )}
      {list.loading && !list.data ? <Loading /> : (
        <div className="max-h-[50vh] overflow-y-auto rounded-xl border border-slate-200 scrollbar-thin dark:border-white/10">
          <table className="min-w-full text-sm"><thead className="sticky top-0 bg-slate-50 dark:bg-navy-900"><tr>
            <th className="th"><input type="checkbox" checked={picked.length === rows.length && rows.length > 0} onChange={(e) => setPicked(e.target.checked ? rows.map((r: any) => r.id) : [])} /></th>
            <th className="th text-start">{t("field.matricule")}</th><th className="th text-start">{t("field.last_name")}</th><th className="th text-start">{t("field.first_name")}</th></tr></thead>
            <tbody>{rows.map((s: any) => (
              <tr key={s.id} className="border-t border-slate-100 dark:border-white/5">
                <td className="px-3"><input type="checkbox" checked={picked.includes(s.id)} onChange={(e) => setPicked(e.target.checked ? [...picked, s.id] : picked.filter((x) => x !== s.id))} /></td>
                <td className="td font-mono text-xs" dir="ltr">{s.matricule}</td><td className="td">{s.last_name}</td><td className="td">{s.first_name}</td></tr>))}</tbody></table>
        </div>
      )}
    </Modal>
  );
}

function DeleteSection({ sec, promo, onClose, onDone }: { sec: any; promo: any; onClose: () => void; onDone: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [moveTo, setMoveTo] = useState("");
  const [force, setForce] = useState(false);
  const others = promo.groups.flatMap((g: any) => g.sections.filter((s: any) => s.id !== sec.id).map((s: any) => ({ ...s, group: g.group })));
  const go = async () => {
    try { await api.del(`/api/sections/${sec.id}?${moveTo ? `move_to=${moveTo}&` : ""}${force ? "force=true" : ""}`); toast("success", t("common.deleted")); onClose(); onDone(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  return (
    <Modal open onClose={onClose} title={t("sections.deleteTitle", { x: `${t("sections.group")} ${sec.group} · ${sec.code}` })}
      footer={<><button className="btn-outline" onClick={onClose}>{t("common.cancel")}</button><button className="btn-danger" disabled={sec.enrolled > 0 && !moveTo} onClick={go}>{t("common.delete")}</button></>}>
      <div className="space-y-3 text-sm">
        {sec.enrolled > 0 && <Field label={t("sections.moveStudentsFirst", { n: sec.enrolled })}><select className="input" value={moveTo} onChange={(e) => setMoveTo(e.target.value)}><option value="">—</option>
          {others.map((s: any) => <option key={s.id} value={s.id}>{t("sections.group")} {s.group} · {s.code}</option>)}</select></Field>}
        <label className="flex items-start gap-2"><input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} className="mt-1" />{t("sections.forceTimetable")}</label>
      </div>
    </Modal>
  );
}
