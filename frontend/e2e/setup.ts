import { randomBytes } from 'node:crypto'
import { existsSync } from 'node:fs'
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { once } from 'node:events'

export default async function setup() {
  const localPython =
    process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python'
  process.env.SMOKE_PASSWORD = randomBytes(20).toString('hex')
  const server = spawn(
    existsSync(localPython) ? localPython : 'python',
    ['../tests/smoke_server.py'],
    {
      stdio: ['pipe', 'pipe', 'inherit'],
      windowsHide: true,
    },
  )
  const lines = createInterface({ input: server.stdout })
  const timeout = setTimeout(() => server.kill(), 240000)
  try {
    for await (const line of lines) {
      if (!line.startsWith('SMOKE_URL=')) continue
      process.env.SMOKE_URL = line.split('=')[1]
      break
    }
    if (!process.env.SMOKE_URL) throw new Error('Isolated server exited during setup')
    const response = await fetch(process.env.SMOKE_URL + '/api/health')
    if (!response.ok) throw new Error('Health check failed')
  } catch (error) {
    server.kill()
    throw error
  } finally {
    clearTimeout(timeout)
  }
  return async () => {
    if (server.exitCode !== null) return
    const exited = once(server, 'exit')
    server.stdin.end()
    const limit = setTimeout(() => server.kill(), 10000)
    try {
      await exited
    } finally {
      clearTimeout(limit)
    }
  }
}
