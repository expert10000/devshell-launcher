# Typed stage workspace v1

The CGAL Workbench can run the same bounded typed journey one stage at a time. The versioned [stage catalog](../schemas/scientific-typed-stage-actions.v1.json) fixes the next operation, required parent and input role, and declared outputs. The existing one-click Boolean → MATH3D journey remains available.

Each action starts from a saved, successful parent run. The launcher verifies the parent's source snapshot, its registered input hash, the original distinct-input Boolean and both closed-topology validation records. It copies every registered parent output into a new run before starting the next worker. A changed artifact or stale source fails preflight beside the stage button. Failed or cancelled runs have no successful output registration and cannot become a parent.

| Stage | Selected input | Recorded result |
|---|---|---|
| Gmsh | Boolean OBJ surface | Tetrahedral `volume.msh` and independently extracted `boundary.obj`; the launcher checks positive 3D cells and volume plus `BooleanVolume` 3D and `InputBoundary` 2D physical groups. Mesh size is fixed at 0.5 mm in v1. |
| VTK | The exact registered Gmsh boundary OBJ | VTP surface analysis, topology, area, enclosed volume and a hash-checked PNG preview. VTK analyzes the extracted boundary, not tetrahedral cells. |
| SciPy | The exact registered VTK VTP | Surface area with squared unit, world frame, tolerance and VTP hash. |
| MATH3D | The exact registered SciPy measurement | Converted OBJ, typed provenance, document, resource, M3DM export, independent product verification and new-process cold reopen. |

Every intermediate run has recipe `scientific.typed-stage`, a `typedStage` record with the parent run ID and original Boolean source identity, and its own History entry. The final MATH3D run has recipe `scientific.typed-journey` and the same `typedJourney` result shape as the one-click path, so the existing relation verifier can check the complete artifact chain. The UI shows a selected stage's geometry or image on demand, with units and hashes beside its metrics. Opening a saved stage is read-only.

This v1 catalog contains one operation per stage. Changing CGAL or VTK Workbench operations uses their separate versioned operation catalog. Additional meshing sizes, algorithms or numeric measurements need their own guarded catalog version and new desktop, broker and product evidence before promotion.

The live desktop acceptance script exercises both paths, changed-file rejection between Gmsh and VTK, stage records, cancellation and cold reopen. The six-capability release and typed bundle must be rebuilt at the merged source HEAD after this source change.
