import type { BarMode } from "./shared/ipc";

type Timer = ReturnType<typeof setTimeout>;
type Schedule = (callback: () => void, delay: number) => Timer;
type Cancel = (timer: Timer) => void;

/** Hides idle/done bars after a linger period, pausing that period during microphone holds. */
export class BarAutoHide {
  private timer: Timer | undefined;
  private held = false;
  private mode: BarMode = "idle";
  private generation = 0;
  private readonly delay: number;
  private readonly hide: () => void;
  private readonly schedule: Schedule;
  private readonly cancel: Cancel;

  constructor(
    delay: number,
    hide: () => void,
    schedule: Schedule = setTimeout,
    cancel: Cancel = clearTimeout,
  ) {
    this.delay = delay;
    this.hide = hide;
    this.schedule = schedule;
    this.cancel = cancel;
  }

  get isHeld(): boolean {
    return this.held;
  }

  update(mode: BarMode): void {
    this.mode = mode;
    this.clear();
    this.scheduleForMode();
  }

  hold(): void {
    this.held = true;
    this.clear();
  }

  release(): void {
    this.held = false;
    this.clear();
    this.scheduleForMode();
  }

  private scheduleForMode(): void {
    if (this.held || (this.mode !== "idle" && this.mode !== "done")) return;
    const generation = this.generation;
    this.timer = this.schedule(() => {
      if (generation !== this.generation) return;
      this.timer = undefined;
      if (!this.held && (this.mode === "idle" || this.mode === "done")) this.hide();
    }, this.delay);
  }

  private clear(): void {
    this.generation++;
    if (this.timer === undefined) return;
    this.cancel(this.timer);
    this.timer = undefined;
  }
}
