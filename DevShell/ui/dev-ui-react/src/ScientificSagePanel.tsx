import type { useScientificRuntime } from './useScientificRuntime'
import { useState } from 'react'

const examples: Record<string, string> = {
  'rational.add': '{"left":{"numerator":"1","denominator":"3"},"right":{"numerator":"1","denominator":"6"}}',
  'polynomial.factor': '{"coefficients":[{"numerator":"-1","denominator":"1"},{"numerator":"0","denominator":"1"},{"numerator":"1","denominator":"1"}]}',
  'matrix.solve': '{"matrix":[[{"numerator":"2","denominator":"1"},{"numerator":"1","denominator":"1"}],[{"numerator":"1","denominator":"1"},{"numerator":"1","denominator":"1"}]],"rhs":[{"numerator":"5","denominator":"1"},{"numerator":"3","denominator":"1"}]}',
  'number-field.quadratic.inspect': '{"radicand":"2","primes":["2","3","7"]}'
}

export function ScientificSagePanel({ native }: { native: ReturnType<typeof useScientificRuntime> }) {
  const [operation, setOperation] = useState('rational.add')
  const [parameters, setParameters] = useState(examples['rational.add'])
  const [inputError, setInputError] = useState('')
  const [jupyterPython, setJupyterPython] = useState('')
  const [sageResultPath, setSageResultPath] = useState('')
  const job = native.jobs['sage-wsl']
  const running = job?.state === 'running'
  const exact = job?.recipeId === 'sage.exact.v1' ? job.result as unknown as { result?: unknown; diagnostics?: { code?: string; message?: string }[]; state?: string } | undefined : undefined
  const handoff = job?.recipeId === 'sage.notebook-handoff' ? job.result as unknown as { result?: unknown; hashes?: Record<string, string>; sageRunId?: string; state?: string } | undefined : undefined
  const runExact = () => {
    try {
      if (parameters.length > 8192) throw new Error('Parameters exceed the 8 KiB limit.')
      const value = JSON.parse(parameters)
      if (!value || Array.isArray(value) || typeof value !== 'object') throw new Error('Parameters must be a JSON object.')
      setInputError('')
      native.send('sage-wsl', 'sage-recipe', { recipeId: 'sage.exact.v1', operation, parameters: value })
    } catch (error) { setInputError(error instanceof Error ? error.message : 'Invalid parameters.') }
  }
  return <section className="scientific-lab-probe" aria-label="SageMath WSL checks">
    <h3>SageMath on WSL Ubuntu</h3>
    <div className="scientific-lab-probe" aria-label="Bounded Sage exact result panel">
      <h4>Exact calculation</h4>
      <p>Choose a versioned operation. Integer and rational values are typed data; expressions and code are not accepted. The fixed field case covers only Q(√2) and primes 2, 3, 7.</p>
      <label>Operation <select value={operation} onChange={event => { setOperation(event.target.value); setParameters(examples[event.target.value]); setInputError('') }}>{Object.keys(examples).map(id => <option key={id} value={id}>{id}</option>)}</select></label>
      <label>Typed parameters <textarea aria-label="Sage typed parameters" rows={5} value={parameters} onChange={event => setParameters(event.target.value)} /></label>
      <button type="button" disabled={native.pending || native.busy} onClick={runExact}>Run exact calculation</button>
      {inputError && <p role="alert">{inputError}</p>}
      {exact && <section aria-label="Sage typed result"><strong>{exact.state ?? job?.state}</strong>{exact.result != null && <pre>{JSON.stringify(exact.result, null, 2)}</pre>}{exact.diagnostics?.map((item, index) => <p key={index}>{item.code}: {item.message}</p>)}</section>}
      <h4>Execute in pinned Jupyter notebook</h4>
      <p>The pinned handoff accepts the verified 1/3 + 1/6 rational fixture, bounded polynomial factors, or a unique rational matrix solution. It checks source and request hashes, reconstructs the exact result in one fixed notebook cell, and saves the executed notebook for cold verification.</p>
      <label>Jupyter Python <input aria-label="Jupyter Python path" value={jupyterPython} onChange={event => setJupyterPython(event.target.value)} placeholder="Absolute path to Jupyter Python" /></label>
      <label>Sage result <input aria-label="Sage result path" value={sageResultPath || (job?.recipeId === 'sage.exact.v1' && job.state === 'succeeded' ? `${job.outputDirectory}\\exact\\results.json` : '')} onChange={event => setSageResultPath(event.target.value)} placeholder="Absolute path to a verified Sage result" /></label>
      <button type="button" disabled={native.pending || native.busy || !jupyterPython.trim()} onClick={() => native.send('sage-wsl', 'sage-recipe', { recipeId: 'sage.notebook-handoff', parameters: { jupyterPython: jupyterPython.trim(), sageResultPath: sageResultPath.trim() || (job?.recipeId === 'sage.exact.v1' ? `${job.outputDirectory}\\exact\\results.json` : '') } })}>Run Sage → Jupyter handoff</button>
      {handoff && <section aria-label="Jupyter handoff result"><strong>{handoff.state ?? job?.state}</strong>{handoff.result != null && <pre>{JSON.stringify(handoff.result, null, 2)}</pre>}{handoff.hashes && <p>Executed notebook SHA-256: <code>{handoff.hashes['executed.ipynb']}</code></p>}{handoff.sageRunId && <p>Sage run: <code>{handoff.sageRunId}</code></p>}</section>}
    </div>
    <p>Run an explicit installation check, exact factorization, or the fixed exact-algebra qualification suite. The suite checks rational arithmetic, polynomial factors, matrix solving, and Q(√2) prime splitting with expected rejections. A cold WSL start may take a minute.</p>
    <div className="scientific-runtime-header-actions">
      <button type="button" disabled={native.pending || native.busy} onClick={() => native.send('sage-wsl', 'sage-recipe', { recipeId: 'sage.version' })}>Check Sage installation</button>
      <button type="button" disabled={native.pending || native.busy} onClick={() => native.send('sage-wsl', 'sage-recipe', { recipeId: 'sage.factor-smoke' })}>Test exact factorization</button>
      <button type="button" disabled={native.pending || native.busy} onClick={() => native.send('sage-wsl', 'sage-recipe', { recipeId: 'sage.qualify-exact' })}>Qualify exact Sage cases</button>
      <button type="button" disabled={!running} onClick={() => native.send('sage-wsl', 'stop', { jobId: job?.jobId })}>Stop</button>
    </div>
    {job && <><p role="status">{job.recipeId}: {job.state} / {job.stage ?? 'queued'} / {Math.round(job.durationMs / 1000)} s</p>
      {job.error && <p role="alert">{job.error}</p>}
      <pre aria-label="SageMath test log">{job.log || 'Waiting for WSL output…'}</pre>
      {job.state !== 'running' && <button type="button" onClick={() => native.send('', 'history')}>Load test history</button>}
    </>}
  </section>
}
