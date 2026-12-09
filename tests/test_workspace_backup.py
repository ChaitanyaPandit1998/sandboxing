import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from manage_codex_session import WorkerError
from workspace_backup import read_backup, save_backup


class WorkspaceBackupTests(unittest.TestCase):
    def test_round_trip_rejects_modified_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode='w') as tar:
                contents = b'backup check'
                info = tarfile.TarInfo('marker.txt')
                info.size = len(contents)
                tar.addfile(info, io.BytesIO(contents))

            data = stream.getvalue()
            archive = target / save_backup(target, data)['archive']
            self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
            self.assertEqual(read_backup(archive), data)
            archive.write_bytes(data[:-1] + b'x')
            with self.assertRaisesRegex(WorkerError, 'backup_checksum_mismatch'):
                read_backup(archive)

    def test_destination_must_be_private(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'shared'
            target.mkdir()
            target.chmod(0o755)
            with self.assertRaisesRegex(WorkerError, 'backup_directory_must_be_private'):
                save_backup(target, b'data')
            self.assertEqual(list(target.iterdir()), [])
