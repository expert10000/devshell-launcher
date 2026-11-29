import { useEffect, useRef, useState } from 'react'
import type { ScientificRuntimeReport } from './scientificRuntimeReport'
import type { ScientificRunRequest, ScientificRunResult } from './scientificRuntimeProfiles'

export type ScientificBridge = { postMessage: (message: unknown) => void; addEventListener: (name: 'message', handler: (event: MessageEvent) => void) => void; removeEventListener: (name: 'message', handler: (event: MessageEvent) => void) => void }
export interface ScientificJob { jobId: string; profileId: string; runtimeId: string; recipeId: string; state: string; stage?: string; startedAtUtc?: string; durationMs: number; log: string; error?: string; outputDirectory: string; request?: ScientificRunRequest; result?: ScientificRunResult }
export interface BooleanDraft { draftId: string; sourceJobId: string; parameters: { inputAId: string; inputBId: string; operation: string; outputName: string; scaleB: number; translateB: number[] } }
export interface ScientificDataset { id: string; name: string; category: string; path: string; bytes: number; sha256: string; sourcePath: string; sourceRoot: string; expectedProblem: boolean; primitive?: { schemaVersion: number; shape: string; sizeMm: number; lengthUnit: string; frame: string }; validation?: { state: string; closed?: boolean; triangles?: number; message?: string; profileId?: string } }
export interface ScientificEnvironment { environment: Record<string, string>; vcpkgRoot: string | null; installedVcpkg: string | null; vcpkgUsed: boolean; report: ScientificRuntimeReport; evidence?: { compilerVersion?: string | null; compilerSource?: string; rendering?: ScientificRunResult['rendering'] } }
export interface ScientificMeshPreview { name: string; positions: number[]; bounds: number[]; points: number; triangles: number; previewTriangles: number; sampled: boolean; note: string }
export interface ScientificArtifactPreview { jobId: string; artifactPath: string; geometry: { before: ScientificMeshPreview | null; beforeSecond?: ScientificMeshPreview | null; after: ScientificMeshPreview }; result: ScientificRunResult }
export interface ScientificDatasetPreview { inputId: string; sha256: string; geometry: ScientificMeshPreview }
export interface ScientificHistoryImagePreview { jobId: string; artifactPath: string; image: { dataUrl: string; mimeType: string; size: number } }
export interface ScientificHistoryThumbnail { jobId: string; artifactPath: string; dataUrl?: string; error?: string }
export interface ScientificHistoryEntry { jobId: string; runtimeId: string; recipeId: string; testCaseId?: string | null; state: string; durationMs: number; finishedAtUtc: string; artifactCount: number; meshArtifactCount?: number; thumbnailPath?: string | null }
export interface ScientificQualificationSummary { runtimeId: string; capabilities: { capabilityId: string; highestLevel: string; supportingRuns: { runId: string; recordId: string; recipeId: string; finishedAtUtc: string }[] }[]; excludedFailedRuns: number; excludedStaleRecords: number; excludedUnknownRecords: number }
export interface Math3DReadiness { ready: boolean; canPrepare: boolean; checks: { id: string; label: string; ready: boolean; canPrepare: boolean; detail: string }[] }
export interface ScientificMatrixCase { id: string; datasetId: string; name: string; expected: 'succeeded' | 'rejected'; reason: string }
export interface ScientificCiImport { bundleId: string; importedAtUtc: string; applicability: string; reasons: string[]; executionLocation: 'ci'; agentId: string; hostFingerprintSha256: string; gpuAgent: boolean; gpuQualification: boolean; runtimeId: string; capabilityId: string; jobState: string; sourceJobId: string; certificationRecordId: string; suiteRevisionSha256: string; environmentFingerprintSha256: string }
export interface ScientificDriftDiagnosis { runId: string; runtimeId: string; state: 'current' | 'stale' | 'unknown'; sourceState?: string; environmentState?: string; findings: { id: string; state: string; detail: string; nextStep: string }[] }
export interface ScientificRetestPlan { planId: string; baseline: string; changedPaths: string[]; changedEnvironment: string[]; unmappedChanges: string[]; suites: { id: string; provider: string; runner: string; reasons: string[]; managedAction?: string | null; recipeId?: string | null }[]; execution?: { state: string; suites: { id: string; state: string; runId?: string; qualificationSha256?: string; reason?: string }[] } }
export interface InspectSelection { state: string; selectedProvider: string; recommendedProvider?: string | null; manualProvider?: string | null; reason: string; tier?: string; classId?: string; mediansMs?: Record<string, number>; rankingEvidence?: { phases?: Record<string, { pairedCgalMinusVtk95PctMs: number[]; mediansMs: Record<string, number> }> }; productFiles?: Record<string, string> }

export function useScientificRuntime(bridge: ScientificBridge | null, profileId: string | null, refreshReport: () => void) {
  const [jobs, setJobs] = useState<Record<string, ScientificJob>>({})
  const [environments, setEnvironments] = useState<Record<string, ScientificEnvironment>>({})
  const [previews, setPreviews] = useState<Record<string, ScientificArtifactPreview>>({})
  const [datasetPreview, setDatasetPreview] = useState<ScientificDatasetPreview | null>(null)
  const [datasets, setDatasets] = useState<{ importedAt: string; note: string; entries: ScientificDataset[] } | null>(null)
  const [history, setHistory] = useState<ScientificHistoryEntry[] | null>(null)
  const [historyResult, setHistoryResult] = useState<ScientificRunResult | null>(null)
  const [historyResults, setHistoryResults] = useState<Record<string, ScientificRunResult>>({})
  const [qualificationSummaries, setQualificationSummaries] = useState<Record<string, ScientificQualificationSummary>>({})
  const [historyPreviews, setHistoryPreviews] = useState<Record<string, ScientificArtifactPreview>>({})
  const [historyImages, setHistoryImages] = useState<Record<string, ScientificHistoryImagePreview>>({})
  const [historyThumbnails, setHistoryThumbnails] = useState<Record<string, ScientificHistoryThumbnail>>({})
  const [testMatrix, setTestMatrix] = useState<ScientificMatrixCase[] | null>(null)
  const [ciMatrix, setCiMatrix] = useState<ScientificCiImport[] | null>(null)
  const [driftDiagnosis, setDriftDiagnosis] = useState<ScientificDriftDiagnosis | null>(null)
  const [booleanDraft, setBooleanDraft] = useState<BooleanDraft | null>(null)
  const [math3dReadiness, setMath3dReadiness] = useState<Math3DReadiness | null>(null)
  const [retestPlan, setRetestPlan] = useState<ScientificRetestPlan | null>(null)
  const [inspectSelection, setInspectSelection] = useState<InspectSelection | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [errorAction, setErrorAction] = useState<string | null>(null)
  const requests = useRef(new Map<string, { action: string; thumbnailKey?: string; timer: ReturnType<typeof setTimeout> }>())
  const completed = useRef(new Set<string>())
  const refresh = useRef(refreshReport); refresh.current = refreshReport
  const mergeJob = (job: ScientificJob) => {
    if (!job || job.profileId !== profileId) return
    setJobs(previous => {
      const existing = previous[job.runtimeId]
      if (existing?.jobId === job.jobId && existing.state !== 'running' && job.state === 'running') return previous
      if (existing?.jobId !== job.jobId && existing?.startedAtUtc && job.startedAtUtc && existing.startedAtUtc > job.startedAtUtc) return previous
      return { ...previous, [job.runtimeId]: job }
    })
    if (job.state === 'succeeded' && (job.recipeId === 'diagnostics' || job.recipeId === 'setup.install') && !completed.current.has(job.jobId)) { completed.current.add(job.jobId); refresh.current() }
  }
  const send = (runtimeId: string, action: string, extra: Record<string, unknown> = {}) => {
    if (!bridge || !profileId) { setErrorAction(action); setError('This action requires the DevShell desktop app and a selected profile.'); return }
    const requestId = crypto.randomUUID()
    const background = action === 'history-thumbnail'
    const thumbnailKey = background ? `${extra.jobId}|${extra.artifactPath}` : undefined
    if (!background) { setError(''); setErrorAction(null); setNotice(''); setPending(true) }
    else if (thumbnailKey) setHistoryThumbnails(previous => ({ ...previous, [thumbnailKey]: { jobId: String(extra.jobId), artifactPath: String(extra.artifactPath) } }))
    const timer = setTimeout(() => { requests.current.delete(requestId); setPending([...requests.current.values()].some(item => item.action !== 'history-thumbnail')); if (thumbnailKey) setHistoryThumbnails(previous => ({ ...previous, [thumbnailKey]: { jobId: String(extra.jobId), artifactPath: String(extra.artifactPath), error: 'Thumbnail timed out.' } })); else { setErrorAction(action); setError(`${action} response timed out. Inspect job status before retrying a run.`) } }, action === 'export' ? 600000 : action === 'import-meshes' ? 300000 : action === 'inspect-selection-preview' ? 210000 : action === 'retest-plan' ? 180000 : action === 'dataset-preview' ? 45000 : runtimeId === 'sage-wsl' && ['qualification-summary', 'history-result', 'history-drift-diagnose'].includes(action) ? 180000 : 30000)
    requests.current.set(requestId, { action, thumbnailKey, timer })
    bridge.postMessage({ type: 'scientific.runtime', profileId, runtimeId, requestId, action, ...extra })
  }
  useEffect(() => {
    setJobs({}); setEnvironments({}); setPreviews({}); setDatasets(null); setHistory(null); setHistoryResult(null); setHistoryResults({}); setQualificationSummaries({}); setHistoryPreviews({}); setHistoryImages({}); setHistoryThumbnails({}); setTestMatrix(null); setCiMatrix(null); setDriftDiagnosis(null); setRetestPlan(null); setInspectSelection(null); setMath3dReadiness(null); setBooleanDraft(null); setError(''); setErrorAction(null); setNotice(''); setPending(false); completed.current.clear()
    if (!bridge || !profileId) return
    const receive = (event: MessageEvent) => {
      let message: { type?: string; profileId?: string; runtimeId?: string; requestId?: string; action?: string; error?: string; job?: ScientificJob; data?: unknown }
      try { message = typeof event.data === 'string' ? JSON.parse(event.data) : event.data } catch { return }
      if (message.type === 'scientific.runtime.job') { if (message.job?.profileId === profileId) mergeJob(message.job); return }
      if (message.type === 'scientific.runtime.retest' && message.profileId === profileId) { const update = message as { execution?: ScientificRetestPlan['execution']; planId?: string }; setRetestPlan(previous => previous && previous.planId === update.planId ? { ...previous, execution: update.execution } : previous); return }
      if (message.type !== 'scientific.runtime.result' || message.profileId !== profileId || !message.requestId) return
      const waiting = requests.current.get(message.requestId)
      if (!waiting) return
      clearTimeout(waiting.timer); requests.current.delete(message.requestId); setPending([...requests.current.values()].some(item => item.action !== 'history-thumbnail'))
      if (waiting.thumbnailKey) {
        const key = waiting.thumbnailKey
        setHistoryThumbnails(previous => ({ ...previous, [key]: message.error
          ? { jobId: key.split('|')[0], artifactPath: key.slice(key.indexOf('|') + 1), error: message.error }
          : message.data as ScientificHistoryThumbnail }))
        return
      }
      if (message.error) { setErrorAction(waiting.action); setError(message.error); return }
      if (message.action === 'status' && Array.isArray(message.data)) message.data.forEach(item => mergeJob(item as ScientificJob))
      else if (message.action === 'history' && Array.isArray(message.data)) { setHistory(message.data as ScientificHistoryEntry[]); setHistoryResult(null); setHistoryResults({}); setQualificationSummaries({}); setHistoryPreviews({}); setHistoryImages({}); setHistoryThumbnails({}) }
      else if (message.action === 'qualification-summary' && message.data) { const summary = message.data as ScientificQualificationSummary; setQualificationSummaries(previous => ({ ...previous, [summary.runtimeId]: summary })) }
      else if (message.action === 'history-boolean-draft' && message.data) setBooleanDraft({ ...message.data as Omit<BooleanDraft, 'draftId'>, draftId: message.requestId })
      else if ((message.action === 'import-meshes' || message.action === 'primitive-create') && message.data) { const imported = message.data as ScientificJob & { cancelled?: boolean }; if (imported.cancelled) setNotice('Mesh import cancelled.'); else mergeJob(imported) }
      else if (message.action === 'history-result' && message.data) { const result = message.data as ScientificRunResult; setHistoryResult(result); setHistoryResults(previous => ({ ...previous, [result.runId]: result })) }
      else if (message.action === 'history-image-preview' && message.data) { const preview = message.data as ScientificHistoryImagePreview; setHistoryImages(previous => ({ ...previous, [`${preview.jobId}|${preview.artifactPath}`]: preview })) }
      else if (message.action === 'history-preview' && message.data) { const preview = message.data as ScientificArtifactPreview; setHistoryPreviews(previous => ({ ...previous, [`${preview.jobId}|${preview.artifactPath}`]: preview })) }
      else if ((message.action === 'workbench-math3d-handoff' || message.action === 'typed-journey' || message.action === 'typed-stage') && message.data) mergeJob(message.data as ScientificJob)
      else if ((message.action === 'recipe' || message.action === 'sage-recipe' || message.action === 'lab-probe' || message.action === 'install-runtime' || message.action === 'cgal-recipe' || message.action === 'boolean-recipe' || message.action === 'math3d-integration' || message.action === 'math3d-prepare-run' || message.action === 'l5-worker' || message.action === 'l5-cgal-repair' || message.action === 'l5-cgal-orientation' || message.action === 'l6-reproduce' || message.action === 'l6-cgal-repair' || message.action === 'l6-cgal-orientation' || message.action === 'l7-cgal-repair' || message.action === 'l8-cgal-repair' || message.action === 'l9-cgal-repair' || message.action === 'l5-cgal-remesh' || message.action === 'l6-cgal-remesh' || message.action === 'l7-cgal-remesh' || message.action === 'l8-cgal-remesh' || message.action === 'l9-cgal-remesh' || message.action === 'l5-cgal-inspect' || message.action === 'l6-cgal-inspect' || message.action === 'l7-cgal-inspect' || message.action === 'l8-cgal-inspect' || message.action === 'l9-cgal-inspect' || message.action === 'l5-cgal-orient' || message.action === 'l6-cgal-orient' || message.action === 'l7-cgal-orient' || message.action === 'l8-cgal-orient' || message.action === 'l9-cgal-orient' || message.action === 'l5-vtk-read' || message.action === 'l6-vtk-read' || message.action === 'l7-vtk-read' || message.action === 'l8-vtk-read' || message.action === 'l9-vtk-read' || message.action === 'l7-math3d-import' || message.action === 'l7-cgal-vtk-math3d' || message.action === 'l7-gmsh-interop' || message.action === 'l8-resilience' || message.action === 'l8-gmsh-resilience' || message.action === 'l9-math3d-product' || message.action === 'l9-gmsh-product' || message.action === 'l5-gmsh-volume' || message.action === 'l6-gmsh-volume' || message.action === 'l7-gmsh-volume' || message.action === 'l8-gmsh-volume' || message.action === 'gmsh-volume-product-readiness' || message.action === 'l9-gmsh-volume' || message.action === 'test-hold' || message.action === 'stop') && message.data) mergeJob(message.data as ScientificJob)
      else if (message.action === 'artifacts' && message.data && message.runtimeId) setPreviews(previous => ({ ...previous, [message.runtimeId!]: message.data as ScientificArtifactPreview }))
      else if (message.action === 'environment' && message.data && message.runtimeId) setEnvironments(previous => ({ ...previous, [message.runtimeId!]: message.data as ScientificEnvironment }))
      else if (message.action === 'math3d-readiness' && message.data) setMath3dReadiness(message.data as Math3DReadiness)
      else if (message.action === 'datasets' && message.data) setDatasets(message.data as { importedAt: string; note: string; entries: ScientificDataset[] })
      else if (message.action === 'dataset-preview' && message.data) setDatasetPreview(message.data as ScientificDatasetPreview)
      else if (message.action === 'repair-fixtures' && message.data) { setDatasets(message.data as { importedAt: string; note: string; entries: ScientificDataset[] }); setNotice('Authored repair fixtures copied and registered.') }
      else if (message.action === 'test-matrix' && Array.isArray(message.data)) setTestMatrix(message.data as ScientificMatrixCase[])
      else if (message.action === 'ci-matrix' && Array.isArray(message.data)) setCiMatrix(message.data as ScientificCiImport[])
      else if ((message.action === 'retest-plan' || message.action === 'retest-status' || message.action === 'retest-start' || message.action === 'retest-stop') && message.data) setRetestPlan(message.data as ScientificRetestPlan)
      else if (message.action === 'history-drift-diagnose' && message.data) setDriftDiagnosis(message.data as ScientificDriftDiagnosis)
      else if (message.action === 'inspect-selection-preview' && message.data) mergeJob(message.data as ScientificJob)
      else if (message.action === 'inspect-selection-run' && message.data) mergeJob(message.data as ScientificJob)
      else if ((message.action === 'run-matrix' || message.action === 'vtk-rejections' || message.action === 'real-mesh-suite') && message.data) mergeJob(message.data as ScientificJob)
      else if (message.action === 'export') { const result = message.data as { path?: string; cancelled?: boolean }; setNotice(result.cancelled ? 'Profile export cancelled.' : `Profile exported: ${result.path ?? ''}`) }
      else if (message.action === 'terminal') setNotice('External scientific PowerShell opened; not a VS developer shell.')
    }
    bridge.addEventListener('message', receive)
    send('', 'status') // Metadata only; never rerun a restored recipe.
    return () => { bridge.removeEventListener('message', receive); requests.current.forEach(item => clearTimeout(item.timer)); requests.current.clear() }
    // Callback refs keep completed diagnostics from restarting subscriptions.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bridge, profileId])
  return { profileId, jobs, environments, previews, datasetPreview, datasets, history, historyResult, historyResults, qualificationSummaries, historyPreviews, historyImages, historyThumbnails, testMatrix, ciMatrix, driftDiagnosis, retestPlan, inspectSelection, math3dReadiness, booleanDraft, pending, error, errorAction, notice, send, busy: Object.values(jobs).some(job => job.state === 'running') }
}
