import { useTranslation } from "react-i18next";
import { Building, ChevronRight, Layers, Network, Users } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { Badge, Card, Loading, PageHeader, useAsync } from "../components/ui";

/** Read-only overview of the academic hierarchy: department → year → level → specialty → semester → group → section → students. */
export default function Structure() {
  const { t } = useTranslation();
  const { meta, settings, version } = useApp();
  const tree = useAsync(() => api.get("/api/sections/tree"), [version]);
  const programs = useAsync(() => api.get("/api/programs"), [version]);
  const levels = meta.levels as string[];
  return (
    <div>
      <PageHeader icon={<Network className="h-6 w-6" />} title={t("nav.structure")} subtitle={t("structure.subtitle")} />
      <Card className="mb-6">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {["department", "year", "level", "specialty", "semester", "group", "section", "students"].map((k, i, a) => (
            <span key={k} className="inline-flex items-center gap-2"><Badge tone={i < 2 ? "slate" : i < 5 ? "indigo" : "teal"}>{t(`structure.h.${k}`)}</Badge>{i < a.length - 1 && <ChevronRight className="h-4 w-4 text-slate-300 rtl:rotate-180" />}</span>
          ))}
        </div>
        <p className="mt-3 text-xs text-slate-500">{t("structure.hint")}</p>
      </Card>
      <div className="mb-6 grid gap-4 md:grid-cols-3">
        <Card><p className="label">{t("structure.h.department")}</p><p className="flex items-center gap-2 font-semibold"><Building className="h-4 w-4 text-brand-500" />{settings.institution.department}</p><p className="text-xs text-slate-500">{settings.institution.faculty} · {settings.institution.university}</p></Card>
        <Card><p className="label">{t("structure.h.year")}</p><p className="font-semibold">{settings.institution.academic_year}</p><p className="text-xs text-slate-500">{t(settings.institution.current_period === "even" ? "common.evenSemesters" : "common.oddSemesters")}</p></Card>
        <Card><p className="label">{t("nav.programs")}</p><p className="font-semibold">{programs.data?.length ?? "–"}</p><p className="text-xs text-slate-500">{t("structure.cycles")}</p></Card>
      </div>
      {tree.loading && !tree.data ? <Loading /> : (
        <div className="grid gap-4 xl:grid-cols-2">
          {levels.map((lv) => {
            const promos = (tree.data || []).filter((p: any) => p.level === lv);
            if (!promos.length) return null;
            return (
              <Card key={lv} title={`${lv} · ${meta.level_semesters[lv].join(" / ")}`} icon={<Layers className="h-4 w-4" />}
                subtitle={t("structure.levelSummary", { n: promos.reduce((a: number, p: any) => a + (p.students || p.declared), 0), p: promos.length })}>
                <div className="space-y-3">
                  {promos.map((p: any) => (
                    <div key={p.program_id} className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
                      <div className="flex items-center justify-between"><p className="font-semibold"><span className="me-2 font-mono text-brand-600">{p.program}</span>{p.program_name}</p>
                        <Badge tone="teal"><Users className="h-3 w-3" />{p.students || p.declared}</Badge></div>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {p.groups.map((g: any) => (
                          <div key={g.group} className="rounded-lg bg-slate-50 px-2.5 py-1.5 text-xs dark:bg-white/5">
                            <b>{t("sections.group")} {g.group}</b>
                            <span className="ms-2 text-slate-500">{g.sections.map((s: any) => `${s.code} (${s.enrolled || s.size})`).join(" · ")}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
