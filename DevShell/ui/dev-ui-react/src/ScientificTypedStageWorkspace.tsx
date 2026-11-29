import { useEffect, useRef, useState } from 'react'
import type { ScientificRunResult } from './scientificRuntimeProfiles'
import type { useScientificRuntime } from './useScientificRuntime'
import { MeshCanvas, ScientificMeshInspection } from './ScientificMeshViewer'
import { initialCamera } from './scientificCamera'
import catalog from '../../../../schemas/scientific-typed-stage-actions.v2.json'

type Native = ReturnType<typeof useScientificRuntime>
type Stage = (typeof catalog.stages)[number]
type StageId = Stage['id']
const stages = catalog.stages
const previousStage: Record<StageId, string> = { gmsh: 'cgal.boolean', vtk: 'gmsh', scipy: 'vtk', math3d: 'scipy' }
const metric = (value?: number) => typeof value === 'number' && Number.isFinite(value) ? value.toPrecision(6) : 'unavailable'

function stageFacts(result: ScientificRunResult, id: StageId) {
  const saved = result.typedStage
  if (!saved) return ''
  if (id === 'gmsh') return `Target ${saved.meshSizeMm ?? 0.5} mm · 3D volume: ${saved.gmsh?.tetrahedra?.toLocaleString() ?? 'unknown'} tetrahedra · ${metric(saved.gmsh?.tetrahedralVolume)} mm³. 2D extracted boundary: ${saved.boundary?.triangles?.toLocaleString() ?? 'unknown'} triangles. Groups: BooleanVolume (${saved.gmsh?.physicalGroups.BooleanVolume?.dimension ?? '?'}D), InputBoundary (${saved.gmsh?.physicalGroups.InputBoundary?.dimension ?? '?'}D).`
  if (id === 'vtk') return `${saved.vtk?.triangles?.toLocaleString() ?? 'unknown'} triangles · area ${metric(saved.vtk?.surfaceArea)} mm² · enclosed volume ${metric(saved.vtk?.enclosedVolume)} mm³ · ${saved.previewStyle ?? 'solid'} preview`
  if (id === 'scipy') return `${metric(saved.scipy?.measurement.value)} ${saved.scipy?.measurement.unit ?? 'mm²'} · ${saved.scipy?.measurement.frame ?? 'world'} frame · VTK area ${metric(saved.vtk?.surfaceArea)} mm² · difference ${metric(saved.scipy && saved.vtk ? Math.abs(saved.scipy.measurement.value - saved.vtk.surfaceArea) : undefined)} within tolerance ${metric(saved.scipy?.measurement.tolerance)}`
  return result.typedJourney ? `Document ${result.typedJourney.product.documentId} · M3DM SHA-256 ${result.typedJourney.product.m3dmSha256} · consumer ${result.typedJourney.product.consumerCommit} · cold reopen ${result.typedJourney.coldReopen.verdict}, generation ${result.typedJourney.coldReopen.generation} · ${result.typedJourney.verification.verdict}` : 'Awaiting verified MATH3D save and reopen'
}

export function ScientificTypedStageWorkspace({ native, edited, onHistory }: { native: Native; edited: boolean; onHistory: (jobId?: string) => void }) {
  const [stageId, setStageId] = useState<StageId>('gmsh')
  const [parentId, setParentId] = useState('')
  const [attemptedStage, setAttemptedStage] = useState<StageId | ''>('')
  const [selectedPreview, setSelectedPreview] = useState<{ runId: string; path: string } | null>(null)
  const [meshSizeMm, setMeshSizeMm] = useState(0.5)
  const [previewStyle, setPreviewStyle] = useState('solid')
  const [comparisonCamera, setComparisonCamera] = useState(initialCamera)
  const requested = useRef(new Set<string>())
  const refreshed = useRef('')
  const stage = stages.find(item => item.id === stageId) ?? stages[0]
  const entries = (native.history ?? []).filter(item => item.runtimeId === 'cgal-win-conda' &&
    ['cgal.boolean', 'scientific.typed-stage', 'scientific.typed-journey'].includes(item.recipeId))
    .sort((left, right) => right.finishedAtUtc.localeCompare(left.finishedAtUtc))
  const candidates = entries.filter(item => item.recipeId !== 'scientific.typed-journey').slice(0, 24)
  const toLoad = [...candidates.filter(item => item.recipeId === 'cgal.boolean'),
    ...candidates.filter(item => item.recipeId === 'scientific.typed-stage')]
    .find(item => !native.historyResults[item.jobId] && !requested.current.has(item.jobId))
  const live = native.jobs['cgal-win-conda']
  const stageJob = live?.recipeId === 'scientific.typed-stage' || live?.recipeId === 'scientific.typed-journey' ? live : undefined

  useEffect(() => {
    if (!toLoad || native.pending) return
    requested.current.add(toLoad.jobId)
    native.send('cgal-win-conda', 'history-result', { jobId: toLoad.jobId })
    // Saved metadata is read serially. Opening the workspace does not start a worker.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [toLoad?.jobId, native.pending, native.historyResults])

  useEffect(() => {
    if (!stageJob || stageJob.state === 'running' || native.pending || refreshed.current === stageJob.jobId) return
    refreshed.current = stageJob.jobId
    requested.current.clear()
    native.send('', 'history')
    // Refresh once after a managed stage finishes so its saved artifacts become selectable.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stageJob?.jobId, stageJob?.state, native.pending])

  const parents = candidates.filter(item => {
    const result = native.historyResults[item.jobId]
    return stageId === 'gmsh' ? item.recipeId === 'cgal.boolean' && item.state === 'succeeded'
      : result?.state === 'succeeded' && item.recipeId === 'scientific.typed-stage' && result.typedStage?.stage === previousStage[stageId]
  })
  const selectedId = parents.some(item => item.jobId === parentId) ? parentId : parents[0]?.jobId ?? ''
  const parent = native.historyResults[selectedId]
  const inputPath = stageId === 'gmsh' ? parent?.boolean?.outputArtifact.replace(/\.m3dm$/i, '.obj') ?? '' : stage.inputArtifact
  const input = parent?.artifacts.find(item => item.path === inputPath)
  const stale = parent?.gitSourceDrift?.state === 'stale'
  const canRun = !!parent && !!input && !stale && !edited && !native.busy && !native.pending
  const preview = selectedPreview ? native.historyPreviews[`${selectedPreview.runId}|${selectedPreview.path}`] : undefined
  const image = selectedPreview ? native.historyImages[`${selectedPreview.runId}|${selectedPreview.path}`] : undefined
  const gmshSaved = entries.find(item => native.historyResults[item.jobId]?.typedStage?.stage === 'gmsh' && item.state === 'succeeded')
  const vtkSaved = entries.find(item => native.historyResults[item.jobId]?.typedStage?.stage === 'vtk' &&
    native.historyResults[item.jobId]?.typedStage?.parentRunId === gmshSaved?.jobId && item.state === 'succeeded')
  const volumeExterior = gmshSaved ? native.historyPreviews[`${gmshSaved.jobId}|boundary/boundary.obj`]?.geometry.after : undefined
  const vtkSurface = vtkSaved ? native.historyPreviews[`${vtkSaved.jobId}|vtk/analysis.vtp`]?.geometry.after : undefined
  const selected = selectedPreview ? native.historyResults[selectedPreview.runId]?.artifacts.find(item => item.path === selectedPreview.path) : undefined
  const start = () => {
    if (!canRun) return
    setAttemptedStage(stageId)
    native.send('cgal-win-conda', 'typed-stage', { stage: stageId, jobId: selectedId, artifactPath: inputPath,
      ...(stageId === 'gmsh' ? { meshSizeMm } : stageId === 'vtk' ? { previewStyle } : stageId === 'scipy' ? { measurementKind: 'surface-area' } : {}) })
  }
  const open = (runId: string, path: string, action: string) => native.send('cgal-win-conda', action, { jobId: runId, artifactPath: path })

  return <div className="scientific-typed-stage-workspace" aria-label="Typed stage workspace">
    <h5>Run a verified next stage</h5>
    <p>Select a saved parent and its exact hashed output. Each action saves a new run, carries verified upstream artifacts forward, and can be cancelled independently.</p>
    <div className="scientific-typed-stage-controls">
      <label>Next operation<select aria-label="Typed next operation" value={stageId} onChange={event => { setStageId(event.target.value as StageId); setParentId(''); setAttemptedStage('') }}>
        {stages.map(item => <option key={item.id} value={item.id}>{item.provider} · {item.label}</option>)}</select></label>
      <label>Saved parent<select aria-label="Typed stage parent" value={selectedId} onChange={event => setParentId(event.target.value)}>
        {parents.length === 0 && <option value="">No verified {previousStage[stageId]} run loaded</option>}
        {parents.map(item => <option key={item.jobId} value={item.jobId}>{item.recipeId} · {item.jobId.slice(0, 12)} · {item.finishedAtUtc}</option>)}
      </select></label>
    </div>
    {stageId === 'gmsh' && <label>Target tetrahedral size (mm)<select aria-label="Gmsh target size" value={meshSizeMm} onChange={event => setMeshSizeMm(Number(event.target.value))}>{catalog.stages[0].options!.meshSizeMm!.map(size => <option key={size} value={size}>{size} mm</option>)}</select></label>}
    {stageId === 'vtk' && <label>Saved preview style<select aria-label="VTK preview style" value={previewStyle} onChange={event => setPreviewStyle(event.target.value)}>{catalog.stages[1].options!.previewStyle!.map(style => <option key={style} value={style}>{style}</option>)}</select></label>}
    {stageId === 'scipy' && <p>Guarded measurement: surface area (mm²). Other measurements require a new contract and release evidence.</p>}
    <p>{stage.note}</p>
    {input && <p>Input <code>{input.path}</code> · SHA-256 <code>{input.sha256}</code> · {input.bytes?.toLocaleString() ?? 'unknown'} bytes.</p>}
    {stale && <p role="alert">Selected parent source is stale. Rerun its source stage before continuing.</p>}
    {!input && selectedId && <p role="alert">The parent lacks the required registered {stage.inputArtifact} input.</p>}
    <div className="scientific-inspector-actions"><button disabled={!canRun} onClick={start}>Run {stage.provider} stage</button>
      {stageJob?.state === 'running' && <button disabled={native.pending} onClick={() => native.send('cgal-win-conda', 'stop', { jobId: stageJob.jobId })}>Cancel current stage</button>}
      <button disabled={native.pending} onClick={() => { requested.current.clear(); native.send('', 'history') }}>Refresh saved stages</button></div>
    {attemptedStage === stageId && native.errorAction === 'typed-stage' && native.error && <p role="alert">{stage.provider} preflight failed: {native.error}</p>}
    {stageJob && <p role="status">Current stage: {stageJob.stage ?? stageJob.state} · {stageJob.state}{stageJob.error && ` · ${stageJob.error}`}</p>}
    <div className="scientific-typed-journey-grid">{stages.map(item => {
      const entry = entries.find(saved => native.historyResults[saved.jobId]?.typedStage?.stage === item.id && saved.state === 'succeeded')
      const result = entry && native.historyResults[entry.jobId]
      const artifacts = result?.artifacts.filter(artifact => item.outputs.includes(artifact.path)) ?? []
      return <section key={item.id} aria-label={`${item.provider} saved stage`}>
        <h5>{item.provider} · {result ? 'saved' : 'awaiting run'}</h5>
        {result ? <><p>{stageFacts(result, item.id)}</p><p>Source <code>{result.typedStage?.sourceCommit.slice(0, 12)}</code> · parent <code>{result.typedStage?.parentRunId.slice(0, 12)}</code></p>
          {item.id === 'gmsh' && <p>Reveal <code>gmsh/volume.msh</code> for tetrahedral cells. Preview <code>boundary/boundary.obj</code> for the extracted surface; the surface is a derived view of the volume.</p>}
          <ul>{artifacts.map(artifact => <li key={artifact.path}><code>{artifact.path}</code><small>SHA-256 {artifact.sha256} · {artifact.bytes?.toLocaleString() ?? 'unknown'} bytes</small>
            <div className="scientific-inspector-actions">
              {/\.(obj|vtp|m3dm)$/i.test(artifact.path) && <button disabled={native.pending} onClick={() => { setSelectedPreview({ runId: result.runId, path: artifact.path }); open(result.runId, artifact.path, 'history-preview') }}>Preview 3D</button>}
              {/\.png$/i.test(artifact.path) && <button disabled={native.pending} onClick={() => { setSelectedPreview({ runId: result.runId, path: artifact.path }); open(result.runId, artifact.path, 'history-image-preview') }}>Preview image</button>}
              {/\.(obj|stl|ply|vtp|m3dm|png)$/i.test(artifact.path) && <button disabled={native.pending} onClick={() => open(result.runId, artifact.path, 'history-open-artifact')}>Open</button>}
              <button disabled={native.pending} onClick={() => open(result.runId, artifact.path, 'history-reveal-artifact')}>Reveal</button>
            </div></li>)}</ul><button onClick={() => onHistory(result.runId)}>Open saved run in History</button></> : <p>{item.note}</p>}
      </section>
    })}</div>
    {(gmshSaved || vtkSaved) && <section className="scientific-typed-journey-preview" aria-label="Volume exterior and VTK surface comparison">
      <h5>Volume exterior → VTK analyzed surface</h5>
      <p>The left view is the boundary extracted from the 3D tetrahedral MSH; it does not display interior cells. Both 3D views share rotation and zoom.</p>
      <div className="scientific-inspector-actions">
        {gmshSaved && <button disabled={native.pending} onClick={() => open(gmshSaved.jobId, 'boundary/boundary.obj', 'history-preview')}>Load volume exterior</button>}
        {vtkSaved && <button disabled={native.pending} onClick={() => open(vtkSaved.jobId, 'vtk/analysis.vtp', 'history-preview')}>Load VTK surface</button>}
      </div>
      {native.errorAction === 'history-preview' && native.error && <p role="alert">Comparison preview failed: {native.error}</p>}
      <div className="scientific-typed-comparison">
        {volumeExterior && <MeshCanvas mesh={volumeExterior} camera={comparisonCamera} setCamera={setComparisonCamera} bounds={volumeExterior.bounds} after={false} label="GMSH / 3D volume exterior" />}
        {vtkSurface && <MeshCanvas mesh={vtkSurface} camera={comparisonCamera} setCamera={setComparisonCamera} bounds={vtkSurface.bounds} after label="VTK / analyzed 2D boundary" />}
      </div>
      <p>Interior tetrahedra: {native.historyResults[gmshSaved?.jobId ?? '']?.typedStage?.gmsh?.tetrahedra?.toLocaleString() ?? 'unavailable'} · extracted triangles: {native.historyResults[gmshSaved?.jobId ?? '']?.typedStage?.boundary?.triangles?.toLocaleString() ?? 'unavailable'} · VTK area: {metric(native.historyResults[vtkSaved?.jobId ?? '']?.typedStage?.vtk?.surfaceArea)} mm².</p>
    </section>}
    {selected && <section className="scientific-typed-journey-preview" aria-label="Selected stage artifact preview"><h5>Preview · {selected.path}</h5>
      {preview?.geometry.after && <ScientificMeshInspection key={`${selectedPreview?.runId}|${selected.path}`} geometry={preview.geometry} />}
      {image?.image && <img src={image.image.dataUrl} alt={`Saved stage preview ${selected.path}`} />}
      {!preview && !image && <p role="status">{native.pending ? 'Loading verified artifact…' : 'Preview unavailable. Open or reveal the saved artifact.'}</p>}
      {(native.errorAction === 'history-preview' || native.errorAction === 'history-image-preview') && native.error && <p role="alert">{native.error}</p>}
    </section>}
  </div>
}
