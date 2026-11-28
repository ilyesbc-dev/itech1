// Slotify desktop shell (Electron).
// - Packaged: starts the bundled backend (resources/backend/slotify-backend[.exe]) – no Python, Node or terminal needed.
// - Development: starts the backend from the repository virtual environment.
// The database lives in the per-user application-data folder (%APPDATA%\Slotify\data on Windows), never in Program Files.
const { app, BrowserWindow, dialog, Menu } = require("electron");
const { spawn, execFile } = require("child_process");
const path = require("path");
const fs = require("fs");
const http = require("http");

const PORT = Number(process.env.SLOTIFY_PORT || 8765);
const ORIGIN = `http://127.0.0.1:${PORT}`;
const ROOT = path.resolve(__dirname, "..");
let server = null;
let win = null;

if (!app.requestSingleInstanceLock()) { app.quit(); }
app.on("second-instance", () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });

function backendCommand() {
  const exe = process.platform === "win32" ? "slotify-backend.exe" : "slotify-backend";
  if (app.isPackaged) {
    return { cmd: path.join(process.resourcesPath, "backend", exe), args: [], cwd: path.join(process.resourcesPath, "backend") };
  }
  const py = process.platform === "win32" ? path.join(ROOT, ".venv", "Scripts", "python.exe") : path.join(ROOT, ".venv", "bin", "python");
  return { cmd: fs.existsSync(py) ? py : (process.platform === "win32" ? "python" : "python3"), args: ["-m", "app.main"], cwd: path.join(ROOT, "backend") };
}

function health() {
  return new Promise((resolve) => {
    const req = http.get(`${ORIGIN}/api/health`, (res) => { res.resume(); resolve(res.statusCode === 200); });
    req.on("error", () => resolve(false));
    req.setTimeout(1000, () => { req.destroy(); resolve(false); });
  });
}

function splash() {
  const s = new BrowserWindow({ width: 420, height: 300, frame: false, resizable: false, show: false, backgroundColor: "#0c1128",
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true } });
  const logo = fs.readFileSync(path.join(__dirname, "build", "icon.png")).toString("base64");
  s.loadURL("data:text/html;charset=utf-8," + encodeURIComponent(
    `<html><body style="margin:0;height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;background:#0c1128;color:#cbd5e1;font-family:Segoe UI,sans-serif">
     <img src="data:image/png;base64,${logo}" width="72" height="72" style="border-radius:16px"/>
     <h2 style="color:#fff;margin:16px 0 4px">Slot<span style="color:#2dd4bf">ify</span></h2>
     <p style="font-size:13px;margin:0">Démarrage du moteur d'optimisation…</p></body></html>`));
  s.once("ready-to-show", () => s.show());
  return s;
}

async function startServer() {
  if (await health()) return; // already running
  const { cmd, args, cwd } = backendCommand();
  const dataDir = path.join(app.getPath("userData"), "data");
  fs.mkdirSync(dataDir, { recursive: true });
  // fixed executable + fixed arguments, no shell
  server = spawn(cmd, args, { cwd, shell: false, windowsHide: true,
    env: { ...process.env, SLOTIFY_PORT: String(PORT), SLOTIFY_DATA_DIR: dataDir } });
  const log = fs.createWriteStream(path.join(app.getPath("userData"), "backend.log"), { flags: "a" });
  server.stdout.pipe(log); server.stderr.pipe(log);
  server.on("exit", (code) => { if (code && !app.isQuitting) dialog.showErrorBox("Slotify", `Le moteur local s'est arrêté (code ${code}). Journal : ${path.join(app.getPath("userData"), "backend.log")}`); });
  for (let i = 0; i < 180; i++) {
    if (await health()) return;
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error("Le moteur d'optimisation local n'a pas démarré (voir backend.log dans le dossier de données de Slotify).");
}

function stopServer() {
  if (!server || server.killed || server.exitCode !== null) return;
  if (process.platform === "win32") {
    execFile("taskkill", ["/pid", String(server.pid), "/T", "/F"], () => {}); // whole process tree, no shell
  } else {
    server.kill("SIGTERM");
  }
}

async function createWindow() {
  win = new BrowserWindow({
    width: 1480, height: 940, minWidth: 1100, minHeight: 700, title: "Slotify", show: false, backgroundColor: "#0c1128",
    icon: path.join(__dirname, "build", "icon.png"),
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true, webSecurity: true, spellcheck: false },
  });
  Menu.setApplicationMenu(null);
  win.webContents.on("will-navigate", (e, url) => { if (!url.startsWith(ORIGIN)) e.preventDefault(); });
  win.webContents.setWindowOpenHandler(({ url }) => (url.startsWith("blob:") || url.startsWith(ORIGIN) ? { action: "allow" } : { action: "deny" }));
  win.webContents.session.setPermissionRequestHandler((_wc, _perm, cb) => cb(false));
  win.once("ready-to-show", () => win.show());
  await win.loadURL(ORIGIN);
  if (process.env.SLOTIFY_SMOKE) { // automated smoke test: capture the UI, report, quit
    await new Promise((r) => setTimeout(r, 1500));
    fs.writeFileSync(process.env.SLOTIFY_SMOKE, (await win.webContents.capturePage()).toPNG());
    console.log("SMOKE_OK", await win.webContents.executeJavaScript("document.title"));
    app.quit();
  }
}

app.whenReady().then(async () => {
  const s = splash();
  try { await startServer(); await createWindow(); s.close(); }
  catch (e) { s.close(); dialog.showErrorBox("Slotify", String(e.message || e)); app.quit(); }
});
app.on("window-all-closed", () => app.quit());
app.on("before-quit", () => { app.isQuitting = true; stopServer(); });
process.on("exit", stopServer);
