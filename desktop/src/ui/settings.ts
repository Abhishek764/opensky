import './fonts';
import './settings.css';
import logo from '../logo.svg';
import type { Provider, Settings } from '../shared/ipc';

const INSTALL: Record<string, string> = {
  chatgpt: 'https://github.com/openai/codex',
  opencode: 'https://opencode.ai',
  'gemini-cli': 'https://github.com/google-gemini/gemini-cli',
};
const LEAD: Record<Provider['kind'], string> = {
  plan: 'Uses the subscription you already pay for through its official command-line tool. No API key and no extra bill. Slower per step than an API key.',
  api: 'Pay per use with an API key from the provider. The fastest option.',
  local: 'Runs on this PC with no account. Needs a vision model and a decent GPU.',
};
const GROUPS: [Provider['kind'], string][] = [
  ['plan', 'A plan you already have'],
  ['api', 'API key'],
  ['local', 'On this PC'],
];

const api = window.opensky;
const $ = <T extends HTMLElement>(selector: string) => document.querySelector<T>(selector)!;
const form = $<HTMLFormElement>('.layout');
const nav = $('.providers');
const keyInput = $<HTMLInputElement>('#api_key');
const modelInput = $<HTMLInputElement>('#model');
const baseInput = $<HTMLInputElement>('#base_url');
const nameInput = $<HTMLInputElement>('#provider_name');
const hint = $('.hint');
const endpoint = $<HTMLDetailsElement>('.endpoint');
const speed = $<HTMLInputElement>('#mouse_speed');
const hotkey = $<HTMLInputElement>('#hotkey');
const microphone = $<HTMLSelectElement>('#microphone');
const message = $('.message');
$<HTMLImageElement>('.top__logo').src = logo;

// The last row of the provider list: it clears the fields so a new endpoint can be typed in.
const CUSTOM: Provider = {
  id: '',
  label: 'Add your own endpoint',
  kind: 'api',
  default_model: '',
  base_url: '',
  installed: true,
  sign_in: '',
  help: 'Any server that speaks the OpenAI Chat Completions API, with image input and tool calls.',
  hint: '',
  custom: true,
  has_key: false,
};

let settings: Settings | null = null;
let selected: Provider;

function say(text: string, tone: 'ok' | 'error' | '' = ''): void {
  message.textContent = text;
  message.dataset.tone = tone;
}

function speedLabel(value: number): string {
  if (value === 0) return 'instant';
  return value < 0.25 ? 'quick' : value < 0.5 ? 'easy to follow' : 'slow';
}

/** bill_boerst -> Bill Boerst */
const voiceLabel = (name: string) => name.replace(/(^|_)(\w)/g, (_, gap: string, letter: string) => (gap && ' ') + letter.toUpperCase());

function renderVoices(voices: string[], current: string): void {
  const names = voices.includes(current) ? voices : [current, ...voices];
  $('.voices__list').replaceChildren(
    ...names.map((name) => {
      const label = document.createElement('label');
      label.className = 'voice';
      label.dataset.voice = name;
      const input = document.createElement('input');
      input.type = 'radio';
      input.name = 'voice';
      input.value = name;
      input.checked = name === current;
      label.append(input, voiceLabel(name));
      return label;
    }),
  );
}

function renderNav(): void {
  if (!settings) return;
  nav.replaceChildren();
  for (const [kind, title] of GROUPS) {
    const heading = document.createElement('h3');
    heading.textContent = title;
    nav.append(heading);
    for (const provider of settings.providers.filter((p) => p.kind === kind)) {
      nav.append(navRow(provider));
    }
  }
  nav.append(navRow(CUSTOM));
}

function navRow(provider: Provider): HTMLButtonElement {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = provider.custom ? 'provider provider--custom' : 'provider';
  button.dataset.id = provider.id;
  button.setAttribute('aria-current', String(provider === selected));
  const name = document.createElement('span');
  name.className = 'provider__name';
  name.textContent = provider.label;
  button.append(name);
  if (provider !== CUSTOM && provider.kind !== 'local') {
    const ready = provider.kind === 'plan' ? provider.installed : provider.has_key;
    const mark = document.createElement('span');
    mark.className = ready ? 'provider__mark' : 'provider__mark provider__mark--off';
    mark.textContent = ready ? (provider.kind === 'plan' ? 'installed' : 'key saved') : provider.kind === 'plan' ? 'not installed' : '';
    button.append(mark);
  }
  return button;
}

function select(provider: Provider): void {
  selected = provider;
  const current = provider.id === settings?.config.provider; // never true for the empty CUSTOM row
  form.dataset.kind = provider.kind;
  form.dataset.custom = String(provider.custom);
  $('.detail__title').textContent = provider.label;
  $('.detail__lead').textContent = provider.custom
    ? 'Point OpenSky at any OpenAI-compatible endpoint. Give it a name you will recognise, the URL of its /v1 root, and a model that sees images and calls tools.'
    : LEAD[provider.kind];
  modelInput.value = current ? (settings?.config.model ?? '') : '';
  modelInput.placeholder = provider.default_model || 'Default model';
  baseInput.value = current ? (settings?.config.base_url ?? '') : '';
  baseInput.placeholder = provider.base_url || 'https://';
  nameInput.value = provider.custom ? provider.id : '';
  endpoint.open = provider.custom || Boolean(baseInput.value);
  keyInput.value = '';
  keyInput.placeholder = provider.has_key
    ? 'Saved in your credential store. Paste a new key to replace it.'
    : provider.kind === 'local'
      ? 'No key needed'
      : 'Paste your key';
  $<HTMLDataListElement>('#models').replaceChildren();

  hint.hidden = !provider.hint;
  hint.textContent = provider.hint ? `No key yet? There is a ${provider.hint}.` : '';

  const help = $('.key-help');
  help.replaceChildren();
  if (provider.custom) {
    help.textContent = 'Optional: local servers usually need none. The key is kept in your OS credential store, never in the config file.';
  } else {
    const site = provider.help.split(/\s+/)[0];
    if (site && site.includes('.')) {
      const link = document.createElement('a');
      link.href = `https://${site}`;
      link.target = '_blank';
      link.rel = 'noreferrer';
      link.textContent = site;
      help.append('Get a key at ', link, provider.help.slice(site.length));
    } else help.textContent = provider.help;
  }

  if (provider.kind === 'plan') {
    const badge = $('.badge');
    badge.textContent = provider.installed ? 'Installed' : 'Not installed';
    badge.className = provider.installed ? 'badge' : 'badge badge--off';
    $<HTMLAnchorElement>('.detail__install').href = INSTALL[provider.id] ?? 'https://abhishek764.github.io/opensky/';
    $('.sign-in').textContent = provider.sign_in;
  }
  renderNav();
  say('');
}

async function loadMicrophones(chosen: string): Promise<void> {
  let names: string[] = [];
  try {
    names = (await api.request('microphones.list')) as string[];
  } catch {
    names = []; // voice support missing: the default choice still saves fine
  }
  const options = [Object.assign(document.createElement('option'), { value: '', textContent: 'System default' })];
  for (const name of names) options.push(Object.assign(document.createElement('option'), { value: name, textContent: name }));
  if (chosen && !names.includes(chosen)) {
    // Keep a saved choice that is currently unplugged instead of silently dropping it.
    options.push(Object.assign(document.createElement('option'), { value: chosen, textContent: `${chosen} (not connected)` }));
  }
  microphone.replaceChildren(...options);
  microphone.value = chosen;
}

async function load(): Promise<void> {
  const loaded = (await api.request('settings.get')) as Settings;
  settings = loaded;
  const { config } = loaded;
  speed.value = String(config.mouse_speed);
  $('#speed_out').textContent = speedLabel(config.mouse_speed);
  $<HTMLInputElement>('#confirm_all_actions').checked = config.confirm_all_actions;
  $<HTMLInputElement>('#grab_selection').checked = config.grab_selection;
  $<HTMLInputElement>('#wake_word').checked = config.wake_word;
  $<HTMLInputElement>('#speak_captions').checked = config.speak_captions;
  $<HTMLInputElement>('#speak_captions').disabled = !loaded.can_speak;
  $('#speak_missing').hidden = loaded.can_speak;
  $('.voices').hidden = !loaded.can_speak;
  renderVoices(loaded.voices, config.speaker_voice);
  $<HTMLTextAreaElement>('#instructions').value = config.instructions;
  await loadMicrophones(config.microphone ?? '');
  setHotkey(loaded.hotkey);
  select(loaded.providers.find((p) => p.id === config.provider) ?? loaded.providers[0]);
  if (!loaded.ready) say('Pick a provider and save to get started.');
}

const MODIFIER_KEYS = new Set(['Control', 'Alt', 'Shift', 'Meta']);

/** pynput's form, <ctrl>+<alt>+o, shown as Ctrl + Alt + O. */
function setHotkey(value: string): void {
  hotkey.dataset.value = value;
  hotkey.value = value
    .split('+')
    .filter(Boolean)
    .map((part) => part.replace(/[<>]/g, ''))
    .map((part) => (part === 'cmd' ? 'Win' : part.length === 1 ? part.toUpperCase() : part[0].toUpperCase() + part.slice(1)))
    .join(' + ');
}

function keyName(event: KeyboardEvent): string | null {
  const { code } = event;
  if (/^Key[A-Z]$/.test(code)) return code.slice(3).toLowerCase();
  if (/^Digit\d$/.test(code)) return code.slice(5);
  if (/^F\d{1,2}$/.test(code)) return `<${code.toLowerCase()}>`;
  const named: Record<string, string> = { Space: '<space>', Enter: '<enter>', Tab: '<tab>', Backquote: '`', Slash: '/', Period: '.', Comma: ',' };
  return named[code] ?? null;
}

hotkey.addEventListener('keydown', (event) => {
  if (event.key === 'Tab') return;
  event.preventDefault();
  if (MODIFIER_KEYS.has(event.key)) return;
  const key = keyName(event);
  const mods = [event.ctrlKey && '<ctrl>', event.altKey && '<alt>', event.shiftKey && '<shift>', event.metaKey && '<cmd>'].filter(Boolean);
  if (!key || !mods.length) {
    say('Hold Ctrl, Alt, Shift or Win and press a letter, number, F-key or Space.', 'error');
    return;
  }
  setHotkey([...mods, key].join('+'));
  say('New shortcut. Save to use it.');
});

async function fetchModels(): Promise<void> {
  if (selected.custom && !baseInput.value.trim()) {
    say('Type the endpoint URL first, then fetch its models.', 'error');
    return;
  }
  say('Asking the provider for its models…');
  try {
    const models = (await api.request('models.list', {
      provider: providerId(),
      api_key: keyInput.value,
      base_url: baseInput.value,
    })) as string[];
    const list = $<HTMLDataListElement>('#models');
    list.replaceChildren(...models.map((id) => Object.assign(document.createElement('option'), { value: id })));
    say(models.length ? `${models.length} models. Start typing to pick one.` : 'The provider listed no models.', models.length ? 'ok' : '');
  } catch (error) {
    say(`Could not list models: ${(error as Error).message}`, 'error');
  }
}

/** The name a custom provider is saved under, as the engine accepts it; the built-in id otherwise. */
function providerId(): string {
  if (!selected.custom) return selected.id;
  return nameInput.value.trim().toLowerCase().replace(/[^a-z0-9_-]+/g, '-').replace(/^[^a-z0-9]+/, '').slice(0, 40);
}

async function save(): Promise<void> {
  const button = $<HTMLButtonElement>('button[type="submit"]');
  button.disabled = true;
  try {
    if (selected.custom && !providerId()) throw new Error('Give your endpoint a name.');
    if (selected.custom && !baseInput.value.trim()) throw new Error('Type the endpoint URL for your own provider.');
    say('Saving…');
    const result = (await api.request('settings.save', {
      provider: providerId(),
      model: modelInput.value,
      base_url: baseInput.value,
      api_key: keyInput.value,
      mouse_speed: Number(speed.value),
      confirm_all_actions: $<HTMLInputElement>('#confirm_all_actions').checked,
      grab_selection: $<HTMLInputElement>('#grab_selection').checked,
      wake_word: $<HTMLInputElement>('#wake_word').checked,
      speak_captions: $<HTMLInputElement>('#speak_captions').checked,
      speaker_voice: document.querySelector<HTMLInputElement>('input[name="voice"]:checked')?.value ?? settings!.config.speaker_voice,
      instructions: $<HTMLTextAreaElement>('#instructions').value,
      microphone: microphone.value,
      hotkey: hotkey.dataset.value ?? '',
    })) as { ready: boolean };
    await load();
    say(
      result.ready ? 'Saved. Press the hotkey and tell OpenSky what to do.' : selected.kind === 'plan' ? 'Saved. Install the tool and sign in, then it is ready.' : 'Saved, but this provider still needs a key.',
      result.ready ? 'ok' : 'error',
    );
  } catch (error) {
    say((error as Error).message.replace(/^Error invoking remote method '[^']+': (Error: )?/, ''), 'error');
  } finally {
    button.disabled = false;
  }
}

// A click, not a change: choosing the same voice again plays it again.
$('.voices__list').addEventListener('click', (event) => {
  if (event.target instanceof HTMLInputElement) api.command('voice.preview', { voice: event.target.value });
});

api.onEvent((event) => {
  if (event.type !== 'preview') return;
  const voice = document.querySelector<HTMLElement>(`.voice[data-voice="${CSS.escape(String(event.voice))}"]`);
  if (voice) voice.dataset.state = String(event.state);
});

nav.addEventListener('click', (event) => {
  const id = (event.target as HTMLElement).closest<HTMLElement>('.provider')?.dataset.id;
  if (id === '') return select(CUSTOM);
  const provider = settings?.providers.find((p) => p.id === id);
  if (provider) select(provider);
});

document.addEventListener('click', (event) => {
  const action = (event.target as HTMLElement).closest<HTMLElement>('[data-action]')?.dataset.action;
  if (!settings && action !== 'close') return;
  if (action === 'fetch') void fetchModels();
  if (action === 'close') api.ui('settings:close');
  if (action === 'forget') {
    api.command('chat.new');
    say('Forgotten. The next task starts a new conversation.', 'ok');
  }
  if (action === 'copy') void navigator.clipboard.writeText(selected.sign_in).then(() => say('Copied. Paste it in a terminal.', 'ok'));
});

speed.addEventListener('input', () => ($('#speed_out').textContent = speedLabel(Number(speed.value))));
form.addEventListener('submit', (event) => {
  event.preventDefault();
  if (settings) void save();
});

void load().catch((error) => say(`The engine is not answering: ${(error as Error).message}`, 'error'));
