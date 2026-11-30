// Opt-in live DevShell check of the bounded matrix Sage → Jupyter path.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createRequire } from 'node:module'
import { existsSync, readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'

const require = createRequire(import.meta.url)
const root = join(import.meta.dirname, '..')
const local = join(root, 'DevShell', 'ui', 'dev-ui-react', 'node_modules', 'playwright-core')
const { chromium } = require(existsSync(local) ? local : join(homedir(), '.cache', 'codex-runtimes', 'codex-primary-runtime', 'dependencies', 'node', 'node_modules', 'playwright'))
const python = process.env.DEVSHELL_JUPYTER_PYTHON
assert.ok(python && existsSync(python), 'A prepared Jupyter Python is required')
const browser = await chromium.connectOverCDP(process.env.DEVSHELL_CDP_URL)
try {
  const page = browser.contexts().flatMap(context => context.pages()).find(item => item.url().includes('app.local'))
  assert.ok(page, 'DevShell app page is required')
  page.setDefaultTimeout(30000)
  const profile = page.locator('#workspace-profile-select')
  if (await profile.inputValue() !== 'desktop-five') await profile.selectOption('desktop-five')
  await page.getByText('RUNTIMES / Scientific', { exact: true }).click()
  await page.getByLabel('Scientific execution environment').selectOption('wsl')
  await page.locator('.scientific-runtime-item').filter({ hasText: 'SageMath' }).click()
  await page.getByRole('navigation', { name: 'Scientific runtime sections' }).getByRole('button', { name: 'Tests' }).click()
  const panel = page.getByRole('region', { name: 'SageMath WSL checks' })
  const bridge = (action, fields = {}) => page.evaluate(({ action, fields }) => new Promise((resolve, reject) => {
    const requestId = crypto.randomUUID()
    const timer = setTimeout(() => reject(new Error(`${action} timed out`)), 30000)
    const receive = event => {
      const message = typeof event.data === 'string' ? JSON.parse(event.data) : event.data
      if (message.type !== 'scientific.runtime.result' || message.requestId !== requestId) return
      clearTimeout(timer)
      window.chrome.webview.removeEventListener('message', receive)
      if (message.error) reject(new Error(message.error))
      else resolve(message.data)
    }
    window.chrome.webview.addEventListener('message', receive)
    window.chrome.webview.postMessage({ type: 'scientific.runtime', profileId: 'desktop-five', runtimeId: 'sage-wsl', requestId, action, ...fields })
  }), { action, fields })

  await panel.getByLabel('Operation').selectOption('matrix.solve')
  await panel.getByRole('button', { name: 'Run exact calculation' }).click()
  await panel.getByText(/sage\.exact\.v1: succeeded/).waitFor({ timeout: 180000 })
  const exact = (await bridge('status')).find(item => item.recipeId === 'sage.exact.v1')
  assert.equal(exact?.state, 'succeeded')
  assert.equal(exact.result.operation, 'matrix.solve')
  assert.deepEqual(exact.result.result.solution.map(item => item.numerator), ['2', '1'])
  const sageResultPath = join(exact.outputDirectory, 'exact', 'results.json')
  await panel.getByLabel('Jupyter Python path').fill(python)
  await panel.getByLabel('Sage result path').fill(sageResultPath)
  await panel.getByRole('button', { name: 'Run Sage → Jupyter handoff' }).click()
  await panel.getByText(/sage\.notebook-handoff: succeeded/).waitFor({ timeout: 180000 })
  const handoff = (await bridge('status')).find(item => item.recipeId === 'sage.notebook-handoff')
  assert.equal(handoff?.state, 'succeeded')
  const output = join(handoff.outputDirectory, 'handoff')
  const record = JSON.parse(readFileSync(join(output, 'results.json'), 'utf8'))
  assert.equal(record.schemaVersion, 3)
  assert.equal(record.operation, 'matrix.solve')
  assert.equal(record.result.size, 2)
  assert.deepEqual(record.result.solution.map(item => item.numerator), ['2', '1'])
  const verified = JSON.parse(execFileSync(python,
    [join(root, 'tools', 'sage_jupyter_handoff.py'), 'verify', '--output-root', output],
    { encoding: 'utf8', timeout: 30000 }))
  assert.equal(verified.verdict, 'verified-typed-handoff')
  const archive = join(handoff.outputDirectory, 'handoff.zip')
  const bundled = JSON.parse(execFileSync(python,
    [join(root, 'tools', 'sage_jupyter_handoff.py'), 'bundle', '--output-root', output, '--archive', archive],
    { encoding: 'utf8', timeout: 30000 }))
  const reopened = JSON.parse(execFileSync(python,
    [join(root, 'tools', 'sage_jupyter_handoff.py'), 'verify-bundle', '--archive', archive],
    { encoding: 'utf8', timeout: 30000 }))
  assert.equal(reopened.archiveSha256, bundled.archiveSha256)
  assert.equal(reopened.verdict, 'verified-typed-handoff')
  const history = await bridge('history')
  assert.equal(history.find(item => item.jobId === handoff.jobId)?.state, 'succeeded')
  const saved = await bridge('history-result', { jobId: handoff.jobId })
  assert.equal(saved.notebookEvidence.state, 'current')

  // A second live fixture exercises rational entries and a larger matrix.
  await panel.getByLabel('Sage typed parameters').fill(JSON.stringify({
    matrix: [
      [{ numerator: '1', denominator: '2' }, { numerator: '1', denominator: '1' }, { numerator: '0', denominator: '1' }],
      [{ numerator: '0', denominator: '1' }, { numerator: '2', denominator: '3' }, { numerator: '1', denominator: '1' }],
      [{ numerator: '0', denominator: '1' }, { numerator: '0', denominator: '1' }, { numerator: '3', denominator: '4' }]
    ], rhs: [
      { numerator: '4', denominator: '1' }, { numerator: '6', denominator: '1' }, { numerator: '3', denominator: '1' }
    ]
  }))
  await panel.getByRole('button', { name: 'Run exact calculation' }).click()
  await panel.getByText(/sage\.exact\.v1: succeeded/).waitFor({ timeout: 180000 })
  const larger = (await bridge('status')).find(item => item.recipeId === 'sage.exact.v1')
  assert.deepEqual(larger.result.result.solution.map(item => item.numerator), ['2', '3', '4'])
  await panel.getByLabel('Sage result path').fill(join(larger.outputDirectory, 'exact', 'results.json'))
  await panel.getByRole('button', { name: 'Run Sage → Jupyter handoff' }).click()
  await panel.getByText(/sage\.notebook-handoff: succeeded/).waitFor({ timeout: 180000 })
  const largerHandoff = (await bridge('status')).find(item => item.recipeId === 'sage.notebook-handoff')
  const largerOutput = join(largerHandoff.outputDirectory, 'handoff')
  assert.equal(JSON.parse(execFileSync(python,
    [join(root, 'tools', 'sage_jupyter_handoff.py'), 'verify', '--output-root', largerOutput],
    { encoding: 'utf8', timeout: 30000 })).verdict, 'verified-typed-handoff')

  await panel.getByLabel('Sage typed parameters').fill(JSON.stringify({
    matrix: [[{ numerator: '1', denominator: '1' }, { numerator: '1', denominator: '1' }],
      [{ numerator: '2', denominator: '1' }, { numerator: '2', denominator: '1' }]],
    rhs: [{ numerator: '1', denominator: '1' }, { numerator: '2', denominator: '1' }]
  }))
  await panel.getByRole('button', { name: 'Run exact calculation' }).click()
  await panel.getByText(/sage\.exact\.v1: failed/).waitFor({ timeout: 180000 })
  const rejected = (await bridge('status')).find(item => item.recipeId === 'sage.exact.v1')
  assert.equal(rejected.result.diagnostics[0].code, 'singular-matrix')
  assert.deepEqual(rejected.result.artifacts, [])
  console.log(`PASS: two unique Sage matrix solutions, archive, History, and singular rejection (${handoff.jobId})`)
} finally {
  await browser.close()
}
