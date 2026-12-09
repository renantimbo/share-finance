import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Em dev o Vite repassa /api para o backend (porta 8001), igual o Nginx faz
// em produção. Assim front e API ficam na mesma origem e o cookie de sessão funciona.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { '/api': { target: 'http://127.0.0.1:8001', changeOrigin: false } },
  },
})
