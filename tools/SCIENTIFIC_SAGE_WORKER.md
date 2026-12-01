# Sage exact worker (DS-SCI-016)

`scientific-sage-worker.py` implements four bounded exact operations through SageMath in WSL: `rational.add`, `polynomial.factor`, `matrix.solve`, and `number-field.quadratic.inspect`. The last operation is fixed to Q(√2) and primes 2, 3, and 7. `scientific-sage-wsl.py` is a Windows transport that discovers Sage in the selected WSL distribution, maps paths with `wslpath`, and runs the worker without a DevShell process. It uses a sibling Python in a Sage Conda environment or `sage -python` for distribution packages. Set `MATH3D_WSL_DISTRO` when the distribution is not `Ubuntu`.

```powershell
python tools/scientific-sage-wsl.py probe
$run = Join-Path $env:TEMP ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run | Out-Null
@{
  schemaVersion = 1
  runId = [guid]::NewGuid().ToString('N')
  runtimeId = 'sage-wsl'
  recipeId = 'sage.exact.v1'
  operation = 'rational.add'
  parameters = @{
    left = @{ numerator = '1'; denominator = '3' }
    right = @{ numerator = '1'; denominator = '6' }
  }
} | ConvertTo-Json -Depth 8 | Set-Content -Encoding utf8 (Join-Path $run 'request.json')
python tools/scientific-sage-wsl.py run --request (Join-Path $run 'request.json')
Get-Content (Join-Path $run 'results.json')
```

The adapter writes `worker-request.json` with the WSL working directory. A run has one immutable `results.json` and a bounded `full.log`; use a new directory for each request. The worker rejects unknown fields and operations, malformed exact values, zero denominators, zero leading coefficients, non-square or singular matrices, and oversized requests. Integers are decimal strings; rationals are canonical numerator/positive-denominator pairs in results. Polynomial coefficients are in ascending degree order. Matrix dimensions are 1–6, polynomial degree is 1–6, and source integer strings are at most 18 digits. No Python or Sage expression text is evaluated from the request.

The result repeats the versioned envelope and contains `state`, `exitCode`, `versions`, typed `result`, diagnostics with error codes, and no file artifacts. The adapter imposes a 120-second default timeout, kills its owned process tree on timeout or interruption, and saves a typed transport failure if WSL cannot run. The `probe` handshake reports the resolved Sage/Python executables and available operations.

In DevShell, **Qualify exact Sage cases** runs twelve fixed positive and rejection cases as one owned managed job. The saved result links each child request/result hash and source fingerprint to separate L3 records for rational addition, polynomial factorization, matrix solving, and the quadratic-field fixture. History verifies those child files and marks source or environment drift. The suite independently checks rational sums, polynomial reconstruction, matrix equations, field discriminant/basis, prime splitting and Galois order. These scoped L3 records do not grant L5–L9, broker discovery, or MATH3D promotion.

The v2 suite adds signed rational arithmetic, a repeated factor of `(x - 1)^2`, and a rational 3×3 matrix solution. On the prepared Windows/WSL host, `pwsh -File tools/Run-Sage-Qualification-Acceptance.ps1` runs all twelve cases from a clean source commit and retains child files, the suite result, and a source-pinned acceptance summary under `.scientific`. The runner accepts `-Python`, `-Distro`, and `-OutputRoot` overrides.

The separate candidate localhost broker profile exposes only these twelve fixed cases over the version 1 broker API. Run `pwsh -File tools/Run-Sage-Broker-Acceptance.ps1` on the prepared Windows/WSL host for source-pinned discovery and live HTTP acceptance. It checks seven positive jobs, five expected rejections, cancellation, artifact tampering and restart recovery. This candidate transport does not grant certified support or promotion; see [scientific-broker/README.md](scientific-broker/README.md).

For candidate reproducibility evidence, `pwsh -File tools/Run-Sage-Reproducibility-Acceptance.ps1` runs the full v2 suite twice in separate processes and then cold-verifies both saved trees. `scientific-sage-reproduce.py verify --record <reproducibility.json>` rechecks source, interpreter and case identities, saved hashes, exact results, rejection codes and agreement between runs. Its `.sha256` sidecar detects changes to the local record; it is not an authenticity signature. The record is candidate L4 evidence and does not create a managed L4 qualification or enable broker promotion.
