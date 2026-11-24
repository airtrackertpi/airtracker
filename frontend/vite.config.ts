import react from '@vitejs/plugin-react'
import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'

// En Docker sobre Windows los cambios de archivos no generan eventos del
// sistema; se detectan por sondeo.
const usePolling = process.env.VITE_USE_POLLING === 'true'
// El navegador llega al servidor de Vite a través de Nginx (puerto publicado).
const hmrClientPort = process.env.VITE_HMR_CLIENT_PORT
  ? Number(process.env.VITE_HMR_CLIENT_PORT)
  : undefined

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // Alias de importación: @/ apunta a src/ (igual que paths en tsconfig.app.json).
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    watch: usePolling ? { usePolling: true, interval: 300 } : undefined,
    hmr: hmrClientPort ? { clientPort: hmrClientPort } : undefined,
  },
})
