// Opt-in live DevShell journey. Run against a clean committed checkout and pulled MATH3D.
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { scientificDesktopPage } from './scientific-desktop-page.mjs'

const require = createRequire(import.meta.url)
const root = process.env.DEVSHELL_TYPED_WORKTREE_ROOT || join(import.meta.dirname, '..')
const { chromium } = require(join(root, 'DevShell', 'ui', 'dev-ui-react', 'node_modules', 'playwright-core'))
const dataRoot = join(root, '.scientific')
const runs = join(dataRoot, 'runs')
assert.ok(process.env.DEVSHELL_CDP_URL, 'Set DEVSHELL_CDP_URL to the owned DevShell CDP endpoint.')
mkdirSync(runs, { recursive: true })

async function completed(before, recipeId, expected = 'succeeded', timeoutMs = 600_000) {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    for (const name of readdirSync(runs)) {
      if (before.has(name) || !/^[0-9a-f]{32}$/.test(name)) continue
      const folder = join(runs, name)
      const path = join(folder, 'results.json')
      if (!existsSync(path) || !existsSync(join(folder, 'fingerprint.json'))) continue
      let result
      try { result = JSON.parse(readFileSync(path, 'utf8')) } catch { continue }
      if (result.recipeId !== recipeId) continue
      assert.equal(result.state, expected, `${recipeId}: ${result.state} / ${JSON.stringify(result.diagnostics)}`)
      return { name, result, folder }
    }
    await delay(500)
  }
  throw new Error(`Managed ${recipeId} did not save a completed History record.`)
}

const browser = await chromium.connectOverCDP(process.env.DEVSHELL_CDP_URL)
try {
  const page = await scientificDesktopPage(browser)
  page.setDefaultTimeout(120_000)
  await page.getByText('RUNTIMES / Scientific', { exact: true }).click()
  const main = page.getByRole('main', { name: 'Scientific Runtimes' })
  await main.getByLabel('Scientific execution environment').selectOption('windows-native')
  await main.locator('.scientific-runtime-item').filter({ hasText: 'CGAL' }).first().click()
  const nav = main.getByRole('navigation', { name: 'Scientific runtime sections' })
  await nav.getByRole('button', { name: 'Boolean', exact: true }).click()
  const panel = main.getByRole('region', { name: 'Boolean mesh operation' })
  await panel.getByRole('button', { name: 'Refresh inputs and readiness' }).click()
  await delay(1000)
  if (await panel.getByRole('button', { name: 'Open preparation' }).isVisible()) {
    await panel.getByRole('button', { name: 'Open preparation' }).click()
    const preparation = main.getByRole('region', { name: 'MATH3D native worker integration' })
    const beforePreparation = new Set(readdirSync(runs))
    await preparation.getByRole('button', { name: 'Prepare & Run' }).click()
    const prepared = await completed(beforePreparation, 'integration.math3d.native-boolean', 'succeeded', 900_000)
    assert.equal(prepared.result.comparison.verdict, 'pass')
    await nav.getByRole('button', { name: 'Boolean', exact: true }).click()
    await panel.getByRole('button', { name: 'Refresh inputs and readiness' }).click()
  }
  const primitiveRuns = []
  for (const [shape, size] of [['cube', '2'], ['tetrahedron', '1.5']]) {
    await panel.getByLabel('Primitive shape').selectOption(shape)
    await panel.getByLabel('Primitive size in mm').fill(size)
    const beforePrimitive = new Set(readdirSync(runs))
    await panel.getByRole('button', { name: 'Create and validate primitive' }).click()
    const imported = await completed(beforePrimitive, 'datasets.import')
    const entry = imported.result.imports[0]
    assert.equal(entry.state, 'passed')
    assert.ok(entry.id && /^[0-9a-f]{64}$/.test(entry.sha256))
    primitiveRuns.push(entry)
  }
  const entries = primitiveRuns
  assert.notEqual(entries[0].sha256, entries[1].sha256)
  await nav.getByRole('button', { name: 'Workbench', exact: true }).click()
  const object = main.getByLabel('Mesh input')
  await object.getByLabel('Workbench object').selectOption(entries[0].id)
  const workbenchJourneyStart = main.getByRole('region', { name: 'Workbench typed journey' })
  await workbenchJourneyStart.getByLabel('Workbench Boolean mesh B').selectOption(entries[1].id)
  await workbenchJourneyStart.getByRole('button', { name: 'Open CGAL Boolean' }).click()
  assert.equal(await panel.getByLabel('Boolean mesh A').inputValue(), entries[0].id)
  assert.equal(await panel.getByLabel('Boolean mesh B').inputValue(), entries[1].id)
  await panel.getByLabel('Boolean mesh A').selectOption(entries[0].id)
  await panel.getByLabel('Boolean mesh B').selectOption(entries[1].id)
  await panel.getByLabel('Boolean operation').selectOption('union')
  await panel.locator('details').filter({ hasText: 'Mesh B placement' }).locator('summary').click()
  await panel.getByLabel('Offset X').fill('0.75')
  const beforeBoolean = new Set(readdirSync(runs))
  await panel.getByRole('button', { name: 'Run Boolean' }).click()
  const boolean = await completed(beforeBoolean, 'cgal.boolean')
  assert.equal(boolean.result.boolean.empty, false)
  assert.notEqual(boolean.result.inputArtifacts[0].sha256, boolean.result.inputArtifacts[1].sha256)
  await panel.getByRole('button', { name: 'Continue through Gmsh, VTK, SciPy and MATH3D' }).waitFor()
  const beforeJourney = new Set(readdirSync(runs))
  await panel.getByRole('button', { name: 'Continue through Gmsh, VTK, SciPy and MATH3D' }).click()
  const journey = await completed(beforeJourney, 'scientific.typed-journey')
  assert.equal(journey.result.sourceRunId, boolean.result.runId)
  assert.equal(journey.result.typedJourney.verification.verdict, 'verified-typed-product-relations')
  assert.equal(journey.result.typedJourney.coldReopen.newProcess, true)
  assert.equal(journey.result.typedJourney.scipy.measurement.unit, 'mm2')
  assert.equal(journey.result.typedJourney.gmsh.dimension, 3)
  assert.ok(journey.result.artifacts.some(item => item.path === 'vtk/preview.png'))
  await nav.getByRole('button', { name: 'Workbench', exact: true }).click()
  const workbenchJourney = main.getByRole('region', { name: 'Workbench typed journey' })
  await workbenchJourney.getByText(journey.result.runId).waitFor()
  for (const stage of ['Gmsh', 'VTK', 'SciPy', 'MATH3D']) {
    await workbenchJourney.getByRole('region', { name: `${stage} journey stage` }).getByText(`${stage} · verified`).waitFor()
  }
  await workbenchJourney.getByText('gmsh/volume.msh').waitFor()
  await workbenchJourney.getByText('scipy/measurement.json').waitFor()
  await workbenchJourney.getByText('product/read.m3dm').waitFor()
  await workbenchJourney.getByRole('region', { name: 'VTK journey stage' }).getByRole('button', { name: 'Preview image' }).click()
  await workbenchJourney.getByRole('region', { name: 'Journey artifact preview' }).getByRole('img').waitFor()
  const stages = workbenchJourney.getByLabel('Typed stage workspace')
  const nextOperation = stages.getByLabel('Typed next operation')
  const stageParent = stages.getByLabel('Typed stage parent')
  await nextOperation.selectOption('gmsh')
  await stageParent.locator(`option[value="${boolean.result.runId}"]`).waitFor({ state: 'attached' })
  await stageParent.selectOption(boolean.result.runId)
  const beforeGmshStage = new Set(readdirSync(runs))
  await stages.getByLabel('Gmsh target size').selectOption('0.75')
  await stages.getByRole('button', { name: 'Run Gmsh stage' }).click()
  const gmshStage = await completed(beforeGmshStage, 'scientific.typed-stage')
  assert.equal(gmshStage.result.typedStage.stage, 'gmsh')
  assert.equal(gmshStage.result.typedStage.gmsh.dimension, 3)
  assert.equal(gmshStage.result.typedStage.meshSizeMm, 0.75)
  assert.ok(gmshStage.result.artifacts.some(item => item.path === 'gmsh/volume.msh'))
  assert.ok(gmshStage.result.artifacts.some(item => item.path === 'boundary/boundary.obj'))
  await nextOperation.selectOption('vtk')
  await stageParent.locator(`option[value="${gmshStage.result.runId}"]`).waitFor({ state: 'attached' })
  await stageParent.selectOption(gmshStage.result.runId)
  const boundary = join(gmshStage.folder, 'boundary', 'boundary.obj')
  const originalBoundary = readFileSync(boundary)
  try {
    writeFileSync(boundary, Buffer.concat([originalBoundary, Buffer.from('\n# changed\n')]))
    await stages.getByRole('button', { name: 'Run VTK stage' }).click()
    await stages.getByRole('alert').filter({ hasText: /artifact changed|hash/i }).waitFor()
  } finally { writeFileSync(boundary, originalBoundary) }
  const beforeVtkStage = new Set(readdirSync(runs))
  await stages.getByLabel('VTK preview style').selectOption('wireframe')
  await stages.getByRole('button', { name: 'Run VTK stage' }).click()
  const vtkStage = await completed(beforeVtkStage, 'scientific.typed-stage')
  assert.equal(vtkStage.result.typedStage.stage, 'vtk')
  assert.equal(vtkStage.result.typedStage.parentRunId, gmshStage.result.runId)
  assert.equal(vtkStage.result.typedStage.previewStyle, 'wireframe')
  assert.ok(vtkStage.result.typedStage.vtk.surfaceArea > 0)
  assert.ok(Math.abs(vtkStage.result.typedStage.vtk.enclosedVolume - gmshStage.result.typedStage.gmsh.tetrahedralVolume)
    <= gmshStage.result.typedStage.gmsh.tetrahedralVolume * 0.02)
  assert.ok(vtkStage.result.artifacts.some(item => item.path === 'vtk/analysis.vtp'))
  assert.ok(vtkStage.result.artifacts.some(item => item.path === 'vtk/preview.png'))
  await nextOperation.selectOption('scipy')
  await stageParent.locator(`option[value="${vtkStage.result.runId}"]`).waitFor({ state: 'attached' })
  await stageParent.selectOption(vtkStage.result.runId)
  const beforeScipyStage = new Set(readdirSync(runs))
  await stages.getByRole('button', { name: 'Run SciPy stage' }).click()
  const scipyStage = await completed(beforeScipyStage, 'scientific.typed-stage')
  assert.equal(scipyStage.result.typedStage.stage, 'scipy')
  assert.equal(scipyStage.result.typedStage.scipy.measurement.unit, 'mm2')
  assert.equal(scipyStage.result.typedStage.scipy.measurement.frame, 'world')
  assert.ok(Math.abs(scipyStage.result.typedStage.scipy.measurement.value - vtkStage.result.typedStage.vtk.surfaceArea)
    <= scipyStage.result.typedStage.scipy.measurement.tolerance)
  assert.equal(scipyStage.result.typedStage.parentRunId, vtkStage.result.runId)
  await nextOperation.selectOption('math3d')
  await stageParent.locator(`option[value="${scipyStage.result.runId}"]`).waitFor({ state: 'attached' })
  await stageParent.selectOption(scipyStage.result.runId)
  const beforeMath3DStage = new Set(readdirSync(runs))
  await stages.getByRole('button', { name: 'Run MATH3D stage' }).click()
  const stagedJourney = await completed(beforeMath3DStage, 'scientific.typed-journey')
  assert.equal(stagedJourney.result.typedStage.stage, 'math3d')
  assert.equal(stagedJourney.result.typedStage.parentRunId, scipyStage.result.runId)
  assert.equal(stagedJourney.result.typedJourney.verification.verdict, 'verified-typed-product-relations')
  assert.equal(stagedJourney.result.typedJourney.coldReopen.newProcess, true)
  assert.equal(stagedJourney.result.typedJourney.product.consumerCommit, journey.result.typedJourney.product.consumerCommit)
  await stages.getByRole('region', { name: 'Gmsh saved stage' }).getByText('gmsh/volume.msh').first().waitFor()
  await stages.getByRole('region', { name: 'VTK saved stage' }).getByRole('button', { name: 'Preview image' }).click()
  await stages.getByRole('region', { name: 'Selected stage artifact preview' }).getByRole('img').waitFor()
  const comparison = stages.getByRole('region', { name: 'Volume exterior and VTK surface comparison' })
  await comparison.getByRole('button', { name: 'Load volume exterior' }).click()
  await comparison.getByRole('button', { name: 'Load VTK surface' }).click()
  await comparison.locator('canvas').first().waitFor()
  assert.equal(await comparison.locator('canvas').count(), 2)
  await nav.getByRole('button', { name: 'History', exact: true }).click()
  await main.getByRole('button', { name: /Refresh history|Load history/ }).click()
  await main.locator(`[data-run-id="${journey.result.runId}"]`).getByRole('button', { name: 'Result' }).click()
  await main.getByRole('region', { name: 'Saved typed scientific journey' }).getByText('verified-typed-product-relations').waitFor()
  await main.locator(`[data-run-id="${boolean.result.runId}"]`).getByRole('button', { name: 'Result' }).click()
  const surface = join(boolean.folder, boolean.result.boolean.outputArtifact.replace(/\.m3dm$/, '.obj'))
  const originalSurface = readFileSync(surface)
  try {
    writeFileSync(surface, Buffer.concat([originalSurface, Buffer.from('\n# tampered\n')]))
    await main.getByRole('button', { name: /Continue typed Gmsh/ }).click()
    await main.locator('.scientific-journey-start').getByRole('alert').filter({ hasText: /artifact changed/i }).waitFor()
  } finally { writeFileSync(surface, originalSurface) }
  const beforeCancelled = new Set(readdirSync(runs))
  await main.getByRole('button', { name: /Continue typed Gmsh/ }).click()
  await nav.getByRole('button', { name: 'Boolean', exact: true }).click()
  await panel.getByRole('button', { name: 'Stop journey' }).click()
  const cancelled = await completed(beforeCancelled, 'scientific.typed-journey', 'cancelled')
  assert.equal(cancelled.result.artifacts.length, 0)
  console.log(JSON.stringify({ verdict: 'managed-typed-journey-passed', booleanRunId: boolean.result.runId,
    primitiveInputHashes: entries.map(item => item.sha256),
    journeyRunId: journey.result.runId, stagedJourneyRunId: stagedJourney.result.runId,
    gmshStageRunId: gmshStage.result.runId, vtkStageRunId: vtkStage.result.runId,
    scipyStageRunId: scipyStage.result.runId, cancelledRunId: cancelled.result.runId,
    sourceCommit: journey.result.typedJourney.verification.sourceCommit,
    consumerCommit: journey.result.typedJourney.product.consumerCommit,
    documentId: journey.result.typedJourney.product.documentId }))
} finally { await browser.close() }
