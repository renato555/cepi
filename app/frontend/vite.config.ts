/// <reference types="vitest/config" />
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Ports come from the worktree's environment file, written by .claude/skills/dev-start/cepi_env.py.
// Real environment variables win, so the script (or you) can override them.
function devEnv(): Record<string, string> {
  const file = fileURLToPath(new URL('../../.dev/env', import.meta.url))
  if (!existsSync(file)) return {}
  return Object.fromEntries(
    readFileSync(file, 'utf8')
      .split('\n')
      .filter((line) => line.includes('=') && !line.startsWith('#'))
      .map((line) => [line.slice(0, line.indexOf('=')), line.slice(line.indexOf('=') + 1)]),
  )
}

const env = { ...devEnv(), ...process.env }
const webPort = Number(env.CEPI_WEB_PORT ?? 5200)
const apiPort = Number(env.CEPI_API_PORT ?? 8100)

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: webPort,
    strictPort: true,
    proxy: { '/api': `http://127.0.0.1:${apiPort}` },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.ts'],
  },
})
