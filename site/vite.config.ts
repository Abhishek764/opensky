import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Served from https://abhishek764.github.io/opensky/
export default defineConfig({
  base: '/opensky/',
  plugins: [react()],
})
