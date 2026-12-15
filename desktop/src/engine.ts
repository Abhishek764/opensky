// Runs the Python engine and speaks its JSON-lines protocol.
import { app } from 'electron';
import { spawn, type ChildProcess } from 'node:child_process';
import { EventEmitter } from 'node:events';
import path from 'node:path';
import readline from 'node:readline';
import type { EngineEvent, Payload } from './shared/ipc';

interface Command {
  file: string;
  args: string[];
  cwd?: string;
}

interface Pending {
  resolve: (value: unknown) => void;
  reject: (error: Error) => void;
  timer: NodeJS.Timeout;
}

const REQUEST_TIMEOUT_MS = 45_000;
const MAX_RESTART_DELAY_MS = 10_000;

/** The packaged engine sits in resources; in development it runs from the repo's venv. */
export function engineCommand(): Command {
  if (app.isPackaged) {
    return { file: path.join(process.resourcesPath, 'opensky-engine', 'opensky-engine.exe'), args: ['engine'] };
  }
  const repo = path.resolve(app.getAppPath(), '..');
  const python = process.env.OPENSKY_PYTHON || path.join(repo, '.venv', 'Scripts', 'python.exe');
  return { file: python, args: ['-m', 'opensky', 'engine'], cwd: repo };
}

export class Engine extends EventEmitter<{ event: [EngineEvent] }> {
  private proc: ChildProcess | null = null;
  private nextId = 1;
  private pending = new Map<number, Pending>();
  private quitting = false;
  private restartDelay = 500;

  constructor(private readonly command: Command) {
    super();
  }

  start(): void {
    const { file, args, cwd } = this.command;
    const proc = spawn(file, args, {
      cwd,
      windowsHide: true,
      stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env, PYTHONUTF8: '1', PYTHONUNBUFFERED: '1' },
    });
    this.proc = proc;
    readline.createInterface({ input: proc.stdout! }).on('line', (line) => this.receive(line));
    readline.createInterface({ input: proc.stderr! }).on('line', (line) => console.error(`[engine] ${line}`));
    proc.on('error', (error) => this.emit('event', { type: 'error', text: `Could not start the engine: ${error.message}` }));
    proc.on('exit', (code) => this.exited(proc, code));
  }

  request(type: string, payload: Payload = {}): Promise<unknown> {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`The engine did not answer ${type}`));
      }, REQUEST_TIMEOUT_MS);
      this.pending.set(id, { resolve, reject, timer });
      this.write({ ...payload, type, id });
    });
  }

  send(type: string, payload: Payload = {}): void {
    this.write({ ...payload, type });
  }

  stop(): void {
    this.quitting = true;
    const proc = this.proc;
    if (!proc) return;
    proc.stdin?.end(); // the engine exits when its input closes
    setTimeout(() => proc.exitCode === null && proc.kill(), 2000).unref();
  }

  private write(message: Record<string, unknown>): void {
    const stdin = this.proc?.stdin;
    if (!stdin?.writable) {
      this.emit('event', { type: 'error', text: 'The engine is not running' });
      return;
    }
    stdin.write(JSON.stringify(message) + '\n');
  }

  private receive(line: string): void {
    let event: EngineEvent;
    try {
      event = JSON.parse(line);
    } catch {
      console.error(`[engine] ${line}`);
      return;
    }
    if (event.type === 'ready') this.restartDelay = 500;
    if (event.type !== 'reply') {
      this.emit('event', event);
      return;
    }
    const pending = this.pending.get(Number(event.id));
    if (!pending) return;
    this.pending.delete(Number(event.id));
    clearTimeout(pending.timer);
    if (event.ok) pending.resolve(event.result);
    else pending.reject(new Error(String(event.error)));
  }

  private exited(proc: ChildProcess, code: number | null): void {
    if (this.proc !== proc) return;
    this.proc = null;
    for (const { reject, timer } of this.pending.values()) {
      clearTimeout(timer);
      reject(new Error('The engine stopped'));
    }
    this.pending.clear();
    if (this.quitting) return;
    this.emit('event', { type: 'error', text: `The engine stopped (code ${code}); restarting` });
    this.emit('event', { type: 'working', on: false });
    setTimeout(() => this.start(), this.restartDelay);
    this.restartDelay = Math.min(this.restartDelay * 2, MAX_RESTART_DELAY_MS);
  }
}
