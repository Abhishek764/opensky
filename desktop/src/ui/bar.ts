import './fonts';
import './bar.css';
import logo from '../logo.svg';
import type { BarMode, EngineEvent } from '../shared/ipc';

const FEED_LINES = 6;
const api = window.opensky;
const $ = <T extends HTMLElement>(selector: string) => document.querySelector<T>(selector)!;

const root = $('.bar');
const card = $('.card');
const form = $<HTMLFormElement>('.ask');
const input = $<HTMLInputElement>('#task');
const context = $('.context');
const feed = $('.feed');
const confirmBox = $('.confirm');
const confirmText = $('.confirm__text');
const answer = $('.answer');
const answerText = $('.answer__text');
const pillStatus = $('.pill__status');
const steerForm = $<HTMLFormElement>('.steer');
const steerInput = $<HTMLInputElement>('#steer');
$<HTMLImageElement>('.ask__logo').src = logo;

let mode: BarMode = 'idle';
let listening = false;
const mics = [...document.querySelectorAll<HTMLButtonElement>('.mic')]; // the bar's and the pill's
const PLACEHOLDER = 'Tell OpenSky what to do';
const STEER_PLACEHOLDER = 'Say or type a change';

function setListening(on: boolean): void {
  listening = on;
  root.dataset.listening = String(on);
  for (const mic of mics) {
    mic.setAttribute('aria-pressed', String(on));
    mic.setAttribute('aria-label', on ? 'Stop listening' : 'Speak');
    if (!on) mic.style.setProperty('--level', '0');
  }
  input.placeholder = on ? 'Listening… say what to do' : PLACEHOLDER;
  steerInput.placeholder = on ? 'Listening…' : STEER_PLACEHOLDER;
}

function startWorking(): void {
  clearRun();
  context.hidden = true;
  input.value = '';
  steerInput.value = '';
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
  if (next === 'idle' || next === 'done') input.focus();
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

function decide(ok: boolean): void {
  api.command('task.confirm', { ok });
  setMode('working');
}

const handlers: Record<string, (event: EngineEvent) => void> = {
  summon: (event) => {
    if (mode === 'working' || mode === 'confirm') return;
    const label = String(event.label ?? '');
    context.textContent = label;
    context.hidden = !label;
    if (mode === 'done') clearRun();
    setMode('idle');
    input.select();
  },
  status: (event) => note('status', String(event.text ?? '')),
  tool: (event) => note('tool', String(event.text ?? '')),
  say: (event) => note('say', String(event.text ?? '')),
  error: (event) => note('error', String(event.text ?? '')),
  confirm: (event) => {
    confirmText.textContent = String(event.text ?? '');
    setMode('confirm');
  },
  recording: (event) => setListening(Boolean(event.on)),
  level: (event) => {
    const level = String(Math.min(Number(event.value) || 0, 0.2));
    for (const mic of mics) mic.style.setProperty('--level', level);
  },
  transcript: (event) => {
    const text = String(event.text ?? '');
    if (mode === 'working' || mode === 'confirm') note('you', text && `“${text}”`); // a change, said mid-task
    else input.value = text;
  },
  working: (event) => {
    if (event.on && mode !== 'working') startWorking(); // a spoken task starts in the engine
    if (!event.on && (mode === 'working' || mode === 'confirm')) setMode('done'); // also covers an engine restart
  },
  finished: (event) => {
    const text = String(event.answer ?? '');
    answerText.textContent = text;
    answer.querySelector('.answer__text')!.toggleAttribute('hidden', !text);
    setMode('done');
  },
};

api.onEvent((event) => handlers[event.type]?.(event));

form.addEventListener('submit', (event) => {
  event.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  if (listening) api.command('voice.stop', { cancel: true });
  startWorking();
  api.command('task.run', { text });
});

steerForm.addEventListener('submit', (event) => {
  event.preventDefault();
  const text = steerInput.value.trim();
  if (!text) return;
  if (listening) api.command('voice.stop', { cancel: true });
  steerInput.value = '';
  note('you', `“${text}”`);
  api.command('task.run', { text }); // the engine hands it to the running task
});

document.addEventListener('click', (event) => {
  const action = (event.target as HTMLElement).closest<HTMLElement>('[data-action]')?.dataset.action;
  if (action === 'settings') api.ui('settings:open');
  if (action === 'mic') api.command(listening ? 'voice.stop' : 'voice.start');
  if (action === 'stop') api.command('task.stop');
  if (action === 'allow') decide(true);
  if (action === 'deny') decide(false);
  if (action === 'new-chat') {
    api.command('chat.new');
    clearRun();
    setMode('idle');
  }
});

document.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape') return;
  if (listening) api.command('voice.stop', { cancel: true });
  else if (mode === 'confirm') decide(false);
  else if (mode === 'idle' || mode === 'done') api.ui('bar:hide');
});

for (const field of [input, steerInput]) {
  field.addEventListener('input', () => {
    if (listening) api.command('voice.stop', { cancel: true }); // typing instead of talking
  });
}

new ResizeObserver(sendLayout).observe(card);
setMode('idle');
