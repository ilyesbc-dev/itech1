import { useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertCircle, CheckCircle2, Eye, EyeOff, Lock, User } from "lucide-react";
import { useApp } from "../context";
import { LanguageSwitcher } from "../components/Layout";
import { LogoMark } from "../components/Logo";
import { cx, errMsg, Spinner } from "../components/ui";

export default function Login() {
  const { t } = useTranslation();
  const { login } = useApp();
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [show, setShow] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [ok, setOk] = useState(false);
  const [touched, setTouched] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (!u || !p) return;
    setBusy(true); setErr("");
    try { await login(u, p); setOk(true); }
    catch (x: any) { setErr(x?.status === 401 ? t("auth.invalid") : x?.status === 429 ? t("auth.tooMany") : x?.status === 423 ? t("auth.locked") : errMsg(x)); }
    finally { setBusy(false); }
  };
  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-navy-950 px-4">
      {/* lightweight animated background: slow drifting slot grid + two soft glows (CSS only) */}
      <div className="login-grid pointer-events-none absolute inset-0 opacity-[.35]" />
      <div className="pointer-events-none absolute -top-40 start-1/4 h-[520px] w-[520px] rounded-full bg-brand-600/25 blur-[120px] login-float" />
      <div className="pointer-events-none absolute -bottom-48 end-1/4 h-[480px] w-[480px] rounded-full bg-teal-500/20 blur-[120px] login-float-rev" />
      <div className="absolute end-4 top-4 z-10"><LanguageSwitcher compact /></div>

      <div className="relative z-10 w-full max-w-[420px] login-enter">
        <div className="mb-7 flex flex-col items-center text-center">
          <LogoMark size={64} className="shadow-[0_18px_50px_-15px_rgba(45,212,191,.55)] rounded-[22%]" />
          <h1 className="mt-4 text-3xl font-bold tracking-tight text-white">Slot<span className="text-teal-400">ify</span></h1>
          <p className="mt-1 text-sm text-slate-400">{t("auth.tagline")}</p>
        </div>
        <form onSubmit={submit} noValidate className="rounded-2xl border border-white/10 bg-white/[.97] p-7 shadow-[0_30px_80px_-20px_rgba(0,0,0,.6)] dark:bg-navy-900/95">
          <h2 className="text-lg font-bold text-slate-900 dark:text-white">{t("auth.title")}</h2>
          <p className="mt-0.5 text-sm text-slate-500">{t("auth.subtitle")}</p>
          <div className="mt-6 space-y-4">
            <label className="block">
              <span className="label">{t("auth.username")}</span>
              <div className="relative">
                <User className="pointer-events-none absolute start-3 top-2.5 h-4 w-4 text-slate-400" />
                <input className={cx("input ps-9 transition-shadow", touched && !u && "border-rose-300 ring-2 ring-rose-500/10")} value={u}
                  onChange={(e) => setU(e.target.value)} autoComplete="username" autoFocus />
              </div>
              {touched && !u && <span className="mt-1 block text-xs text-rose-600">{t("auth.required")}</span>}
            </label>
            <label className="block">
              <span className="label">{t("auth.password")}</span>
              <div className="relative">
                <Lock className="pointer-events-none absolute start-3 top-2.5 h-4 w-4 text-slate-400" />
                <input className={cx("input pe-10 ps-9", touched && !p && "border-rose-300 ring-2 ring-rose-500/10")} type={show ? "text" : "password"}
                  value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" />
                <button type="button" onClick={() => setShow(!show)} className="absolute end-2 top-1.5 rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-white/10"
                  aria-label={show ? t("auth.hide") : t("auth.show")} title={show ? t("auth.hide") : t("auth.show")}>
                  {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {touched && !p && <span className="mt-1 block text-xs text-rose-600">{t("auth.required")}</span>}
            </label>
            {err && <p className="flex items-start gap-2 rounded-xl bg-rose-50 p-3 text-sm text-rose-700 animate-fadein dark:bg-rose-500/10 dark:text-rose-300"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />{err}</p>}
            {ok && <p className="flex items-center gap-2 rounded-xl bg-emerald-50 p-3 text-sm text-emerald-700 animate-fadein"><CheckCircle2 className="h-4 w-4" />{t("auth.success")}</p>}
            <button className="btn-primary w-full py-2.5 text-[15px]" disabled={busy}>{busy ? <><Spinner />{t("auth.signingIn")}</> : t("auth.signIn")}</button>
          </div>
        </form>
        <p className="mt-5 text-center text-xs text-slate-500">{t("auth.footer")}</p>
      </div>
    </div>
  );
}
