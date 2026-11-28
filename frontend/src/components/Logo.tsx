import { useTranslation } from "react-i18next";

// Slotify mark: an "S" drawn with timetable slots — filled cells are scheduled sessions, the accent cell
// is the slot the optimiser just placed. Flat colours, no gradients.
const S_CELLS = [
  [1, 1, 1],
  [1, 0, 0],
  [1, 1, 1],
  [0, 0, 1],
  [1, 1, 1],
];

export function LogoMark({ size = 36, className = "", mono = false }: { size?: number; className?: string; mono?: boolean }) {
  const cell = 9, gap = 3, pad = 9;
  const w = pad * 2 + 3 * cell + 2 * gap;
  const h = pad * 2 + 5 * cell + 4 * gap;
  const vb = Math.max(w, h);
  const ox = (vb - w) / 2, oy = (vb - h) / 2;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${vb} ${vb}`} className={className} role="img" aria-label="Slotify">
      <rect width={vb} height={vb} rx={vb * 0.24} fill={mono ? "currentColor" : "#1e2a5a"} />
      {S_CELLS.flatMap((row, r) => row.map((on, c) => {
        const accent = r === 2 && c === 1;
        return (
          <rect key={`${r}-${c}`} x={ox + pad + c * (cell + gap)} y={oy + pad + r * (cell + gap)} width={cell} height={cell} rx={2.2}
            fill={on ? (accent ? "#2dd4bf" : "#ffffff") : "none"} stroke={on ? "none" : "#ffffff"} strokeOpacity={0.22} strokeWidth={1} />
        );
      }))}
    </svg>
  );
}

export function Logo({ size = 36, sub = true, light = false }: { size?: number; sub?: boolean; light?: boolean }) {
  const { t } = useTranslation();
  return (
    <div className="flex items-center gap-3">
      <LogoMark size={size} />
      <div className="leading-tight" dir="auto">
        <p dir="ltr" className={`text-[17px] font-bold tracking-tight ${light ? "text-white" : "text-navy-900 dark:text-white"}`}>
          Slot<span className="text-teal-500">ify</span>
        </p>
        {sub && <p className={`text-[10px] font-medium uppercase tracking-[.12em] ${light ? "text-slate-400" : "text-slate-500"}`}>{t("brand.tagline")}</p>}
      </div>
    </div>
  );
}
