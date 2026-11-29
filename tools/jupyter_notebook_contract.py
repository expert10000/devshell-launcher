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
import socket
import subprocess
import sys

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
    notebook = nbformat.read(source, as_version=4)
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
        "schema": "devshell.jupyter.notebook.v1",
        "source": str(source),
        "source_sha256": source_hash,
        "environment": environment(),
        "kernel": kernel,
        "artifacts": {
            "executed.ipynb": digest(artifact.read_bytes()),
            "cell_outputs": digest(canonical(output_record(executed))),
        },
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest_path


def verify(manifest_path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != "devshell.jupyter.notebook.v1":
        raise ValueError("Unknown notebook contract schema")
    if manifest["environment"] != environment():
        raise ValueError("Jupyter interpreter or package inventory changed")
    source = nbformat.read(Path(manifest["source"]), as_version=4)
    if digest(canonical(source_record(source))) != manifest["source_sha256"]:
        raise ValueError("Notebook source changed")
    artifact = manifest_path.parent / "executed.ipynb"
    if digest(artifact.read_bytes()) != manifest["artifacts"]["executed.ipynb"]:
        raise ValueError("Executed notebook changed")
    executed = nbformat.read(artifact, as_version=4)
    if digest(canonical(source_record(executed))) != manifest["source_sha256"]:
        raise ValueError("Executed notebook source differs")
    if digest(canonical(output_record(executed))) != manifest["artifacts"]["cell_outputs"]:
        raise ValueError("Cell outputs changed")
    return manifest


def accept(source, workspace, output_dir):
    source = source.resolve(strict=True)
    workspace = workspace.resolve(strict=True)
    source.relative_to(workspace)
    controller_path = Path(__file__).resolve().parents[1] / "BatchLauncher/service_control.py"
    spec = importlib.util.spec_from_file_location("devshell_service_control", controller_path)
    controller = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(controller)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    started = None
    try:
        started = controller.start(str(workspace), port, open_browser=False)
        if started["state"] != "running":
            raise RuntimeError(started["message"])
        manifest_path = run(source, output_dir)
    finally:
        if started and started["state"] == "running":
            stopped = controller.stop(str(workspace), port)
            if stopped["state"] != "stopped":
                raise RuntimeError(stopped["message"])
    subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "verify", "--manifest", str(manifest_path)],
        check=True,
    )
    return manifest_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--source", type=Path, required=True)
    run_parser.add_argument("--output-dir", type=Path, required=True)
    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument("--manifest", type=Path, required=True)
    accept_parser = subparsers.add_parser("accept")
    accept_parser.add_argument("--source", type=Path, required=True)
    accept_parser.add_argument("--workspace", type=Path, required=True)
    accept_parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "run":
        print(run(args.source, args.output_dir))
    elif args.action == "accept":
        print(f"Jupyter start, execute, save, stop, and cold verify passed: {accept(args.source, args.workspace, args.output_dir)}")
    else:
        verified = verify(args.manifest)
        print(f"Verified {verified['source']} and saved outputs")


if __name__ == "__main__":
    main()
