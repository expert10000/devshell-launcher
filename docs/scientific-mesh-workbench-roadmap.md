# Scientific mesh workbench roadmap

Updated 2026-11-28. The [six-capability and typed journey release](https://github.com/expert10000/devshell-launcher/releases/tag/scientific-six-typed-c9e09d9) passed at source `c9e09d96992ebf0e7c576fdcbe4e06abdb66b655`, with pulled MATH3D `12e87f93d6d50737553fd3c229b8863481336c60`. Its signed six-capability and typed bundles were downloaded and independently verified. This Workbench result-flow change moves source beyond that release; support at the new HEAD requires fresh qualification. The Workbench selects an object, operation, managed job, and verified result; installed algorithms and arbitrary imports acquire no qualification through this UI.

## Release closure record

The six-capability run at `447c1ca` completed managed desktop and broker gates for inspection, orientation repair, remesh, hole repair, volume, and VTK read. Its checkpoint and coexistence record are source-pinned, and the MATH3D consumer identity is pinned to `12e87f93`. The signed ZIP, release matrix and reproducibility report passed offline verification. This records the release at the qualified source commit; later roadmap and code commits move main forward and therefore do not make the prior qualification current for later source.

The source-pinned [downloadable bundle](https://github.com/expert10000/devshell-launcher/releases/download/scientific-six-447c1ca7bf22/six-capability-e81cd6e407241fa443c37ae70d4b9c94d17fa049152577ca0887482fcccf41b3.zip) has SHA-256 `e81cd6e407241fa443c37ae70d4b9c94d17fa049152577ca0887482fcccf41b3`; its manifest SHA-256 is `738932a5c43f4e1ae6656d937d8d5de12e1b97f53d5c3f9eb87bf99bf7996c7e`. The independent verifier returned `verified-historical-evidence` and `signature: trusted` after download.

## Product shape

Use the **Workbench** tab in DevShell Scientific Runtimes, with the selected provider visible in the left rail. The tab keeps one profile, one cancel action, and the existing History/artifact checks. The tested MATH3D consumer checkout is pinned to `12e87f93`; newer MATH3D commits require renewed consumer evidence. DevShell converts a verified OBJ/VTP result into MATH3D's bounded OBJ intake, embeds source run and consumer identity in the Mesh document origin, then checks document, resource and M3DM reload.

The workbench has **Object** (registered local copy, hash, format and validation), **Operation** (provider, feature, parameters, scope and run/cancel), **Result** (synchronized input/output 3D layers, focused metrics, diagnostics, log and artifact hashes), and a read-only **Typed journey** review. The review loads the latest saved CGAL Boolean → Gmsh → VTK → SciPy → MATH3D run, groups its measurements and hashed artifacts by stage, and previews saved geometry or the VTK image on request. It identifies source drift and never starts a worker while opening. Starting the journey remains an explicit Continue action in Boolean or History; failed preflight appears beside that action. Switching operations preserves the selected object and states when its format is unsupported. Failed or cancelled runs do not advertise successful geometry.

## Provider and operation contract

| Provider | First operations in the workbench | Boundary |
|---|---|---|
| CGAL | Validate, guarded isotropic remesh, orientation repair, bounded hole fill | Existing `cgal-recipe` adapter and OBJ output; closed/open input rules shown per operation |
| VTK | Inspect, simplify, compute normals | Existing `recipe` adapter and VTP output; topology and auto-orientation restrictions shown per operation |
| Gmsh | Next: registered surface and volume generation | Separate dimensional input and cell-preserving output; never present a boundary surface as the volume result |
| Python/SciPy, SageMath | Next: typed numeric or exact-result workspace panels | No mesh operation is implied by the provider being installed |

The versioned `schemas/scientific-workbench-operations.v1.json` is shared by the UI and native validator. Native allowlists, dataset hashes, output paths, timeouts and owned process cancellation remain authoritative. Capability labels distinguish **available action**, **qualified scope**, **current evidence**, and **unsupported input**. The manual provider choice and inspection ranking abstention remain explicit.

## Delivery sequence

1. **Live desktop slice — done.** CGAL and VTK import, preview, operation, rejection, cancellation, restart, and History were exercised at `a485cb0`; the recovery fix loads saved objects and result links. See `docs/scientific-mesh-workbench-live-acceptance.md`.
2. **Bounded object intake — done for this scope.** VTK registers OBJ/STL/PLY/VTP as hashed copies; VTP uses the v1 safe XML/base64 PolyData policy. CGAL retains OFF, with an explicit preview limitation. Format errors appear before Run and malformed VTP is rejected before registration. See `docs/scientific-workbench-intake-policy.v1.md`.
3. **Typed operations and result review — v1 done.** UI and launcher read one versioned catalog. Worker guards remain narrower; result review shows topology and counts beside synchronized before/after views. Quality and normal-array analysis, export, and operation presets remain future scoped features.
4. **MATH3D handoff — implemented and accepted at `46067b6`.** A managed action reads a verified saved Workbench result, converts bounded OBJ/VTP geometry, binds source and MATH3D Git identity, and reloads the saved Mesh document and M3DM. Desktop and broker gates passed, and a signed portable bundle verified offline for that source commit.
5. **Six-capability release at `447c1ca` — closed for that source.** Desktop, broker, product, benchmark, report, signed publication, and independent offline verification passed. The released ZIP is source-pinned; later source commits require renewed qualification before support is current.
6. **Typed cross-provider journey — contract started.** The v1 journey contract requires two distinct registered source hashes, independent topology validation, CGAL Boolean, Gmsh, VTK, SciPy, pulled MATH3D, save/export and a new-process cold reopen. The offline artifact verifier checks stage order, content hashes, units, coordinate frame, generation, source and consumer identity, and parent links. It does not grant capability support without live gates. See `docs/scientific-typed-journey.v1.md`.
7. **Operation implementation — local, managed, and broker candidate gates passed in draft branches.** A bounded Boolean OBJ to tetrahedral Gmsh bridge retains dimensional and physical-group meaning; its actual tetrahedral boundary is extracted for VTK. The typed VTK worker saves topology, area, volume, VTP and an offscreen preview; SciPy records a corresponding area and tolerance. A live local smoke passed two distinct registered CGAL Boolean sources through Gmsh → VTK → SciPy → pulled MATH3D, then saved and reopened the Mesh document and export in another process. The managed action verifies the saved Boolean parent and closed-topology inputs, owns and cancels downstream processes, and saves History artifacts. Live desktop acceptance covered restart, rejection, and cancellation; HTTP broker acceptance covered transport, rejection, tampering, cancellation, and blocked promotion. See [release gate](scientific-typed-journey-release-gate.md).
8. **Installed journey release closure — done at `c9e09d9`.** Six desktop and broker L9 gates, the installed DevShell journey, pulled MATH3D cold reopen, signed portable bundles, and independent offline verification passed. The [published release](https://github.com/expert10000/devshell-launcher/releases/tag/scientific-six-typed-c9e09d9) pins its exact source and consumer identities. This record is historical after the Workbench result-flow change.
9. **Workbench journey result flow — implementation at this source.** Show Gmsh, VTK, SciPy and MATH3D measurements and artifacts in Workbench, with previews on request. Display preflight rejection beside Continue in Boolean and History. Live desktop acceptance and a new current-HEAD release remain required after merge.

## Acceptance before calling this complete

- Import/select an object, switch CGAL/VTK operations, run and cancel from DevShell, then reopen each result through History.
- Verify the same input/output hash and geometry counts in the 3D and textual views; reject changed artifacts and invalid parameter or format combinations.
- Exercise a successful output, an expected rejection, cancellation, restart, and saved-document reload in the real desktop app.
- Keep qualified class boundaries and ranking abstention visible. Do not promote support based on an attractive preview or an unverified worker result.

The local `ScientificArtifactChecks` suite passed 183 checks through the shared catalog and provider handoff allowlist. Live runs are recorded in the Workbench evidence notes. The `c9e09d9` release verified 163 six-capability payloads and 27 typed journey payloads with trusted signatures. Run the current-HEAD release gates again after source or MATH3D consumer drift; a screenshot or historical bundle does not promote newer source support.
