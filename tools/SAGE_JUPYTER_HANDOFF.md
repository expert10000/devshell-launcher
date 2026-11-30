# Bounded Sage → Jupyter handoff

The DevShell Sage panel runs four typed exact operations through the managed WSL adapter. It accepts JSON parameters under the worker's version 1 limits; Sage/Python source text is never evaluated from the panel. The job saves the worker request, typed result, source fingerprint, and content hashes in History. Stop cancels the owned adapter process.

The notebook handoff accepts the succeeded `rational.add` 1/3 + 1/6 fixture and bounded `polynomial.factor` results of degree one to six. The polynomial path independently multiplies the typed rational factors in the pinned Python notebook and again in the cold verifier. It checks the original Sage request relation, factor multiplicities, source and artifact hashes, pinned kernel command, and interpreter identity. The saved notebook is inert until the explicit handoff action; no Sage expression or code is read from the result.

From a prepared checkout, run and verify independently:

```powershell
& 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe' tools\sage_jupyter_handoff.py run --sage-result '<Sage run>\exact\results.json' --output-root '<fresh output folder>' --run-id '<run id>'
& 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe' tools\sage_jupyter_handoff.py verify --output-root '<output folder>'
```

The verifier rejects changed notebook, Sage input, kernel command, worker, runner, template, interpreter, or package identities. History runs this read-only verifier with the interpreter configured in the selected profile and shows current, stale, or unknown notebook evidence. The live Windows checks are `tools/Run-Sage-Polynomial-Acceptance.ps1` for real polynomial factorization, notebook execution, and History, and `tools/Run-Sage-Jupyter-Restart-Acceptance.ps1` for interrupted rational handoff recovery. The polynomial fixture currently checked live is x² − 1; the bounded factor reconstruction contract covers other degree one to six results, but those have not all been qualified live. This does not qualify arbitrary notebooks, general Sage expressions, or L5–L9 Sage support.
