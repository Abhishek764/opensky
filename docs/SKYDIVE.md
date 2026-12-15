# Skydive feature map

What OpenAI announced for Skydive on 14 December 2026
([launch post](https://openai.com/index/meet-skydive/)), and how OpenSky covers
each point. This map is built only from public material: the launch post and
its demos. OpenSky does not use any OpenAI code or assets.

Status: ✅ shipped · 🟡 partial · 🗺️ on the roadmap

| Skydive (public description) | OpenSky | Status |
| --- | --- | --- |
| Tell it what you want by typing | Floating command bar, summoned with a global shortcut | ✅ |
| …or by speaking | Push-to-talk voice through any speech-to-text API | 🟡 |
| Switch between voice and text in one session | Same conversation for both | ✅ |
| Starts the first step while you are still talking | Needs streaming speech; planned with realtime audio APIs | 🗺️ |
| Sees what is on your screen | Screenshot with a coordinate grid at the start and after every action batch | ✅ |
| Live video feed of the desktop | Fresh screenshot per batch instead of continuous video | 🟡 |
| Clicks, types, navigates across apps | Click, double/right click, drag, scroll, type, shortcuts, open apps/URLs/files | ✅ |
| Overlay graphics: circles, drawings, annotations | Transparent click-through overlay: pointer, circle, box, arrow, label | ✅ |
| Responds with on-screen text | Captions on the overlay | ✅ |
| Customise how on-screen text looks ("change the background colour") | `style_captions` tool: ask for colours in plain words | ✅ |
| Teaches: circles where you should click | `point` and `annotate` without clicking | ✅ |
| Start from an icon or a keyboard shortcut | Global shortcut and system tray icon | ✅ |
| Stop: on-screen stop button | **Stop** in the command bar | ✅ |
| Stop: Esc twice | Esc twice, anywhere | ✅ |
| Stop: the same shortcut that started it | Same shortcut toggles / stops | ✅ |
| You take control by moving the mouse | Any mouse movement that isn't the agent's stops the run | ✅ |
| Pauses for review before sending messages or deleting files | Model flags sensitive actions; rules catch risky shortcuts, installers, destructive commands; **Allow / Deny** | ✅ |
| Adjustable cursor speed | `mouse_speed` setting | ✅ |
| Screen images and audio are not stored | Nothing is written to disk; images go only to your chosen provider | ✅ |
| Real-time safety checks on actions | Rule-based review layer plus prompt rules about on-screen instructions | 🟡 |
| Default and Fastest speed tiers | Pick any model; fast/cheap models work for simple tasks | 🟡 |
| macOS only, paid plans | Windows, Linux (X11), macOS; any provider, including free local models | ✅ |

## Why screenshots and not video

Skydive streams video into a model built for it. Public multimodal APIs take
images per request, so OpenSky gets most of the speed another way:

1. The model can call several tools in one turn (click → type → enter).
2. After a batch, OpenSky waits for the screen to settle and attaches a new
   screenshot itself. The model never spends a turn asking to look.
3. Only the last two screenshots stay in the conversation, so requests stay small.
4. A light grid on each screenshot lets the model place clicks precisely on
   the first try.
