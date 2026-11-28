import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, ArrowUpRight, Check, CornerDownLeft, Cpu, Loader2, ShieldCheck, Sparkles, Wand2, X } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { Badge, cx, errMsg, Progress } from "./ui";

type Turn = { id: number; query: string; res?: any; error?: string; confirm?: any; job?: any; dismissed?: boolean };

export default function Assistant({ suggestions = [] }: { suggestions?: string[] }) {
  const { t, i18n } = useTranslation();
  const { can } = useApp();
  const [text, setText] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [examples, setExamples] = useState<string[]>([]);
  const feed = useRef<HTMLDivElement>(null);
  const lang = i18n.language;

  useEffect(() => { api.get(`/api/assistant/examples?lang=${lang}`).then((r) => setExamples(r.examples)).catch(() => {}); }, [lang]);
  useEffect(() => { feed.current?.scrollTo({ top: feed.current.scrollHeight, behavior: "smooth" }); }, [turns]);

  const update = (id: number, patch: Partial<Turn>) => setTurns((ts) => ts.map((x) => (x.id === id ? { ...x, ...patch } : x)));
  const ask = async (q: string) => {
    const query = q.trim();
    if (!query || busy) return;
    const id = Date.now();
    setTurns((ts) => [...ts.slice(-7), { id, query }]);
    setText("");
    setBusy(true);
    try { update(id, { res: await api.post("/api/assistant/query", { text: query, lang }) }); }
    catch (e) { update(id, { error: errMsg(e) }); }
    finally { setBusy(false); }
  };
  const confirm = async (turn: Turn) => {
    setBusy(true);
    try {
      const c = await api.post("/api/assistant/confirm", { action_id: turn.res.action.id, lang });
      update(turn.id, { confirm: c });
      if (c.job_id) pollJob(turn.id, c.job_id);
    } catch (e) { update(turn.id, { error: errMsg(e) }); }
    finally { setBusy(false); }
  };
  const pollJob = (id: number, jobId: string) => {
    const tick = async () => {
      try {
        const j = await api.get(`/api/jobs/${jobId}`);
        update(id, { job: j });
        if (j.state !== "done" && j.state !== "error") setTimeout(tick, 900);
      } catch { /* ignore */ }
    };
    tick();
  };

  return (
    <section className="card overflow-hidden animate-fadein">
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 bg-navy-900 px-5 py-4 text-white dark:border-white/5">
        <div className="relative flex h-10 w-10 items-center justify-center rounded-xl bg-teal-400/15 ring-1 ring-teal-300/30">
          <Sparkles className="h-5 w-5 text-teal-300" />
          <span className="absolute -end-0.5 -top-0.5 h-2.5 w-2.5 rounded-full bg-emerald-400 ring-2 ring-navy-900" />
        </div>
        <div className="min-w-0 flex-1">
          <h2 className="text-[15px] font-bold">{t("assistant.title")}</h2>
          <p className="text-xs text-slate-300">{t("assistant.subtitle")}</p>
        </div>
        <span className="chip bg-white/10 py-1 text-slate-200"><Cpu className="h-3.5 w-3.5" />{t("assistant.local")}</span>
        <span className="chip bg-white/10 py-1 text-slate-200"><ShieldCheck className="h-3.5 w-3.5" />{t("assistant.safe")}</span>
      </div>

      <div ref={feed} className="max-h-[440px] space-y-4 overflow-y-auto px-5 py-4 scrollbar-thin">
        {turns.length === 0 && (
          <div className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600 dark:bg-white/5 dark:text-slate-300">
            <p className="font-semibold text-slate-800 dark:text-white">{t("assistant.welcome")}</p>
            <p className="mt-1">{t("assistant.welcomeText")}</p>
          </div>
        )}
        {turns.map((turn) => (
          <div key={turn.id} className="space-y-2 animate-fadein">
            <div className="flex justify-end"><p className="max-w-[85%] rounded-2xl rounded-ee-sm bg-navy-800 px-4 py-2 text-sm text-white">{turn.query}</p></div>
            {!turn.res && !turn.error && <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" />{t("assistant.thinking")}</p>}
            {turn.error && <p className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">{turn.error}</p>}
            {turn.res && <Answer turn={turn} onAsk={ask} onConfirm={() => confirm(turn)} onCancel={() => update(turn.id, { dismissed: true })} canAct={can("planner")} busy={busy} />}
          </div>
        ))}
      </div>

      <div className="border-t border-slate-100 p-4 dark:border-white/5">
        <form onSubmit={(e) => { e.preventDefault(); ask(text); }} className="relative">
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} maxLength={500}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(text); } }}
            placeholder={t("assistant.placeholder")}
            className="input min-h-[64px] resize-none pe-28 text-[15px] leading-relaxed" aria-label={t("assistant.placeholder")} />
          <button className="btn-primary absolute bottom-2.5 end-2.5 px-3 py-1.5" disabled={busy || !text.trim()}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <CornerDownLeft className="h-4 w-4 rtl:-scale-x-100" />}{t("assistant.send")}
          </button>
        </form>
        <div className="mt-3 flex flex-wrap gap-1.5">
          {[...suggestions, ...examples].slice(0, 8).map((ex, i) => (
            <button key={i} onClick={() => ask(ex)} disabled={busy}
              className={cx("chip cursor-pointer py-1.5 transition hover:-translate-y-px", i < suggestions.length
                ? "bg-amber-50 text-amber-800 ring-1 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-200"
                : "bg-slate-100 text-slate-600 hover:bg-brand-50 hover:text-brand-700 dark:bg-white/5 dark:text-slate-300")}>
              {i < suggestions.length && <Wand2 className="h-3 w-3" />}{ex}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}

function Answer({ turn, onAsk, onConfirm, onCancel, canAct, busy }: { turn: Turn; onAsk: (q: string) => void; onConfirm: () => void; onCancel: () => void; canAct: boolean; busy: boolean }) {
  const { t } = useTranslation();
  const r = turn.res;
  const c = turn.confirm;
  const tone = r.status === "error" ? "border-rose-200 bg-rose-50/60 dark:border-rose-500/20 dark:bg-rose-500/5"
    : r.status === "preview" ? "border-amber-200 bg-amber-50/50 dark:border-amber-500/20 dark:bg-amber-500/5"
    : "border-slate-200 bg-white dark:border-white/10 dark:bg-white/[.02]";
  return (
    <div className={cx("max-w-[95%] rounded-2xl rounded-ss-sm border p-4 text-sm", tone)}>
      <div className="mb-1 flex items-center gap-2">
        <Sparkles className="h-3.5 w-3.5 text-teal-500" />
        <Badge tone={r.status === "preview" ? "amber" : r.status === "clarify" ? "indigo" : r.status === "error" ? "red" : "teal"}>{t(`assistant.status.${r.status}`)}</Badge>
        <span className="text-[11px] text-slate-400">{t(`assistant.intent.${r.intent}`, { defaultValue: r.intent })}</span>
      </div>
      <p className="whitespace-pre-line text-slate-800 dark:text-slate-100">{r.message}</p>
      {r.table?.rows?.length > 0 && (
        <div className="mt-3 max-h-60 overflow-auto rounded-xl border border-slate-200 scrollbar-thin dark:border-white/10">
          <table className="min-w-full text-xs">
            <thead className="sticky top-0 bg-slate-50 dark:bg-navy-900"><tr>{r.table.columns.map((h: string) => <th key={h} className="th text-start">{h}</th>)}</tr></thead>
            <tbody>{r.table.rows.map((row: any[], i: number) => <tr key={i} className="border-t border-slate-100 dark:border-white/5">{row.map((v, j) => <td key={j} className="px-3 py-1.5">{String(v ?? "")}</td>)}</tr>)}</tbody>
          </table>
        </div>
      )}
      {r.warnings?.map((w: string) => <p key={w} className="mt-2 flex items-start gap-1.5 text-xs text-amber-700 dark:text-amber-300"><AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />{w}</p>)}
      {r.options?.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">{r.options.map((o: any) => <button key={o.label} onClick={() => onAsk(o.query)} className="btn-outline px-2.5 py-1 text-xs">{o.label}</button>)}</div>
      )}
      {r.suggestions?.length > 0 && (
        <ul className="mt-2 space-y-1">{r.suggestions.map((s: string) => <li key={s}><button onClick={() => onAsk(s)} className="text-start text-xs text-brand-600 hover:underline dark:text-brand-300">→ {s}</button></li>)}</ul>
      )}
      {r.action && !c && !turn.dismissed && canAct && (
        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-amber-200/70 pt-3 dark:border-amber-500/20">
          <span className="text-xs text-slate-500">{t("assistant.confirmHint")}</span>
          <div className="flex-1" />
          <button className="btn-outline px-3 py-1.5 text-xs" onClick={onCancel} disabled={busy}><X className="h-3.5 w-3.5" />{t("common.cancel")}</button>
          <button className="btn-teal px-3 py-1.5 text-xs" onClick={onConfirm} disabled={busy}><Check className="h-3.5 w-3.5" />{r.action.label}</button>
        </div>
      )}
      {turn.dismissed && !c && <p className="mt-2 text-xs text-slate-400">{t("assistant.cancelled")}</p>}
      {c && (
        <div className={cx("mt-3 rounded-xl p-3 text-sm", c.status === "error" ? "bg-rose-50 text-rose-700 dark:bg-rose-500/10 dark:text-rose-300" : "bg-emerald-50 text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-200")}>
          <p className="flex items-start gap-2">{c.status === "error" ? <AlertTriangle className="mt-0.5 h-4 w-4" /> : <Check className="mt-0.5 h-4 w-4" />}{c.message}</p>
          {turn.job && (
            <div className="mt-2">
              <div className="mb-1 flex justify-between text-xs"><span>{t(`generator.phase.${turn.job.phase}`, { defaultValue: turn.job.phase })}</span><span>{turn.job.elapsed_s}s</span></div>
              <Progress value={turn.job.state === "done" ? 100 : (100 * turn.job.elapsed_s) / ((turn.job.time_limit || 20) * 1.4 + 5)} tone="teal" />
              {turn.job.state === "done" && <p className="mt-1 text-xs">{t("assistant.jobDone", { id: turn.job.timetable_id })}</p>}
              {turn.job.state === "error" && <p className="mt-1 text-xs text-rose-600">{turn.job.error}</p>}
            </div>
          )}
        </div>
      )}
      {(c?.link || r.link) && (c?.status !== "error") && (
        <button onClick={() => (window.location.hash = `/${c?.link || r.link}`)} className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:underline dark:text-brand-300">
          {t("assistant.open")} {t(`nav.${c?.link || r.link}`)} <ArrowUpRight className="h-3.5 w-3.5 rtl:-scale-x-100" />
        </button>
      )}
    </div>
  );
}
