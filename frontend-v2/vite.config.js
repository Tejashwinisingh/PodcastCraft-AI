import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: {
      '/api/backend': {
        target: 'http://172.17.0.1:8001',
        changeOrigin: true,
        rewrite: path => path.replace(/^\/api\/backend/, ''),
      },
      '/api/n8n': {
        target: 'http://127.0.0.1:5678',
        changeOrigin: true,
        rewrite: path => path.replace(/^\/api\/n8n/, ''),
      },
    },
  },
})
