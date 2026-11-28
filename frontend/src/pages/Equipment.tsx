import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Projector } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { Badge, Card, cx, Loading, PageHeader, useAsync } from "../components/ui";

/** Equipment inventory derived from the rooms (projectors, computers, labs…) and the modules that require it. */
export default function Equipment() {
  const { t } = useTranslation();
  const { meta, version } = useApp();
  const rooms = useAsync(() => api.get("/api/rooms"), [version]);
  const modules = useAsync(() => api.get("/api/modules"), [version]);
  const [sel, setSel] = useState<string>("");
  const stats = useMemo(() => {
    const tags = new Set<string>([...meta.equipment, ...(rooms.data || []).flatMap((r: any) => r.equipment)]);
    return [...tags].map((e) => {
      const rs = (rooms.data || []).filter((r: any) => r.equipment.includes(e));
      const ms = (modules.data || []).filter((m: any) => Object.values(m.room_requirements || {}).some((q: any) => (q?.equipment || []).includes(e)));
      return { tag: e, rooms: rs, seats: rs.reduce((a: number, r: any) => a + r.capacity, 0), modules: ms };
    }).sort((a, b) => b.rooms.length - a.rooms.length);
  }, [rooms.data, modules.data, meta.equipment]);
  const cur = stats.find((s) => s.tag === sel) || stats[0];
  if (rooms.loading && !rooms.data) return <Loading />;
  return (
    <div>
      <PageHeader icon={<Projector className="h-6 w-6" />} title={t("nav.equipment")} subtitle={t("equipment.subtitle")} />
      <div className="grid gap-6 xl:grid-cols-[1fr_1.2fr]">
        <Card title={t("equipment.inventory")}>
          <div className="space-y-2">
            {stats.map((s) => (
              <button key={s.tag} onClick={() => setSel(s.tag)} className={cx("flex w-full items-center justify-between rounded-xl border p-3 text-start transition",
                cur?.tag === s.tag ? "border-brand-300 bg-brand-50/50 dark:bg-brand-500/10" : "border-slate-200 hover:border-slate-300 dark:border-white/10")}>
                <span className="font-semibold">{t(`equip.${s.tag}`, { defaultValue: s.tag })}</span>
                <span className="flex gap-2"><Badge tone="teal">{t("equipment.roomsN", { n: s.rooms.length })}</Badge><Badge>{t("equipment.seatsN", { n: s.seats })}</Badge>
                  <Badge tone={s.modules.length ? "indigo" : "slate"}>{t("equipment.modulesN", { n: s.modules.length })}</Badge></span>
              </button>
            ))}
          </div>
        </Card>
        {cur && (
          <Card title={t(`equip.${cur.tag}`, { defaultValue: cur.tag })} subtitle={t("equipment.detail")}>
            <p className="label">{t("nav.rooms")}</p>
            <div className="mb-4 flex flex-wrap gap-1.5">{cur.rooms.map((r: any) => <Badge key={r.id} tone={r.in_pool ? "teal" : "slate"}>{r.code} · {t(`roomType.${r.type}`)} · {r.capacity}</Badge>)}
              {!cur.rooms.length && <p className="text-sm text-slate-500">{t("equipment.noRoom")}</p>}</div>
            <p className="label">{t("equipment.requiredBy")}</p>
            <div className="flex flex-wrap gap-1.5">{cur.modules.map((m: any) => <Badge key={m.id} tone="indigo">{m.code} · {m.level}</Badge>)}
              {!cur.modules.length && <p className="text-sm text-slate-500">{t("equipment.noModule")}</p>}</div>
            {cur.modules.length > 0 && !cur.rooms.some((r: any) => r.in_pool) && <p className="mt-3 text-sm text-rose-600">{t("equipment.shortage")}</p>}
          </Card>
        )}
      </div>
    </div>
  );
}
