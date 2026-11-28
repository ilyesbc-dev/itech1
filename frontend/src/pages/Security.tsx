import { useState } from "react";
import { useTranslation } from "react-i18next";
import { CheckCircle2, FileCheck2, KeyRound, RefreshCw, ScanSearch, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { Badge, Card, cx, errMsg, Field, Loading, Modal, PageHeader, useAsync, useToast } from "../components/ui";

export default function Security() {
  const { t } = useTranslation();
  const { can } = useApp();
  const toast = useToast();
  const st = useAsync(() => api.get("/api/security/integrity"), []);
  const audit = useAsync(() => can("admin") ? api.get("/api/security/audit") : Promise.resolve(null), []);
  const events = useAsync(() => can("admin") ? api.get("/api/security/events") : Promise.resolve([]), []);
  const [reseal, setReseal] = useState(false);
  const [note, setNote] = useState("");
  const [doc, setDoc] = useState<any>(null);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const verify = async () => { try { st.setData(await api.post("/api/security/integrity/verify")); toast("info", t("security.verifiedNow")); events.reload(); } catch (e) { toast("error", errMsg(e)); } };
  const doReseal = async () => {
    try { await api.post("/api/security/integrity/reseal", { note, confirm: "I have reviewed the integrity report" }); toast("success", t("security.resealed")); setReseal(false); st.reload(); events.reload(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  const checkDoc = async (f: File) => { const fd = new FormData(); fd.append("file", f); try { setDoc(await api.upload("/api/security/verify-document", fd)); } catch (e) { toast("error", errMsg(e)); } };
  const changePw = async () => { try { await api.post("/api/auth/password", pw); toast("success", t("security.pwChanged")); setPw({ current_password: "", new_password: "" }); audit.reload(); } catch (e) { toast("error", errMsg(e)); } };
  const s = st.data;
  return (
    <div>
      <PageHeader icon={<ShieldCheck className="h-6 w-6" />} title={t("nav.security")} subtitle={t("security.subtitle")} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={t("security.manifest")} icon={s?.status === "ok" ? <ShieldCheck className="h-4 w-4" /> : <ShieldAlert className="h-4 w-4" />} subtitle={t("security.manifestSub")}
          actions={<><button className="btn-outline" onClick={verify}><RefreshCw className="h-4 w-4" />{t("security.verifyNow")}</button>{can("admin") && s?.status !== "ok" && <button className="btn-danger" onClick={() => setReseal(true)}>{t("security.review")}</button>}</>}>
          {!s ? <Loading /> : (
            <div className="space-y-2 text-sm">
              <div className="flex items-center gap-2"><Badge tone={s.status === "ok" ? "green" : "red"} className="text-sm">{t(`security.state.${s.status}`, { defaultValue: s.status })}</Badge><span className="text-slate-500">{t("security.checkedAt", { at: s.checked_at, m: s.manifest_state })}</span></div>
              <p className="break-all font-mono text-xs text-slate-500" dir="ltr">SHA-256 {s.database_sha256}</p>
              <p className="text-xs text-slate-500">{t("security.tracked", { f: s.tracked_files.join(", "), n: s.registered_documents, at: s.manifest_updated_at })}</p>
              {s.issues?.map((i: any, k: number) => <p key={k} className="rounded-lg bg-rose-50 p-2 text-rose-700 dark:bg-rose-500/10 dark:text-rose-300" dir="auto">{i.file}: {i.problem}</p>)}
            </div>
          )}
        </Card>
        <Card title={t("security.verifyDoc")} icon={<FileCheck2 className="h-4 w-4" />} subtitle={t("security.verifyDocSub")}>
          <input type="file" className="input" onChange={(e) => e.target.files?.[0] && checkDoc(e.target.files[0])} />
          {doc && <div className={cx("mt-3 rounded-xl p-3 text-sm", doc.known ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-200" : "bg-amber-50 text-amber-800 dark:bg-amber-500/10 dark:text-amber-200")}>
            {doc.known ? t("security.authentic", { name: doc.name, kind: doc.kind, at: doc.at }) : t("security.unknownDoc")}
            <p className="mt-1 break-all font-mono text-[10px] opacity-70" dir="ltr">{doc.sha256}</p></div>}
        </Card>
        {can("admin") && (
          <Card title={t("security.audit")} icon={<ScanSearch className="h-4 w-4" />} subtitle={t("security.auditSub")} actions={<><Badge tone={audit.data?.score >= 90 ? "green" : "amber"}>{t("security.score", { n: audit.data?.score ?? "–" })}</Badge><button className="btn-outline" onClick={audit.reload}><RefreshCw className="h-4 w-4" />{t("security.run")}</button></>}>
            {!audit.data ? <Loading /> : (
              <div className="space-y-1.5">{audit.data.checks.map((c: any) => (
                <div key={c.check} className="flex items-start gap-2 text-sm">{c.passed ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />}
                  <div><p>{t(`security.checks.${c.id}`, { defaultValue: c.check })}</p><p className="text-xs text-slate-400" dir="auto">{c.detail}</p></div></div>))}</div>
            )}
          </Card>
        )}
        <Card title={t("security.changePw")} icon={<KeyRound className="h-4 w-4" />} subtitle={t("security.changePwSub")}>
          <div className="space-y-3">
            <Field label={t("security.currentPw")}><input type="password" className="input" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
            <Field label={t("security.newPw")}><input type="password" className="input" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
            <button className="btn-primary" onClick={changePw} disabled={!pw.current_password || pw.new_password.length < 8}>{t("security.updatePw")}</button>
          </div>
        </Card>
        {can("admin") && (
          <Card title={t("security.events")} className="lg:col-span-2">
            <div className="max-h-72 overflow-y-auto text-xs scrollbar-thin">{(events.data || []).map((e: any, i: number) => (
              <div key={i} className="flex gap-3 border-b border-slate-100 py-1.5 dark:border-white/5"><span className="w-36 shrink-0 text-slate-400" dir="ltr">{e.ts}</span>
                <Badge tone={e.severity === "critical" ? "red" : e.severity === "warning" ? "amber" : "slate"}>{t(`security.sev.${e.severity}`, { defaultValue: e.severity })}</Badge><b>{e.event}</b><span className="truncate text-slate-400" dir="ltr">{JSON.stringify(e.details)}</span></div>))}</div>
          </Card>
        )}
      </div>
      <Modal open={reseal} onClose={() => setReseal(false)} title={t("security.resealTitle")}
        footer={<><button className="btn-outline" onClick={() => setReseal(false)}>{t("common.cancel")}</button><button className="btn-danger" disabled={note.length < 5} onClick={doReseal}>{t("security.resealConfirm")}</button></>}>
        <p className="text-sm text-slate-600 dark:text-slate-300">{t("security.resealText")}</p>
        <Field label={t("security.justification")} className="mt-3"><input className="input" value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      </Modal>
    </div>
  );
}
