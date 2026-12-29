import { CHANNELS, UI_ACTIONS, includes } from './shared/ipc.ts';
import type { IpcMain, IpcMainEvent } from 'electron';

export interface BarUiHandlers {
  trusted(event: IpcMainEvent): boolean;
  show(): void;
  hide(): void;
  hold(): void;
  release(): void;
  openSettings(): void;
  closeSettings(): void;
}

/** Register the bar's trusted renderer actions at the main-process IPC boundary. */
export function registerBarUiActions(ipcMain: Pick<IpcMain, 'on'>, handlers: BarUiHandlers): void {
  ipcMain.on(CHANNELS.ui, (event, action: unknown) => {
    if (!handlers.trusted(event) || !includes(UI_ACTIONS, action)) return;
    switch (action) {
      case 'bar:show':
        handlers.show();
        break;
      case 'bar:hide':
        handlers.hide();
        break;
      case 'bar:hold':
        handlers.hold();
        break;
      case 'bar:release':
        handlers.release();
        break;
      case 'settings:open':
        handlers.openSettings();
        break;
      case 'settings:close':
        handlers.closeSettings();
        break;
    }
  });
}
