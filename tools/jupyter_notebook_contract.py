"""Execute and verify a small, reproducible Jupyter notebook artifact.

The runner and kernel must use the same Python interpreter. A manifest records
the source, environment, executed notebook, and canonical cell outputs so a
later process can verify the saved result without executing code again.
"""

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import uuid

import nbformat
from nbclient import NotebookClient


PACKAGES = ("jupyterlab", "notebook", "ipykernel", "nbclient", "nbformat")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def source_record(notebook):
    return {
        "kernel": notebook.metadata.get("kernelspec", {}).get("name"),
        "cells": [
            {"type": cell.cell_type, "source": cell.source}
            for cell in notebook.cells
        ],
    }


def output_record(notebook):
    return [
        {"cell": index, "outputs": json.loads(canonical(cell.get("outputs", [])).decode("utf-8"))}
        for index, cell in enumerate(notebook.cells)
        if cell.cell_type == "code"
    ]


def environment():
    return {
        "interpreter": str(Path(sys.executable).resolve()),
        "python": sys.version.split()[0],
        "packages": {package: importlib.metadata.version(package) for package in PACKAGES},
    }


def same_interpreter(left, right):
    return os.path.normcase(os.path.realpath(left)) == os.path.normcase(os.path.realpath(right))


def run(source, output_dir):
    source = source.resolve(strict=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    saved_source = output_dir / "source.ipynb"
    if source == saved_source.resolve():
        raise ValueError("Notebook source must be outside its evidence directory")
    for name in ("source.ipynb", "executed.ipynb", "manifest.json"):
        (output_dir / name).unlink(missing_ok=True)
    shutil.copyfile(source, saved_source)
    notebook = nbformat.read(saved_source, as_version=4)
    kernel = source_record(notebook)["kernel"]
    if not kernel:
        raise ValueError("Notebook must name a kernelspec")
    source_hash = digest(canonical(source_record(notebook)))

    # Check the actual kernel executable before accepting any notebook output.
    probe = nbformat.v4.new_code_cell("import sys; print(sys.executable)")
    notebook.cells.insert(0, probe)
    python_dir = str(Path(sys.executable).parent)
    old_path = os.environ.get("PATH", "")
    os.environ["PATH"] = python_dir + os.pathsep + old_path
    try:
        executed = NotebookClient(
            notebook, kernel_name=kernel, timeout=120,
            resources={"metadata": {"path": str(source.parent)}},
        ).execute()
    finally:
        os.environ["PATH"] = old_path
    probe_output = executed.cells.pop(0).outputs
    actual_python = "".join(item.get("text", "") for item in probe_output if item.output_type == "stream").strip()
    if not same_interpreter(actual_python, sys.executable):
        raise RuntimeError(f"Kernel interpreter differs from runner: {actual_python!r}")

    artifact = output_dir / "executed.ipynb"
    manifest_path = output_dir / "manifest.json"
    nbformat.write(executed, artifact)
    manifest = {
        "schema": "devshell.jupyter.notebook.v2",
        "source": str(source),
        "source_sha256": source_hash,
        "environment": environment(),
        "kernel": kernel,
        "artifacts": {
            "source.ipynb": digest(saved_source.read_bytes()),
            "executed.ipynb": digest(artifact.read_bytes()),
            "cell_outputs": digest(canonical(output_record(executed))),
        },
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest_path


def verify(manifest_path, *, check_current_source=False):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    schema = manifest.get("schema")
    if schema not in ("devshell.jupyter.notebook.v1", "devshell.jupyter.notebook.v2"):
        raise ValueError("Unknown notebook contract schema")
    if manifest["environment"] != environment():
        raise ValueError("Jupyter interpreter or package inventory changed")
    if schema == "devshell.jupyter.notebook.v2":
        source_path = manifest_path.parent / "source.ipynb"
        if digest(source_path.read_bytes()) != manifest["artifacts"]["source.ipynb"]:
            raise ValueError("Saved notebook source changed")
    else:
        source_path = Path(manifest["source"])
    source = nbformat.read(source_path, as_version=4)
    if digest(canonical(source_record(source))) != manifest["source_sha256"]:
        raise ValueError("Notebook source changed")
    if check_current_source:
        current = nbformat.read(Path(manifest["source"]), as_version=4)
        if digest(canonical(source_record(current))) != manifest["source_sha256"]:
            raise ValueError("Current notebook source changed")
    artifact = manifest_path.parent / "executed.ipynb"
    if digest(artifact.read_bytes()) != manifest["artifacts"]["executed.ipynb"]:
        raise ValueError("Executed notebook changed")
    executed = nbformat.read(artifact, as_version=4)
    if digest(canonical(source_record(executed))) != manifest["source_sha256"]:
        raise ValueError("Executed notebook source differs")
    if digest(canonical(output_record(executed))) != manifest["artifacts"]["cell_outputs"]:
        raise ValueError("Cell outputs changed")
    return manifest


def verify_replay(output_dir, *, check_current_source=False):
    output_dir = output_dir.resolve(strict=True)
    record = json.loads((output_dir / "replay.json").read_text(encoding="utf-8"))
    if record.get("schema") not in ("devshell.jupyter.replay.v1", "devshell.jupyter.replay.v2"):
        raise ValueError("Unknown notebook replay schema")
    manifests = (output_dir / "manifest.json", output_dir / "replay" / "manifest.json")
    if set(record.get("manifest_sha256", {})) != {"first", "second"}:
        raise ValueError("Notebook replay manifest inventory changed")
    for label, path in zip(("first", "second"), manifests):
        if digest(path.read_bytes()) != record["manifest_sha256"][label]:
            raise ValueError(f"{label} notebook manifest changed")
    first, second = (verify(path, check_current_source=check_current_source) for path in manifests)
    if first["source_sha256"] != second["source_sha256"] or first["environment"] != second["environment"]:
        raise ValueError("Notebook source or environment differs across runs")
    if record["schema"] == "devshell.jupyter.replay.v2":
        if first["artifacts"]["source.ipynb"] != second["artifacts"]["source.ipynb"]:
            raise ValueError("Notebook source bytes differ across runs")
        if record.get("source_file_sha256") != first["artifacts"]["source.ipynb"]:
            raise ValueError("Notebook replay source identity changed")
    if first["artifacts"]["cell_outputs"] != second["artifacts"]["cell_outputs"]:
        raise ValueError("Notebook outputs differ after service restart")
    if record.get("cell_outputs_sha256") != first["artifacts"]["cell_outputs"]:
        raise ValueError("Notebook replay output identity changed")
    return record


def accept(source, workspace, output_dir):
    source = source.resolve(strict=True)
    workspace = workspace.resolve(strict=True)
    source.relative_to(workspace)
    output_dir.mkdir(parents=True, exist_ok=False)
    controller_path = Path(__file__).resolve().parents[1] / "BatchLauncher/service_control.py"
    spec = importlib.util.spec_from_file_location("devshell_service_control", controller_path)
    controller = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(controller)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    def cycle(destination):
        started = None
        try:
            started = controller.start(str(workspace), port, open_browser=False)
            if started["state"] != "running":
                raise RuntimeError(started["message"])
            return run(source, destination)
        finally:
            if started and started["state"] == "running":
                stopped = controller.stop(str(workspace), port)
                if stopped["state"] != "stopped":
                    raise RuntimeError(stopped["message"])

    first_path = cycle(output_dir)
    second_path = cycle(output_dir / "replay")
    first, second = verify(first_path, check_current_source=True), verify(second_path, check_current_source=True)
    if first["artifacts"]["cell_outputs"] != second["artifacts"]["cell_outputs"]:
        raise ValueError("Notebook outputs differ after service restart")
    record = {
        "schema": "devshell.jupyter.replay.v2",
        "manifest_sha256": {"first": digest(first_path.read_bytes()), "second": digest(second_path.read_bytes())},
        "source_file_sha256": first["artifacts"]["source.ipynb"],
        "cell_outputs_sha256": first["artifacts"]["cell_outputs"],
    }
    (output_dir / "replay.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "verify-replay", "--output-dir", str(output_dir),
         "--check-current-source"],
        check=True,
    )
    return output_dir / "replay.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--source", type=Path, required=True)
    run_parser.add_argument("--output-dir", type=Path, required=True)
    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument("--manifest", type=Path, required=True)
    verify_parser.add_argument("--check-current-source", action="store_true")
    replay_parser = subparsers.add_parser("verify-replay")
    replay_parser.add_argument("--output-dir", type=Path, required=True)
    replay_parser.add_argument("--check-current-source", action="store_true")
    accept_parser = subparsers.add_parser("accept")
    accept_parser.add_argument("--source", type=Path, required=True)
    accept_parser.add_argument("--workspace", type=Path, required=True)
    destination = accept_parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--output-dir", type=Path)
    destination.add_argument("--output-root", type=Path)
    args = parser.parse_args()
    if args.action == "run":
        print(run(args.source, args.output_dir))
    elif args.action == "accept":
        output_dir = args.output_dir
        if args.output_root:
            args.output_root.mkdir(parents=True, exist_ok=True)
            output_dir = args.output_root / ("run-" + uuid.uuid4().hex)
        print(f"Jupyter start, execute, stop, restart, replay, and cold verify passed: {accept(args.source, args.workspace, output_dir)}")
    elif args.action == "verify-replay":
        verified = verify_replay(args.output_dir, check_current_source=args.check_current_source)
        print(f"Verified two saved notebook runs with output SHA-256 {verified['cell_outputs_sha256']}")
    else:
        verified = verify(args.manifest, check_current_source=args.check_current_source)
        print(f"Verified {verified['source']} and saved outputs")


if __name__ == "__main__":
    main()
