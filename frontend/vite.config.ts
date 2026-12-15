import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    cors: false,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8765',
        // Preserve the browser's Host so the backend can verify its Origin.
        changeOrigin: false,
      },
    },
  },
})
