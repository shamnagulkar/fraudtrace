/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // CLAUDE.md: the frontend runs on port 5173; fail instead of silently picking another port.
    port: 5173,
    strictPort: true,
    // The browser only talks to Vite; /api is forwarded to Spring Boot (no CORS, one origin).
    proxy: { '/api': 'http://127.0.0.1:8080' },
  },
  test: {
    include: ['src/**/*.test.{ts,tsx}'],
    environment: 'jsdom',
    setupFiles: ['src/test/setup.ts'],
  },
})
