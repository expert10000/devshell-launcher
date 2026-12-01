"""Create a source-pinned, candidate Sage exact localhost broker profile."""

import argparse
import json
from pathlib import Path

from sage_exact_broker import CASES, SOURCES, SageExactBroker, sha
from source_snapshot import repository_snapshot


def create(args):
    source = Path(args.source_root).resolve(strict=True)
    python = Path(args.python).resolve(strict=True)
    snapshot = repository_snapshot(source)
    if snapshot['dirty']:
        raise ValueError('Commit Sage broker source before generating a profile.')
    config = {'schemaVersion': 1, 'profileKind': 'sage-exact', 'runtimeId': 'sage-wsl',
              'sourceRoot': str(source), 'jobsRoot': str(Path(args.jobs_root).resolve()),
              'python': str(python), 'pythonSha256': sha(python), 'distro': args.distro,
              'sourceCommit': snapshot['commit'],
              'sourceHashes': {name: sha(source / name) for name in SOURCES}}
    SageExactBroker(config).verify()
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'profile': str(output), 'sourceCommit': snapshot['commit'],
                      'candidateCases': len(CASES)}, separators=(',', ':')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--jobs-root', type=Path, required=True)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--distro', default='Ubuntu')
    parser.add_argument('--output', type=Path, required=True)
    create(parser.parse_args())
