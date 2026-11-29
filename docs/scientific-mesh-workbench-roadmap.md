# Scientific mesh workbench roadmap

Updated 2026-11-29. The [staged six-capability and typed journey release](https://github.com/expert10000/devshell-launcher/releases/tag/scientific-six-staged-25cbf82) passed at source `25cbf826ef1ea42e1574562805c25d9fa7ce3521`, with pulled MATH3D `12e87f93d6d50737553fd3c229b8863481336c60`. Both signed bundles were downloaded and independently verified. Later source changes need fresh qualification; compare the source commit in the [latest release](https://github.com/expert10000/devshell-launcher/releases/latest) with `main` before claiming current support. The Workbench selects an object, operation, managed job, and verified result; installed algorithms and arbitrary imports acquire no qualification through this UI.

## Release closure record

The six-capability run at `447c1ca` completed managed desktop and broker gates for inspection, orientation repair, remesh, hole repair, volume, and VTK read. Its checkpoint and coexistence record are source-pinned, and the MATH3D consumer identity is pinned to `12e87f93`. The signed ZIP, release matrix and reproducibility report passed offline verification. This records the release at the qualified source commit; later roadmap and code commits move main forward and therefore do not make the prior qualification current for later source.

The source-pinned [downloadable bundle](https://github.com/expert10000/devshell-launcher/releases/download/scientific-six-447c1ca7bf22/six-capability-e81cd6e407241fa443c37ae70d4b9c94d17fa049152577ca0887482fcccf41b3.zip) has SHA-256 `e81cd6e407241fa443c37ae70d4b9c94d17fa049152577ca0887482fcccf41b3`; its manifest SHA-256 is `738932a5c43f4e1ae6656d937d8d5de12e1b97f53d5c3f9eb87bf99bf7996c7e`. The independent verifier returned `verified-historical-evidence` and `signature: trusted` after download.

## Product shape

Use the **Workbench** tab in DevShell Scientific Runtimes, with the selected provider visible in the left rail. The tab keeps one profile, one cancel action, and the existing History/artifact checks. The tested MATH3D consumer checkout is pinned to `12e87f93`; newer MATH3D commits require renewed consumer evidence. DevShell converts a verified OBJ/VTP result into MATH3D's bounded OBJ intake, embeds source run and consumer identity in the Mesh document origin, then checks document, resource and M3DM reload.

The workbench has **Object** (registered local copy, hash, format and validation), **Operation** (provider, feature, parameters, scope and run/cancel), **Result** (synchronized input/output 3D layers, focused metrics, diagnostics, log and artifact hashes), and a **Typed journey** workspace. It loads the latest saved CGAL Boolean → Gmsh → VTK → SciPy → MATH3D run, groups measurements and hashed artifacts by stage, and previews saved geometry or the VTK image on request. A second path runs Gmsh, VTK, SciPy and MATH3D as separate managed stages from verified saved parent artifacts. It identifies source drift and never starts a worker while opening. Starting the one-click journey remains an explicit Continue action in Boolean or History; failed preflight appears beside that action. Switching operations preserves the selected object and states when its format is unsupported. Failed or cancelled runs do not advertise successful geometry. See [typed stage workspace v1](scientific-typed-stage-workspace.v1.md).

## Provider and operation contract

| Provider | First operations in the workbench | Boundary |
|---|---|---|
| CGAL | Validate, guarded isotropic remesh, orientation repair, bounded hole fill | Existing `cgal-recipe` adapter and OBJ output; closed/open input rules shown per operation |
| VTK | Inspect, simplify, compute normals | Existing `recipe` adapter and VTP output; topology and auto-orientation restrictions shown per operation |
| Gmsh | Bounded Boolean-surface tetrahedral generation in the typed stage workspace | Separate 3D MSH and derived 2D boundary; v2 target sizes 0.35, 0.5, and 0.75 mm |
| Python/SciPy, SageMath | SciPy surface-area measurement in the typed stage workspace; broader numeric and exact panels remain scoped | The selected VTP hash, squared unit, frame and tolerance are checked; no other installed operation is implied |

The versioned `schemas/scientific-workbench-operations.v1.json` is shared by the UI and native validator. Native allowlists, dataset hashes, output paths, timeouts and owned process cancellation remain authoritative. Capability labels distinguish **available action**, **qualified scope**, **current evidence**, and **unsupported input**. The manual provider choice and inspection ranking abstention remain explicit.

## Delivery sequence

1. **Live desktop slice — done.** CGAL and VTK import, preview, operation, rejection, cancellation, restart, and History were exercised at `a485cb0`; the recovery fix loads saved objects and result links. See `docs/scientific-mesh-workbench-live-acceptance.md`.
2. **Bounded object intake — done for this scope.** VTK registers OBJ/STL/PLY/VTP as hashed copies; VTP uses the v1 safe XML/base64 PolyData policy. CGAL retains OFF, with an explicit preview limitation. Format errors appear before Run and malformed VTP is rejected before registration. See `docs/scientific-workbench-intake-policy.v1.md`.
3. **Typed operations and result review — v1 done.** UI and launcher read one versioned catalog. Worker guards remain narrower; result review shows topology and counts beside synchronized before/after views. Quality and normal-array analysis, export, and operation presets remain future scoped features.
4. **MATH3D handoff — implemented and accepted at `46067b6`.** A managed action reads a verified saved Workbench result, converts bounded OBJ/VTP geometry, binds source and MATH3D Git identity, and reloads the saved Mesh document and M3DM. Desktop and broker gates passed, and a signed portable bundle verified offline for that source commit.
5. **Six-capability release at `447c1ca` — closed for that source.** Desktop, broker, product, benchmark, report, signed publication, and independent offline verification passed. The released ZIP is source-pinned; later source commits require renewed qualification before support is current.
6. **Typed cross-provider journey — contract started.** The v1 journey contract requires two distinct registered source hashes, independent topology validation, CGAL Boolean, Gmsh, VTK, SciPy, pulled MATH3D, save/export and a new-process cold reopen. The offline artifact verifier checks stage order, content hashes, units, coordinate frame, generation, source and consumer identity, and parent links. It does not grant capability support without live gates. See `docs/scientific-typed-journey.v1.md`.
7. **Operation implementation — local, managed, and broker candidate gates passed in draft branches.** A bounded Boolean OBJ to tetrahedral Gmsh bridge retains dimensional and physical-group meaning; its actual tetrahedral boundary is extracted for VTK. The typed VTK worker saves topology, area, volume, VTP and an offscreen preview; SciPy records a corresponding area and tolerance. A live local smoke passed two distinct registered CGAL Boolean sources through Gmsh → VTK → SciPy → pulled MATH3D, then saved and reopened the Mesh document and export in another process. The managed action verifies the saved Boolean parent and closed-topology inputs, owns and cancels downstream processes, and saves History artifacts. Live desktop acceptance covered restart, rejection, and cancellation; HTTP broker acceptance covered transport, rejection, tampering, cancellation, and blocked promotion. See [release gate](scientific-typed-journey-release-gate.md).
8. **Installed journey release closure — done at `19ac26d`.** Six desktop and broker L9 gates, the installed DevShell journey, pulled MATH3D cold reopen, signed portable bundles, and independent offline verification passed. The [published release](https://github.com/expert10000/devshell-launcher/releases/tag/scientific-six-typed-19ac26d) pins its exact source and consumer identities.
9. **Workbench journey result flow — done at `19ac26d`.** Gmsh, VTK, SciPy and MATH3D measurements, hashes, previews and changed-file preflight errors are visible in Workbench. The release at that source passed live acceptance.
10. **Staged Workbench path — released at `25cbf82`.** A versioned catalog connects saved Boolean, Gmsh, VTK, SciPy and MATH3D actions with copied, verified parent artifacts. Merged-HEAD desktop, broker and MATH3D gates passed, including changed-file rejection, cancellation and cold reopen. The signed six-capability bundle carries 163 payloads, and the signed staged typed journey bundle carries 27; downloaded copies passed independent offline verification. The typed journey remains a candidate orchestration profile, not a seventh certified L9 capability.

## Next bounded expansion

1. **Implemented; current-HEAD release pending.** Publication measures build and verification stages and reuses verified sealed dependencies during report construction. Independent report and offline verification remain separate.
2. **Implemented; live gate required.** The Workbench creates deterministic cube and tetrahedron OBJ sources, validates registered copies with CGAL, records hash, millimetre unit and world frame, and selects distinct A/B content before Boolean.
3. **Implemented; live gate required.** The v2 stage catalog guards Gmsh target sizes and VTK preview styles; SciPy is deliberately restricted to surface area. Synchronized views compare the derived volume exterior and VTK surface. Interior tetrahedra remain a separate MSH artifact and textual count.
4. **Release gate.** Requalify the expanded scope at the final merged HEAD with managed primitive creation, changed-artifact rejection, cancellation, installed DevShell, broker and pulled MATH3D cold reopen. Publish signed portable evidence only after those gates pass.

## Acceptance before calling this complete

- Import/select an object, switch CGAL/VTK operations, run and cancel from DevShell, then reopen each result through History.
- Verify the same input/output hash and geometry counts in the 3D and textual views; reject changed artifacts and invalid parameter or format combinations.
- Exercise a successful output, an expected rejection, cancellation, restart, and saved-document reload in the real desktop app.
- Keep qualified class boundaries and ranking abstention visible. Do not promote support based on an attractive preview or an unverified worker result.

The local `ScientificArtifactChecks` suite passed 189 checks through the shared catalog and provider handoff allowlist. Live runs are recorded in the Workbench evidence notes. The `25cbf82` release verified 163 six-capability payloads and 27 typed journey payloads with trusted signatures. Run the current-HEAD release gates again after source or MATH3D consumer drift; a screenshot or historical bundle does not promote newer source support.
