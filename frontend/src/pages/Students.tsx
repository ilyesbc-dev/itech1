import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { ArrowRightLeft, FileUp, Search, UsersRound } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { ImportWizard } from "../components/Editors";
import { Badge, Card, errMsg, Loading, PageHeader, useAsync, useToast } from "../components/ui";

export default function Students() {
  const { t } = useTranslation();
  const { meta, can, version } = useApp();
  const toast = useToast();
  const [level, setLevel] = useState("");
  const [program, setProgram] = useState("");
  const [section, setSection] = useState("");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState<number[]>([]);
  const [target, setTarget] = useState("");
  const [imp, setImp] = useState(false);
  useEffect(() => { const h = setTimeout(() => setQuery(q), 300); return () => clearTimeout(h); }, [q]);
  const programs = useAsync(() => api.get("/api/programs"), []);
  const tree = useAsync(() => api.get("/api/sections/tree"), [version]);
  const params = new URLSearchParams({ ...(level && { level }), ...(program && { program_id: program }), ...(section && { section_id: section }), ...(query && { q: query }), limit: "1000" });
  const list = useAsync(() => api.get(`/api/students?${params}`), [level, program, section, query, version]);
  const sections = (tree.data || []).filter((p: any) => (!level || p.level === level) && (!program || p.program_id === +program))
    .flatMap((p: any) => p.groups.flatMap((g: any) => g.sections.map((s: any) => ({ id: s.id, label: `${p.level}-${p.program} ${s.label}`, enrolled: s.enrolled, cap: s.capacity }))));
  const rows = list.data?.students || [];
  const move = async () => {
    try { const r = await api.post("/api/sections/move", { student_ids: picked, target_section_id: +target }); toast("success", t("sections.moved", { n: r.moved })); setPicked([]); list.reload(); tree.reload(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  return (
    <div>
      <PageHeader icon={<UsersRound className="h-6 w-6" />} title={t("nav.students")} subtitle={t("students.subtitle", { n: list.data?.total ?? "…" })}
        actions={can("planner") && <button className="btn-outline" onClick={() => setImp(true)}><FileUp className="h-4 w-4" />{t("common.import")}</button>} />
      <Card>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <div className="relative w-64"><Search className="pointer-events-none absolute start-3 top-2.5 h-4 w-4 text-slate-400" />
            <input className="input ps-9" placeholder={t("students.search")} value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <select className="input w-28" value={level} onChange={(e) => { setLevel(e.target.value); setSection(""); }}><option value="">{t("common.allLevels")}</option>{meta.levels.map((l: string) => <option key={l}>{l}</option>)}</select>
          <select className="input w-44" value={program} onChange={(e) => { setProgram(e.target.value); setSection(""); }}><option value="">{t("common.allPrograms")}</option>{programs.data?.map((p: any) => <option key={p.id} value={p.id}>{p.code}</option>)}</select>
          <select className="input w-56" value={section} onChange={(e) => setSection(e.target.value)}><option value="">{t("students.allSections")}</option>{sections.map((s: any) => <option key={s.id} value={s.id}>{s.label}</option>)}</select>
          <span className="ms-auto text-xs text-slate-400">{t("common.records", { count: rows.length })}</span>
        </div>
        {can("planner") && picked.length > 0 && (
          <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl bg-brand-50 p-2 text-sm dark:bg-brand-500/10">
            <span>{t("sections.selected", { n: picked.length })}</span>
            <select className="input w-64" value={target} onChange={(e) => setTarget(e.target.value)}><option value="">{t("sections.moveTo")}</option>{sections.map((s: any) => <option key={s.id} value={s.id}>{s.label} ({s.enrolled}/{s.cap || "∞"})</option>)}</select>
            <button className="btn-primary px-3 py-1.5 text-xs" disabled={!target} onClick={move}><ArrowRightLeft className="h-3.5 w-3.5" />{t("sections.move")}</button>
          </div>
        )}
        {list.loading && !list.data ? <Loading /> : (
          <div className="max-h-[65vh] overflow-auto rounded-xl border border-slate-200 scrollbar-thin dark:border-white/10">
            <table className="min-w-full text-sm"><thead className="sticky top-0 bg-slate-50 dark:bg-navy-900"><tr>
              <th className="th"><input type="checkbox" checked={picked.length > 0 && picked.length === rows.length} onChange={(e) => setPicked(e.target.checked ? rows.map((r: any) => r.id) : [])} /></th>
              {["matricule", "last_name", "first_name"].map((f) => <th key={f} className="th text-start">{t(`field.${f}`)}</th>)}<th className="th text-start">{t("common.level")}</th><th className="th text-start">{t("sections.section")}</th></tr></thead>
              <tbody>{rows.map((s: any) => (
                <tr key={s.id} className="border-t border-slate-100 dark:border-white/5">
                  <td className="px-3"><input type="checkbox" checked={picked.includes(s.id)} onChange={(e) => setPicked(e.target.checked ? [...picked, s.id] : picked.filter((x) => x !== s.id))} /></td>
                  <td className="td font-mono text-xs" dir="ltr">{s.matricule}</td><td className="td">{s.last_name}</td><td className="td">{s.first_name}</td>
                  <td className="td"><Badge tone="indigo">{s.level}</Badge></td><td className="td" dir="ltr">{s.section}</td></tr>))}</tbody></table>
          </div>
        )}
      </Card>
      <ImportWizard open={imp} onClose={() => setImp(false)} entity="student" onDone={() => { list.reload(); tree.reload(); }} />
    </div>
  );
}
