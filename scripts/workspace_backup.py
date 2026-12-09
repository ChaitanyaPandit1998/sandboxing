#!/usr/bin/env python3
"""Operator-only scheduled backup and offline restore for bounded workspaces."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import uuid

from manage_codex_session import AGENT, RUNTIME, Worker, WorkerError
from workspace_export import MAX_ARCHIVE_BYTES, archive_workspace, validate_archive
from workspace_lifecycle import require_idle
from workspace_storage import checked_volume

DEFAULT_STATE = Path.home() / '.local/state/gvisor-poc-worker'
ARCHIVE_NAME = re.compile(r'workspace-[0-9TZ-]+-([a-f0-9]{64})\.tar')
RESTORE_PROGRAM = """
set -eu
cd /workspace
test -z "$(find . -mindepth 1 -maxdepth 1 -print -quit)"
stage=$(mktemp -d .restore.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
tar --extract --file=- --directory="$stage" --no-same-owner --no-same-permissions
mv -T --no-clobber -- "$stage" restored
test ! -e "$stage"
"""


def private_directory(directory):
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise WorkerError('backup_directory_must_be_private')


def save_backup(directory, data):
    private_directory(directory)
    digest = hashlib.sha256(data).hexdigest()
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    archive = directory / f'workspace-{timestamp}-{digest}.tar'
    with tempfile.NamedTemporaryFile(dir=directory, prefix='.backup-') as temporary:
        temporary.write(data)
        temporary.flush()
        os.fsync(temporary.fileno())
        os.link(temporary.name, archive, follow_symlinks=False)
        directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    return {'archive': archive.name, 'bytes': len(data), 'sha256': digest}


def read_backup(archive):
    private_directory(archive.parent)
    match = ARCHIVE_NAME.fullmatch(archive.name)
    if not match:
        raise WorkerError('backup_filename_invalid')
    fd = os.open(archive, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_size > MAX_ARCHIVE_BYTES):
            raise WorkerError('backup_file_invalid')
        data = stream.read(MAX_ARCHIVE_BYTES + 1)
    if hashlib.sha256(data).hexdigest() != match[1]:
        raise WorkerError('backup_checksum_mismatch')
    validate_archive(data)
    return data


def restore_backup(worker, data):
    if checked_volume(worker) is None:
        raise WorkerError('workspace_not_found')
    require_idle(worker)
    name = 'poc-workspace-restore-' + uuid.uuid4().hex
    command = [
        'docker', 'run', '--interactive', '--name', name, '--pull=never',
        '--label', worker.label, '--label', 'poc.purpose=workspace-restore',
        '--runtime='+RUNTIME, '--network=none', '--read-only', '--user=10001:10001',
        '--cpus=1', '--memory=128m', '--pids-limit=32', '--cap-drop=ALL',
        '--security-opt=no-new-privileges', '--mount',
        'type=volume,source='+worker.volume+',target=/workspace',
        '--entrypoint=/bin/bash', AGENT, '-c', RESTORE_PROGRAM,
    ]
    try:
        result = subprocess.run(command, input=data, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=45)
        if result.returncode:
            raise WorkerError('backup_restore_failed_or_target_not_empty')
    except subprocess.TimeoutExpired:
        raise WorkerError('backup_restore_timeout') from None
    finally:
        try:
            worker.docker('rm', '-f', name)
        except WorkerError:
            if worker.exists('container', name) is not None:
                raise WorkerError('workspace_probe_cleanup_failed') from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state-dir', type=Path, default=DEFAULT_STATE)
    parser.add_argument('--principal', required=True)
    action = parser.add_subparsers(dest='action', required=True)
    action.add_parser('backup').add_argument('directory', type=Path)
    action.add_parser('restore').add_argument('archive', type=Path)
    args = parser.parse_args()
    try:
        worker = Worker(args.state_dir, args.principal, 'member')
        if args.action == 'backup':
            private_directory(args.directory)
            with worker.locked():
                data = archive_workspace(worker)
            result = save_backup(args.directory, data)
        else:
            data = read_backup(args.archive)
            with worker.locked():
                restore_backup(worker, data)
            result = {'restored': True, 'path': 'restored', 'sha256': hashlib.sha256(data).hexdigest()}
    except (OSError, WorkerError) as exc:
        error = str(exc) if isinstance(exc, WorkerError) else 'backup_io_failed'
        print(json.dumps({'error': error}), file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
