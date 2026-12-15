# OpenSky website

The landing page at https://abhishek764.github.io/opensky/, built with Vite, React and TypeScript
and prerendered to static HTML, so it reads without JavaScript.

```bash
npm install
npm run dev      # local server
npm run build    # type-check, build, prerender into dist/
```

`.github/workflows/pages.yml` deploys `dist/` to GitHub Pages on every push to `main` that touches `site/`.

- The app screenshots in `public/captures` are real OpenSky widgets, made by `scripts/capture_ui.py`
  (`python scripts/capture_ui.py site/public/captures` from the repo root).
- The sky photographs in `public/photos` are from Wikimedia Commons; their credits are in the page footer.
- `src/components/reactbits` holds adapted React Bits components (BlurText, FadeContent).
