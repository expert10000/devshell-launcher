# Jupyter notebook contract

This Jupyter extension runs a deterministic notebook twice with the configured
Python kernel and saves evidence for a later cold verification. It uses the
same `service_control.py` that DevShell uses for Jupyter lifecycle actions.
The acceptance command chooses a free loopback port, never opens a browser,
and stops the workspace server after each run. It restarts the service before
the second run and requires identical canonical cell outputs.

In the modern DevShell profiles, run **Jupyter - Verify Notebook Contract**
from Jupyter Studio's quick tasks. Each invocation gets a separate `run-<id>`
folder under `%LOCALAPPDATA%\DevShellLauncher\jupyter-contract`, so concurrent
or repeated tasks cannot overwrite earlier evidence. The task prints its
evidence path and saves a ZIP archive beside that folder when it completes.

From the repository root, set `$jupyterPython` to the Python executable used
by the selected DevShell profile, then run:

```powershell
$jupyterPython = 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe'
& $jupyterPython tools/jupyter_notebook_contract.py accept `
  --workspace JupyterWorkspace `
  --source JupyterWorkspace/notebooks/04_reproducible_contract.ipynb `
  --output-root C:\jupyter-contract-evidence --bundle
```

The printed run directory contains the saved `source.ipynb`, `executed.ipynb`,
`manifest.json`, a second run under `replay/`, and `replay.json` linking the two
manifests. Each manifest records the source hash, kernel, exact interpreter
path, Python and Jupyter package versions, and saved notebook and output
hashes. For a later read-only verification, run:

```powershell
& $jupyterPython tools/jupyter_notebook_contract.py verify-replay `
  --output-dir C:\jupyter-contract-evidence\run-<id>
```

Verification uses the saved source copy and works after the original checkout
moves. Add `--check-current-source` to compare with the original source path
when it is still available. It rejects changed saved source, environment,
notebook, or outputs, as well as different outputs across the service restart.
Version 1 manifests remain readable. The manifest is a local consistency
record, not a signed provenance record. The
acceptance command exercises DevShell's service controller and a Jupyter
kernel; UI open/reopen acceptance remains in
`tools/Run-Jupyter-Reopen-Acceptance.ps1`. The fixed Sage result handoff is
separately covered by `tools/sage_jupyter_handoff.py`.

The ZIP beside a completed run contains exactly the two saved sources, two
executed notebooks, two manifests, and the replay record. Verify the archive
without manually extracting it:

```powershell
& $jupyterPython tools/jupyter_notebook_contract.py verify-bundle `
  --archive C:\jupyter-contract-evidence\run-<id>.zip
```

The archive has fixed member names, size limits, and no links or path traversal.
Its bytes are deterministic for a given run directory. Verification still
requires the same pinned Jupyter Python and package inventory; the archive is
portable across checkout paths, not a cross-environment qualification.

Use **Jupyter - Verify Latest Contract Run** in Jupyter Studio to inspect the
newest saved run and its archive. It fails when the newest run is incomplete or
invalid, leaving the evidence untouched. To inspect up to 20 recent runs from
a terminal, including failed verification reasons, run:

```powershell
& $jupyterPython tools/jupyter_notebook_contract.py list-runs `
  --output-root C:\jupyter-contract-evidence
```
