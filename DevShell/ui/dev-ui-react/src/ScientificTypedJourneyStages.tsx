import { useState } from 'react'
import type { ScientificRunResult } from './scientificRuntimeProfiles'
import type { useScientificRuntime } from './useScientificRuntime'
import { ScientificMeshInspection } from './ScientificMeshViewer'

type Native = ReturnType<typeof useScientificRuntime>
type Artifact = ScientificRunResult['artifacts'][number]

const metric = (value: number | undefined) => typeof value === 'number' && Number.isFinite(value) ? value.toPrecision(6) : 'unavailable'

export function ScientificTypedJourneyStages({ result, native }: { result: ScientificRunResult; native: Native }) {
  const [selectedPath, setSelectedPath] = useState('')
  const journey = result.typedJourney
  if (!journey || result.state !== 'succeeded') return null

  const stages = [
    { name: 'Gmsh', detail: `${journey.gmsh.tetrahedra.toLocaleString()} tetrahedra · ${metric(journey.gmsh.tetrahedralVolume)} mm³ · ${journey.boundary.triangles.toLocaleString()} boundary triangles`,
      paths: ['gmsh/', 'boundary/'] },
    { name: 'VTK', detail: `${journey.vtk.triangles.toLocaleString()} triangles · area ${metric(journey.vtk.surfaceArea)} mm² · enclosed volume ${metric(journey.vtk.enclosedVolume)} mm³`,
      paths: ['vtk/', 'converted.obj', 'conversion.json'] },
    { name: 'SciPy', detail: `${metric(journey.scipy.measurement.value)} ${journey.scipy.measurement.unit} · ${journey.scipy.measurement.frame} frame`,
      paths: ['scipy/'] },
    { name: 'MATH3D', detail: `Document ${journey.product.documentId} · cold reopen ${journey.coldReopen.verdict}, generation ${journey.coldReopen.generation} · ${journey.verification.verdict}`,
      paths: ['typed-provenance.json', 'product/', 'cold-reopen.json', 'verification.json'] },
  ]
  const selectedArtifact = result.artifacts.find(item => item.path === selectedPath)
  const meshPreview = native.historyPreviews[`${result.runId}|${selectedPath}`]
  const imagePreview = native.historyImages[`${result.runId}|${selectedPath}`]
  const open = (artifact: Artifact, action: string) => native.send(result.runtimeId, action, { jobId: result.runId, artifactPath: artifact.path })

  return <div className="scientific-typed-journey-stages" aria-label="Typed journey stages">
    <p><strong>Verified saved journey</strong> · Boolean source <code>{result.sourceRunId}</code> · provenance SHA-256 <code>{journey.provenanceSha256}</code></p>
    {result.gitSourceDrift?.state === 'stale' && <p role="status">Historical result: {result.gitSourceDrift.reasons.join('; ')}. Rerun at the current source before promotion.</p>}
    <div className="scientific-typed-journey-grid">{stages.map(stage => {
      const artifacts = result.artifacts.filter(item => stage.paths.some(path => item.path.startsWith(path)))
      return <section key={stage.name} aria-label={`${stage.name} journey stage`}>
        <h5>{stage.name} · verified</h5><p>{stage.detail}</p>
        <ul>{artifacts.map(artifact => <li key={artifact.path}>
          <code>{artifact.path}</code><small>SHA-256 {artifact.sha256 ?? 'unavailable'} · {artifact.bytes?.toLocaleString() ?? 'unknown'} bytes</small>
          <div className="scientific-inspector-actions">
            {/\.(obj|vtp|m3dm)$/i.test(artifact.path) && <button disabled={native.pending} onClick={() => { setSelectedPath(artifact.path); open(artifact, 'history-preview') }}>Preview 3D</button>}
            {/\.png$/i.test(artifact.path) && <button disabled={native.pending} onClick={() => { setSelectedPath(artifact.path); open(artifact, 'history-image-preview') }}>Preview image</button>}
            {/\.(obj|stl|ply|vtp|m3dm|png)$/i.test(artifact.path) && <button disabled={native.pending} onClick={() => open(artifact, 'history-open-artifact')}>Open</button>}
            <button disabled={native.pending} onClick={() => open(artifact, 'history-reveal-artifact')}>Reveal</button>
          </div>
        </li>)}</ul>
      </section>
    })}</div>
    {selectedArtifact && <section className="scientific-typed-journey-preview" aria-label="Journey artifact preview">
      <h5>Preview · <code>{selectedArtifact.path}</code></h5>
      {meshPreview?.geometry.after && <ScientificMeshInspection key={`${result.runId}|${selectedPath}`} geometry={meshPreview.geometry} />}
      {imagePreview?.image && <img src={imagePreview.image.dataUrl} alt={`Saved VTK preview ${selectedPath}`} />}
      {!meshPreview && !imagePreview && <p role="status">{native.pending ? 'Loading verified preview…' : 'Preview unavailable. Open or reveal the saved artifact.'}</p>}
      {native.error && (native.errorAction === 'history-preview' || native.errorAction === 'history-image-preview') && <p role="alert">{native.error}</p>}
    </section>}
    <p className="scientific-runtime-note">Saved artifact actions verify the recorded file before opening it. The source, units, frame, MATH3D consumer and cold-reopen relations are checked by the journey verifier.</p>
  </div>
}
