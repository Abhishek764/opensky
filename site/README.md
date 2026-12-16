# OpenSky website

The landing page at https://abhishek764.github.io/opensky/, built with Vite, React and TypeScript
and prerendered to static HTML, so it reads without JavaScript.

```bash
npm install
npm run dev      # local server
npm run build    # type-check, build, prerender into dist/
```

`.github/workflows/pages.yml` deploys `dist/` to GitHub Pages on every push to `main` that touches `site/`.

- The app screenshots in `public/captures` come from the Electron app: `npm run capture` in `desktop/`
  renders the real bar and settings pages with scripted engine events and rewrites the images and
  `captures.json`, which records their sizes and where the settings fields sit.
- The sky photographs in `public/photos` are from Wikimedia Commons; their credits are in the page footer.
- `src/components/reactbits` holds adapted React Bits components (BlurText, FadeContent).
