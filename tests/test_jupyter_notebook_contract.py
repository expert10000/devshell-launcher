import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile


repo = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("contract", repo / "tools/jupyter_notebook_contract.py")
contract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contract)


def expect_rejected(callback, message):
    try:
        callback()
    except ValueError as error:
        assert message in str(error), error
    else:
        raise AssertionError(f"Expected rejection: {message}")


with tempfile.TemporaryDirectory(prefix="devshell-jupyter-contract-") as temporary:
    root = Path(temporary)
    source = root / "source.ipynb"
    shutil.copyfile(repo / "JupyterWorkspace/notebooks/04_reproducible_contract.ipynb", source)
    manifest_path = contract.run(source, root / "evidence")
    manifest = contract.verify(manifest_path)
    assert manifest["schema"] == "devshell.jupyter.notebook.v2"
    assert (root / "evidence/source.ipynb").is_file()
    assert manifest["kernel"] == "python3"
    assert manifest["environment"]["interpreter"] == str(Path(sys.executable).resolve())
    executed = json.loads((root / "evidence/executed.ipynb").read_text(encoding="utf-8"))
    output = "".join(
        "".join(item.get("text", ""))
        for cell in executed["cells"] for item in cell.get("outputs", [])
        if item.get("output_type") == "stream"
    )
    assert "sum=1\n" in output
    assert "sha256=" in output
    print("PASS: pinned interpreter and saved deterministic outputs")

    original_artifact = (root / "evidence/executed.ipynb").read_bytes()
    (root / "evidence/executed.ipynb").write_bytes(original_artifact + b" ")
    expect_rejected(lambda: contract.verify(manifest_path), "Executed notebook changed")
    (root / "evidence/executed.ipynb").write_bytes(original_artifact)

    original_manifest = manifest_path.read_text(encoding="utf-8")
    altered_manifest = json.loads(original_manifest)
    altered_manifest["environment"]["packages"]["ipykernel"] = "0.0.0"
    manifest_path.write_text(json.dumps(altered_manifest), encoding="utf-8")
    expect_rejected(lambda: contract.verify(manifest_path), "package inventory changed")
    manifest_path.write_text(original_manifest, encoding="utf-8")

    replay_dir = root / "replay-evidence"
    contract.accept(source, root, replay_dir)
    contract.verify_replay(replay_dir)
    archive = root / "replay-evidence.zip"
    repeat_archive = root / "repeat.zip"
    assert contract.bundle(replay_dir, archive) == contract.bundle(replay_dir, repeat_archive)
    assert contract.verify_bundle(archive)["cell_outputs_sha256"] == contract.verify_replay(replay_dir)["cell_outputs_sha256"]
    assert contract.inspect_run(replay_dir)["state"] == "verified"
    altered_archive = root / "altered.zip"
    with zipfile.ZipFile(archive) as original, zipfile.ZipFile(altered_archive, "w") as altered:
        for item in original.infolist():
            data = original.read(item)
            if item.filename == "replay/executed.ipynb":
                data += b" "
            altered.writestr(item, data)
    expect_rejected(lambda: contract.verify_bundle(altered_archive), "Executed notebook changed")
    with zipfile.ZipFile(root / "extra-entry.zip", "w") as invalid:
        invalid.writestr("../outside", b"not allowed")
    expect_rejected(lambda: contract.verify_bundle(root / "extra-entry.zip"), "archive inventory changed")
    print("PASS: deterministic portable archive verifies and rejects changed or extra entries")

    saved_root = root / "saved-runs"
    saved_root.mkdir()
    older = saved_root / ("run-" + "0" * 32)
    latest = saved_root / ("run-" + "1" * 32)
    for index, directory in enumerate((older, latest)):
        shutil.copytree(replay_dir, directory)
        shutil.copyfile(archive, directory.with_suffix(".zip"))
        os.utime(directory, (1000 + index, 1000 + index))
    assert contract.verify_latest(saved_root)["run"] == str(latest.resolve())
    assert len(contract.saved_runs(saved_root)) == 2
    latest_record = json.loads((latest / "replay.json").read_text(encoding="utf-8"))
    latest_record["cell_outputs_sha256"] = "0" * 64
    (latest / "replay.json").write_text(json.dumps(latest_record), encoding="utf-8")
    assert contract.inspect_run(latest)["state"] == "invalid"
    expect_rejected(lambda: contract.verify_latest(saved_root), "Latest Jupyter contract run is invalid")
    assert contract.inspect_run(older)["state"] == "verified"
    print("PASS: saved-run inspection verifies archives and reports the latest invalid run")
    replay_artifact = replay_dir / "replay/executed.ipynb"
    original_replay_artifact = replay_artifact.read_bytes()
    replay_artifact.write_bytes(original_replay_artifact + b" ")
    expect_rejected(lambda: contract.verify_replay(replay_dir), "Executed notebook changed")
    replay_artifact.write_bytes(original_replay_artifact)
    print("PASS: cold service restart reproduces outputs and rejects replay tampering")

    source.write_text(source.read_text(encoding="utf-8").replace("Fraction(1, 2)", "Fraction(2, 2)"), encoding="utf-8")
    expect_rejected(lambda: contract.verify(manifest_path, check_current_source=True), "Current notebook source changed")
    contract.verify(manifest_path)
    source.unlink()
    contract.verify(manifest_path)
    contract.verify_replay(replay_dir)
    moved = root / "moved-evidence"
    shutil.copytree(replay_dir, moved)
    contract.verify_replay(moved)
    saved_source = root / "evidence/source.ipynb"
    saved_source.write_bytes(saved_source.read_bytes() + b" ")
    expect_rejected(lambda: contract.verify(manifest_path), "Saved notebook source changed")
    print("PASS: environment drift and saved source tampering rejected; moved evidence survives source removal")
