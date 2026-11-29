import { ScientificAdditionalCoverage } from './ScientificAdditionalCoverage'
import { ScientificBooleanPanel } from './ScientificBooleanPanel'
import ScientificReadiness from './ScientificReadiness';
import { useEffect, useMemo, useRef, useState } from 'react'
import { createScientificProfiles, executionNames } from './scientificRuntimeProfiles'
import type { RuntimeExecution, RuntimeProfile, ScientificRunRequest } from './scientificRuntimeProfiles'
import { runtimeSections, scientificPlugin } from './scientificRuntimePlugins'
import type { ScientificSection } from './scientificRuntimePlugins'
import { loadScientificRuntimeReport } from './scientificRuntimeReport'
import type { ScientificRuntimeReport } from './scientificRuntimeReport'
import { useScientificRuntime } from './useScientificRuntime'
import type { ScientificBridge } from './useScientificRuntime'
import { ScientificEnvironmentInspector } from './ScientificEnvironmentInspector'
import { ScientificRecipePanel } from './ScientificRecipePanel'
import { ScientificArtifacts } from './ScientificArtifacts'
import { ScientificHistory } from './ScientificHistory'
import { ScientificTestMatrix } from './ScientificTestMatrix'
import { ScientificCapabilityCoverage } from './ScientificCapabilityCoverage'
import { ScientificMath3DIntegration } from './ScientificMath3DIntegration'
import { ScientificMath3DManagedJob } from './ScientificMath3DManagedJob'
import { ScientificInspectSelection } from './ScientificInspectSelection'
import { ScientificSagePanel } from './ScientificSagePanel'
import { ScientificMath3DTestCatalog } from './ScientificMath3DTestCatalog'
import { ScientificRuntimeMatrix } from './ScientificRuntimeMatrix'
import { ScientificMeshWorkbench } from './ScientificMeshWorkbench'
import { runtimeEvidenceLabel } from './scientificRuntimeEvidence'

type ScientificProject = { id: string; name: string; root?: string | null; repositories?: { id: string; name: string; path?: string | null }[] }
function hostRootFor(projects: ScientificProject[]) {
  const math3d = projects.flatMap(project => project.repositories ?? []).find(repository => repository.name.toLowerCase() === 'math3d')
  return (math3d?.path ?? projects[0]?.root ?? '').replace(/[\\/][^\\/]+[\\/]*$/, '')
}

export function ScientificRuntimesWorkspace({ profileId, projects, bridge }: { profileId: string | null; projects: ScientificProject[]; bridge: ScientificBridge | null }) {
  const hostRoot = hostRootFor(projects)
  const [execution, setExecution] = useState<RuntimeExecution>('windows-native')
  const [runtimeKind, setRuntimeKind] = useState('cgal')
  const [historyComparison, setHistoryComparison] = useState<string[]>([])
  const [historyFocus, setHistoryFocus] = useState<string | null>(null)
  const [booleanInputs, setBooleanInputs] = useState({ a: '', b: '' })
  const [section, setSection] = useState<ScientificSection>('State')
  const [overrides, setOverrides] = useState<Record<string, Partial<RuntimeProfile>>>({})
  const [copyStatus, setCopyStatus] = useState('')
  const [report, setReport] = useState<ScientificRuntimeReport | null>(null)
  const [reportError, setReportError] = useState('')
  const [reportLoading, setReportLoading] = useState(false)
  const reportGeneration = useRef(0)
  useEffect(() => { reportGeneration.current++; setExecution('windows-native'); setRuntimeKind('cgal'); setSection('State'); setHistoryComparison([]); setHistoryFocus(null); setOverrides({}); setCopyStatus(''); setReport(null); setReportError(''); setReportLoading(false); return () => { reportGeneration.current++ } }, [profileId])
  const profiles = useMemo(() => createScientificProfiles(hostRoot, execution), [hostRoot, execution])
  const seed = profiles.find(profile => profile.kind === runtimeKind) ?? profiles[0]
  const plugin = scientificPlugin(seed.kind)
  const configured = !!plugin?.configuredBackends.includes(execution)
  const availableSections = runtimeSections(seed.kind, execution)
  const activeSection = availableSections.includes(section) ? section : 'State'
  const observed = report?.runtimes.find(item => item.id === seed.id)
  const runtime = { ...seed, ...(observed ? { environmentRoot: observed.environmentRoot, executable: observed.executable, cmake: observed.tools?.cmake?.path ?? seed.cmake, compiler: report?.compiler.path ?? seed.compiler, sdkRoot: observed.sdk?.root } : {}), ...overrides[seed.id] }
  const edited = !!overrides[seed.id]
  const checks = [runtime.versionProbe, ...runtime.healthChecks]
  const patchProfile = (field: 'executable' | 'environmentRoot' | 'compiler' | 'cmake' | 'sdkRoot', value: string) => {
    setOverrides(previous => ({ ...previous, [runtime.id]: { ...previous[runtime.id], [field]: value } }))
    setCopyStatus('')
  }
  const contract: ScientificRunRequest = {
    schemaVersion: 1, runId: '<assigned-by-runner>', runtimeId: runtime.id,
    recipeId: runtime.recipes[0]?.id ?? '<validated-recipe-id>', operation: 'runtime.health',
    parameters: {}, inputArtifacts: [], workingDirectory: '<scoped-run-directory>', timeoutSeconds: 30,
    outputArtifacts: [{ path: 'results.json', mediaType: 'application/json' }],
  }
  const copyProfile = async () => {
    try {
      // Only explicit path/tool fields and recipe metadata; never copy the host environment.
      await navigator.clipboard.writeText(JSON.stringify({ ...runtime, environment: {}, recipes: runtime.recipes.map(recipe => ({ ...recipe, steps: recipe.steps.map(step => ({ ...step, executable: runtime.executable || step.executable })) })) }, null, 2))
      setCopyStatus('Profile definition copied. No environment values or probe results were exported.')
    } catch { setCopyStatus('Clipboard access unavailable. No profile was exported.') }
  }
  const math3dProject = projects.find(project => project.repositories?.some(repository => repository.name.toLowerCase() === 'math3d'))
  const math3dRepo = math3dProject?.repositories?.find(repository => repository.name.toLowerCase() === 'math3d')
  const loadReport = async () => {
    const generation = ++reportGeneration.current
    setReportLoading(true); setReportError(''); setReport(null)
    try { const next = await loadScientificRuntimeReport(bridge, profileId); if (generation === reportGeneration.current) setReport(next) }
    catch (error) { if (generation === reportGeneration.current) setReportError(error instanceof Error ? error.message : 'Could not load local report.') }
    finally { if (generation === reportGeneration.current) setReportLoading(false) }
  }
  const native = useScientificRuntime(bridge, profileId, () => { void loadReport() })
  const matrixProfiles = [...createScientificProfiles(hostRoot, 'windows-native').filter(item => item.kind !== 'sage'),
    ...createScientificProfiles(hostRoot, 'wsl').filter(item => item.kind === 'sage')]
  const openMatrixProvider = (runtimeId: string, target: 'State' | 'History') => {
    const profile = matrixProfiles.find(item => item.id === runtimeId)
    if (!profile) return
    setExecution(profile.execution); setRuntimeKind(profile.kind); setSection(target); setHistoryFocus(null); setHistoryComparison([])
  }
  const openMatrixRun = (runtimeId: string, runId: string) => {
    openMatrixProvider(runtimeId, 'History')
    setHistoryFocus(runId)
  }
  useEffect(() => { if (bridge && profileId) void loadReport() }, [bridge, profileId])
  useEffect(() => {
    if (!native.booleanDraft) return
    setExecution('windows-native'); setRuntimeKind('cgal'); setSection('Boolean')
  }, [native.booleanDraft?.draftId])
  const matrixEntry = native.history?.find(item => item.runtimeId === 'cgal-win-conda' && item.recipeId === 'matrix.cgal.validation')
  const matrixHistory = useRef(native.history)
  const requestedMatrix = useRef<string | null>(null)
  const savedMatrix = matrixEntry ? native.historyResults[matrixEntry.jobId] : undefined
  useEffect(() => {
    if (matrixHistory.current !== native.history) { matrixHistory.current = native.history; requestedMatrix.current = null }
    if (matrixEntry && !savedMatrix && requestedMatrix.current !== matrixEntry.jobId) {
      requestedMatrix.current = matrixEntry.jobId
      native.send('cgal-win-conda', 'history-result', { jobId: matrixEntry.jobId })
    }
  }, [native.history, matrixEntry?.jobId, savedMatrix])
  const liveMatrix = native.jobs['cgal-win-conda']?.recipeId === 'matrix.cgal.validation' ? native.jobs['cgal-win-conda'] : undefined
  const matrixResult = liveMatrix?.result?.matrixSummary ? liveMatrix.result : savedMatrix
  const matrixSummary = matrixResult?.matrixSummary
  const matrixLabel = matrixSummary ? `CGAL matrix ${matrixSummary.passed}/${matrixSummary.total} ${matrixResult?.state === 'succeeded' ? 'passed' : 'recorded'}` : ''
  const jobs = Object.values(native.jobs).sort((a, b) => Number(b.state === 'running') - Number(a.state === 'running') || Date.parse(b.startedAtUtc ?? '') - Date.parse(a.startedAtUtc ?? ''))
  const [clock, setClock] = useState(() => Date.now())
  useEffect(() => {
    if (!jobs.some(job => job.state === 'running')) return
    const timer = window.setInterval(() => setClock(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [jobs.some(job => job.state === 'running')])
  const showArtifacts = (runtimeId: string) => {
    const target = createScientificProfiles(hostRoot, 'windows-native').find(profile => profile.id === runtimeId)
    if (!target || !runtimeSections(target.kind, target.execution).includes('Artifacts')) return
    setExecution('windows-native'); setRuntimeKind(target.kind); setSection('Artifacts'); setHistoryComparison([])
  }
  return <main className="scientific-runtime-workspace" aria-label="Scientific Runtimes">
    <header className="scientific-runtime-header"><div><span className="scientific-runtime-kicker">RUNTIMES / SCIENTIFIC</span><h1>Scientific Runtimes</h1><p>A scientific-runtime laboratory for MATH3D. Profiles describe intent; probes establish readiness.</p></div><div className="scientific-runtime-header-actions"><button disabled={reportLoading} onClick={loadReport}>{reportLoading ? 'Loading report...' : 'Load local report'}</button>{configured && runtime.id === 'gmsh-win-conda' && <button disabled={native.busy || native.pending} onClick={() => native.send(runtime.id, 'install-runtime')}>Install / repair Gmsh</button>}{configured && plugin?.holdTest && <button disabled={native.busy || native.pending} onClick={() => native.send(runtime.id, 'test-hold')}>Run 30-second Stop test</button>}<p className="scientific-runtime-note">{report ? `Recorded ${new Date(report.generatedAt).toLocaleString()}` : 'No inventory loaded / opening does not run probes'}. Test job runs only when clicked.</p></div></header>
    {reportError && <p role="alert">{reportError}</p>}
    {native.error && <p role="alert">{native.error}</p>}
    {native.notice && <p role="status">{native.notice}</p>}
    <section className="scientific-job-bar" aria-label="Scientific job status">
      <strong>Managed jobs</strong>
      {!jobs.length ? <span className="scientific-job-idle">No jobs in this profile. Opening this workspace does not run a recipe.</span> : jobs.map(job => {
        const started = Date.parse(job.startedAtUtc ?? '')
        const duration = job.state === 'running' && Number.isFinite(started) ? Math.max(job.durationMs, clock - started) : job.durationMs
        const elapsed = `${Math.floor(duration / 60000)}:${String(Math.floor(duration / 1000) % 60).padStart(2, '0')}`
        return <div className="scientific-job-summary" key={job.jobId}>
          <div className="scientific-job-info">
          <span className={`scientific-job-state ${job.state === 'running' ? 'running' : ''}`}>{job.state}</span>
          <span className="scientific-job-name" title={`${job.runtimeId} / ${job.recipeId}`}>{job.runtimeId} / {job.recipeId}</span>
          <span className="scientific-job-stage" role="status">{job.stage || job.state}</span>
          <time aria-label="Elapsed time">{elapsed}</time>
          </div>
          <button disabled={job.state !== 'running'} onClick={() => native.send(job.runtimeId, 'stop', { jobId: job.jobId })}>Stop</button>
          <button onClick={() => native.send(job.runtimeId, 'open-log', { jobId: job.jobId })}>Open log</button>
          <button disabled={!createScientificProfiles(hostRoot, 'windows-native').some(profile => profile.id === job.runtimeId && runtimeSections(profile.kind, profile.execution).includes('Artifacts'))} onClick={() => showArtifacts(job.runtimeId)}>View artifacts</button>
        </div>
      })}
    </section>
    <div className="scientific-runtime-grid">
      <aside className="scientific-runtime-inventory" aria-label="Scientific runtime inventory">
        <label>Environment<select aria-label="Scientific execution environment" value={execution} onChange={event => { setExecution(event.target.value as RuntimeExecution); setSection('State'); setHistoryComparison([]); setCopyStatus('') }}>{Object.entries(executionNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <p className="scientific-runtime-note">{execution === 'windows-native' ? report ? `Recorded installation report from ${report.generatedAt}. This is historical inventory, not live operation qualification.` : 'Candidate native paths. Load a local report to see recorded installation and probe evidence.' : execution === 'wsl' ? 'SageMath has explicit state and exact factorization tests. Selecting a runtime does not start WSL.' : 'Adapter planned. Selecting it does not start Docker.'}</p>
        {profiles.map(profile => { const inventory = report?.runtimes.find(item => item.id === profile.id); const live = native.jobs[profile.id]; const supported = !!scientificPlugin(profile.kind)?.configuredBackends.includes(execution); return <button key={profile.id} className={`scientific-runtime-item ${runtime.kind === profile.kind ? 'selected' : ''}`} aria-pressed={runtime.kind === profile.kind} onClick={() => { setRuntimeKind(profile.kind); setSection(activeSection === 'Workbench' && (profile.kind === 'cgal' || profile.kind === 'vtk') ? 'Workbench' : 'State'); setHistoryComparison([]); setHistoryFocus(null); setCopyStatus('') }}><strong>{profile.name}</strong><span>{runtimeEvidenceLabel({ configured: supported, loading: reportLoading, loadError: reportError, recordedState: inventory?.state, version: inventory?.version, edited: !!overrides[profile.id], managedJobState: live?.state })}{supported && profile.id === 'cgal-win-conda' && matrixLabel ? ` / ${matrixLabel}` : ''}</span><small>{profile.id}</small></button> })}
      </aside>
      <section className="scientific-runtime-detail" aria-label={`${runtime.name} runtime details`}>
        <div className="scientific-runtime-detail-heading"><div><h2>{runtime.name} / {executionNames[execution]}</h2><code>{runtime.id}</code></div><span className="scientific-runtime-status">{runtimeEvidenceLabel({ configured, loading: reportLoading, loadError: reportError, recordedState: observed?.state, version: observed?.version, edited, managedJobState: native.jobs[runtime.id]?.state })}{configured && runtime.id === 'cgal-win-conda' && matrixLabel ? ` / ${matrixLabel}` : ''}</span></div>
        <nav className="scientific-runtime-sections" aria-label="Scientific runtime sections">{availableSections.map(name => <button key={name} className={activeSection === name ? 'selected' : ''} aria-pressed={activeSection === name} onClick={() => { setSection(name); setCopyStatus('') }}>{name}</button>)}</nav>
        <div className="scientific-runtime-section">
          {activeSection === 'Workbench' && configured && (runtime.kind === 'cgal' || runtime.kind === 'vtk') && <ScientificMeshWorkbench runtime={runtime} native={native} edited={edited} onHistory={jobId => { setHistoryFocus(jobId ?? null); setSection('History') }} onBoolean={(a, b) => { setBooleanInputs({ a, b }); setRuntimeKind('cgal'); setSection('Boolean') }} />}
          {(activeSection === 'State' || activeSection === 'Tests' || activeSection === 'Commands') && configured && plugin?.commandView === 'sage' && <ScientificSagePanel native={native} />}
          {activeSection === 'State' && !configured && <><h3>Not configured</h3><p>No managed {runtime.name} adapter is registered for {executionNames[execution]}. Select a configured environment to view its probes and tests.</p></>}
          {activeSection === 'State' && configured && plugin?.commandView !== 'sage' && <><h3>Readiness evidence</h3>{observed ? <><p>Recorded checks for <code>{observed.environmentRoot}</code>. {edited && 'These describe the installed environment, not your edited definition.'}</p><ul className="scientific-runtime-checks">{observed.checks.map(check => <li key={check.id}><span>{check.name}<code>{check.detail}</code></span><small>{check.state} / {check.durationMs} ms</small></li>)}</ul><p>Python {observed.pythonVersion ?? 'unknown'} / {observed.architecture ?? 'unknown architecture'}.{plugin?.sdk && <> C++ compile: {observed.sdk?.compilation ?? 'not-tested'} / link: {observed.sdk?.linking ?? 'not-tested'}{runtime.kind === 'vtk' ? ` / offscreen rendering: ${observed.sdk?.rendering ?? 'not-tested'}` : ''}.</>}</p></> : <p>No installation inventory is loaded. A managed probe may provide narrower evidence below.</p>}<details><summary>Planned acceptance checks</summary><ul className="scientific-runtime-checks">{checks.map(check => <li key={check.id}><span>{check.name}</span><small>Not checked</small></li>)}</ul></details>{plugin?.sdk && <p className="scientific-runtime-note">Run tools/Inspect-ScientificRuntimes.ps1 explicitly, then Load local report. A package import or installed SDK files do not establish a successful C++ build or rendering readiness.</p>}</>}
          {activeSection === 'Environment' && <><h3>Candidate environment definition</h3><p>Paths are editable for this session only. They do not create environments or change PATH.</p><div className="scientific-runtime-fields">{([['environmentRoot', 'Environment root'], ['executable', 'Executable / Python'], ['compiler', 'Compiler'], ['cmake', 'CMake'], ['sdkRoot', 'C++ SDK / vcpkg root']] as const).filter(([field]) => plugin?.sdk || (field !== 'compiler' && field !== 'cmake' && field !== 'sdkRoot')).map(([field, name]) => <label key={field}>{name}<input aria-label={`Scientific ${name}`} value={runtime[field] ?? ''} placeholder="Not configured" onChange={event => patchProfile(field, event.target.value)} spellCheck={false} /></label>)}</div><p className="scientific-runtime-note">Inherited environment variables are neither read nor displayed; persistent overrides and validation belong to the runtime-profile slice.</p><button onClick={copyProfile}>Copy profile definition</button></>}
          {activeSection === 'Commands' && plugin?.commandView === 'mesh' && <>
  {plugin?.labProbe && (
    <div className="scientific-lab-probe">
      <button type="button" onClick={() => void native.send(runtime.id, "lab-probe")}>Probe in runtime-lab</button>
      <span>Runs in an isolated process. Follow its managed job or open History for the result.</span>
    </div>
  )}{plugin?.sdk && <ScientificReadiness profileId={profileId ?? ""} runtimeId={runtime.id} observed={observed} native={native} />}
<ScientificRecipePanel runtime={runtime} native={native} edited={edited} onArtifacts={() => setSection('Artifacts')} /></>}
          {activeSection === 'Boolean' && plugin?.integrationView === 'cgal' && <ScientificBooleanPanel runtime={runtime} native={native} edited={edited} initialAId={booleanInputs.a} initialBId={booleanInputs.b} onArtifacts={() => setSection('Artifacts')} onHistory={() => setSection('History')} onPrepare={() => setSection('Integration')} onCompare={(original, rerun) => { setHistoryComparison([original, rerun]); native.send('', 'history'); setSection('History') }} />}
          {activeSection === 'Tests' && (plugin?.testView === 'cgal' || plugin?.testView === 'vtk') && <ScientificCapabilityCoverage runtime={runtime} native={native} edited={edited} observed={observed} />}
          {activeSection === 'Tests' && (plugin?.testView === 'candidate' || plugin?.testView === 'sage') && <ScientificAdditionalCoverage runtime={runtime} observed={observed} native={native} />}
          {activeSection === 'Tests' && plugin?.testView === 'cgal' && <ScientificTestMatrix runtime={runtime} native={native} edited={edited} math3dRepositoryPath={math3dRepo?.path ?? null} />}
          {activeSection === 'Tests' && plugin?.testView !== 'cgal' && plugin?.testView !== 'sage' && <><h3>Capability acceptance tests</h3><ul className="scientific-runtime-checks">{runtime.healthChecks.map(check => <li key={check.id}><span>{check.name}{check.capability && <code>{check.capability}</code>}</span><small>Planned / not run</small></li>)}</ul><p>Tests must emit machine-readable results, logs, resolved versions, and geometry artifact references. No imported code runs by selecting a test.</p></>}
          {activeSection === 'Catalog' && configured && plugin?.catalogTests && <ScientificMath3DTestCatalog native={native} runtimeId={runtime.id} tests={plugin.catalogTests} onHistory={() => setSection('History')} />}
          {activeSection === 'Benchmarks' && <><h3>Reproducible benchmarks</h3><p>No benchmark runs. The runner will record input size, runtime/tool versions, hardware metadata, duration, and output validity before timings can be compared.</p><button disabled title="Benchmark recipes follow the managed runner">Run benchmark</button></>}
          {activeSection === 'Packages' && <><h3>Package provenance</h3>{observed ? <div className="scientific-runtime-package-scroll"><table><thead><tr><th>Package</th><th>Version</th><th>Build</th><th>Source</th></tr></thead><tbody>{observed.packages.map((item, index) => <tr key={`${item.name}:${index}`}><td>{item.name}</td><td>{item.version}</td><td>{item.build}</td><td>{item.source}</td></tr>)}</tbody></table></div> : <p>No package inventory loaded.</p>}{runtime.id === 'gmsh-win-conda' && <p className="scientific-runtime-note">Install / repair Gmsh uses this profile's workspace root and a local Conda installation. It installs Gmsh, its Python binding, CMake, Ninja, NumPy and SciPy in a dedicated environment, then refreshes the inventory.</p>}{plugin?.sdk && <><p>Explicit install-missing workflow: <code>tools/Install-ScientificRuntimes.ps1 -WorkspaceRoot &lt;workspace&gt; -CondaExecutable &lt;conda.exe&gt; -PublishToLauncher</code></p><p className="scientific-runtime-note">Creates separate devshell-cgal/devshell-vtk environments. Existing MATH3D environments and system PATH are unchanged; environments with all required packages are not upgraded.</p></>}</>}
          {activeSection === 'Artifacts' && plugin?.artifactView === 'mesh' && <><ScientificArtifacts runtime={runtime} native={native} /><button disabled={!math3dProject || !math3dRepo} onClick={() => { if (math3dProject && math3dRepo) window.dispatchEvent(new CustomEvent('devshell.workspace.open', { detail: { kind: 'files', projectId: math3dProject.id, repositoryId: math3dRepo.id } })) }}>Open MATH3D files</button></>}
          {activeSection === 'Matrix' && <ScientificRuntimeMatrix profiles={matrixProfiles} report={report} native={native} onOpenProvider={openMatrixProvider} onOpenRun={openMatrixRun} />}
          {activeSection === 'History' && <ScientificHistory key={runtime.id} native={native} runtimeId={runtime.id} focusRunId={historyFocus} comparisonSeed={historyComparison} showComparisonPresets={plugin?.comparisonPresets} />}
          {activeSection === 'Integration' && plugin?.integrationView === 'cgal' && <><ScientificInspectSelection native={native} onHistory={() => setSection('History')} /><ScientificMath3DIntegration runtime={runtime} native={native} edited={edited} onHistory={() => setSection('History')} /><ScientificMath3DManagedJob native={native} onHistory={() => setSection('History')} /><h3>MATH3D execution contract</h3><p>This is a request-schema preview, not a submitted job. Worker transport must consume structured requests/results, not parse terminal presentation.</p><pre>{JSON.stringify(contract, null, 2)}</pre><button onClick={copyProfile}>Copy profile definition</button><p>Outputs include exit state, duration, resolved versions, validated capabilities, diagnostics, log references, and scoped artifact references.</p></>}
          {activeSection === 'Integration' && plugin?.integrationView === 'unconfigured' && <><h3>{runtime.name} / MATH3D integration</h3><p>Not configured. No MATH3D worker contract or artifact import suite is registered for this provider.</p></>}
          {(activeSection === 'State' || activeSection === 'Environment') && configured && plugin?.sdk && <>
<ScientificReadiness profileId={profileId ?? ""} runtimeId={runtime.id} observed={observed} native={native} />
<ScientificEnvironmentInspector runtime={runtime} observed={observed} report={report} native={native} edited={edited} matrixSummary={runtime.id === 'cgal-win-conda' ? matrixSummary : undefined} matrixState={matrixResult?.state} />
</>}
          {activeSection === 'Environment' && observed && plugin?.sdk && <details><summary>Installed tools / SDK evidence</summary><pre>{JSON.stringify({ environmentRoot: observed.environmentRoot, executable: observed.executable, compiler: report?.compiler, sdk: observed.sdk, tools: observed.tools }, null, 2)}</pre></details>}
          {copyStatus && <p role="status">{copyStatus}</p>}
        </div>
        <footer className="scientific-runtime-capabilities"><strong>Declared capabilities / evidence-specific, not blanket readiness</strong><div>{runtime.capabilities.map(capability => { const recorded = configured && observed?.validatedCapabilities?.includes(capability); const managed = configured && native.jobs[runtime.id]?.result?.validatedCapabilities?.includes(capability); return <code key={capability}>{capability} / {!configured ? 'not configured' : edited ? 'definition edited / evidence stale' : managed ? 'managed job reported' : recorded ? 'installation report claim' : 'not validated'}</code> })}</div></footer>
      </section>
    </div>
  </main>
}
