# Jupyter notebook contract

This first Jupyter extension runs a deterministic notebook with the configured
Python kernel and saves evidence for a later cold verification. It uses the
same `service_control.py` that DevShell uses for Jupyter lifecycle actions.
The acceptance command chooses a free loopback port, never opens a browser,
and stops only the server it started for this workspace.

In the modern DevShell profiles, run **Jupyter - Verify Notebook Contract**
from Jupyter Studio's quick tasks. Evidence is saved under
`%LOCALAPPDATA%\DevShellLauncher\jupyter-contract`.

From the repository root, set `$jupyterPython` to the Python executable used
by the selected DevShell profile, then run:

```powershell
$jupyterPython = 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe'
& $jupyterPython tools/jupyter_notebook_contract.py accept `
  --workspace JupyterWorkspace `
  --source JupyterWorkspace/notebooks/04_reproducible_contract.ipynb `
  --output-dir C:\jupyter-contract-evidence
```

The output directory contains `executed.ipynb` and `manifest.json`. The
manifest records the source hash, kernel, exact interpreter path, Python and
Jupyter package versions, saved notebook hash, and canonical cell output hash.
For a later read-only verification, run:

```powershell
& $jupyterPython tools/jupyter_notebook_contract.py verify `
  --manifest C:\jupyter-contract-evidence\manifest.json
```

Verification rejects changed source, environment, notebook, or outputs. The
manifest is a local consistency record, not a signed provenance record. The
acceptance command exercises DevShell's service controller and a Jupyter
kernel; UI open/reopen acceptance remains in
`tools/Run-Jupyter-Reopen-Acceptance.ps1`. Typed Sage result handoff is the
next independent Jupyter milestone.
