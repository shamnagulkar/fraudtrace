/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // CLAUDE.md: the frontend runs on port 5173; fail instead of silently picking another port.
  server: { port: 5173, strictPort: true },
  test: { include: ['src/**/*.test.{ts,tsx}'] },
})
