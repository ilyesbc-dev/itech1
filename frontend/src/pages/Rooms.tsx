import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Building2, CalendarPlus, FileUp, Map, Plus, Table2, Trash2 } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { AvailabilityGrid, ImportWizard, MultiCheck } from "../components/Editors";
import { Badge, Card, Confirm, cx, DataTable, Empty, errMsg, Field, Loading, Modal, PageHeader, Tabs, useAsync, useToast } from "../components/ui";

export const STATUS = {
  available: { cls: "bg-emerald-500", soft: "bg-emerald-50 border-emerald-200 text-emerald-800 dark:bg-emerald-500/10 dark:border-emerald-500/30 dark:text-emerald-200" },
  occupied: { cls: "bg-rose-500", soft: "bg-rose-50 border-rose-200 text-rose-800 dark:bg-rose-500/10 dark:border-rose-500/30 dark:text-rose-200" },
  reserved: { cls: "bg-amber-500", soft: "bg-amber-50 border-amber-200 text-amber-800 dark:bg-amber-500/10 dark:border-amber-500/30 dark:text-amber-200" },
  unavailable: { cls: "bg-slate-400", soft: "bg-slate-100 border-slate-200 text-slate-500 dark:bg-white/5 dark:border-white/10 dark:text-slate-400" },
} as const;

export default function Rooms() {
  const { t } = useTranslation();
  const [tab, setTab] = useState<"inventory" | "reservations">("inventory");
  return (
    <div>
      <PageHeader icon={<Building2 className="h-6 w-6" />} title={t("nav.rooms")} subtitle={t("rooms.subtitle")}
        actions={<Tabs value={tab} onChange={setTab} items={[{ value: "inventory", label: t("rooms.inventory") }, { value: "reservations", label: t("rooms.reservations") }]} />} />
      {tab === "inventory" && <Inventory />}
      {tab === "reservations" && <Reservations />}
    </div>
  );
}

export function Legend() {
  const { t } = useTranslation();
  return <div className="flex flex-wrap gap-3 text-xs">{Object.entries(STATUS).map(([k, v]) => <span key={k} className="inline-flex items-center gap-1.5"><span className={cx("h-3 w-3 rounded", v.cls)} />{t(`occ.${k}`)}</span>)}</div>;
}

export function OccupancyMap() {
  const { t } = useTranslation();
  const { meta, version, settings } = useApp();
  const today = new Date();
  const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  // Friday is a holiday and Saturday is the usual rest day: default to the next Sunday in that case
  const shift = today.getDay() === 5 ? 2 : today.getDay() === 6 ? 1 : 0;
  const [date, setDate] = useState(iso(new Date(today.getTime() + shift * 86400000)));
  const [time, setTime] = useState(settings.timeslots_normal.slots[0].start);
  const [type, setType] = useState("");
  const [cap, setCap] = useState(0);
  const [equip, setEquip] = useState<string[]>([]);
  const [dept, setDept] = useState("all");
  const occ = useAsync(() => api.get(`/api/resources/occupancy?on=${date}&time=${time}`), [date, time, version]);
  const rooms = (occ.data?.rooms || []).filter((r: any) => (!type || r.type === type) && r.capacity >= cap &&
    equip.every((e) => r.equipment.includes(e)) && (dept === "all" || (dept === "pool" ? r.in_pool : !r.in_pool)));
  const buildings = useMemo(() => {
    const b: Record<string, Record<number, any[]>> = {};
    for (const r of rooms) { ((b[r.building] ||= {})[r.floor] ||= []).push(r); }
    return b;
  }, [rooms]);
  const times = [...new Set([...settings.timeslots_normal.slots.map((s: any) => s.start), ...settings.timeslots_ramadan.slots.map((s: any) => s.start)])].sort();
  return (
    <div className="space-y-6">
      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <Field label={t("common.date")}><input type="date" className="input" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
          <Field label={t("timetable.time")}><select className="input" value={time} onChange={(e) => setTime(e.target.value)}>{times.map((t: any) => <option key={t}>{t}</option>)}</select></Field>
          <Field label={t("rooms.type")}><select className="input" value={type} onChange={(e) => setType(e.target.value)}><option value="">{t("common.allTypes")}</option>{meta.room_types.map((x: string) => <option key={x} value={x}>{t(`roomType.${x}`)}</option>)}</select></Field>
          <Field label={t("rooms.department")}><select className="input" value={dept} onChange={(e) => setDept(e.target.value)}><option value="all">{t("common.all")}</option><option value="pool">{t("rooms.pool")}</option><option value="other">{t("rooms.otherDepts")}</option></select></Field>
          <Field label={t("rooms.minCapacity", { n: cap })}><input type="range" min={0} max={220} step={10} value={cap} onChange={(e) => setCap(+e.target.value)} className="w-36 accent-brand-600" /></Field>
          <Field label={t("nav.equipment")}><MultiCheck render={(o) => t(`equip.${o}`)} options={meta.equipment} value={equip} onChange={setEquip} /></Field>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-slate-100 pt-3 dark:border-white/5">
          <Legend />
          <span className="ms-auto text-xs text-slate-500">{occ.data ? `${t(`days.${occ.data.weekday}`)} · ${occ.data.timetable || t("dashboard.noTimetable")} · ${t("rooms.live")}` : ""}</span>
          {occ.data && Object.entries(occ.data.counts).map(([k, v]: any) => <Badge key={k} tone={k === "available" ? "green" : k === "occupied" ? "red" : k === "reserved" ? "amber" : "slate"}>{v} {t(`occ.${k}`)}</Badge>)}
        </div>
      </Card>
      {occ.loading && !occ.data ? <Loading /> : Object.keys(buildings).length === 0 ? <Empty title={t("rooms.noMatch")} /> : (
        <div className="grid gap-6 xl:grid-cols-2">
          {Object.entries(buildings).sort().map(([b, floors]) => (
            <Card key={b} title={t("rooms.building", { b })} subtitle={t("rooms.roomsN", { n: Object.values(floors).flat().length })}>
              <div className="space-y-4">
                {Object.entries(floors).sort((x, y) => +y[0] - +x[0]).map(([f, rs]) => (
                  <div key={f} className="flex gap-3">
                    <div className="flex w-14 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-center text-xs font-semibold text-slate-500 dark:bg-white/5">{t("rooms.floor", { f })}</div>
                    <div className="grid flex-1 grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
                      {rs.map((r: any) => {
                        const s = STATUS[r.status as keyof typeof STATUS];
                        return (
                          <div key={r.id} title={r.label} className={cx("relative rounded-xl border p-2.5 text-xs transition hover:shadow-card", s.soft)}>
                            <span className={cx("absolute end-2 top-2 h-2.5 w-2.5 rounded-full", s.cls)} />
                            <p className="font-bold">{r.code}</p>
                            <p className="opacity-75">{t(`roomType.${r.type}`)} · {r.capacity}</p>
                            <p className="mt-1 truncate font-medium">{r.label || t(`occ.${r.status}`)}</p>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function Matrix() {
  const { t } = useTranslation();
  const { version } = useApp();
  const [kind, setKind] = useState<"room" | "teacher" | "group">("room");
  const m = useAsync(() => api.get(`/api/resources/matrix?kind=${kind}`), [kind, version]);
  return (
    <Card title={t("util.matrix")} subtitle={m.data ? t("util.matrixSub", { name: m.data.timetable.name }) : ""} actions={<><Legend /><Tabs value={kind} onChange={setKind} items={[{ value: "room", label: t("nav.rooms") }, { value: "teacher", label: t("nav.teachers") }, { value: "group", label: t("sections.sections") }]} /></>}>
      {m.loading && !m.data ? <Loading /> : !m.data ? <Empty title={t("common.generateFirst")} /> : (
        <div className="overflow-x-auto scrollbar-thin">
          <table className="border-separate border-spacing-0.5 text-[10px]">
            <thead><tr><th className="sticky start-0 bg-white px-2 dark:bg-navy-900" />
              {m.data.days.map((d: string) => <th key={d} colSpan={m.data.slots.length} className="px-1 py-1 text-xs font-semibold text-slate-600 dark:text-slate-300">{t(`daysShort.${d}`)}</th>)}</tr>
              <tr><th className="sticky start-0 bg-white dark:bg-navy-900" />{m.data.days.flatMap((d: string) => m.data.slots.map((s: any) => <th key={d + s.start} className="w-9 font-normal text-slate-400">{s.start.slice(0, 2)}h</th>))}</tr></thead>
            <tbody>{m.data.rows.map((r: any) => (
              <tr key={r.id}><td className="sticky start-0 z-10 whitespace-nowrap bg-white pe-3 text-xs dark:bg-navy-900"><b>{r.label}</b> <span className="text-slate-400">{r.sub}</span></td>
                {r.cells.map((c: any, i: number) => <td key={i} title={`${t(`occ.${c.status}`)}${c.label ? ` – ${c.label}` : ""}`}
                  className={cx("h-6 w-9 rounded", STATUS[c.status as keyof typeof STATUS].cls, c.status === "available" && "opacity-30")} />)}</tr>))}</tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function Inventory() {
  const { t } = useTranslation();
  const { meta, can, version } = useApp();
  const toast = useToast();
  const rooms = useAsync(() => api.get("/api/rooms"), [version]);
  const [edit, setEdit] = useState<any>(null);
  const [del, setDel] = useState<any>(null);
  const [imp, setImp] = useState(false);
  const save = async () => {
    const { id, department_id, in_pool, own, occupants, ...body } = edit;
    try { if (id) await api.put(`/api/rooms/${id}`, body); else await api.post("/api/rooms", body); toast("success", t("common.saved")); setEdit(null); rooms.reload(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  return (
    <Card actions={can("planner") && <><button className="btn-outline" onClick={() => setImp(true)}><FileUp className="h-4 w-4" />{t("common.import")}</button>
      <button className="btn-primary" onClick={() => setEdit({ code: "", name: "", type: "TD_ROOM", capacity: 40, equipment: [], building: "A", floor: 0, is_available: true, is_shared: false, unavailability: {} })}><Plus className="h-4 w-4" />{t("rooms.add")}</button></>}
      title={t("rooms.inventory")} subtitle={t("rooms.inventorySub")}>
      {rooms.loading && !rooms.data ? <Loading /> : (
        <DataTable rows={rooms.data || []} onRowClick={(r) => setEdit({ ...r })} searchKeys={(r: any) => `${r.code} ${r.name} ${r.type} ${r.equipment.join(" ")}`}
          columns={[
            { key: "code", label: t("common.room"), render: (r: any) => <div><p className="font-semibold">{r.code}</p><p className="text-xs text-slate-400">{r.name}</p></div> },
            { key: "type", label: t("rooms.type"), render: (r: any) => <Badge tone="indigo">{t(`roomType.${r.type}`)}</Badge> },
            { key: "capacity", label: t("rooms.capacity"), render: (r: any) => r.type === "TEACHER_OFFICE" ? t("offices.occupancy", { n: r.occupants.length }) : r.capacity },
            { key: "equipment", label: t("nav.equipment"), render: (r: any) => <div className="flex flex-wrap gap-1">{r.equipment.map((e: string) => <Badge key={e}>{t(`equip.${e}`, { defaultValue: e })}</Badge>)}</div> },
            { key: "building", label: t("rooms.location"), render: (r: any) => t("rooms.locationValue", { b: r.building, f: r.floor }) },
            { key: "in_pool", label: t("rooms.poolCol"), render: (r: any) => r.own ? <Badge tone="teal">{t("rooms.own")}</Badge> : r.is_shared ? <Badge tone="violet">{t("rooms.shared")}</Badge> : <Badge>{t("rooms.otherDept")}</Badge> },
            { key: "is_available", label: t("common.status"), render: (r: any) => r.is_available ? <Badge tone="green">{t("rooms.inService")}</Badge> : <Badge tone="red">{t("occ.unavailable")}</Badge> },
          ]} />
      )}
      {edit && (
        <Modal open wide onClose={() => setEdit(null)} title={edit.id ? t("common.editX", { x: edit.code }) : t("rooms.new")}
          footer={<>{edit.id && can("admin") && <button className="btn-outline me-auto text-rose-600" onClick={() => { setDel(edit); setEdit(null); }}><Trash2 className="h-4 w-4" />{t("common.delete")}</button>}
            <button className="btn-outline" onClick={() => setEdit(null)}>{t("common.cancel")}</button>{can("planner") && <button className="btn-primary" onClick={save}>{t("common.save")}</button>}</>}>
          <div className="grid gap-4 md:grid-cols-3">
            <Field label={t("common.code")}><input className="input" value={edit.code} onChange={(e) => setEdit({ ...edit, code: e.target.value.toUpperCase() })} /></Field>
            <Field label={t("common.name")} className="md:col-span-2"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label={t("rooms.type")}><select className="input" value={edit.type} onChange={(e) => setEdit({ ...edit, type: e.target.value, capacity: e.target.value === "TEACHER_OFFICE" ? 3 : edit.capacity })}>{meta.room_types.map((x: string) => <option key={x} value={x}>{t(`roomType.${x}`)}</option>)}</select></Field>
            <Field label={edit.type === "TEACHER_OFFICE" ? t("offices.max") : t("rooms.seats")}><input className="input" type="number" min={1} max={edit.type === "TEACHER_OFFICE" ? 3 : 2000} value={edit.capacity} onChange={(e) => setEdit({ ...edit, capacity: +e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-2"><Field label={t("rooms.buildingLabel")}><input className="input" value={edit.building} onChange={(e) => setEdit({ ...edit, building: e.target.value })} /></Field>
              <Field label={t("rooms.floorLabel")}><input className="input" type="number" value={edit.floor} onChange={(e) => setEdit({ ...edit, floor: +e.target.value })} /></Field></div>
            <Field label={t("nav.equipment")} className="md:col-span-3"><MultiCheck render={(o) => t(`equip.${o}`)} options={meta.equipment} value={edit.equipment} onChange={(v) => setEdit({ ...edit, equipment: v })} /></Field>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.is_available} onChange={(e) => setEdit({ ...edit, is_available: e.target.checked })} />{t("rooms.inService")}</label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.is_shared} onChange={(e) => setEdit({ ...edit, is_shared: e.target.checked })} />{t("rooms.sharedWith")}</label>
            <div className="md:col-span-3"><AvailabilityGrid label={t("rooms.unavailablePeriods")} value={edit.unavailability} onChange={(v) => setEdit({ ...edit, unavailability: v })} /></div>
          </div>
        </Modal>
      )}
      <Confirm open={!!del} onClose={() => setDel(null)} danger title={t("rooms.delete")} confirmLabel={t("common.delete")} text={t("rooms.deleteText", { x: del?.code })}
        onConfirm={async () => { try { await api.del(`/api/rooms/${del.id}`); rooms.reload(); toast("success", t("common.deleted")); } catch (e) { toast("error", errMsg(e)); } }} />
      <ImportWizard open={imp} onClose={() => setImp(false)} entity="room" onDone={rooms.reload} />
    </Card>
  );
}

function Reservations() {
  const { t } = useTranslation();
  const { meta, can, version } = useApp();
  const toast = useToast();
  const res = useAsync(() => api.get("/api/reservations"), [version]);
  const rooms = useAsync(() => api.get("/api/rooms"), []);
  const [f, setF] = useState<any>({ room_id: "", mode: "date", date: "", day: "SUN", start: "08:00", end: "09:30", purpose: "" });
  const create = async () => {
    try {
      await api.post("/api/reservations", { room_id: +f.room_id, date: f.mode === "date" ? f.date : null, day: f.mode === "weekly" ? f.day : null, start: f.start, end: f.end, purpose: f.purpose });
      toast("success", t("rooms.reserved")); res.reload();
    } catch (e) { toast("error", errMsg(e)); }
  };
  const roomCode = (id: number) => rooms.data?.find((r: any) => r.id === id)?.code;
  return (
    <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
      <Card title={t("rooms.newReservation")} icon={<CalendarPlus className="h-4 w-4" />} subtitle={t("rooms.overlapRejected")}>
        <div className="space-y-3">
          <Field label={t("common.room")}><select className="input" value={f.room_id} onChange={(e) => setF({ ...f, room_id: e.target.value })}><option value="">{t("common.choose")}</option>
            {rooms.data?.filter((r: any) => r.in_pool).map((r: any) => <option key={r.id} value={r.id}>{r.code} – {r.name}</option>)}</select></Field>
          <Tabs value={f.mode} onChange={(v) => setF({ ...f, mode: v })} items={[{ value: "date", label: t("rooms.oneOff") }, { value: "weekly", label: t("rooms.weekly") }]} />
          {f.mode === "date" ? <Field label={t("common.date")}><input type="date" className="input" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
            : <Field label={t("rooms.weekday")}><select className="input" value={f.day} onChange={(e) => setF({ ...f, day: e.target.value })}>{meta.days.map((d: string) => <option key={d} value={d}>{t(`days.${d}`)}</option>)}</select></Field>}
          <div className="grid grid-cols-2 gap-2"><Field label={t("common.start")}><input type="time" className="input" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></Field>
            <Field label={t("common.end")}><input type="time" className="input" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></Field></div>
          <Field label={t("rooms.purpose")}><input className="input" value={f.purpose} onChange={(e) => setF({ ...f, purpose: e.target.value })} maxLength={200} /></Field>
          <button className="btn-primary w-full" disabled={!can("planner") || !f.room_id} onClick={create}>{t("rooms.reserve")}</button>
        </div>
      </Card>
      <Card title={t("rooms.reservations")}>
        <DataTable rows={res.data || []} columns={[
          { key: "room_id", label: t("common.room"), render: (r: any) => <b>{roomCode(r.room_id)}</b> },
          { key: "date", label: t("timetable.when"), render: (r: any) => r.date ? r.date : <Badge tone="indigo">{t("rooms.every", { d: t(`days.${r.day}`) })}</Badge> },
          { key: "start", label: t("timetable.time"), render: (r: any) => `${r.start}–${r.end}` },
          { key: "purpose", label: t("rooms.purpose") },
          { key: "id", label: "", render: (r: any) => can("planner") && !r.replacement_id ? <button className="btn-ghost px-2 py-1 text-xs text-rose-600" onClick={async () => { await api.del(`/api/reservations/${r.id}`); res.reload(); }}>{t("common.cancel")}</button> : r.replacement_id ? <Badge tone="amber">{t("nav.replacements")}</Badge> : null },
        ]} />
      </Card>
    </div>
  );
}
