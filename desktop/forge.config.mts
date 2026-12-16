import type { ForgeConfig } from '@electron-forge/shared-types';
import { MakerSquirrel } from '@electron-forge/maker-squirrel';
import { MakerZIP } from '@electron-forge/maker-zip';
import { VitePlugin } from '@electron-forge/plugin-vite';
import { FusesPlugin } from '@electron-forge/plugin-fuses';
import { FuseV1Options, FuseVersion } from '@electron/fuses';
import { existsSync } from 'node:fs';

// The Python engine, built by packaging/build_engine.ps1, ships beside the app.
const engine = '../dist/opensky-engine';

const config: ForgeConfig = {
  packagerConfig: {
    asar: true,
    name: 'OpenSky',
    executableName: 'opensky',
    icon: './assets/icon',
    extendInfo: { NSMicrophoneUsageDescription: 'OpenSky listens for spoken commands when the microphone is enabled.' },
    // Packaging changes Electron's fuses and Info.plist, so local macOS builds need a new signature.
    osxSign: {
      identity: '-',
      identityValidation: false,
      preAutoEntitlements: false,
      continueOnError: false,
      optionsForFile: () => ({ hardenedRuntime: false }),
    },
    appCopyright: 'OpenSky contributors, MIT licence',
    extraResource: ['./assets', ...(existsSync(engine) ? [engine] : [])],
  },
  rebuildConfig: {},
  makers: [
    new MakerSquirrel({
      name: 'OpenSky',
      setupExe: 'OpenSkySetup.exe',
      setupIcon: './assets/icon.ico',
      iconUrl: 'https://raw.githubusercontent.com/Abhishek764/opensky/main/packaging/opensky.ico',
    }),
    new MakerZIP({}, ['win32']),
  ],
  plugins: [
    new VitePlugin({
      build: [
        { entry: 'src/main.ts', config: 'vite.main.config.mts', target: 'main' },
        { entry: 'src/preload.ts', config: 'vite.preload.config.mts', target: 'preload' },
      ],
      renderer: [{ name: 'main_window', config: 'vite.renderer.config.mts' }],
    }),
    new FusesPlugin({
      version: FuseVersion.V1,
      [FuseV1Options.RunAsNode]: false,
      [FuseV1Options.EnableCookieEncryption]: true,
      [FuseV1Options.EnableNodeOptionsEnvironmentVariable]: false,
      [FuseV1Options.EnableNodeCliInspectArguments]: false,
      [FuseV1Options.EnableEmbeddedAsarIntegrityValidation]: true,
      [FuseV1Options.OnlyLoadAppFromAsar]: true,
    }),
  ],
};

export default config;
