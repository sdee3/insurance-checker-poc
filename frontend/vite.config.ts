import fs from 'node:fs'
import https from 'node:https'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

const root = path.dirname(fileURLToPath(import.meta.url))
const statePath = path.resolve(root, '../infra/terraform.tfstate')

function emulatorApiHost(): string {
  if (process.env.EMULATOR_API_HOST) return process.env.EMULATOR_API_HOST
  const state = JSON.parse(fs.readFileSync(statePath, 'utf8')) as {
    outputs?: { api_endpoint?: { value?: string } }
  }
  const endpoint = state.outputs?.api_endpoint?.value
  if (!endpoint) throw new Error('api_endpoint is missing from infra/terraform.tfstate')
  return new URL(endpoint).host
}

function emulatorProxy(): Plugin {
  return {
    name: 'aws-emulator-api-proxy',
    configureServer(server) {
      server.middlewares.use('/api', (req, res) => {
        const headers: Record<string, string> = {}
        for (const [key, value] of Object.entries(req.headers)) {
          if (typeof value === 'string') headers[key] = value
        }
        headers.host = emulatorApiHost()
        const upstream = https.request(
          {
            host: '127.0.0.1',
            port: 9297,
            path: req.url ?? '/',
            method: req.method,
            headers,
            rejectUnauthorized: false,
          },
          (upstreamRes) => {
            res.statusCode = upstreamRes.statusCode ?? 502
            for (const [key, value] of Object.entries(upstreamRes.headers)) {
              if (value !== undefined) res.setHeader(key, value)
            }
            upstreamRes.pipe(res)
          },
        )
        upstream.on('error', (error) => {
          res.statusCode = 502
          res.setHeader('content-type', 'application/json')
          res.end(JSON.stringify({ error: `emulator proxy failed: ${error.message}` }))
        })
        req.pipe(upstream)
      })
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), emulatorProxy()],
  server: {
    // Fixture JSON lives one level above the Vite project root.
    fs: { allow: ['..'] },
  },
})
