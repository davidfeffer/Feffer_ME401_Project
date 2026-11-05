import { spawn, type ChildProcess } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

const API_PORT = Number(process.env.CHP_PORT ?? 8401)
const apiProxy = { '/api': `http://127.0.0.1:${API_PORT}` }

/** Starts the Python calculation server alongside `vite` and `vite preview`. */
function pythonApi(): Plugin {
  let child: ChildProcess | undefined
  const start = () => {
    if (child || process.env.CHP_EXTERNAL_API) return
    child = spawn(process.env.PYTHON ?? 'python3', ['-m', 'chp.server'], {
      cwd: fileURLToPath(new URL('./python', import.meta.url)),
      env: { ...process.env, CHP_PORT: String(API_PORT) },
      stdio: 'inherit',
    })
    child.on('exit', () => {
      child = undefined
    })
    const stop = () => child?.kill()
    process.once('exit', stop)
    process.once('SIGINT', () => {
      stop()
      process.exit(130)
    })
    process.once('SIGTERM', () => {
      stop()
      process.exit(143)
    })
  }
  return {
    name: 'python-api',
    configureServer(server) {
      start()
      server.httpServer?.once('close', () => child?.kill())
    },
    configurePreviewServer(server) {
      start()
      server.httpServer?.once('close', () => child?.kill())
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), pythonApi()],
  server: { proxy: apiProxy },
  preview: { proxy: apiProxy },
})
