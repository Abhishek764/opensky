export const REPO = 'https://github.com/Abhishek764/opensky'
export const RELEASE = `${REPO}/releases/latest`
export const INSTALLER = `${REPO}/releases/download/v0.1.1/OpenSky-0.1.1-Setup.exe`
export const BASE = import.meta.env.BASE_URL

export const asset = (path: string) => `${BASE}${path}`
