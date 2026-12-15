import json
import contextlib
import fcntl
import io
import pathlib
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from manage_codex_session import Worker, WorkerError
import managed_mcp as mcp


class ManagedMcpTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.worker = Worker(self.directory.name)
        self.sid = 'a' * 32
        self.worker.db.execute('INSERT INTO sessions(id,state,owner) VALUES(?,?,?)',
                               (self.sid,'ready','local-pilot'))
        self.worker.db.commit()

    def tearDown(self):
        self.worker.db.close()
        self.directory.cleanup()

    def test_default_and_owner_assignment_boundaries(self):
        self.assertEqual(mcp.configuration(self.worker,self.sid), '')
        grant = mcp.issue(self.worker,'filesystem',3600)
        mcp.bind(self.worker,self.sid)
        self.assertIn('--read-only',mcp.configuration(self.worker,self.sid))
        self.assertIn('--confine-roots',mcp.configuration(self.worker,self.sid))
        self.assertNotIn('api.githubcopilot.com',mcp.allowed_hosts(self.worker,self.sid))
        self.worker.principal = 'different-owner'
        self.assertEqual(mcp.assignments(self.worker),[])
        self.worker.role = 'member'
        with self.assertRaisesRegex(WorkerError,'operator_required'):
            mcp.issue(self.worker,'github',3600,'github_pat_'+'x'*30)
        with self.assertRaisesRegex(WorkerError,'session_not_found'):
            mcp.configuration(self.worker,self.sid)

    def test_github_secret_and_session_host_scope(self):
        token = 'github_pat_' + 'x'*30
        grant = mcp.issue(self.worker,'github',3600,token)
        mcp.bind(self.worker,self.sid)
        self.assertNotIn(token,json.dumps(mcp.assignments(self.worker)))
        self.assertEqual((self.worker.root/('mcp-token-'+grant['id'])).stat().st_mode & 0o777,0o600)
        self.assertIn('issues/readonly',mcp.configuration(self.worker,self.sid))
        self.assertIn('api.githubcopilot.com',mcp.allowed_hosts(self.worker,self.sid))
        with patch.object(self.worker,'stop') as stop:
            mcp.revoke(self.worker,grant['id'])
            stop.assert_called_once_with(self.sid,reason='mcp_grant_ended')
        self.assertFalse((self.worker.root/('mcp-token-'+grant['id'])).exists())
        with self.assertRaisesRegex(WorkerError,'mcp_grant_ended'):
            mcp.configuration(self.worker,self.sid)

    def test_expiry_stops_bound_session(self):
        grant = mcp.issue(self.worker,'filesystem',60)
        mcp.bind(self.worker,self.sid)
        with patch('managed_mcp.time.time',return_value=grant['expires']+1), patch.object(self.worker,'stop') as stop:
            mcp.enforce(self.worker)
            stop.assert_called_once_with(self.sid,reason='mcp_grant_ended')

    def test_invalid_profile_duration_and_uninstalled_image(self):
        for connector, seconds in [('unknown',3600),('filesystem',0),('filesystem',86401)]:
            with self.assertRaisesRegex(WorkerError,'invalid_mcp_grant'):
                mcp.issue(self.worker,connector,seconds)
        mcp.issue(self.worker,'filesystem',3600)
        mcp.bind(self.worker,self.sid)
        with self.assertRaisesRegex(WorkerError,'mcp_image_not_installed'):
            mcp.agent_image(self.worker,self.sid,'base')

    def test_private_token_prompt_does_not_block_reconciliation(self):
        from manage_codex_session import main
        def enter_token(prompt):
            with (self.worker.root / 'worker.lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return 'github_pat_' + 'x'*30
        argv = ['worker', '--state-dir', self.directory.name, 'grant-mcp', '--connector', 'github']
        with patch.object(sys, 'argv', argv), patch('manage_codex_session.Worker', return_value=self.worker), patch.object(sys.stdin, 'isatty', return_value=True), patch('getpass.getpass', side_effect=enter_token), contextlib.redirect_stdout(io.StringIO()):
            main()
        self.assertEqual(len(mcp.assignments(self.worker)), 1)

    def test_interrupted_grant_secret_is_cleaned_by_reconciler(self):
        orphan = self.worker.root / ('mcp-token-' + 'b'*32)
        orphan.write_text('SYNTHETIC_UNCOMMITTED_TOKEN')
        mcp.enforce(self.worker)
        self.assertFalse(orphan.exists())
