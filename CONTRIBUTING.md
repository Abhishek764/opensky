# Contributing to OpenSky

Thanks for helping. OpenSky is small on purpose, so one person can read the
whole thing in an afternoon. Please keep it that way.

## Ways to help

- **Try it and report what broke.** Include your OS, model, and what you asked.
- **Pick an issue.** Look for [`good first issue`](https://github.com/Abhishek764/opensky/labels/good%20first%20issue)
  and [`help wanted`](https://github.com/Abhishek764/opensky/labels/help%20wanted).
- **Take a roadmap item.** Open an issue first so we can agree on the shape.
- **Improve the docs.** If something confused you, it will confuse others.

## Set up

```bash
git clone https://github.com/<you>/opensky.git
cd opensky
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev,voice]"
pytest
```

Run the app with `opensky`, or one task with `opensky run "..."`.
`opensky doctor --ping` checks your setup.

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) before larger changes.

## Pull requests

1. Fork, branch from `dev`, and open the pull request **against `dev`**, not
   `main`. The maintainer merges `dev` into `main` for releases.
2. Keep the change focused: one fix or feature per PR.
3. Add or update a test at the public edge of the module you changed
   (`Agent.run`, `ToolBox.call`, `needs_review`, …). Tests must not need a
   display, network or API key; see `tests/conftest.py` for the fakes.
4. Run `pytest` and make sure it passes. If you changed `desktop/`, run
   `npm run typecheck`, `npx oxlint` and `npm test` there too.
5. Explain *why* in the PR description, and how you checked it works. For UI
   changes, add a screenshot or short clip.

What happens next: on your first pull request GitHub holds the checks as
"awaiting approval" until the maintainer starts them, so nothing is wrong on
your side. Reply to each review comment, the bot's included, and press
**Resolve conversation** once it is settled: `main` does not accept a pull
request with open conversations.

### Adding a tool

1. Add its schema to `SCHEMAS` in `src/opensky/tools.py`.
2. Handle it in `ToolBox.call`. Return `acted=True` if it changes the screen.
3. If it can do damage, add it to `ACTION_TOOLS` in `safety.py` and cover it in
   `needs_review`.
4. Add a test in `tests/test_tools.py`.
5. Add a row to [docs/SKYDIVE.md](docs/SKYDIVE.md) if it closes a gap.

### Adding a provider preset

Add a line to `PRESETS` in `src/opensky/config.py` and a row to the models
table in the README. The provider must speak the OpenAI Chat Completions API
with tool calls and image input.

## Style

- Plain, readable Python 3.10+. Type hints on public functions.
- Comments explain *why*, not *what*.
- No new dependency without a good reason; say why in the PR.

## Code of Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). Be kind.
