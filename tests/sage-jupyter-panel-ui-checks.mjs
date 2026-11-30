// Opt-in live check. Launch DevShell with WebView2 CDP and a prepared Jupyter Python.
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
const browser = await chromium.connectOverCDP(process.env.DEVSHELL_CDP_URL || 'http://127.0.0.1:9477')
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
  await panel.getByLabel('Sage typed parameters').fill('{"left":{"numerator":"1","denominator":"3"},"right":{"numerator":"1","denominator":"6"}}')
  await panel.getByRole('button', { name: 'Run exact calculation' }).click()
  await panel.getByText(/sage\.exact\.v1: succeeded/).waitFor({ timeout: 180000 })
  await panel.getByRole('region', { name: 'Sage typed result' }).getByText('1', { exact: false }).first().waitFor()
  const status = () => page.evaluate(() => new Promise((resolve, reject) => {
    const requestId = crypto.randomUUID()
    const timer = setTimeout(() => reject(new Error('Scientific status timed out')), 10000)
    const receive = event => {
      const message = typeof event.data === 'string' ? JSON.parse(event.data) : event.data
      if (message.type !== 'scientific.runtime.result' || message.requestId !== requestId) return
      clearTimeout(timer); window.chrome.webview.removeEventListener('message', receive); resolve(message.data)
    }
    window.chrome.webview.addEventListener('message', receive)
    window.chrome.webview.postMessage({ type: 'scientific.runtime', action: 'status', profileId: 'desktop-five', requestId })
  }))
  const jobs = await status()
  const exact = jobs.find(item => item.recipeId === 'sage.exact.v1')
  assert.equal(exact?.state, 'succeeded')
  assert.equal(exact.result.result.sum.numerator, '1')
  assert.equal(exact.result.result.sum.denominator, '2')
  await panel.getByLabel('Jupyter Python path').fill(process.env.DEVSHELL_JUPYTER_PYTHON)
  await panel.getByRole('button', { name: 'Run Sage → Jupyter handoff' }).click()
  await panel.getByText(/sage\.notebook-handoff: succeeded/).waitFor({ timeout: 180000 })
  const handoff = (await status()).find(item => item.recipeId === 'sage.notebook-handoff')
  assert.equal(handoff?.state, 'succeeded')
  assert.ok(handoff.result.artifacts.some(item => item.path === 'handoff/executed.ipynb'))
  const verified = JSON.parse(execFileSync(process.env.DEVSHELL_JUPYTER_PYTHON,
    [join(root, 'tools', 'sage_jupyter_handoff.py'), 'verify', '--output-root', join(handoff.outputDirectory, 'handoff')],
    { encoding: 'utf8', timeout: 30000 }))
  assert.equal(verified.verdict, 'verified-typed-handoff')
  await page.getByRole('navigation', { name: 'Scientific runtime sections' }).getByRole('button', { name: 'History' }).click()
  await page.evaluate(() => {
    window.__sageHistoryReceived = false
    window.__sageHistoryListener = event => {
      const message = typeof event.data === 'string' ? JSON.parse(event.data) : event.data
      if (message.type === 'scientific.runtime.result' && message.action === 'history') window.__sageHistoryReceived = true
    }
    window.chrome.webview.addEventListener('message', window.__sageHistoryListener)
  })
  await page.getByRole('button', { name: /^(Load|Refresh) history$/ }).click()
  await page.waitForFunction(() => window.__sageHistoryReceived)
  await page.evaluate(() => window.chrome.webview.removeEventListener('message', window.__sageHistoryListener))
  const row = page.locator('.scientific-history-scroll tbody tr').filter({ hasText: 'sage.notebook-handoff' }).first()
  await row.getByRole('button', { name: 'Result' }).click()
  await page.getByRole('status').filter({ hasText: 'Saved Sage → Jupyter notebook evidence:' }).getByText('current', { exact: true }).waitFor({ timeout: 120000 })
  await page.getByRole('navigation', { name: 'Scientific runtime sections' }).getByRole('button', { name: 'Tests' }).click()
  const result = JSON.parse(readFileSync(join(exact.outputDirectory, 'exact', 'results.json'), 'utf8'))
  assert.equal(result.operation, 'rational.add')
  assert.equal(result.result.sum.numerator, '1')
  await panel.getByLabel('Jupyter Python path').fill(process.env.DEVSHELL_JUPYTER_PYTHON)
  await panel.getByLabel('Sage result path').fill(join(exact.outputDirectory, 'exact', 'results.json'))
  await panel.getByRole('button', { name: 'Run Sage → Jupyter handoff' }).click()
  await panel.getByRole('button', { name: 'Stop', exact: true }).click()
  await panel.getByText(/sage\.notebook-handoff: cancelled/).waitFor({ timeout: 30000 })
  const cancelled = (await status()).find(item => item.recipeId === 'sage.notebook-handoff')
  assert.equal(cancelled.state, 'cancelled')
  assert.equal(cancelled.result.artifacts.length, 0, 'Cancelled notebook must not promote artifacts')
  await panel.getByLabel('Sage typed parameters').fill('{"left":{"numerator":"1","denominator":"0"},"right":{"numerator":"1","denominator":"6"}}')
  await panel.getByRole('button', { name: 'Run exact calculation' }).click()
  await panel.getByText(/sage\.exact\.v1: failed/).waitFor({ timeout: 180000 })
  const rejected = (await status()).find(item => item.recipeId === 'sage.exact.v1')
  assert.equal(rejected.result.diagnostics[0].code, 'zero-denominator')
  console.log('PASS: Sage panel executed typed exact input and managed Jupyter handoff')
} finally {
  await browser.close()
}
