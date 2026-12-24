/// <reference types="vitest/config" />
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig, type ProxyOptions } from 'vite'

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

// The API, and the MCP with the sign-in for it (`PATHS` in the backend's mcp_server.py).
const BACKEND_PATHS = ['/api', '^/(mcp|authorize|token|register|revoke)(\\?|$)', '/.well-known/']

// The backend counts requests by it (`limits.py`). In place of what the visitor sent, so that nobody can make one up.
const tellVisitorsAddress: ProxyOptions['configure'] = (proxy) => {
  proxy.on('proxyReq', (toBackend, request) => {
    toBackend.setHeader('X-Forwarded-For', request.socket.remoteAddress ?? '')
  })
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: webPort,
    strictPort: true,
    // `changeOrigin: false` keeps the browser's Host header: the MCP answers only on CEPI's address.
    proxy: Object.fromEntries(
      BACKEND_PATHS.map((path) => [
        path,
        { target: `http://127.0.0.1:${apiPort}`, changeOrigin: false, configure: tellVisitorsAddress },
      ]),
    ),
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.ts'],
  },
})
