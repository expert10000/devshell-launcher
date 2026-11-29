# Bounded Sage → Jupyter handoff

The DevShell Sage panel runs four typed exact operations through the managed WSL adapter. It accepts JSON parameters under the worker's version 1 limits; Sage/Python source text is never evaluated from the panel. The job saves the worker request, typed result, source fingerprint, and content hashes in History. Stop cancels the owned adapter process.

The first notebook path accepts a succeeded `rational.add` result for 1/3 + 1/6 only. Choose the absolute Jupyter Python path in the panel, then run the handoff from the completed Sage result. DevShell saves the fixed notebook source, copied typed Sage request/result, pinned kernel command, executed notebook, hashes, and environment identity. The saved notebook is inert until this explicit action. The runner verifies the `1/2` result again after reopening the saved notebook; it never executes code from the Sage result.

From a prepared checkout, run and verify independently:

```powershell
& 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe' tools\sage_jupyter_handoff.py run --sage-result '<Sage run>\exact\results.json' --output-root '<fresh output folder>' --run-id '<run id>'
& 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe' tools\sage_jupyter_handoff.py verify --output-root '<output folder>'
```

The verifier rejects changed notebook, Sage input, kernel command, worker, runner, template, interpreter, or package identities. History runs this read-only verifier with the interpreter configured in the selected profile and shows current, stale, or unknown notebook evidence. The live acceptance script `tests/sage-jupyter-panel-ui-checks.mjs` exercises accepted exact input, notebook handoff, History verification, independent saved-document verification, and a zero-denominator rejection. This is bounded fixture evidence; it does not qualify arbitrary notebooks, general Sage expressions, or L5–L9 Sage support.
