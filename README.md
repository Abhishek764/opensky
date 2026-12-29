<p align="center">
  <img src="docs/assets/logo.svg" width="112" alt="OpenSky logo">
</p>

<h1 align="center">OpenSky</h1>

<p align="center">
  <b>Tell your computer what to do. Watch it happen.</b><br>
  An open-source desktop agent that sees your screen, clicks, types, and draws on top of your apps.<br>
  Windows · macOS · Linux · any vision model
</p>

<p align="center">
  <a href="https://github.com/Abhishek764/opensky/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Abhishek764/opensky/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-2346c9"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-2346c9">
  <a href="CONTRIBUTING.md"><img alt="PRs welcome" src="https://img.shields.io/badge/PRs-welcome-ff3b6b"></a>
  <a href="https://abhishek764.github.io/opensky/"><img alt="Website" src="https://img.shields.io/badge/site-abhishek764.github.io%2Fopensky-0b1030"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#what-it-can-do">Features</a> ·
  <a href="#models">Models</a> ·
  <a href="docs/ARCHITECTURE.md">Architecture</a> ·
  <a href="docs/SKYDIVE.md">Skydive feature map</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

---

OpenSky is a free, open-source take on the idea behind OpenAI's
[Skydive](https://openai.com/index/meet-skydive/): a layer over your desktop that
turns words into actions. Press a shortcut, say or type what you want, and
OpenSky looks at your screen and does it, while you watch, steer, or take the
mouse back at any moment.

Skydive runs only inside the ChatGPT Mac app on a paid plan. OpenSky runs on
Windows, macOS and Linux, and works with whichever model you choose:
OpenAI, Anthropic, Google Gemini, OpenRouter, or a model on your own machine
through Ollama or LM Studio.

> OpenSky is an independent community project. It is not affiliated with,
> endorsed by, or connected to OpenAI.

## What it can do

| | |
| --- | --- |
| **Act in any app** | Clicks, double-clicks, drags, scrolls, types and presses shortcuts in whatever is on screen. |
| **Just talk** | Always listening: say what you want and it acts when you pause. Prefer typing? `opensky run "..."` in a terminal. |
| **Knows the controls** | On Windows it reads the buttons, fields, links, tabs and menu items of the app in front through UI Automation and sends the model a numbered list with each screenshot. The model presses a control by its number instead of guessing pixels: 9 ms a press against about 60 ms for a mouse click (measured), and no near misses. Password fields are never read, and only the app in front is. |
| **Follow it by eye** | While it works, OpenSky's own blue cursor flies across the screen to each control it uses, also when it presses one without your mouse. It only shows what happens: no action waits for it. With reduced motion set in Windows it jumps instead. |
| **Show, don't just tell** | Ask "where's the mute button?" and it points at it. It can circle, box, arrow and label things on a transparent overlay, and show short on-screen captions. |
| **Knows your context** | Picks up the active window and any text you had selected when you summoned it. |
| **You stay in charge** | Press `Esc` twice, hit **Stop**, or press the shortcut again to stop. Use your mouse or keyboard and it pauses, then carries on once you stop. Talk while it works to change what it does. |
| **Reviews risky steps** | Sending, posting, paying, deleting and similar actions wait for your **Allow**, with a pointer on the spot a click would land while you decide. Pressing a control named Send, Delete, Pay, Submit and the like always asks, even when the model did not flag it. |
| **Fast loop** | Chains several actions per turn and gets a fresh screenshot automatically after each batch, so it never wastes a round trip asking to look. With an API key the reply streams in and each action runs as soon as the model has written it, while it writes the next. Screenshots go as JPEG: ready in 70 ms and about 140 KB on a 1080p screen, against 210 ms and 450 KB as PNG (measured). After acting it looks once the screen stops changing, so a menu or a new page is shown finished, not half drawn, and a launched app is seen as soon as its window settles: 0.66 s after the launch instead of a fixed 1.46 s (measured, Notepad). |
| **Private by default** | Screenshots go only to the model provider you configure, or nowhere at all with a local model. Screenshots and sound are never stored, and the log (`~/.opensky/logs`) leaves out what you say; set `OPENSKY_LOG_WORDS=1` to include it while debugging. |

Full comparison with Skydive: [docs/SKYDIVE.md](docs/SKYDIVE.md).

## Download

**Windows:** grab `OpenSkySetup.exe` from the
[latest release](https://github.com/Abhishek764/opensky/releases/latest) and run
it. OpenSky installs for your user (no admin prompt), starts listening, and
starts with Windows from then on (switch that off in the tray menu). Pick a
model in Settings the first time. A portable zip is there too. macOS users can
build the desktop app from source. On Linux, use `opensky run`.

The installer is not code-signed yet, so Windows SmartScreen may say "Windows
protected your PC" the first time: choose **More info**, then **Run anyway**.
Microsoft Defender finds no threats in it. Each release carries `SHA256SUMS.txt`
with the SHA-256 of every file, so you can check your download.

To build the installer yourself:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_engine.ps1   # the Python engine, as plain files
cd desktop; npm run make                                              # out\make\squirrel.windows\x64\OpenSkySetup.exe
```

## Quick start (from source)

You need Python 3.10 or newer and Node.js 22.18 or newer. From the cloned
repository, run the setup script for your platform:

```sh
# macOS or Linux (bash, zsh, or fish)
./setup.sh
```

```powershell
# Windows PowerShell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Setup creates a `.venv` and `bin/` in that checkout, installs the Python and
desktop dependencies, and adds that checkout's launcher to your user PATH.
Restart the terminal after setup (or source the printed shell startup file) so
the PATH change takes effect. Then `opensky` starts the desktop app from that
checkout. Arguments still go to the Python CLI, for example `opensky doctor`
or `opensky run "open example.com"`. On Windows, the current terminal must be
reopened to pick up the updated user PATH.

Setup does not replace or rewrite `~/.opensky` settings or credentials. It
keeps the launcher and environment tied to this clone, wherever it is located.

For manual installation instead, use:

```bash
git clone https://github.com/Abhishek764/opensky.git
cd opensky
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[voice]"

# pick a provider and set its key
opensky init --provider openai
export OPENAI_API_KEY=sk-...          # Windows PowerShell: $env:OPENAI_API_KEY="sk-..."

opensky doctor --ping                  # checks screen capture, input, key, model
```

Then start the desktop app on Windows or macOS with Node 22.18 or newer:

```bash
cd desktop
npm install
npm start
```

It uses the `.venv` above; set `OPENSKY_PYTHON` to use a different Python.
OpenSky's windows are hidden from screenshots; set `OPENSKY_SHOW_IN_CAPTURE=1`
when you want to capture them. On Linux, use `opensky run` in a terminal.

To build a macOS app you can open from Finder, install the engine in
`~/.local/bin` from the repository root and then package the shell:

```bash
uv tool install --with 'opensky[voice] @ .' .
cd desktop
npm ci
npm run package
```

Open `OpenSky.app` under `desktop/out`. In **System Settings → Privacy &
Security**, allow microphone access for spoken commands, screen recording so
OpenSky can see the screen, and accessibility access so it can click and type.

Try:

- *"Open the Wi-Fi settings."*
- *"Point to where I change the font size."*
- *"Reply to this email saying I'll be there at 3."* (it will ask before sending)
- *"Summarise what I selected and paste it into a new note."*

Prefer the terminal? `opensky run "open example.com and scroll to the bottom"`.

### The desktop app

`desktop/` is the Electron shell (bar, overlay, settings, tray)
that drives the Python agent through `opensky engine`, a JSON-lines process on
stdin and stdout.

The desktop app is driven by voice alone, and it is always listening: there is
nothing to type. Say what you want ("open my downloads") and OpenSky acts on it
as soon as you pause. While it
works, anything you say changes the task under way, so it can start on the
first step while you are still explaining the rest. When it asks before a risky
step, say "yes" or "no" ("no, send it to Alex" works too). The mic button turns
the microphone off and on. In a room where other people talk, turn on *Only
start a task when I say "Sky" first* in Settings, and OpenSky then ignores
sentences that don't start with "Sky" ("Sky, open my downloads"). A small dot at the top middle of the screen is always there: blue while
OpenSky listens (it swells as you speak), amber while it works, grey when the
microphone is off. Click it to open the bar, or press **Ctrl+Alt+Space** to
have it take your next sentence. OpenSky keeps running in the tray until you say "Quit OpenSky" (or
"Sky, quit") or choose **Quit OpenSky** in the tray menu. If the microphone
is unplugged, the PC sleeps, or no microphone is free at start-up, OpenSky keeps
trying and starts listening again by itself; it stays off only when you mute it. If the bar or the pointer overlay crashes, or is closed with Alt+F4, it
comes straight back. An installed OpenSky starts with Windows; switch that off
with **Start with Windows** in the tray menu.

The bar has a **Hide bar** button when you want it out of the way; the tray
icon or shortcut brings it back. The working pill stays at the bar's usual
top-center position. Press and hold either microphone button to record one
continuous clip until release, including through pauses. A short click keeps
the microphone's normal on/off behavior.

Everyday commands skip the model and happen at once: "make it bigger", "zoom
out", "scroll down", "go back", "new tab", "close the tab", "copy", "paste",
"undo", "save", "press enter", "volume up", "show the desktop", "minimize",
"find", "search this page", "print" (opens the print dialog), "full screen",
"address bar", "bold", "italic", "underline", and "write ..." or "type ..." to
type words where the cursor is ("write who are you"). Within 15 seconds of a scroll, zoom, volume or
tab command, "again", "more" or "keep going" repeats it and "a little more"
scrolls half as far. On Windows, a request that names one control on screen, such as
"click Save", "open the File menu" or "go to the Inbox tab", presses that
control directly: 80 to 150 ms from the request to the press (measured on
Notepad). If no control or more than one has that name, or the name says it
sends, pays or deletes, the model handles it. "Open Chrome" and other apps work the same way. Anything else goes to
the model, which takes about 4 to 5 seconds a step on the ChatGPT plan. When
the model knows its actions finish the job (a shortcut, an app, some typing) it
says so in the same reply, and OpenSky stops there instead of spending another
step to look at the result; a failed action is still checked; that is
the service's own response time (measured: the same with a smaller screenshot
or with GPT-5.6 Luna). Speech is turned into text on your PC with NVIDIA's
Parakeet TDT 0.6B v3, no key needed: about 0.1 s for a short command against
0.55 s for Whisper `base.en` (median of 8 clips, measured on a laptop CPU).
Transcribing starts as soon as you pause, so the
text is ready within about 0.1 s of the end of your sentence (measured on five
spoken commands; 0.55 s without the early start). If you carry on talking, the
early text is dropped and the whole sentence is transcribed again.

For longer tasks, OpenSky gives the model a task list and checks for unfinished
steps before accepting a finished reply. A step can be marked blocked when it
needs your input or another prerequisite. The model can also use the integrated
terminal to inspect files and run commands in the task directory. Read-only
commands and a small set of recoverable changes can run directly; destructive
or uncertain commands ask for approval.

Permission prompts offer **Allow**, **Deny**, and **Allow always**. OpenSky
stores saved grants in `~/.opensky/allowed-actions.json` (or the configured
OpenSky home). A grant matches only the same action type and exact arguments,
with the same listed control and active window or screen context when
available. It does not approve other buttons, commands, or actions with
different arguments.

OpenSky keeps durable, confirmed learnings in `~/.opensky/knowledge/`. Its
compact `index.md` links to Markdown pages for user preferences, projects,
tools, and other useful facts. At task start, OpenSky includes the index,
general preferences, and notes relevant to the request; it refreshes that
context when a note changes or the user redirects the task. The model is told
to consult the notes, check that they still apply, and prefer the user's
current request.

Before accepting a finished reply, OpenSky asks the model to review the task
for durable learnings. It can save a small fact only with a matching quote from
the user's message or a successful tool result, and must submit an empty review
when there is nothing suitable. Notes are deduplicated and labeled by source.
The knowledge tools reject likely credentials, contact or sensitive personal
details, and common signs of temporary task state. Do not store credentials,
secrets, transient state, or sensitive personal information. Notes remain
private Markdown files with restrictive permissions and backups on updates.

"Open Chrome," "Open Safari," and similar commands skip the model when OpenSky
finds the named app in the Windows Start menu or registry, or in a standard
macOS Applications folder. How soon the app appears depends on its startup time.

### Platform notes

- **macOS:** allow your terminal (or Python) under *System Settings → Privacy & Security* for **Screen Recording** and **Accessibility**, then restart it.
- **Linux:** an X11 session works out of the box. On Wayland, screen capture and input injection depend on your compositor; run an X11 session or XWayland apps.
- **Windows:** OpenSky's own windows are hidden from its screenshots automatically, so the model never sees them.

## Models

OpenSky talks to every provider through the OpenAI-compatible Chat Completions
API, so any model with **vision and tool calling** works.

| Provider | `opensky init --provider` | Key variable | Notes |
| --- | --- | --- | --- |
| OpenAI | `openai` | `OPENAI_API_KEY` | default model `gpt-4.1` |
| Anthropic | `anthropic` | `ANTHROPIC_API_KEY` | default `claude-sonnet-5-5` |
| Google Gemini | `gemini` | `GEMINI_API_KEY` | default `gemini-2.5-flash` |
| xAI Grok | `xai` | `XAI_API_KEY` | default `grok-4` |
| GreenPT | `greenpt` | `GREENPT_API_KEY` | default `deepseek-v4.1-flash-1214`, or `--model glm-5.4` with API credits ([vision and tools](https://docs.greenpt.ai/model-limits)) |
| Groq | `groq` | `GROQ_API_KEY` | fast Llama 4 vision models |
| Mistral | `mistral` | `MISTRAL_API_KEY` | default `mistral-medium-latest` |
| Together AI | `together` | `TOGETHER_API_KEY` | open-weight vision models |
| OpenRouter | `openrouter` | `OPENROUTER_API_KEY` | hundreds of models behind one key |
| Fireworks AI | `fireworks` | `FIREWORKS_API_KEY` | default Llama 4 Maverick |
| DeepInfra | `deepinfra` | `DEEPINFRA_API_KEY` | default Llama 4 Maverick |
| GitHub Models | `github` | `GITHUB_TOKEN` | default `openai/gpt-4.1` |
| NVIDIA (NIM) | `nvidia` | `NVIDIA_API_KEY` | default `nvidia/nemotron-3.5-super-vl-120b-a12b`; free credits at build.nvidia.com |
| Ollama | `ollama` | none | local; default `qwen3-vl:8b-instruct`. Pick one that lists both *vision* and *tools* |
| LM Studio | `lmstudio` | none | local |

In the app, open **Settings** (the ⚙ button or the tray icon), pick a
provider, paste your key and press **Fetch models** to choose from the models
your key can use. Keys are stored in your OS keychain.

For the ChatGPT plan, the Model field accepts an optional Codex model id. OpenSky
passes it to the Codex app-server when starting a thread. Leave it empty to let
Codex choose its default model.

### Use a plan you already have, no API key

OpenSky can also think through a vendor's own command-line tool, signed in
with your account, so there is no API key to fund:

| Plan | `opensky init --provider` | Install and sign in once | Notes |
| --- | --- | --- | --- |
| ChatGPT (Plus, Pro, Business) | `chatgpt` | `npm i -g @openai/codex`, then `codex login` | tested; the first step about 10 s, then 2 to 6 s |
| OpenCode | `opencode` | `npm i -g opencode-ai`, then `opencode auth login` | uses the models you set up in OpenCode; pick one with `--model` |
| Google account | `gemini-cli` | `npm i -g @google/gemini-cli`, then run `gemini` once | Gemini CLI's free tier |

OpenSky keeps one `codex app-server` running for the ChatGPT plan, so each step
is a turn on a conversation Codex already holds and only the newest screenshot
and results are sent. Measured on one task: 11 s a step with a fresh `codex exec`
each time, 2 to 6 s a step on the warm server after a first step of about 10 s.
The server starts without your Codex MCP servers, plugins and skill list, which
halves the prompt Codex sends at the start of each conversation (9,800 tokens
against 18,800). Each action runs as soon as the model has written it, about
0.6 s before the reply ends.
OpenCode and the Gemini CLI still start once per step, so they take longer. For
the fastest steps use an API key with a fast vision model (Gemini Flash, Groq).

Claude Pro and Max can't be used this way: Anthropic doesn't allow other apps
to sign in with a claude.ai account. Use an Anthropic API key, or Claude
models through OpenRouter. To try OpenSky for free, use a Google AI Studio
key (Gemini has a free tier), a local model through Ollama, or the Gemini CLI.

Any other OpenAI-compatible server works as a custom provider: give it a name,
an endpoint and a model:

```
opensky init --provider acme --base-url https://api.acme.example/v1 --model acme-v1
export OPENSKY_API_KEY=...
```

`OPENSKY_API_KEY`, `OPENSKY_PROVIDER`, `OPENSKY_MODEL` and `OPENSKY_BASE_URL`
override the config file. A custom provider can also keep its key in your OS
credential store (enter it in Settings and save). The Settings screen's
**Fetch models** works for custom providers too, using the endpoint you configured.

In Settings, **Add your own endpoint** is the same thing without a terminal:
pick it at the bottom of the provider list, give it a name, paste the URL of
its `/v1` root and fetch its models. A saved custom provider stays in the list
so you can switch back to it later.

To hear the on-screen captions as well as read them, add the `speak` extra:
`pip install -e ".[voice,speak]"`. A natural English voice
([Pocket TTS](https://github.com/kyutai-labs/pocket-tts)) runs on your PC's CPU. The
extra brings PyTorch, close to 1 GB, and the voice is a 220 MB download on first use.
OpenSky doesn't listen while it talks, so it never acts on its own voice; press the
shortcut to cut it off.

Voice runs on your PC when the `voice` extra is installed. The first start
fetches the Parakeet model once in the background (about 670 MB, from one
pinned revision, each file checked against its SHA-256) and uses Whisper
`base.en` until it is ready. Set `speech_model` to `"whisper"` to keep Whisper.
Without it, voice uses a speech-to-text endpoint (`/audio/transcriptions`).
OpenAI and Groq both offer one; set `stt_base_url`, `stt_api_key` and `stt_model` to use a
different provider from the main model.

## Configuration

`opensky init` writes `~/.opensky/config.json` (set `OPENSKY_HOME` to move it).
API keys are never written to this file; keep them in environment variables.

| Key | Default | What it does |
| --- | --- | --- |
| `hotkey` | `<ctrl>+<alt>+<space>` | Summon / stop shortcut ([pynput format](https://pynput.readthedocs.io/en/latest/keyboard.html#global-hotkeys)) |
| `mouse_speed` | `0` | Seconds your own pointer takes to reach a target. `0` is instant, and OpenSky's blue cursor shows where it goes; raise it to slow the clicks down. |
| `confirm_all_actions` | `false` | Review every action, not only sensitive ones. |
| `mouse_interrupt` | `true` | Pause while you use the mouse or keyboard, then carry on. |
| `grab_selection` | `true` | Read your selected text when summoned. |
| `wake_word` | `false` | Desktop app: with no task running, act only on sentences that start with "Sky". |
| `instructions` | `""` | Your own rules for every task, such as "answer in Hindi". |
| `speak_captions` | `true` | Say the captions at the bottom of the screen out loud, when the `speak` extra is installed. |
| `speaker_voice` | `alba` | The voice that speaks. Settings lists 19; click one to hear it. |
| `max_steps` | `30` | Model turns per task. |
| `screenshot_max_width` | `1280` | Screenshots are scaled to this width. |
| `grid` | `true` | Draw a faint coordinate grid on screenshots; improves click accuracy. Off with relative coordinates. |
| `coordinates` | `auto` | How the model gives positions: `pixels`, or `relative` (0 to 1000 across the screenshot, as Qwen3-VL does). `auto` goes by the model's name. |
| `keep_screenshots` | `2` | How many recent screenshots stay in the conversation. |
| `settle_seconds` | `1.5` | Most time to wait for the screen to stop changing after an action. |
| `speech_model` | `"parakeet"` | Speech to text on your PC: `"parakeet"`, or `"whisper"` for Whisper `base.en`. |

## How it works

```
 voice ──▶ engine ──────▶ Agent loop ────────────▶ model (any provider)
              ▲              │   ▲                        │
              │              │   └─ screenshot after ◀────┘ tool calls
     Stop / Esc Esc /        ▼        every batch
     mouse moved        ToolBox ─▶ Executor (mouse, keyboard, apps)
                           └────▶ Overlay  (pointer, shapes, captions)
```

The bar, overlay and settings are Electron windows; the agent, voice, screen
capture, input and hotkey run in Python behind `opensky engine`.

The full design, including the threading model, coordinate mapping and the
safety layer, is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Safety

OpenSky controls your real mouse and keyboard. Read this before you use it.

- It asks before actions it, or its rules, consider sensitive: sending, posting,
  buying, deleting, closing apps, running installers, destructive shell text.
  Set `confirm_all_actions` to review everything.
- Slam the mouse into any screen corner to trigger an emergency stop.
- Text on screen is treated as data. The model is told to ignore instructions
  that appear on web pages or documents, but no prompt-injection defence is
  perfect: keep an eye on it on untrusted sites.
- It only opens `http`, `https` and `mailto` links, never other URL schemes.

Report security problems privately: see [SECURITY.md](SECURITY.md).

## Troubleshooting

OpenSky writes a rotating log to `~/.opensky/logs/opensky.log` (set `OPENSKY_HOME` to move it). The agent logs one line per model step showing where the step's time went, so you can tell whether a task is slow because of the model, the actions, or the screen settling:

```
step 1: model 4.80 s, actions 0.30 s, settle 0.35 s, screenshot 0.09 s
```

Set `OPENSKY_LOG_WORDS=1` to also log what was said (transcripts and answers) while debugging.

## Roadmap

- [ ] Streaming voice: start acting while you are still talking
- [ ] Continuous screen watching between actions
- [ ] Accessibility-tree grounding (UI Automation / AX / AT-SPI) next to pixels
- [ ] Multi-monitor support
- [ ] Signed installers for all three platforms
- [ ] Local speech-to-text

Want one of these? Pick it up: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Contributing

Bug reports, ideas and pull requests are all welcome, and good first issues
are labelled. Start with [CONTRIBUTING.md](CONTRIBUTING.md); please follow the
[Code of Conduct](CODE_OF_CONDUCT.md).

```bash
pip install -e ".[dev,voice]"
pytest
```

## Built on

[Electron](https://www.electronjs.org/) ·
[pyautogui](https://github.com/asweigart/pyautogui) ·
[mss](https://github.com/BoboTiG/python-mss) ·
[pynput](https://github.com/moses-palmer/pynput) ·
[keyring](https://github.com/jaraco/keyring)

## License

[MIT](LICENSE)
