import { contextBridge, ipcRenderer, type IpcRendererEvent } from 'electron';
import { CHANNELS, type EngineEvent, type OpenSkyApi } from './shared/ipc';

const api: OpenSkyApi = {
  request: (type, payload = {}) => ipcRenderer.invoke(CHANNELS.request, type, payload),
  command: (type, payload = {}) => ipcRenderer.send(CHANNELS.command, type, payload),
  layout: (mode, height) => ipcRenderer.send(CHANNELS.layout, mode, height),
  ui: (action) => ipcRenderer.send(CHANNELS.ui, action),
  onEvent: (callback) => {
    const listener = (_: IpcRendererEvent, event: EngineEvent) => callback(event);
    ipcRenderer.on(CHANNELS.event, listener);
    return () => ipcRenderer.removeListener(CHANNELS.event, listener);
  },
};

contextBridge.exposeInMainWorld('opensky', api);
