# SageMath and Jupyter focus

Updated: 2026-11-30. Scientific mesh runtime expansion is paused. The signed six-capability release at `7f3ea09` remains historical evidence when source changes.

## Verified baseline

- SageMath 9.5 in Ubuntu WSL exposes `/usr/bin/sage -python`. The bounded exact worker accepts rational addition, polynomial factorization, matrix solving, and the fixed Q(√2) inspection. Its nine positive and rejection cases passed live after the transport learned this distribution layout. This is L3 scope, not L5–L9 or broker promotion.
- The Jupyter Python at `G:\master\.venvs\devshell-jupyter\Scripts\python.exe` has JupyterLab 4.6.3, Notebook 7.6.2, and ipykernel 7.3.0. DevShell's `desktop-five` profile passed authenticated Jupyter open, process restart, and explicit reopen. Saved browser tabs remained token-free. The acceptance runner now accepts the profile, interpreter, and workspace paths explicitly.

## Next delivery

1. **Sage exact Workbench — bounded slice delivered on this branch.** The four versioned operations run as managed jobs with typed inputs, results, diagnostics, Stop, artifacts, and History. Arbitrary Sage/Python expressions remain outside this surface.
2. **Jupyter notebook contract — fixed slice delivered on this branch.** One pinned kernel executes one fixed notebook; saved output, interpreter, packages, source, and kernel command have independent hash verification. The real DevShell panel path passed, and a changed saved notebook was rejected.
3. **Typed handoff — fixed rational slice delivered on this branch.** A live Sage 1/3 + 1/6 result enters the notebook as typed data. The saved notebook cold verifier rechecks exact 1/2 reconstruction and its Sage request relation. This does not imply general exact-value interchange.
4. **History verification — delivered on this branch.** Opening a saved handoff reruns the read-only notebook verifier with the Jupyter interpreter configured in the active profile. History reports current, stale, or unknown notebook evidence, and Sage's suite fingerprint includes the runner, kernel handoff code, worker, and template.
5. **Cancellation evidence — delivered.** The live desktop check stops a second managed notebook action, confirms its final state is cancelled, and checks that no artifacts were promoted. The same run checks a zero-denominator Sage rejection.
6. **Desktop restart recovery — delivered and checked live.** A durable pending journal records the desktop process identity before the managed notebook action starts. On the next History load, an interrupted run is recorded as cancelled with zero promoted artifacts. The owned-process desktop check terminates DevShell during a handoff, restarts it, verifies the recovered History result, and then verifies a fresh handoff. Run `pwsh -File tools/Run-Sage-Jupyter-Restart-Acceptance.ps1` on the prepared Windows host. The recovery contract also runs in CI.
7. **Polynomial notebook handoff — delivered and checked live.** The existing bounded Sage polynomial factor worker now enters a separate pinned Jupyter notebook. Its exact rational factors reconstruct the source polynomial in the notebook and in the cold verifier, with request, source, environment, and output hashes. The real x² − 1 desktop run and saved History check passed. This is the `polynomial.factor` domain at degree one to six, with one live fixture; it does not extend the quadratic-field or matrix notebook path.
8. **Matrix notebook handoff — delivered and checked live.** A separate pinned notebook accepts unique rational `matrix.solve` results up to 6×6. Exact `A × x = b` reconstruction and elimination prove the request relation and uniqueness in both the notebook and cold verifier. The desktop check covers a 2×2 example, a rational 3×3 example, and a singular rejection; it verifies History and a saved deterministic evidence archive.
9. **Next qualification gates.** Add broker transport and further exact-domain fixtures. Publish only operation-specific support reached by live evidence.

The existing Jupyter notebooks and Sage L3 records remain useful examples. They do not imply a qualified cross-product handoff.
