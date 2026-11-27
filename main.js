// UniPlan AI desktop shell.
// Starts the local Python API (127.0.0.1 only), waits for it to be healthy, then opens a
// hardened BrowserWindow. No Node integration in the renderer, no remote content.
const { app, BrowserWindow, dialog } = require("electron");
const { spawn } = require("child_process");
const path = require("path");
const fs = require("fs");
const http = require("http");

const PORT = Number(process.env.UNIPLAN_PORT || 8765);
const ORIGIN = `http://127.0.0.1:${PORT}`;
const ROOT = path.resolve(__dirname, "..");
let server = null;

function pythonPath() {
  const candidates = process.platform === "win32"
    ? [path.join(ROOT, ".venv", "Scripts", "python.exe")]
    : [path.join(ROOT, ".venv", "bin", "python")];
  return candidates.find((p) => fs.existsSync(p)) || (process.platform === "win32" ? "python" : "python3");
}

function health() {
  return new Promise((resolve) => {
    const req = http.get(`${ORIGIN}/api/health`, (res) => { res.resume(); resolve(res.statusCode === 200); });
    req.on("error", () => resolve(false));
    req.setTimeout(1000, () => { req.destroy(); resolve(false); });
  });
}

async function startServer() {
  if (await health()) return; // already running (e.g. started from a terminal)
  // Fixed executable and argument list – no shell, no user-controlled strings.
  server = spawn(pythonPath(), ["-m", "app.main"], {
    cwd: path.join(ROOT, "backend"), env: { ...process.env, UNIPLAN_PORT: String(PORT) }, shell: false, windowsHide: true,
  });
  server.stdout.on("data", (d) => process.stdout.write(d));
  server.stderr.on("data", (d) => process.stderr.write(d));
  for (let i = 0; i < 120; i++) {
    if (await health()) return;
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error("The local optimisation server did not start. Run scripts/setup first.");
}

async function createWindow() {
  const win = new BrowserWindow({
    width: 1480, height: 940, minWidth: 1100, minHeight: 700, title: "UniPlan AI", backgroundColor: "#0c1128",
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true, webSecurity: true },
  });
  win.removeMenu();
  // Never navigate away from the local app; open nothing external.
  win.webContents.on("will-navigate", (e, url) => { if (!url.startsWith(ORIGIN)) e.preventDefault(); });
  win.webContents.setWindowOpenHandler(({ url }) => (url.startsWith("blob:") || url.startsWith(ORIGIN) ? { action: "allow" } : { action: "deny" }));
  win.webContents.session.setPermissionRequestHandler((_wc, _perm, cb) => cb(false));
  await win.loadURL(ORIGIN);
  if (process.env.UNIPLAN_SMOKE) { // CI smoke test: report that the UI loaded, then quit
    const img = await win.webContents.capturePage();
    fs.writeFileSync(process.env.UNIPLAN_SMOKE, img.toPNG());
    console.log("SMOKE_OK", await win.webContents.executeJavaScript("document.title"));
    app.quit();
  }
}

app.whenReady().then(async () => {
  try { await startServer(); await createWindow(); }
  catch (e) { dialog.showErrorBox("UniPlan AI", String(e.message || e)); app.quit(); }
});
app.on("window-all-closed", () => app.quit());
app.on("before-quit", () => { if (server && !server.killed) server.kill("SIGTERM"); }); // server seals the manifest on shutdown
