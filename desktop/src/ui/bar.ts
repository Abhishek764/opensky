import './fonts';
import './bar.css';
import logo from '../logo.svg';
import type { BarMode, EngineEvent } from '../shared/ipc';
import { bindMicHold, MicPressGesture } from './mic-control';

// OpenSky is driven by voice: the microphone is always on, and the bar shows what it heard,
// what it is doing and what it found. There is nothing to type.

const FEED_LINES = 6;
const api = window.opensky;
const $ = <T extends HTMLElement>(selector: string) => document.querySelector<T>(selector)!;

const root = $('.bar');
const card = $('.card');
const heard = $('.heard');
const context = $('.context');
const feed = $('.feed');
const confirmBox = $('.confirm');
const confirmText = $('.confirm__text');
const confirmHint = $('.confirm__hint');
const answer = $('.answer');
const answerText = $('.answer__text');
const pillStatus = $('.pill__status');
$<HTMLImageElement>('.ask__logo').src = logo;

const mics = [...document.querySelectorAll<HTMLButtonElement>('.mic')]; // the bar's and the pill's
const HINTS = {
  listening: 'Waiting for you to talk',
  muted: 'The microphone is off',
};

const micGesture = new MicPressGesture(
  (action, payload) => api.command(action, payload),
  () => listening,
);
const ignoredMicClicks = new WeakSet<HTMLButtonElement>();

function suppressGeneratedClick(mic: HTMLButtonElement): void {
  ignoredMicClicks.add(mic);
  setTimeout(() => ignoredMicClicks.delete(mic), 0);
}

let mode: BarMode = 'idle';
let listening = false;

function setListening(on: boolean): void {
  listening = on;
  root.dataset.listening = String(on);
  for (const mic of mics) {
    mic.setAttribute('aria-pressed', String(on));
    mic.setAttribute('aria-label', on ? 'Turn the microphone off' : 'Turn the microphone on');
    if (!on) mic.style.setProperty('--level', '0');
  }
  heard.dataset.hint = on ? HINTS.listening : HINTS.muted;
}

function startWorking(): void {
  clearRun();
  context.hidden = true;
  pillStatus.textContent = 'Looking at the screen';
  setMode('working');
}

function setMode(next: BarMode): void {
  mode = next;
  root.dataset.mode = next;
  confirmBox.hidden = next !== 'confirm';
  answer.hidden = next !== 'done';
  sendLayout();
  if (next === 'confirm') $<HTMLButtonElement>('[data-action="allow"]').focus();
}

function sendLayout(): void {
  api.layout(mode, Math.ceil(card.getBoundingClientRect().height) + 28);
}

function note(kind: string, text: string): void {
  if (!text || feed.lastElementChild?.textContent === text) return;
  const line = document.createElement('li');
  line.dataset.kind = kind;
  line.textContent = text;
  feed.append(line);
  while (feed.children.length > FEED_LINES) feed.firstElementChild?.remove();
  pillStatus.textContent = text;
}

function clearRun(): void {
  feed.replaceChildren();
  answerText.textContent = '';
}

function decide(choice: 'allow' | 'deny' | 'always'): void {
  api.command('task.confirm', { choice });
  setMode('working');
}

const handlers: Record<string, (event: EngineEvent) => void> = {
  summon: (event) => {
    if (mode === 'working' || mode === 'confirm') return;
    const label = String(event.label ?? '');
    context.textContent = label;
    context.hidden = !label;
    heard.textContent = '';
    if (mode === 'done') clearRun();
    setMode('idle');
  },
  status: (event) => note('status', String(event.text ?? '')),
  tool: (event) => note('tool', String(event.text ?? '')),
  say: (event) => note('say', String(event.text ?? '')),
  error: (event) => note('error', String(event.text ?? '')),
  confirm: (event) => {
    confirmText.textContent = String(event.text ?? '');
    $<HTMLButtonElement>('[data-action="allow-always"]').disabled = event.allow_always !== true;
    confirmHint.textContent =
      event.allow_always === true
        ? 'Allow always saves this exact action and arguments for the same control and window.'
        : 'Say “yes” or “no”';
    setMode('confirm');
  },
  recording: (event) => setListening(Boolean(event.on)),
  level: (event) => {
    const level = String(Math.min(Number(event.value) || 0, 0.2));
    for (const mic of mics) mic.style.setProperty('--level', level);
  },
  transcript: (event) => {
    const text = String(event.text ?? '');
    if (mode === 'working' || mode === 'confirm') {
      note('you', text && `“${text}”`); // a change, said mid-task
    } else heard.textContent = text;
  },
  working: (event) => {
    if (event.on && mode !== 'working') startWorking();
    if (!event.on && (mode === 'working' || mode === 'confirm')) {
      setMode('done'); // also covers an engine restart
    }
  },
  finished: (event) => {
    const text = String(event.answer ?? '');
    answerText.textContent = text;
    answerText.toggleAttribute('hidden', !text);
    setMode('done');
  },
};

api.onEvent((event) => handlers[event.type]?.(event));

for (const mic of mics) {
  bindMicHold(
    mic,
    micGesture,
    (action) => api.ui(action),
    () => suppressGeneratedClick(mic),
  );
}

document.addEventListener('click', (event) => {
  const target = event.target as HTMLElement;
  const mic = target.closest<HTMLButtonElement>('.mic');
  if (mic && ignoredMicClicks.has(mic)) {
    ignoredMicClicks.delete(mic);
    return;
  }
  const action = target.closest<HTMLElement>('[data-action]')?.dataset.action;
  if (action === 'settings') api.ui('settings:open');
  if (action === 'hide') api.ui('bar:hide');
  if (action === 'mic') micGesture.tap();
  if (action === 'stop') api.command('task.stop');
  if (action === 'allow') decide('allow');
  if (action === 'deny') decide('deny');
  if (action === 'allow-always') decide('always');
  if (action === 'new-chat') {
    api.command('chat.new');
    clearRun();
    heard.textContent = '';
    setMode('idle');
  }
});

document.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape') return;
  if (mode === 'confirm') decide('deny');
  else if (mode === 'idle' || mode === 'done') api.ui('bar:hide');
});

new ResizeObserver(sendLayout).observe(card);
setListening(false);
setMode('idle');
// The engine may have opened the microphone before this page loaded.
void api.request('hello').then((hello) => setListening(Boolean((hello as { listening?: boolean }).listening)));
