import { AppProvider, useApp, useHashRoute, useTheme } from "./context";
import Layout from "./components/Layout";
import { ToastProvider } from "./components/ui";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Structure from "./pages/Structure";
import Programs from "./pages/Programs";
import Sections from "./pages/Sections";
import Students from "./pages/Students";
import Teachers from "./pages/Teachers";
import Modules from "./pages/Modules";
import Rooms from "./pages/Rooms";
import Equipment from "./pages/Equipment";
import Offices from "./pages/Offices";
import Generator from "./pages/Generator";
import Results from "./pages/Results";
import Conflicts from "./pages/Conflicts";
import Utilization from "./pages/Utilization";
import Exams from "./pages/Exams";
import Replacements from "./pages/Replacements";
import Ramadan from "./pages/Ramadan";
import Imports from "./pages/Imports";
import Reports from "./pages/Reports";
import Exports from "./pages/Exports";
import SettingsPage from "./pages/Settings";
import Security from "./pages/Security";
import Users from "./pages/Users";

const PAGES: Record<string, () => JSX.Element | null> = {
  dashboard: Dashboard, structure: Structure, programs: Programs, sections: Sections, students: Students, teachers: Teachers,
  modules: Modules, rooms: Rooms, equipment: Equipment, offices: Offices, generator: Generator, results: Results,
  conflicts: Conflicts, utilization: Utilization, exams: Exams, replacements: Replacements, ramadan: Ramadan,
  imports: Imports, reports: Reports, exports: Exports, settings: SettingsPage, security: Security, users: Users,
};
const ALIASES: Record<string, string> = { overview: "dashboard", groups: "sections" }; // routes of the previous version

function Shell() {
  const { user, meta, settings } = useApp();
  const [route0, go] = useHashRoute();
  useTheme();
  if (!user) return <Login />;
  if (!meta || !settings) return <Splash />;
  const route = ALIASES[route0] || route0;
  const Page = PAGES[route] || Dashboard;
  return <Layout route={PAGES[route] ? route : "dashboard"} go={go}><Page /></Layout>;
}

function Splash() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-navy-950">
      <img src="/favicon.svg" alt="Slotify" className="h-14 w-14 animate-pulseglow rounded-[22%]" />
    </div>
  );
}

export default function App() {
  return <ToastProvider><AppProvider><Shell /></AppProvider></ToastProvider>;
}
