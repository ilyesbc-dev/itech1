// Verifies every static t("…") key exists in each locale and every dynamic namespace has its enum members.
import { mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "fs";
import { dirname, join } from "path";
import { fileURLToPath, pathToFileURL } from "url";
const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
process.chdir(ROOT);
const TMP = join(ROOT, ".i18n-tmp");
mkdirSync(TMP, { recursive: true });
for (const l of ["fr", "en", "ar"]) {
  const src = readFileSync(join("src", "locales", `${l}.ts`), "utf8").replace(/^import type fr from "\.\/fr";/m, "").replace(/: typeof fr/, "");
  writeFileSync(join(TMP, `${l}.mjs`), src);
}
const files = [];
const walk = (d) => readdirSync(d).forEach((f) => { const p = join(d, f); statSync(p).isDirectory() ? walk(p) : p.endsWith(".tsx") && files.push(p); });
walk("src");
const keys = new Set();
for (const f of files) {
  const s = readFileSync(f, "utf8");
  for (const m of s.matchAll(/\bt\(\s*"([a-zA-Z0-9_.]+)"/g)) keys.add(m[1]);
}
const load = async (l) => (await import(pathToFileURL(join(TMP, `${l}.mjs`)).href)).default;
const has = (o, k) => { let c = o; for (const p of k.split(".")) { if (c == null || !(p in c)) return false; c = c[p]; } return true; };
const enums = {
  days: ["SAT", "SUN", "MON", "TUE", "WED", "THU", "FRI"], daysShort: ["SAT", "SUN", "MON", "TUE", "WED", "THU", "FRI"],
  sessionType: ["COURSE", "TD", "TP", "ONLINE"], roomType: ["LECTURE_HALL", "TD_ROOM", "TP_ROOM", "LAB", "TEACHER_OFFICE", "ADMIN_OFFICE"],
  checks: Array.from({ length: 15 }, (_, i) => `H${i + 1}`), status: ["OPTIMAL", "FEASIBLE", "PARTIAL", "INFEASIBLE", "NO_SOLUTION"],
  "generator.phase": ["queued", "loading", "teachers", "baseline", "solving", "validating", "diagnosing", "done"],
  roles: ["admin", "planner", "viewer"], occ: ["available", "occupied", "reserved", "unavailable"],
  entity: ["teacher", "module", "group", "student", "room"], "assistant.status": ["answer", "preview", "clarify", "error", "done", "job"],
  "exams.check": ["group_overlap", "room_overlap", "invigilator_overlap", "capacity", "seating", "friday"],
  "conflicts.family": ["teacher_availability", "five_day", "room_capacity"], jobState: ["queued", "running", "done", "error"],
  navGroup: ["overview", "academic", "resources", "ai", "planning", "documents", "system"],
  nav: ["dashboard", "structure", "programs", "sections", "students", "teachers", "modules", "rooms", "equipment", "offices", "generator", "results",
    "conflicts", "utilization", "exams", "replacements", "ramadan", "imports", "reports", "exports", "settings", "security", "users"],
  equip: ["projector", "computers", "interactive_board", "lab_equipment", "network_equipment", "sound_system"],
  weights: ["student_gaps", "teacher_gaps", "daily_balance", "consecutive", "heavy_days", "room_changes", "unused_capacity", "time_preference", "teacher_preferences", "rest_day", "stability"],
};
let bad = 0;
for (const l of ["fr", "en", "ar"]) {
  const d = await load(l);
  for (const k of keys) if (!has(d, k) && !has(d, k + "_other")) { console.log(`[${l}] missing ${k}`); bad++; }
  for (const [ns, vals] of Object.entries(enums)) for (const v of vals) if (!has(d, `${ns}.${v}`)) { console.log(`[${l}] missing ${ns}.${v}`); bad++; }
}
console.log(`${keys.size} static keys checked in 3 languages, ${bad} problem(s)`);
rmSync(TMP, { recursive: true, force: true });
process.exit(bad ? 1 : 0);
