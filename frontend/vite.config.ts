import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  base: './',
  // Timestamp di build incorporato nel bundle: il client nativo lo confronta
  // con /api/version (apk_mtime del server) per rilevare aggiornamenti APK.
  define: {
    __APP_BUILD_TS__: JSON.stringify(Date.now()),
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
