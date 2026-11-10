import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Dev: API FastAPI ở cổng 8000; build xong được FastAPI phục vụ cùng cổng (09_system/web/dist)
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true, ws: true },
    },
  },
  build: {
    chunkSizeWarningLimit: 1500,
  },
})
