// OpenSky's own cursor. It flies to whatever the agent is about to use, so a control pressed without
// the mouse can be followed too. It only shows what happens: no action ever waits for it.
// Moves are transform animations, which the compositor runs without redrawing the page.
import { flight, type Point, type Pose } from './flight';

const TRAIL_DELAY_MS = 12; // between one dot of the trail and the next
const LINGER_MS = 900; // how long it stays after a command that needed no task

const still = matchMedia('(prefers-reduced-motion: reduce)');
const transform = ({ x, y, tilt }: Pose) => `translate(${x}px, ${y}px) rotate(${tilt}deg)`;

export class Cursor {
  private readonly trail: HTMLElement[];
  private at: Point | null = null;
  private move: Animation | undefined;
  private working = false;
  private hiding: ReturnType<typeof setTimeout> | undefined;

  constructor(private readonly pointer: HTMLElement) {
    this.trail = [...document.querySelectorAll<HTMLElement>('.trail')];
  }

  /** A task starts, at the user's own pointer, or ends. */
  setWorking(on: boolean, from?: Point): void {
    this.working = on;
    if (on && from) this.place(from);
    if (on && this.at) this.show();
    if (!on) this.hideSoon();
  }

  /** Fly to `to`; returns the milliseconds until it lands. */
  flyTo(to: Point): number {
    const from = this.position();
    if (!from || still.matches) {
      this.place(to);
      this.show();
      return 0;
    }
    const { poses, duration } = flight(from, to);
    this.place(to);
    this.show();
    if (!duration) return 0;
    this.move = this.pointer.animate(
      poses.map((pose) => ({ transform: transform(pose) })),
      { duration },
    );
    this.trail.forEach((dot, i) => {
      const fade = 0.5 * (1 - i / this.trail.length);
      const frames = poses.map((pose, n) => ({
        transform: transform(pose),
        opacity: fade * Math.sin((Math.PI * n) / (poses.length - 1)),
      }));
      dot.getAnimations().forEach((animation) => animation.cancel());
      dot.animate(frames, { duration, delay: (i + 1) * TRAIL_DELAY_MS });
    });
    return duration;
  }

  /** Where it is on screen now, which mid-flight is not yet where it is going. */
  private position(): Point | null {
    if (this.pointer.dataset.shown !== 'true') return null;
    if (this.move?.playState !== 'running') return this.at;
    const { e, f } = new DOMMatrix(getComputedStyle(this.pointer).transform);
    return { x: e, y: f };
  }

  private place(at: Point): void {
    this.move?.cancel();
    this.at = at;
    this.pointer.style.transform = transform({ ...at, tilt: 0 });
  }

  private show(): void {
    clearTimeout(this.hiding);
    this.pointer.dataset.shown = 'true';
    if (!this.working) this.hideSoon();
  }

  private hideSoon(): void {
    clearTimeout(this.hiding);
    this.hiding = setTimeout(() => (this.pointer.dataset.shown = 'false'), LINGER_MS);
  }
}
