"""Command line entry point.

    opensky run "task"   run one task from the terminal
    opensky engine       serve the desktop app (desktop/) over stdin and stdout
    opensky init         write a default config file
    opensky doctor       check that everything OpenSky needs works
"""

from __future__ import annotations

import argparse
import sys

from opensky import __version__
from opensky.config import PRESETS, config_file, load_config, save_config


def _cmd_run(args) -> int:
    from opensky.actions import Executor
    from opensky.agent import Agent
    from opensky.elements import make_reader
    from opensky.llm import make_client
    from opensky.screen import capture, enable_dpi_awareness
    from opensky.tools import ToolBox

    from opensky.logs import setup_logging

    enable_dpi_awareness()
    setup_logging()
    cfg = load_config()
    _, model, _ = cfg.resolve()

    def on_event(kind: str, text: str) -> None:
        if kind != "answer":
            print(f"  [{kind}] {text}", file=sys.stderr)

    def confirm(desc: str) -> bool:
        if args.yes:
            return True
        return input(f"Allow {desc}? [y/N] ").strip().lower() in ("y", "yes")

    agent = Agent(
        make_client(cfg),
        model,
        ToolBox(Executor(cfg.mouse_speed), capture=lambda: capture(cfg.screenshot_max_width, cfg.grid),
                reader=make_reader()),
        max_steps=cfg.max_steps,
        keep_screenshots=cfg.keep_screenshots,
        settle_seconds=cfg.settle_seconds,
        confirm=confirm,
        confirm_all=cfg.confirm_all_actions,
        on_event=on_event,
    )
    try:
        print(agent.run(" ".join(args.task), look=not args.no_look))
    except KeyboardInterrupt:
        print("Stopped.")
        return 130
    return 0


def _cmd_init(args) -> int:
    cfg = load_config()
    if args.provider:
        cfg.provider = args.provider
    if args.model:
        cfg.model = args.model
    if args.base_url:
        cfg.base_url = args.base_url
    path = save_config(cfg)
    try:
        base, model, _ = cfg.resolve()
    except ValueError as e:
        print(f"Wrote {path}\n{e}")
        return 1
    from opensky.bridges import BACKENDS

    print(f"Wrote {path}")
    print(f"Provider: {cfg.provider}  Model: {model}  Endpoint: {base or '(none yet)'}")
    if cfg.provider in BACKENDS:
        print("No API key needed: the vendor's CLI signs in with your account.")
    else:
        env = PRESETS.get(cfg.provider, (None, None, None))[2]
        name = env or "OPENSKY_API_KEY"
        print(f"Set your API key in the {name} environment variable (or OPENSKY_API_KEY).")
    return 0


def _cmd_doctor(args) -> int:
    ok = True

    def check(label: str, fn) -> None:
        nonlocal ok
        try:
            detail = fn()
            print(f"  ok    {label}{f'  ({detail})' if detail else ''}")
        except Exception as e:
            ok = False
            print(f"  FAIL  {label}: {type(e).__name__}: {e}")

    cfg = load_config()
    try:
        base, model, key = cfg.resolve()
    except ValueError as e:
        print(f"FAIL  config: {e}")
        return 1
    print(f"OpenSky {__version__}  |  config: {config_file()}")
    print(f"Provider {cfg.provider} | model {model} | {base}")

    def screen():
        from opensky.screen import capture, enable_dpi_awareness

        enable_dpi_awareness()
        s = capture(cfg.screenshot_max_width, cfg.grid)
        return f"{s.width}x{s.height}, scale {s.scale:.2f}"

    def gui():
        import pyautogui

        return f"screen {pyautogui.size()[0]}x{pyautogui.size()[1]}"

    def api_key():
        # a custom provider is the user's own endpoint: it may not need a key
        if key == "not-needed" and cfg.provider in PRESETS and cfg.provider not in ("ollama", "lmstudio"):
            raise RuntimeError("no API key found; see `opensky init`")
        return "found"

    def voice_check():
        from opensky import voice

        return "available" if voice.available() else 'not installed (pip install "opensky[voice]")'

    check("screen capture", screen)
    check("mouse and keyboard", gui)
    check("API key", api_key)
    check("voice input", voice_check)

    if args.ping:

        def ping():
            from opensky.llm import make_client

            r = make_client(cfg).chat.completions.create(
                model=model, messages=[{"role": "user", "content": "Reply with: pong"}], max_tokens=5
            )
            return (r.choices[0].message.content or "").strip()

        check("model responds", ping)
    return 0 if ok else 1


def _cmd_engine(_args) -> int:
    from opensky.engine import serve

    return serve()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="opensky", description="Tell your computer what to do.")
    parser.add_argument("--version", action="version", version=f"opensky {__version__}")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("engine", help="serve the desktop shell over stdin/stdout (JSON lines)")

    p_run = sub.add_parser("run", help="run one task from the terminal")
    p_run.add_argument("task", nargs="+")
    p_run.add_argument("-y", "--yes", action="store_true", help="approve sensitive actions without asking")
    p_run.add_argument("--no-look", action="store_true", help="don't attach a screenshot to the first message")

    p_init = sub.add_parser("init", help="write a config file")
    p_init.add_argument("--provider", help="a preset from `opensky doctor`/Settings, or any name for a custom provider")
    p_init.add_argument("--model")
    p_init.add_argument("--base-url", help="endpoint for a custom provider, e.g. https://api.example.com/v1")

    p_doc = sub.add_parser("doctor", help="check your setup")
    p_doc.add_argument("--ping", action="store_true", help="also send a tiny request to the model")

    args = parser.parse_args(argv)
    handlers = {"run": _cmd_run, "init": _cmd_init, "doctor": _cmd_doctor, "engine": _cmd_engine}
    if args.command is None:  # the desktop app lives in desktop/ and starts the engine itself
        parser.print_help()
        return 0
    try:
        return handlers[args.command](args)
    except ValueError as e:  # configuration problems
        print(f"opensky: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
