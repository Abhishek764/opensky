/// <reference types="@electron-forge/plugin-vite/forge-vite-env" />

interface Window {
  opensky: import('./shared/ipc').OpenSkyApi;
}

declare module '*.css';
declare module '*.svg' {
  const url: string;
  export default url;
}
