import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

// Built files are served by the Python agent (python run.py serve).
// During development, `npm run dev` proxies /api to it.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir: '../agent/static/app', emptyOutDir: true },
  server: { proxy: { '/api': 'http://127.0.0.1:8765' } },
})
