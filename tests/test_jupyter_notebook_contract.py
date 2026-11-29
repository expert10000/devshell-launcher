import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile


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
    replay_artifact = replay_dir / "replay/executed.ipynb"
    replay_artifact.write_bytes(replay_artifact.read_bytes() + b" ")
    expect_rejected(lambda: contract.verify_replay(replay_dir), "Executed notebook changed")
    print("PASS: cold service restart reproduces outputs and rejects replay tampering")

    source.write_text(source.read_text(encoding="utf-8").replace("Fraction(1, 2)", "Fraction(2, 2)"), encoding="utf-8")
    expect_rejected(lambda: contract.verify(manifest_path), "Notebook source changed")
    print("PASS: environment drift and saved artifact/source tampering rejected")
