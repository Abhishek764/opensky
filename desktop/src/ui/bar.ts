import './fonts';
import './bar.css';
import logo from '../logo.svg';
import type { BarMode, EngineEvent } from '../shared/ipc';

// OpenSky is driven by voice: the microphone is always on, and the bar shows what it heard,
// what it is doing and what it found. Explicitly opening the Hyprland bar also allows typing.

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
const answer = $('.answer');
const answerText = $('.answer__text');
const pillStatus = $('.pill__status');
$<HTMLImageElement>('.ask__logo').src = logo;

const mics = [...document.querySelectorAll<HTMLButtonElement>('.mic')]; // the bar's and the pill's
const HINTS = { listening: 'Say “Sky” and what you want', muted: 'The microphone is off' };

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
  if (!heard.isContentEditable) heard.dataset.hint = on ? HINTS.listening : HINTS.muted;
}

function startWorking(): void {
  clearRun();
  context.hidden = true;
  pillStatus.textContent = 'Looking at the screen';
  setMode('working');
}

function setMode(next: BarMode): void {
  mode = next;
  if (next !== 'idle') heard.removeAttribute('contenteditable');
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

function decide(ok: boolean): void {
  api.command('task.confirm', { ok });
  setMode('working');
}

// Voice events can arrive while the user is composing a typed task.
let draft = '';
heard.addEventListener('input', () => {
  if (heard.isContentEditable) draft = heard.innerText;
});

const handlers: Record<string, (event: EngineEvent) => void> = {
  'dispatch.failed': (event) => {
    if (typeof event.draft === 'string') draft = event.draft;
    setMode('idle');
    heard.contentEditable = 'plaintext-only';
    heard.textContent = draft;
    heard.focus();
    note('error', String(event.text));
  },
  summon: (event) => {
    if (mode === 'working' || mode === 'confirm') return;
    if (heard.isContentEditable && (draft || (mode === 'done' && event.edit !== false))) {
      heard.focus();
      return;
    }
    const label = String(event.label ?? '');
    context.textContent = label;
    context.hidden = !label;
    heard.textContent = '';
    if (mode === 'done') clearRun();
    setMode('idle');
    if (event.edit) {
      heard.contentEditable = 'plaintext-only';
      heard.setAttribute('aria-label', 'Ask OpenSky');
      heard.dataset.hint = 'Type a task and press Enter';
      heard.focus();
    } else {
      heard.removeAttribute('contenteditable');
      heard.dataset.hint = listening ? HINTS.listening : HINTS.muted;
    }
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
    else if (!heard.isContentEditable || !heard.innerText.trim()) heard.textContent = text;
  },
  working: (event) => {
    if (event.on && mode !== 'working') startWorking();
    if (!event.on && (mode === 'working' || mode === 'confirm')) setMode('done'); // also covers an engine restart
  },
  finished: (event) => {
    const text = String(event.answer ?? '');
    answerText.textContent = text;
    answerText.toggleAttribute('hidden', !text);
    setMode('done');
    if (event.edit) {
      heard.textContent = draft;
      heard.contentEditable = 'plaintext-only';
      heard.dataset.hint = 'Type a follow-up and press Enter';
      heard.setAttribute('aria-label', 'Follow up with OpenSky');
      requestAnimationFrame(() => heard.focus());
    }
  },
};

api.onEvent((event) => handlers[event.type]?.(event));

document.addEventListener('click', (event) => {
  const action = (event.target as HTMLElement).closest<HTMLElement>('[data-action]')?.dataset.action;
  if (action === 'settings') api.ui('settings:open');
  if (action === 'mic') {
    if (listening) api.command('voice.stop', { cancel: true }); // mute
    else api.command('voice.start');
  }
  if (action === 'stop') api.command('task.stop');
  if (action === 'allow') decide(true);
  if (action === 'deny') decide(false);
  if (action === 'new-chat') {
    draft = '';
    api.command('chat.new');
    clearRun();
    heard.textContent = '';
    heard.dataset.hint = 'Type a task and press Enter';
    heard.setAttribute('aria-label', 'Ask OpenSky');
    setMode('idle');
    if (heard.isContentEditable) heard.focus();
  }
});

heard.addEventListener('keydown', (event) => {
  if (!heard.isContentEditable || event.key !== 'Enter' || event.isComposing) return;
  event.preventDefault();
  const text = heard.innerText.trim();
  if (!text || event.repeat) return;
  if (text.length > 20_000) {
    note('error', 'Please shorten the task to 20,000 characters.');
    return;
  }
  heard.removeAttribute('contenteditable');
  draft = '';
  api.command('task.run', { text });
});

document.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape') return;
  if (mode === 'confirm') decide(false);
  else if (mode === 'idle' || mode === 'done') api.ui('bar:hide');
});

new ResizeObserver(sendLayout).observe(card);
setListening(false);
setMode('idle');
// The engine may have opened the microphone before this page loaded.
void api.request('hello').then((hello) => setListening(Boolean((hello as { listening?: boolean }).listening)));
