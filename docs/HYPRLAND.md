# OpenSky on Hyprland (experimental)

This opt-in backend targets Hyprland with Lua dispatchers (tested with
0.57.2) and **one unrotated output at 0,0**. The Electron bar, beacon and
overlay use XWayland for window placement. The Python engine captures
the Wayland output with `grim` and controls the same pointer and keyboard
you use. It does not start another desktop.

## Before you run it

Install XWayland, `grim`, `wtype` and `hyprctl` through your distribution.
The optional Python dependency `evdev` provides a virtual mouse through
read and write access to `/dev/uinput`. Only use this on a trusted machine where access is already
approved. That permission can inject input into other apps. Do not run
OpenSky as root or make the device world-writable. No new access to
physical keyboards or /dev/input/event* is required by this backend.

The model can see whatever is on the output, including the overlay.
Use a workspace without private windows or notifications. Start with
a disposable document. Stay present and use the **Stop** button on
the working bar. The existing pynput hotkey, Esc-Esc and takeover
detection only see events exposed by XWayland. Do not rely on global
shortcuts or automatic takeover in native Wayland windows. Moving the
pointer to a corner stops the next mouse or keyboard action.

## Run from source

Use the repository's .venv, activate it and run these commands from its root.
Configure a provider with `opensky init` if needed.

```sh
python -m pip install -e '.[hyprland]'
export OPENSKY_HYPRLAND=1
opensky doctor
cd desktop
npm ci
npm start
```

The doctor checks capture, keyboard tool availability and mouse prerequisites.
It does not type or click. The flag applies only to processes that inherit it.
Unset it and restart to use the usual backend. No compositor config or
login setting is written by OpenSky.

## Window rules

With focus following the mouse (mode 1), the Lua hook below temporarily
uses click-to-focus for the active prompt and result. It restores the
previous floating-window policy when focus changes or the bar switches
to working mode. The mouse can still interact with other windows.


For the Lua configuration, add these rules after your general rules.
They match OpenSky's window class and titles. The bar stays focusable
so you can type and confirm actions. Check the class with `hyprctl clients`
if a development launch uses a different application name.

```lua
-- Keep keyboard focus while reading or typing in the OpenSky bar.
local savedFloat
local function updateOpenSkyFocus()
  local win = hl.get_active_window()
  if win and win.class == "opensky" and win.title == "OpenSky" then
    if savedFloat == nil and hl.get_config("input.follow_mouse") == 1 then
      savedFloat = hl.get_config("input.float_switch_override_focus")
      hl.config({ input = { follow_mouse = 2, float_switch_override_focus = 0 } })
    end
  elseif savedFloat ~= nil then
    local restore = savedFloat
    savedFloat = nil
    hl.config({ input = { follow_mouse = 1, float_switch_override_focus = restore } })
  end
end
hl.on("window.active", updateOpenSkyFocus)
hl.on("window.title", updateOpenSkyFocus)
updateOpenSkyFocus()

hl.window_rule({
  match = { class = "^opensky$", title = "^OpenSky( overlay| beacon| working)?$" },
  float = true, pin = true, border_size = 0, rounding = 0,
  no_shadow = true, no_blur = true, no_dim = true, no_anim = true,
  -- If the Hyprbars plugin is loaded, uncomment the following line.
  -- ["hyprbars:no_bar"] = true,
})
hl.window_rule({
  match = { class = "^opensky$", title = "^OpenSky (overlay|beacon)$" },
  no_focus = true, no_initial_focus = true,
})
hl.window_rule({
  match = { class = "^opensky$", title = "^OpenSky overlay$" },
  move = { 0, 0 }, size = { "monitor_w", "monitor_h" },
})
hl.window_rule({
  match = { class = "^opensky$", title = "^OpenSky beacon$" },
  move = { "(monitor_w-window_w)/2", 40 },
})
hl.window_rule({
  match = { class = "^opensky$", title = "^OpenSky settings$" },
  float = true, center = true,
})
```

### On-demand shortcut

In the Hyprland Lua config, point the command below at your packaged
OpenSky executable. Keep the flags on the first launch too. If you run
from source, replace the executable with a wrapper that launches Electron
in the desktop directory and forwards its arguments.

```lua
hl.bind("CTRL + ALT + SPACE", hl.dsp.exec_cmd(
  "env OPENSKY_HYPRLAND=1 /absolute/path/to/opensky --compositor-hotkey --summon"
))
```

Check `hyprctl configerrors` and relaunch. The compositor binding works
even before the app starts. The flag tells the engine to leave this
particular chord to the compositor. The first press opens the typed bar.
During a task the shortcut requests a stop. Use Escape to dismiss the
idle bar or a result. Moving the pointer away or focusing another app keeps the bar open.
After a result, type a follow-up in the same field and press Enter. Start a new chat resets the conversation.
Results stay visible until dismissed or replaced. The beacon
and overlay stay hidden while idle. The tray can also summon the bar.
Selection capture defaults to off on Hyprland. The session's primary selection
can belong to another window. To allow sending this shared text to your
provider, enable selection capture in settings and set
`OPENSKY_SHARED_PRIMARY=1` in the launch environment. This uses optional
`wl-paste` and leaves the regular clipboard alone.

Press the shortcut again during the focus handoff to cancel a pending command.
Quick keyboard commands and approved keystrokes check the window address and
process ID immediately before input. If the target changes, reopen the bar
from the intended window. Hyprland cannot make the check and input atomic.

Enter submits a typed request. Try `open downloads` to request the XDG
Downloads directory in your file manager. This only opens the folder.
A voice summon still leaves the keyboard in the foreground app.
Try `go to workspace 3` with a spare workspace. The engine checks the
result with the compositor. This shortcut follows the existing
`confirm_all_actions` setting.

## Coordinates and limits

On a 2560 × 1440 output at 125%, the centre of a 1280 × 720 model image
is (640, 360). OpenSky maps it to (1280, 720) physical pixels. Only the
input backend converts that to (1024, 576) logical pixels. It checks
the pointer position before a click. A mismatched capture size or
unsupported layout fails explicitly. Keep the monitor layout fixed
during a task. Absolute movement does not interpolate the mouse speed
setting. Keyboard shortcuts depend on the compositor and keymap.
