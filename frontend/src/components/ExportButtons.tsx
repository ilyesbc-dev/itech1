import { useState } from "react";
import { Download, Printer } from "lucide-react";
import { useTranslation } from "react-i18next";
import { download, printPdf } from "../api";
import { errMsg, Spinner, useToast } from "./ui";

export default function ExportButtons({ path, label, formats = ["pdf", "xlsx", "docx", "csv"], print = true }: { path: string; label?: string; formats?: string[]; print?: boolean }) {
  const toast = useToast();
  const { t, i18n } = useTranslation();
  const [busy, setBusy] = useState<string | null>(null);
  const sep = (path.includes("?") ? "&" : "?") + `lang=${i18n.language}&`;
  const go = async (fmt: string) => {
    setBusy(fmt);
    try { const r = await download(`${path}${sep}fmt=${fmt}`); toast("success", t("exports.done", { name: r.name, sha: r.sha.slice(0, 12) })); }
    catch (e) { toast("error", errMsg(e)); } finally { setBusy(null); }
  };
  return (
    <div className="inline-flex flex-wrap items-center gap-1.5">
      {label && <span className="me-1 text-xs font-semibold text-slate-500">{label}</span>}
      {formats.map((f) => <button key={f} className="btn-outline px-2.5 py-1.5 text-xs uppercase" disabled={!!busy} onClick={() => go(f)}>{busy === f ? <Spinner /> : <Download className="h-3.5 w-3.5" />}{f}</button>)}
      {print && <button className="btn-outline px-2.5 py-1.5 text-xs" onClick={() => printPdf(`${path}${sep}fmt=pdf`).catch((e) => toast("error", errMsg(e)))}><Printer className="h-3.5 w-3.5" />{t("common.print")}</button>}
    </div>
  );
}
