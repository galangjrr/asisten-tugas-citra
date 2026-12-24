const { app, BrowserWindow, dialog, ipcMain, screen, session, shell } = require("electron");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const net = require("node:net");
const path = require("node:path");
const { fillAnswer } = require("./tuton-fill");
const { parseUsertext, parseDashboard } = require("./tuton-account");
const { findBookFrame } = require("./rbv-frame");

const HOST = "127.0.0.1";
const ROOT_DIR = path.join(__dirname, "..");
// Tinggi overlay tombol jendela disamakan dengan header aplikasi h-14
const TITLEBAR_HEIGHT = 56;
// Warna simbol tombol jendela mengikuti token teks sekunder di DESIGN.md
const SYMBOL_COLOR = { light: "#565c78", dark: "#9aa5ce" };

// Folder data permanen: .env, tugas tersimpan, dan profil Chromium. Tidak ikut terhapus saat aplikasi di-update.
const DATA_DIR = path.join(process.env.LOCALAPPDATA || app.getPath("appData"), "AsistenTugasCitra");

// Tuton UT berbasis Moodle. ATC_TUTON_URL hanya untuk uji lokal di mode dev.
const TUTON_URL = (!app.isPackaged && process.env.ATC_TUTON_URL) || "https://elearning.ut.ac.id/";

// ATC_DEBUG_PORT membuka port DevTools Protocol di 127.0.0.1 untuk inspeksi halaman, hanya di mode dev
if (!app.isPackaged && /^\d+$/.test(process.env.ATC_DEBUG_PORT || "")) {
  app.commandLine.appendSwitch("remote-debugging-port", process.env.ATC_DEBUG_PORT);
}

let backend = null;
let backendPort = 0;
let isQuitting = false;
let win = null;
let tutonWin = null;

// Profil Chromium disimpan permanen supaya localStorage seperti nama dan NIM tetap ingat
app.setPath("userData", path.join(DATA_DIR, "electron"));

// localStorage terikat ke alamat lengkap dengan port. Port yang berganti tiap dibuka membuat nama, NIM, draf,
// dan pilihan mesin tulis hilang, jadi port tetap dicoba dulu. Port acak hanya dipakai kalau port ini terisi.
const PREFERRED_PORT = 47613;

function findFreePort(preferred = PREFERRED_PORT) {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.once("error", (err) => (preferred ? resolve(findFreePort(0)) : reject(err)));
    srv.listen(preferred, HOST, () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });
}

function waitForServer(port, proc, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  return new Promise((resolve, reject) => {
    const attempt = () => {
      const sock = net.connect(port, HOST);
      sock.once("connect", () => {
        sock.destroy();
        resolve();
      });
      sock.once("error", () => {
        sock.destroy();
        if (proc.exitCode !== null) return reject(new Error(`Mesin aplikasi langsung berhenti saat dinyalakan, kode ${proc.exitCode}. Berkas aplikasi mungkin rusak atau diblokir antivirus.`));
        if (Date.now() > deadline) return reject(new Error("Mesin aplikasi tidak menyala dalam 30 detik. Laptop mungkin sedang berat, atau antivirus masih memeriksanya."));
        setTimeout(attempt, 150);
      });
    };
    attempt();
  });
}

// Versi terpasang memakai exe backend hasil PyInstaller, versi dev memakai python langsung
// stdin dibiarkan berupa pipe yang tidak pernah ditulis. Kalau Electron mati dengan cara apa pun,
// Windows menutup pipe itu dan backend yang menunggu stdin langsung ikut berhenti.
function startBackend(port) {
  const options = { windowsHide: true, stdio: ["pipe", "ignore", "ignore"] };
  const args = [String(port), "--exit-with-parent"];
  if (app.isPackaged) {
    const exe = path.join(process.resourcesPath, "backend", "AsistenTugasCitraServer.exe");
    // Backend membaca .env dari cwd, jadi cwd diarahkan ke folder data permanen
    fs.mkdirSync(DATA_DIR, { recursive: true });
    return spawn(exe, args, { ...options, cwd: DATA_DIR });
  }
  const python = process.env.PYTHON || "python";
  return spawn(python, [path.join(ROOT_DIR, "run_app.py"), ...args], { ...options, cwd: ROOT_DIR });
}

const loadingPage = `data:text/html;charset=utf-8,${encodeURIComponent(`<!doctype html>
<html><body style="margin:0;height:100vh;display:grid;place-items:center;background:#1a1b26;color:#9aa5ce;font:500 13px 'Segoe UI',sans-serif;-webkit-app-region:drag">
Menyiapkan Asisten Tugas Citra</body></html>`)}`;

// Lebar jendela sebagai bagian dari lebar layar. Tuton lebih lebar supaya bentangan dua lembar RBV dan menu sampingnya muat.
const ASSISTANT_WIDTH_RATIO = 0.7;
const TUTON_WIDTH_RATIO = 0.85;

// Tinggi penuh area kerja layar tanpa taskbar, lebar proporsional dari lebar layar, di tengah layar tempat kursor berada
function windowBounds(widthRatio) {
  const { x, y, width, height } = screen.getDisplayNearestPoint(screen.getCursorScreenPoint()).workArea;
  const w = Math.round(width * widthRatio);
  return { x: x + Math.round((width - w) / 2), y, width: w, height };
}

function createWindow() {
  win = new BrowserWindow({
    ...windowBounds(ASSISTANT_WIDTH_RATIO),
    minWidth: 400,
    minHeight: 500,
    title: "Asisten Tugas Citra",
    // Versi terpasang otomatis memakai ikon exe dari electron-builder
    icon: app.isPackaged ? undefined : path.join(ROOT_DIR, "assets", "icon.ico"),
    backgroundColor: "#1a1b26",
    // Title bar bawaan disembunyikan, tombol jendela native dipasang di atas header web dengan latar transparan
    titleBarStyle: "hidden",
    titleBarOverlay: { color: "#00000000", symbolColor: SYMBOL_COLOR.dark, height: TITLEBAR_HEIGHT },
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      sandbox: true,
    },
  });
  win.removeMenu();

  // Tautan Tuton dan RBV dibuka di jendela Tuton supaya login, F9, dan Pakai soal ini tetap jalan.
  // Tautan eksternal lain seperti DOI dibuka di browser bawaan, bukan di jendela aplikasi.
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (isTutonUrl(url)) openTuton(url);
    else if (url.startsWith("http://") || url.startsWith("https://")) shell.openExternal(url);
    return { action: "deny" };
  });

  // Hasil unduhan dilaporkan ke halaman, supaya jelas tersimpan di mana atau kenapa gagal
  win.webContents.session.on("will-download", (event, item) => {
    item.once("done", (_event, state) => sendToApp("download-status", { state, name: item.getFilename(), path: item.getSavePath() }));
  });
  win.webContents.on("render-process-gone", async (event, details) => {
    if (isQuitting || details.reason === "clean-exit") return;
    await dialog.showMessageBox(win, {
      type: "error", title: "Asisten Tugas Citra", message: "Tampilan aplikasi berhenti", buttons: ["Muat ulang"], noLink: true,
      detail: "Laptop mungkin kehabisan memori. Naskah yang tersimpan dan draf soal tetap aman.",
    });
    if (!win.isDestroyed()) win.reload();
  });

  win.loadURL(loadingPage);
}

function sendToApp(channel, payload) {
  if (win && !win.isDestroyed()) win.webContents.send(channel, payload);
}

function isTutonUrl(url) {
  try {
    const { protocol, hostname, origin } = new URL(url);
    if (!app.isPackaged && process.env.ATC_TUTON_URL && origin === new URL(process.env.ATC_TUTON_URL).origin) return true;
    return protocol === "https:" && (hostname === "ut.ac.id" || hostname.endsWith(".ut.ac.id"));
  } catch (err) {
    return false;
  }
}

const LOGIN_HOSTS = ["login.microsoftonline.com", "login.live.com"];

function isLoginPopup(url) {
  if (url === "about:blank") return true;
  try {
    const { protocol, hostname } = new URL(url);
    return protocol === "https:" && LOGIN_HOSTS.includes(hostname);
  } catch (err) {
    return false;
  }
}

// Jendela Tuton memakai sesi terpisah yang disimpan permanen, jadi login cukup sekali dan cookie Tuton
// tidak bercampur dengan halaman Asisten. Password tidak pernah dibaca, login diketik sendiri oleh pengguna.
function openTuton(url = TUTON_URL) {
  if (tutonWin && !tutonWin.isDestroyed()) {
    if (tutonWin.isMinimized()) tutonWin.restore();
    tutonWin.focus();
    // Pindah situs saja, misal Tuton ke RBV. Halaman Tuton yang sedang dibuka, mungkin berisi jawaban setengah jadi, tidak dimuat ulang.
    if (new URL(url).hostname !== new URL(tutonWin.webContents.getURL() || url).hostname) tutonWin.loadURL(url);
    return;
  }
  tutonWin = new BrowserWindow({
    ...windowBounds(TUTON_WIDTH_RATIO),
    minWidth: 400,
    minHeight: 500,
    title: "Tuton UT",
    icon: app.isPackaged ? undefined : path.join(ROOT_DIR, "assets", "icon.ico"),
    autoHideMenuBar: true,
    webPreferences: {
      partition: "persist:tuton",
      preload: path.join(__dirname, "tuton-preload.js"),
      contextIsolation: true,
      sandbox: true,
    },
  });
  tutonWin.removeMenu();
  tutonWin.webContents.setWindowOpenHandler(({ url }) => {
    // Login MyUT membuka popup Microsoft yang dimulai dari about:blank. Popup itu harus jadi jendela anak
    // dengan sesi yang sama, kalau tidak halaman MyUT tidak pernah menerima hasil login dan tombol Masuk terlihat diam.
    if (isLoginPopup(url) && isTutonUrl(tutonWin.webContents.getURL())) {
      return { action: "allow", overrideBrowserWindowOptions: { width: 520, height: 720, autoHideMenuBar: true } };
    }
    // Tautan Tuton yang membuka tab baru tetap dibuka di jendela ini, tautan luar ke browser bawaan
    if (isTutonUrl(url)) tutonWin.loadURL(url);
    else if (url.startsWith("http://") || url.startsWith("https://")) shell.openExternal(url);
    return { action: "deny" };
  });
  // Tanpa ini halaman yang gagal dibuka cuma jadi jendela kosong. Kode -3 berarti pindah halaman, bukan galat.
  tutonWin.webContents.on("did-fail-load", async (event, code, description, failedUrl, isMainFrame) => {
    if (!isMainFrame || code === -3 || !tutonWin) return;
    const target = tutonWin;
    const offline = [-105, -106, -109, -118].includes(code);
    const { response } = await dialog.showMessageBox(target, {
      type: "warning", title: "Tuton UT", message: "Halaman UT gagal dibuka", buttons: ["Coba lagi", "Tutup"], cancelId: 1, noLink: true,
      detail: `${offline ? "Laptop tidak tersambung ke internet, atau server UT sedang tidak bisa dihubungi." : "Server UT menolak atau sedang bermasalah."}\nKode: ${description || code}`,
    });
    if (response === 0 && !target.isDestroyed()) target.loadURL(failedUrl);
  });
  tutonWin.on("closed", () => {
    tutonWin = null;
  });
  tutonWin.on("focus", () => { rbvTarget = tutonWin; });
  listenF9(tutonWin.webContents);
  // Pembaca buku RBV bisa terbuka sebagai jendela anak. Jendela itu ikut mendengar F9 dan jadi sasaran jepret.
  tutonWin.webContents.on("did-create-window", (child) => {
    child.removeMenu();
    listenF9(child.webContents);
    child.on("focus", () => { rbvTarget = child; });
    rbvTarget = child;
  });

  tutonWin.loadURL(url);
}

// Jendela Tuton atau jendela anaknya yang terakhir difokus, jadi F9 dari jendela Asisten memotret halaman yang sedang dibaca
let rbvTarget = null;

// Tombol pintas F9 untuk jepret lembar bacaan RBV secara pasif dari luar tanpa menyentuh DOM
function listenF9(contents) {
  contents.on("before-input-event", (event, input) => {
    if (input.type === "keyDown" && input.key === "F9" && !input.isAutoRepeat) {
      event.preventDefault();
      captureRbvPage(BrowserWindow.fromWebContents(contents));
    }
  });
}

// Di pembaca RBV hanya bingkai lembar buku yang dipotret. Halaman lain, atau jika bingkai tidak ketemu, dipotret utuh.
async function bookFrameRect(contents) {
  try {
    if (new URL(contents.getURL()).hostname !== "pustaka.ut.ac.id") return undefined;
    const find = () => Promise.race([
      contents.executeJavaScript(`(${findBookFrame})()`, true),
      new Promise((resolve) => setTimeout(() => resolve(null), 1500)),
    ]);
    // Pembaca yang masih menggambar atau menata ulang lembar belum punya bingkai, jadi dicoba sekali lagi sesaat kemudian
    let frame = await find();
    if (!frame) {
      await new Promise((resolve) => setTimeout(resolve, 500));
      frame = await find();
    }
    if (!frame || frame.width < 100 || frame.height < 100) return undefined;
    // Ukuran dari halaman dalam piksel CSS, capturePage memakai piksel jendela, jadi dikali zoom halaman
    const zoom = contents.getZoomFactor();
    return {
      x: Math.round(frame.x * zoom), y: Math.round(frame.y * zoom), width: Math.round(frame.width * zoom), height: Math.round(frame.height * zoom),
      clipped: Boolean(frame.clipped),
    };
  } catch (err) {
    return undefined;
  }
}

let isCapturingRbv = false;

async function captureRbvPage(target) {
  if (isCapturingRbv) return;
  const source = [target, rbvTarget, tutonWin].find((w) => w && !w.isDestroyed());
  if (!source) {
    openTuton();
    return;
  }
  if (!win || win.isDestroyed()) return;
  isCapturingRbv = true;
  try {
    // Jendela yang diminimize tidak digambar ulang, hasil jepretnya kosong
    if (source.isMinimized()) source.restore();
    const frame = await bookFrameRect(source.webContents);
    const image = await source.webContents.capturePage(frame && { x: frame.x, y: frame.y, width: frame.width, height: frame.height });
    if (image.isEmpty()) {
      win.webContents.send("rbv-screenshot-captured", { error: "Halaman RBV belum tampil di layar. Buka jendela bukunya, lalu tekan F9 lagi." });
      return;
    }
    win.webContents.send("rbv-screenshot-captured", {
      data: image.toDataURL(),
      title: source.getTitle() || "Ruang Baca Virtual",
      url: source.webContents.getURL(),
      note: frame && frame.clipped ? "Sebagian lembar tertutup menu pembaca. Tutup menu samping RBV lalu tekan F9 lagi supaya teksnya utuh." : "",
    });
  } catch (err) {
    console.error("Gagal menjepret halaman RBV:", err);
    win.webContents.send("rbv-screenshot-captured", { error: "Halaman RBV gagal dijepret. Coba tekan F9 lagi." });
  } finally {
    setTimeout(() => {
      isCapturingRbv = false;
    }, 250);
  }
}

// ---------- Status login Tuton untuk chip akun di header Asisten ----------
// null berarti belum diketahui, misalnya belum dicek atau jaringan mati
let tutonStatus = null;

function setTutonStatus(status) {
  tutonStatus = status;
  if (win && !win.isDestroyed()) win.webContents.send("tuton-status", status);
}

// Saat aplikasi dibuka jendela Tuton belum tentu terbuka, jadi sesi tersimpan dicek lewat halaman dasbor.
// Moodle mengalihkan ke halaman login jika sesi sudah habis, dan halaman itu tidak punya menu akun.
async function checkTutonLogin() {
  try {
    const res = await session.fromPartition("persist:tuton").fetch(new URL("my/", TUTON_URL).href);
    if (!res.ok) return { loggedIn: false, name: "", nim: "" };
    return parseDashboard(await res.text());
  } catch (err) {
    return null;
  }
}

// Jendela Tuton melapor setiap halaman selesai dimuat. Halaman RBV atau login Microsoft tidak punya menu akun, jadi diabaikan.
ipcMain.on("tuton-status", (event, payload) => {
  if (!tutonWin || event.sender !== tutonWin.webContents || !isTutonUrl(event.senderFrame.url)) return;
  if (!payload || typeof payload !== "object") return;
  if (payload.usertext) setTutonStatus(parseUsertext(payload.usertext));
  else if (payload.onLoginPage) setTutonStatus({ loggedIn: false, name: "", nim: "" });
});

ipcMain.handle("get-tuton-status", async (event) => {
  if (!win || event.sender !== win.webContents) return null;
  if (!tutonStatus) tutonStatus = await checkTutonLogin();
  return tutonStatus;
});

// Keluar berarti menghapus cookie sesi Tuton di aplikasi ini saja. Akun Microsoft di browser lain tidak tersentuh.
ipcMain.handle("tuton-logout", async (event) => {
  if (!win || event.sender !== win.webContents) return null;
  if (tutonWin && !tutonWin.isDestroyed()) tutonWin.close();
  await session.fromPartition("persist:tuton").clearStorageData();
  setTutonStatus({ loggedIn: false, name: "", nim: "" });
  return tutonStatus;
});

ipcMain.on("capture-rbv-page", (event) => {
  if (win && event.sender === win.webContents) captureRbvPage();
});

// Hasil baca halaman hanya diterima dari jendela Tuton yang sedang membuka halaman UT
ipcMain.on("tuton-capture", (event, payload) => {
  if (!tutonWin || event.sender !== tutonWin.webContents || !isTutonUrl(event.senderFrame.url)) return;
  if (!win || win.isDestroyed()) return;
  win.webContents.send("tuton-capture", payload);
  if (win.isMinimized()) win.restore();
  win.focus();
});

// Naskah dari Asisten disusun di kolom jawaban Tuton. Tidak ada yang dikirim ke server Tuton,
// fillAnswer hanya mengisi editor dan pengguna sendiri yang menekan tombol kirim.
const FILL_TIMEOUT_MS = 8000;

ipcMain.handle("fill-tuton", async (event, payload) => {
  if (!win || event.sender !== win.webContents) return { ok: false, message: "Permintaan ditolak." };
  if (!payload || typeof payload.html !== "string" || typeof payload.text !== "string") {
    return { ok: false, message: "Naskah kosong atau rusak." };
  }
  if (!tutonWin || tutonWin.isDestroyed()) {
    return { ok: false, message: "Jendela Tuton belum dibuka. Buka Tuton, masuk ke halaman balas diskusi atau isian tugas, lalu coba lagi." };
  }
  if (!isTutonUrl(tutonWin.webContents.getURL())) {
    return { ok: false, message: "Jendela Tuton sedang tidak membuka halaman UT." };
  }
  const target = tutonWin;
  const args = JSON.stringify({ html: payload.html, text: payload.text, force: Boolean(payload.force) });
  const timeout = new Promise((resolve) => setTimeout(() => resolve(null), FILL_TIMEOUT_MS));
  let result;
  try {
    // Dijalankan di dunia utama halaman supaya bisa memakai API TinyMCE milik Moodle
    result = await Promise.race([target.webContents.executeJavaScript(`(${fillAnswer})(${args})`, true), timeout]);
  } catch (err) {
    console.error("Gagal mengisi kolom jawaban Tuton:", err);
  }
  if (!result || typeof result !== "object") {
    return { ok: false, message: "Kolom jawaban gagal diisi. Tunggu halaman Tuton selesai dimuat lalu coba lagi." };
  }
  if (result.ok && !target.isDestroyed()) {
    if (target.isMinimized()) target.restore();
    target.focus();
    // Fokus keyboard dipindah ke halaman. Tanpa ini ketikan bisa jatuh ke bingkai jendela, Space membuka menu jendela.
    target.webContents.focus();
  }
  return result;
});

ipcMain.on("set-theme", (event, isDark) => {
  const target = BrowserWindow.fromWebContents(event.sender);
  if (!target) return;
  target.setTitleBarOverlay({ color: "#00000000", symbolColor: isDark ? SYMBOL_COLOR.dark : SYMBOL_COLOR.light });
});

// Menyalakan backend dan menunggu sampai siap. Kalau nanti berhenti sendiri, halaman diberi tahu.
async function launchBackend(port) {
  const proc = startBackend(port);
  backend = proc;
  const failed = new Promise((resolve, reject) => proc.once("error", (err) => reject(new Error(`Mesin aplikasi tidak bisa dijalankan. ${err.message}`))));
  await Promise.race([waitForServer(port, proc), failed]);
  backendPort = port;
  proc.once("exit", () => {
    if (!isQuitting && backend === proc) sendToApp("backend-down");
  });
}

async function boot() {
  if (!win) createWindow();
  try {
    await launchBackend(await findFreePort());
    win.loadURL(`http://${HOST}:${backendPort}`);
    return true;
  } catch (err) {
    showFatal(err.message);
    return false;
  }
}

// Dipanggil dari halaman aplikasi atau halaman galat. Port lama dipakai lagi supaya halaman yang terbuka tetap tersambung.
let restarting = null;
ipcMain.handle("restart-backend", (event) => {
  if (!win || event.sender !== win.webContents) return false;
  if (!restarting) {
    restarting = (async () => {
      if (!backendPort) {
        if (backend && backend.exitCode === null) backend.kill();
        return boot();
      }
      if (backend && backend.exitCode === null) return true;
      try {
        await launchBackend(backendPort);
        return true;
      } catch (err) {
        console.error("Gagal menjalankan ulang backend:", err);
        return false;
      }
    })().finally(() => { restarting = null; });
  }
  return restarting;
});

function showFatal(message) {
  if (!win || win.isDestroyed()) return;
  const page = `<!doctype html><html lang="id"><meta charset="utf-8"><title>Asisten Tugas Citra</title><body style="margin:0;height:100vh;display:grid;place-content:center;justify-items:center;gap:14px;background:#1a1b26;color:#c0caf5;font:500 14px/1.6 'Segoe UI',sans-serif;-webkit-app-region:drag;text-align:center;padding:0 24px">
<h1 style="margin:0;font-size:20px">Aplikasi belum bisa dibuka</h1>
<p style="margin:0;max-width:52ch;color:#9aa5ce">${message.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</p>
<p style="margin:0;max-width:52ch;color:#9aa5ce">Naskah dan draf yang tersimpan tetap aman.</p>
<button onclick="this.disabled=true;this.textContent='Mencoba lagi';window.desktop.restartBackend()" style="-webkit-app-region:no-drag;padding:10px 18px;border:0;border-radius:7px;background:#7aa2f7;color:#16161e;font:700 14px 'Segoe UI',sans-serif;cursor:pointer">Coba lagi</button></body></html>`;
  win.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(page)}`);
}

// Satu aplikasi satu backend. Membuka lagi cukup memunculkan jendela yang sudah ada.
if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (!win) return;
    if (win.isMinimized()) win.restore();
    win.focus();
  });
  app.whenReady().then(boot);
  app.on("before-quit", () => { isQuitting = true; });
}

app.on("window-all-closed", () => app.quit());

// Keluar normal langsung matikan backend. Keluar paksa ditangani pipe stdin di startBackend.
app.on("will-quit", () => {
  if (backend && backend.exitCode === null) backend.kill();
});
