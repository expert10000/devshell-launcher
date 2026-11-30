# Bounded Sage → Jupyter handoff

The DevShell Sage panel runs four typed exact operations through the managed WSL adapter. It accepts JSON parameters under the worker's version 1 limits; Sage/Python source text is never evaluated from the panel. The job saves the worker request, typed result, source fingerprint, and content hashes in History. Stop cancels the owned adapter process.

The notebook handoff accepts the succeeded `rational.add` 1/3 + 1/6 fixture, bounded `polynomial.factor` results of degree one to six, and unique `matrix.solve` results for rational square matrices of dimension one to six. The polynomial path independently multiplies typed factors; the matrix path checks the original request, reconstructs `A × x = b`, and proves uniqueness with exact elimination. Each operation uses its own pinned notebook and repeats its check in the cold verifier. The saved notebook is inert until the explicit handoff action; no Sage expression or code is read from the result.

From a prepared checkout, run and verify independently:

```powershell
& 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe' tools\sage_jupyter_handoff.py run --sage-result '<Sage run>\exact\results.json' --output-root '<fresh output folder>' --run-id '<run id>'
& 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe' tools\sage_jupyter_handoff.py verify --output-root '<output folder>'
& 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe' tools\sage_jupyter_handoff.py bundle --output-root '<output folder>' --archive '<outside output folder>\handoff.zip'
& 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe' tools\sage_jupyter_handoff.py verify-bundle --archive '<outside output folder>\handoff.zip'
```

The verifier rejects changed notebook, Sage input, kernel command, worker, runner, template, interpreter, or package identities. `bundle` creates a deterministic, bounded ZIP; `verify-bundle` checks its exact inventory and reopens the evidence in a temporary directory under the same pinned interpreter and source environment. History runs the read-only verifier with the interpreter configured in the selected profile and shows current, stale, or unknown notebook evidence. The live Windows checks are `tools/Run-Sage-Polynomial-Acceptance.ps1`, `tools/Run-Sage-Matrix-Acceptance.ps1`, and `tools/Run-Sage-Jupyter-Restart-Acceptance.ps1`. The live matrix fixtures cover the panel's 2×2 example and a rational 3×3 case, plus a singular rejection. The bounded contract permits dimensions one to six, but those have not all been qualified live. This does not qualify arbitrary notebooks, general Sage expressions, or L5–L9 Sage support.
