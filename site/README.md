# OpenSky website

The landing page at https://abhishek764.github.io/opensky/, built with Vite, React and TypeScript
and prerendered to static HTML, so it reads without JavaScript.

```bash
npm install
npm run dev      # local server
npm run build    # type-check, build, prerender into dist/
```

`.github/workflows/pages.yml` deploys `dist/` to GitHub Pages on every push to `main` that touches `site/`.

- The app screenshots in `public/captures` show the earlier PySide app, which has been replaced by the
  Electron app in `desktop/`; they are due to be recaptured from it.
- The sky photographs in `public/photos` are from Wikimedia Commons; their credits are in the page footer.
- `src/components/reactbits` holds adapted React Bits components (BlurText, FadeContent).
