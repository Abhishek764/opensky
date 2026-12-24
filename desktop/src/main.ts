import { app, BrowserWindow, ipcMain, Menu, nativeImage, screen, session, shell, Tray, type IpcMainEvent, type IpcMainInvokeEvent } from 'electron';
import fs from 'node:fs';
import path from 'node:path';
import started from 'electron-squirrel-startup';
import { Engine, engineCommand } from './engine';
import {
  BAR_MODES,
  CHANNELS,
  ENGINE_COMMANDS,
  ENGINE_REQUESTS,
  includes,
  UI_ACTIONS,
  type BarMode,
  type EngineEvent,
  type Payload,
} from './shared/ipc';

const hyprland = process.platform === 'linux' && process.env.OPENSKY_HYPRLAND === '1';
// XWayland provides absolute placement and click-through for the transparent HUD.
if (hyprland) {
  app.commandLine.appendSwitch('ozone-platform', 'x11');
  app.commandLine.appendSwitch('class', 'opensky');
}
if (started || !app.requestSingleInstanceLock()) app.exit(0);

// Hyprland owns the shortcut so it works even when a native Wayland app has focus.
if (hyprland && process.argv.includes('--compositor-hotkey')) process.env.OPENSKY_COMPOSITOR_HOTKEY = '1';
let pendingSummon = hyprland && process.argv.includes('--summon');
let barReady = false;
let dispatching = false;
let cancelPending: (() => void) | undefined;
let capturing = false;
let taskActive = false;

const BAR_WIDTH = 720;
const PILL = { width: 520, height: 72 };
const BAR_HEIGHT = { min: 72, max: 600 };
const MAX_TEXT = 20_000;
const GEOMETRY_KEYS = ['x', 'y', 'x2', 'y2', 'w', 'h'];

type Page = 'bar' | 'overlay' | 'settings' | 'beacon';
let bar: BrowserWindow | null = null;
let beacon: BrowserWindow | null = null;
let overlay: BrowserWindow | null = null;
let settings: BrowserWindow | null = null;
let tray: Tray | null = null;
let barMode: BarMode = 'idle';
let quitting = false; // only Quit, or "Quit OpenSky", ends the app; nothing else closes its windows
const engine = new Engine(engineCommand());
const hideFromCapture = !process.env.OPENSKY_SHOW_IN_CAPTURE; // set it to take screenshots of OpenSky itself

const asset = (name: string) =>
  path.join(app.isPackaged ? path.join(process.resourcesPath, 'assets') : path.join(app.getAppPath(), 'assets'), name);

function load(win: BrowserWindow, page: Page): void {
  if (MAIN_WINDOW_VITE_DEV_SERVER_URL) void win.loadURL(`${MAIN_WINDOW_VITE_DEV_SERVER_URL}/${page}.html`);
  else void win.loadFile(path.join(__dirname, `../renderer/${MAIN_WINDOW_VITE_NAME}/${page}.html`));
}

function trusted(url: string | undefined): boolean {
  if (!url) return false;
  if (MAIN_WINDOW_VITE_DEV_SERVER_URL) return url.startsWith(MAIN_WINDOW_VITE_DEV_SERVER_URL);
  return url.startsWith('file://');
}

function harden(win: BrowserWindow): void {
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('https://')) void shell.openExternal(url);
    return { action: 'deny' };
  });
  win.webContents.on('will-navigate', (event) => event.preventDefault());
}

function create(options: Electron.BrowserWindowConstructorOptions, page: Page): BrowserWindow {
  const win = new BrowserWindow({
    ...(hyprland && { title: page === 'bar' ? 'OpenSky' : 'OpenSky ' + page }),
    ...options,
    show: false,
    icon: asset('icon.ico'),
    webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, sandbox: true, nodeIntegration: false },
  });
  harden(win);
  load(win, page);
  win.webContents.on('render-process-gone', (_event, details) => {
    if (details.reason === 'clean-exit' || win.isDestroyed()) return;
    console.error(`[${page}] renderer ${details.reason}; reloading`);
    load(win, page);
  });
  if (page !== 'settings') {
    win.on('close', (event) => {
      if (quitting) return;
      event.preventDefault(); // Alt+F4 on the bar hides it; OpenSky keeps listening
      if (page === 'bar') win.hide();
    });
  }
  return win;
}

// -- start with Windows --------------------------------------------------------

/** An installed OpenSky starts through Squirrel's Update.exe, which runs the newest version. */
const updateExe = path.resolve(path.dirname(process.execPath), '..', 'Update.exe');
// Only an installed copy can start with Windows: a build run from its folder has no Update.exe to point at.
const installed = app.isPackaged && fs.existsSync(updateExe);

function loginItem(openAtLogin?: boolean): Electron.Settings {
  return { openAtLogin, path: updateExe, args: ['--processStart', `"${path.basename(process.execPath)}"`] };
}

function startsWithWindows(): boolean {
  return installed && app.getLoginItemSettings(loginItem()).openAtLogin;
}

function setStartWithWindows(on: boolean): void {
  if (installed) app.setLoginItemSettings(loginItem(on));
}

/** On by default: the first run of an installed OpenSky turns it on; after that the tray switch decides. */
function startWithWindowsOnFirstRun(): void {
  if (!installed) return;
  const marker = path.join(app.getPath('userData'), 'start-with-windows-set');
  if (fs.existsSync(marker)) return;
  setStartWithWindows(true);
  fs.writeFileSync(marker, '');
}

// -- windows ------------------------------------------------------------------

/** A window can be gone between two engine events (closed, or its renderer crashed); skip it then. */
function deliver(win: BrowserWindow | null, event: EngineEvent | Record<string, unknown>): void {
  if (win && !win.isDestroyed()) win.webContents.send(CHANNELS.event, event);
}

function createOverlay(): void {
  const { bounds } = screen.getPrimaryDisplay();
  overlay = create(
    { ...bounds, frame: false, transparent: true, focusable: false, resizable: false, skipTaskbar: true, hasShadow: false, enableLargerThanScreen: true },
    'overlay',
  );
  overlay.setIgnoreMouseEvents(true);
  overlay.setAlwaysOnTop(true, 'screen-saver');
  overlay.setContentProtection(hideFromCapture); // the model never sees its own drawings
  if (!hyprland) overlay.once('ready-to-show', () => overlay?.showInactive());
  overlay.on('closed', () => {
    overlay = null;
    if (!quitting) createOverlay(); // however it went, OpenSky keeps its overlay until Quit
  });
}

const BEACON = { size: 40, top: 4 }; // a small dot, top middle of the screen, always there

function placeBeacon(): void {
  const area = screen.getPrimaryDisplay().workArea;
  beacon?.setBounds({ width: BEACON.size, height: BEACON.size, x: Math.round(area.x + (area.width - BEACON.size) / 2), y: area.y + BEACON.top });
}

function createBeacon(): void {
  beacon = create(
    { width: BEACON.size, height: BEACON.size, frame: false, transparent: true, focusable: false, resizable: false, skipTaskbar: true, hasShadow: false },
    'beacon',
  );
  placeBeacon();
  beacon.setAlwaysOnTop(true, 'screen-saver');
  beacon.setContentProtection(hideFromCapture); // never in the model's screenshots
  if (!hyprland) beacon.once('ready-to-show', () => beacon?.showInactive());
  beacon.on('closed', () => {
    beacon = null;
    if (!quitting) createBeacon(); // however it went, OpenSky keeps its beacon until Quit
  });
}

function createBar(): void {
  bar = create(
    {
      width: BAR_WIDTH,
      height: BAR_HEIGHT.min,
      frame: false,
      transparent: true,
      resizable: false,
      maximizable: false,
      minimizable: false,
      fullscreenable: false,
      skipTaskbar: true,
      hasShadow: false,
    },
    'bar',
  );
  const invalidateBar = () => { barReady = false; };
  bar.webContents.on('did-start-loading', invalidateBar);
  bar.webContents.on('render-process-gone', invalidateBar);
  bar.webContents.on('did-finish-load', () => {
    barReady = true;
    if (pendingSummon) summonShortcut();
  });
  bar.on('hide', hideDecorations);
  bar.setAlwaysOnTop(true, 'screen-saver');
  bar.setContentProtection(hideFromCapture);
  bar.on('closed', () => {
    barReady = false;
    bar = null;
    if (!quitting) createBar(); // however it went, OpenSky keeps its bar until Quit
  });
  bar.on('blur', () => {
    // Hyprland can change focus just because the pointer crossed a window boundary.
    if (hyprland) return;
    if (barMode === 'idle' || barMode === 'done') bar?.hide();
  });
}

const BAR_LINGER_MS = 12_000;
let hideTimer: NodeJS.Timeout | undefined;

function hideDecorations(): void {
  if (!hyprland) return;
  clearTimeout(hideTimer);
  deliver(overlay, { type: 'overlay', op: 'clear' });
  overlay?.hide();
  beacon?.hide();
}

function summonShortcut(): void {
  if (cancelPending) {
    cancelPending();
    return;
  }
  pendingSummon = !barReady;
  if (pendingSummon) return;
  if (taskActive || barMode === 'confirm') {
    engine.send('task.stop');
    return;
  }
  openTypedBar();
}

function openTypedBar(): void {
  if (dispatching || capturing) return;
  if (!hyprland || bar?.isVisible()) {
    showBar();
    return;
  }
  capturing = true;
  void engine.request('bar.context').then(
    (label) => showBar(String(label ?? '')),
    () => showBar('Could not capture selection'),
  ).finally(() => { capturing = false; });
}

function focusBar(): void {
  if (!bar) return;
  bar.focus();
  if (!hyprland) return;
  // The XWayland surface can be active before its keyboard focus is ready.
  setTimeout(() => {
    if (!bar?.isVisible() || barMode === 'working') return;
    engine.send('bar.focus', { window: bar.getNativeWindowHandle().readUInt32LE() });
  }, 120);
}

function showBar(label = '', typed = hyprland): void {
  if (!bar || (hyprland && (dispatching || taskActive))) return;
  if (hyprland && !barReady) {
    pendingSummon = typed;
    return;
  }
  clearTimeout(hideTimer);
  if (hyprland) beacon?.showInactive();
  const edit = typed && (barMode === 'idle' || barMode === 'done');
  deliver(bar, { type: 'summon', label, edit });
  if (edit) {
    bar.show();
    focusBar();
  } else bar.showInactive();
  bar.moveTop();
}

function layoutBar(mode: BarMode, height: number): void {
  if (!bar) return;
  barMode = mode;
  // Let the compositor release typing focus when the agent controls another app.
  if (hyprland) bar.setTitle(mode === 'working' ? 'OpenSky working' : 'OpenSky');
  if (hyprland && mode !== 'idle') beacon?.showInactive();
  clearTimeout(hideTimer);
  if (!hyprland && (mode === 'idle' || mode === 'done')) hideTimer = setTimeout(() => bar?.hide(), BAR_LINGER_MS);
  const area = screen.getPrimaryDisplay().workArea;
  if (mode === 'working') {
    // A small pill at the bottom: the user can stop the task or change it from here.
    // It never takes focus on its own, so the agent's typing still reaches the user's app.
    bar.setIgnoreMouseEvents(false);
    bar.setBounds({
      width: PILL.width,
      height: PILL.height,
      x: Math.round(area.x + (area.width - PILL.width) / 2),
      y: area.y + area.height - PILL.height - 12,
    });
    if (!bar.isVisible()) bar.showInactive();
    return;
  }
  bar.setIgnoreMouseEvents(false);
  const h = Math.round(Math.min(Math.max(height, BAR_HEIGHT.min), BAR_HEIGHT.max));
  bar.setBounds({
    width: BAR_WIDTH,
    height: h,
    x: Math.round(area.x + (area.width - BAR_WIDTH) / 2),
    y: Math.round(area.y + area.height * 0.18),
  });
  if (mode === 'confirm' || mode === 'done') {
    bar.show();
    bar.moveTop();
    focusBar();
  }
}

function openSettings(): void {
  if (settings) {
    settings.show();
    settings.focus();
    return;
  }
  settings = create(
    { width: 880, height: 680, minWidth: 760, minHeight: 560, title: 'OpenSky settings', autoHideMenuBar: true, backgroundColor: '#fbf8f1' },
    'settings',
  );
  settings.once('ready-to-show', () => settings?.show());
  settings.on('closed', () => {
    settings = null;
    if (!quitting) engine.send('voice.hush'); // a voice being tried out stops with the window
  });
}

function createTray(): void {
  const image = nativeImage.createFromPath(asset('tray.png')).resize({ width: 16, height: 16 });
  tray = new Tray(image);
  tray.setToolTip('OpenSky');
  tray.setContextMenu(
    Menu.buildFromTemplate([
      { label: 'Open OpenSky', click: () => openTypedBar() },
      { label: 'Settings', click: openSettings },
      {
        label: 'Start with Windows',
        type: 'checkbox',
        checked: startsWithWindows(),
        enabled: installed, // a copy that is not installed has nothing to start
        click: (item) => setStartWithWindows(item.checked),
      },
      { type: 'separator' },
      { label: 'Quit OpenSky', click: () => app.quit() },
    ]),
  );
  tray.on('click', () => openTypedBar());
}

// -- engine events --------------------------------------------------------------

/** The macOS engine already reports screen points; scale physical pixels on other platforms. */
function toDip(event: EngineEvent): EngineEvent {
  if (process.platform === 'darwin') return event;
  const scale = screen.getPrimaryDisplay().scaleFactor;
  const args = { ...(event.args as Record<string, unknown>) };
  for (const key of GEOMETRY_KEYS) if (typeof args[key] === 'number') args[key] = (args[key] as number) / scale;
  if (args.geom && typeof args.geom === 'object') {
    const geom = { ...(args.geom as Record<string, unknown>) };
    for (const key of GEOMETRY_KEYS) if (typeof geom[key] === 'number') geom[key] = (geom[key] as number) / scale;
    args.geom = geom;
  }
  return { ...event, args };
}

async function dispatchFromBar(type: string, message: Payload, typed: boolean): Promise<void> {
  if (dispatching) return;
  dispatching = true;
  const fromBar = typed || !!bar?.isVisible();
  try {
    if (bar?.isVisible()) {
      bar.hide();
      await new Promise<void>((resolve, reject) => {
        const timer = setTimeout(resolve, 180);
        cancelPending = () => {
          clearTimeout(timer);
          reject(new Error('Cancelled before sending.'));
        };
      });
      cancelPending = undefined;
    }
    if (bar?.isFocused()) throw new Error('OpenSky still has keyboard focus. Please try again.');
    const body = type === 'task.run' ? { ...message, new_task: true, from_bar: fromBar } : message;
    await engine.request(type, body);
  } catch (error) {
    if (type === 'task.confirm') engine.send('task.stop');
    beacon?.showInactive();
    deliver(bar, { type: 'dispatch.failed', draft: typed ? message.text : undefined, text: String(error) });
    bar?.show();
    focusBar();
  } finally {
    cancelPending = undefined;
    dispatching = false;
  }
}

function route(event: EngineEvent): void {
  switch (event.type) {
    case 'overlay':
      deliver(overlay, toDip(event));
      return;
    case 'voice.command':
      if (hyprland && event.command === 'task.run') {
        void dispatchFromBar('task.run', { text: String(event.text ?? '') }, false);
      } else if (hyprland && event.command === 'task.confirm') {
        deliver(bar, { type: 'working', on: true });
        void dispatchFromBar('task.confirm', { ok: event.ok === true }, false);
      }
      return;
    case 'summon':
      showBar(String(event.label ?? ''), false);
      return;
    case 'working':
      taskActive = Boolean(event.on);
      if (hyprland && taskActive) {
        overlay?.showInactive();
        beacon?.showInactive();
      }
      deliver(overlay, event);
      deliver(bar, event);
      deliver(beacon, event);
      return;
    case 'level':
    case 'recording':
      deliver(bar, event);
      deliver(beacon, event);
      return;
    case 'ready':
      if (!event.ready) openSettings();
      return;
    case 'quit': // the user said "Quit OpenSky"
      app.quit();
      return;
    default:
      deliver(bar, hyprland && event.type === 'finished' ? { ...event, edit: true } : event);
      deliver(settings, event);
  }
}

// -- IPC from the windows -------------------------------------------------------

function payload(value: unknown): Payload {
  if (value === undefined) return {};
  if (typeof value !== 'object' || value === null || Array.isArray(value)) throw new Error('payload must be an object');
  const entries = Object.entries(value);
  if (entries.length > 20) throw new Error('payload has too many fields');
  for (const [, v] of entries) {
    const ok =
      v === null ||
      typeof v === 'boolean' ||
      (typeof v === 'number' && Number.isFinite(v)) ||
      (typeof v === 'string' && v.length <= MAX_TEXT);
    if (!ok) throw new Error('payload values must be short strings, numbers or booleans');
  }
  return value as Payload;
}

function fromApp(event: IpcMainEvent | IpcMainInvokeEvent): boolean {
  return trusted(event.senderFrame?.url);
}

function listen(): void {
  ipcMain.handle(CHANNELS.request, (event, type: unknown, body: unknown) => {
    if (!fromApp(event) || !includes(ENGINE_REQUESTS, type)) throw new Error('not allowed');
    return engine.request(type, payload(body));
  });
  ipcMain.on(CHANNELS.command, (event, type: unknown, body: unknown) => {
    if (!fromApp(event) || !includes(ENGINE_COMMANDS, type)) return;
    if (type === 'task.stop' && cancelPending) {
      cancelPending();
      return;
    }
    try {
      const message = payload(body);
      if (hyprland && event.sender === bar?.webContents && (type === 'task.run' || type === 'task.confirm')) {
        void dispatchFromBar(type, message, type === 'task.run');
        return;
      }
      engine.send(type, message);
    } catch (error) {
      console.error(error);
    }
  });
  ipcMain.on(CHANNELS.layout, (event, mode: unknown, height: unknown) => {
    if (!fromApp(event) || event.sender !== bar?.webContents) return;
    if (includes(BAR_MODES, mode) && typeof height === 'number' && Number.isFinite(height)) layoutBar(mode, height);
  });
  ipcMain.on(CHANNELS.ui, (event, action: unknown) => {
    if (!fromApp(event) || !includes(UI_ACTIONS, action)) return;
    if (action === 'bar:show') openTypedBar();
    if (action === 'bar:hide') bar?.hide();
    if (action === 'settings:open') openSettings();
    if (action === 'settings:close') settings?.close();
  });
}

// -- lifecycle -------------------------------------------------------------------

app.on('second-instance', (_event, argv) => {
  if (hyprland && argv.includes('--summon')) summonShortcut();
  else openTypedBar();
});
app.on('window-all-closed', () => undefined); // lives in the tray
app.on('before-quit', () => {
  quitting = true;
  engine.stop();
});

void app.whenReady().then(() => {
  const allowed = new Set(['clipboard-sanitized-write']); // the Copy button in settings
  session.defaultSession.setPermissionRequestHandler((_wc, permission, callback) => callback(allowed.has(permission)));
  session.defaultSession.setPermissionCheckHandler((_wc, permission) => allowed.has(permission));
  listen();
  createOverlay();
  createBar();
  createBeacon();
  screen.on('display-metrics-changed', placeBeacon);
  startWithWindowsOnFirstRun();
  createTray();
  engine.on('event', route);
  engine.start();
});
