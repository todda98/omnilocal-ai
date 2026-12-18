import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// Clone di "Spese — Expense Tracker" servito da OmniLocal come app interna.
// base = /apps/expense-tracker/ così gli asset non entrano in conflitto con
// quelli del frontend principale; la build finisce in dist/.
export default defineConfig({
  base: '/apps/expense-tracker/',
  plugins: [react(), tailwindcss()],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
})
