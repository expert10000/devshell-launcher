// Opt-in desktop acceptance. The prepare phase terminates only DEVSHELL_APP_PID.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createRequire } from 'node:module'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'

const require = createRequire(import.meta.url)
const root = join(import.meta.dirname, '..')
const local = join(root, 'DevShell', 'ui', 'dev-ui-react', 'node_modules', 'playwright-core')
const { chromium } = require(existsSync(local) ? local : join(homedir(), '.cache', 'codex-runtimes', 'codex-primary-runtime', 'dependencies', 'node', 'node_modules', 'playwright'))
const phase = process.argv[2]
assert.ok(['prepare', 'verify'].includes(phase), 'Expected prepare or verify')
const stateFile = process.env.DEVSHELL_RESTART_CHECK_STATE
const python = process.env.DEVSHELL_JUPYTER_PYTHON
assert.ok(stateFile && python && existsSync(python), 'Restart state path and Jupyter Python are required')

const browser = await chromium.connectOverCDP(process.env.DEVSHELL_CDP_URL)
try {
  const page = browser.contexts().flatMap(context => context.pages()).find(item => item.url().includes('app.local'))
  assert.ok(page, 'DevShell app page is required')
  page.setDefaultTimeout(30000)
  const bridge = (action, fields = {}) => page.evaluate(({ action, fields }) => new Promise((resolve, reject) => {
    const requestId = crypto.randomUUID()
    const timer = setTimeout(() => {
      window.chrome.webview.removeEventListener('message', receive)
      reject(new Error(`Scientific ${action} timed out`))
    }, 30000)
    const receive = event => {
      const message = typeof event.data === 'string' ? JSON.parse(event.data) : event.data
      if (message.type !== 'scientific.runtime.result' || message.requestId !== requestId) return
      clearTimeout(timer)
      window.chrome.webview.removeEventListener('message', receive)
      if (message.error) reject(new Error(message.error))
      else resolve(message.data)
    }
    window.chrome.webview.addEventListener('message', receive)
    window.chrome.webview.postMessage({ type: 'scientific.runtime', action, profileId: 'desktop-five', runtimeId: 'sage-wsl', requestId, ...fields })
  }), { action, fields })
  const profile = page.locator('#workspace-profile-select')
  if (await profile.inputValue() !== 'desktop-five') await profile.selectOption('desktop-five')
  await page.getByText('RUNTIMES / Scientific', { exact: true }).click()
  await page.getByLabel('Scientific execution environment').selectOption('wsl')
  await page.locator('.scientific-runtime-item').filter({ hasText: 'SageMath' }).click()
  await page.getByRole('navigation', { name: 'Scientific runtime sections' }).getByRole('button', { name: 'Tests' }).click()
  const panel = page.getByRole('region', { name: 'SageMath WSL checks' })

  if (phase === 'prepare') {
    await panel.getByLabel('Sage typed parameters').fill('{"left":{"numerator":"1","denominator":"3"},"right":{"numerator":"1","denominator":"6"}}')
    await panel.getByRole('button', { name: 'Run exact calculation' }).click()
    await panel.getByText(/sage\.exact\.v1: succeeded/).waitFor({ timeout: 180000 })
    const exact = (await bridge('status')).find(item => item.recipeId === 'sage.exact.v1')
    assert.equal(exact?.state, 'succeeded')
    const sageResultPath = join(exact.outputDirectory, 'exact', 'results.json')
    assert.equal(JSON.parse(readFileSync(sageResultPath, 'utf8')).result.sum.numerator, '1')
    const pending = await bridge('sage-recipe', { recipeId: 'sage.notebook-handoff', parameters: { jupyterPython: python, sageResultPath } })
    assert.equal(pending.recipeId, 'sage.notebook-handoff')
    assert.equal(pending.state, 'running')
    const runId = pending.jobId || pending.id
    assert.match(runId, /^[0-9a-f]{32}$/)
    assert.ok(existsSync(join(pending.outputDirectory, 'notebook-pending.json')))
    writeFileSync(stateFile, JSON.stringify({ runId, outputDirectory: pending.outputDirectory, sageResultPath }), 'utf8')
    process.kill(Number(process.env.DEVSHELL_APP_PID), 'SIGKILL')
    console.log(`Prepared interrupted notebook run ${runId}`)
  } else {
    const state = JSON.parse(readFileSync(stateFile, 'utf8'))
    const entries = await bridge('history')
    const recovered = entries.find(item => item.jobId === state.runId)
    assert.equal(recovered?.state, 'cancelled')
    assert.equal(recovered.artifactCount, 0)
    const result = await bridge('history-result', { jobId: state.runId })
    assert.equal(result.stage, 'restart-recovery')
    assert.equal(result.recovery.kind, 'desktop-restart')
    assert.equal(result.diagnostics[0].code, 'desktop-interrupted')
    assert.deepEqual(result.artifacts, [])
    assert.equal(JSON.parse(readFileSync(join(state.outputDirectory, 'results.json'), 'utf8')).state, 'cancelled')
    await panel.getByLabel('Jupyter Python path').fill(python)
    await panel.getByLabel('Sage result path').fill(state.sageResultPath)
    await panel.getByRole('button', { name: 'Run Sage → Jupyter handoff' }).click()
    await panel.getByText(/sage\.notebook-handoff: succeeded/).waitFor({ timeout: 180000 })
    const successful = (await bridge('status')).find(item => item.recipeId === 'sage.notebook-handoff')
    assert.equal(successful?.state, 'succeeded')
    const verified = JSON.parse(execFileSync(python,
      [join(root, 'tools', 'sage_jupyter_handoff.py'), 'verify', '--output-root', join(successful.outputDirectory, 'handoff')],
      { encoding: 'utf8', timeout: 30000 }))
    assert.equal(verified.verdict, 'verified-typed-handoff')
    assert.equal((await bridge('history')).find(item => item.jobId === state.runId)?.state, 'cancelled')
    console.log('PASS: interrupted Sage notebook recovered in History; fresh handoff verified')
  }
} finally {
  await browser.close().catch(() => {})
}
