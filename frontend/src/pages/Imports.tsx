import { useTranslation } from "react-i18next";
import { FileUp, History } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { ImportCenter } from "../components/Editors";
import { Badge, Card, PageHeader, useAsync } from "../components/ui";

export default function Imports() {
  const { t } = useTranslation();
  const { version } = useApp();
  const hist = useAsync(() => api.get("/api/history?limit=200"), [version]);
  const imports = (hist.data || []).filter((h: any) => h.action === "import");
  return (
    <div className="space-y-6">
      <PageHeader icon={<FileUp className="h-6 w-6" />} title={t("nav.imports")} subtitle={t("import.subtitle")} />
      <div className="grid gap-4 md:grid-cols-3">
        {["detect", "map", "validate"].map((k, i) => (
          <Card key={k}><p className="label">{i + 1}. {t(`import.step.${k}`)}</p><p className="text-sm text-slate-600 dark:text-slate-300">{t(`import.step.${k}Text`)}</p></Card>
        ))}
      </div>
      <Card title={t("import.title")} icon={<FileUp className="h-4 w-4" />} subtitle={t("import.local")}><ImportCenter /></Card>
      <Card title={t("import.history")} icon={<History className="h-4 w-4" />}>
        {!imports.length ? <p className="text-sm text-slate-500">{t("import.noHistory")}</p> : (
          <div className="space-y-1 text-sm">{imports.map((h: any) => (
            <div key={h.id} className="flex flex-wrap gap-3 border-b border-slate-100 py-1.5 dark:border-white/5">
              <span className="w-36 text-slate-400" dir="ltr">{h.ts.replace("T", " ").slice(0, 16)}</span><b>{h.user}</b><Badge tone="indigo">{t(`entity.${h.entity}`, { defaultValue: h.entity })}</Badge>
              <span>{t("import.created", { n: h.details.created })} · {t("import.updated", { n: h.details.updated })} · {t("import.skipped", { n: h.details.skipped })}</span></div>))}</div>
        )}
      </Card>
    </div>
  );
}
