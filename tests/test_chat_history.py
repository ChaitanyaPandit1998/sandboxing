import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from chat_history import PREPARE


@unittest.skipUnless(shutil.which('node'), 'Node is required for the in-container migration program')
class ChatHistoryTests(unittest.TestCase):
    def test_records_survive_home_replacement_without_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            store = root / 'workspace' / '.sandbox-console' / 'chats'
            program = PREPARE.replace('/workspace/.sandbox-console/chats',str(store))
            first = root / 'first'
            codex = first / '.codex'
            (codex/'sessions').mkdir(parents=True)
            (codex/'sessions'/'conversation.jsonl').write_text('synthetic conversation')
            (codex/'session_index.jsonl').write_text('synthetic index\n')
            (codex/'auth.json').write_text('SYNTHETIC_PRIVATE_AUTH')
            (codex/'config.toml').write_text('SYNTHETIC_MCP_TOKEN')
            def prepare(home):
                subprocess.run(['node','-e',program],env={**os.environ,'HOME':str(home)},check=True,capture_output=True)
            prepare(first)
            prepare(first)
            self.assertTrue((codex/'sessions').is_symlink())
            self.assertEqual((store/'session_index.jsonl').read_text(),'synthetic index\n')
            shutil.rmtree(first)
            second = root/'second'
            prepare(second)
            self.assertEqual((second/'.codex/sessions/conversation.jsonl').read_text(),'synthetic conversation')
            self.assertFalse((second/'.codex/auth.json').exists())
            self.assertFalse((store/'auth.json').exists())
            self.assertFalse((store/'config.toml').exists())
