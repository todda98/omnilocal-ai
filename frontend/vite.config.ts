import { readFileSync } from 'node:fs'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const packageJson = JSON.parse(
  readFileSync(new URL('./package.json', import.meta.url), 'utf8'),
) as { version: string }

// https://vite.dev/config/
export default defineConfig({
  base: './',
  // Timestamp di build incorporato nel bundle: il client nativo lo confronta
  // con /api/version (apk_mtime del server) per rilevare aggiornamenti APK.
  // La versione mostrata in UI deriva da package.json, non da un valore fisso.
  define: {
    __APP_BUILD_TS__: JSON.stringify(Date.now()),
    __APP_VERSION__: JSON.stringify(packageJson.version),
  },
  plugins: [
    react(),
    tailwindcss(),
  ],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      }
    }
  }
})
