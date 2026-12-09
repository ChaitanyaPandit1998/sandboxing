"""Exercise worker approval state with isolated SQLite and synthetic storage."""
import hashlib
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from manage_codex_session import Worker, WorkerError
from workspace_export_approval import consume_export, export_reviews, inspect_export, request_export, review_export


class ExportApprovalTests(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.member = Worker(state.name, 'member-one', 'member')
        self.operator = Worker(state.name, 'reviewer', 'operator')
        self.other = Worker(state.name, 'member-two', 'member')
        for worker in (self.member, self.operator, self.other):
            self.addCleanup(worker.db.close)
        self.volume = {'Name': self.member.volume, 'CreatedAt': 'one', 'Driver': 'local',
                       'Labels': {'poc.worker': self.member.namespace,
                                  'poc.owner': hashlib.sha256(b'member-one').hexdigest()}}
        self.mock = patch.object(self.member, 'exists', return_value=self.volume)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        idle = patch.object(self.member, 'docker', return_value='')
        idle.start()
        self.addCleanup(idle.stop)

    def call(self, worker, operation, *args):
        with worker.locked():
            return operation(worker, *args)

    def approve(self):
        request = self.call(self.member, request_export)
        self.call(self.operator, review_export, request['id'], 'approved')
        return request

    def test_different_operator_and_single_use_with_audit(self):
        request = self.call(self.member, request_export)
        self.assertEqual(self.call(self.member, request_export)['id'], request['id'])
        self.assertEqual(self.call(self.operator, inspect_export, request['id']), request)
        with self.assertRaisesRegex(WorkerError, 'operator_required'):
            self.call(self.other, inspect_export, request['id'])
        with self.assertRaisesRegex(WorkerError, 'approval_required'):
            self.call(self.member, consume_export)
        with self.assertRaisesRegex(WorkerError, 'operator_required'):
            self.call(self.other, review_export, request['id'], 'approved')
        with patch.object(self.member, 'role', 'operator'), self.assertRaisesRegex(WorkerError, 'self_review'):
            self.call(self.member, review_export, request['id'], 'approved')
        self.call(self.operator, review_export, request['id'], 'approved')
        with self.assertRaisesRegex(WorkerError, 'approval_required'):
            self.call(self.other, consume_export)
        self.call(self.member, consume_export)
        with self.assertRaisesRegex(WorkerError, 'approval_required'):
            self.call(self.member, consume_export)
        rows = self.member.db.execute(
            "SELECT actor,outcome FROM authorization_audit WHERE target=? ORDER BY id",
            (request['id'],)).fetchall()
        self.assertEqual([tuple(row) for row in rows],
                         [('member-one', 'requested'), ('reviewer', 'approved'), ('member-one', 'used')])

    def test_queue_respects_role_owner_state_and_expiration(self):
        request = self.call(self.member, request_export)
        self.assertEqual(self.call(self.member, export_reviews), {'mode': 'member', 'request': request})
        self.assertEqual(self.call(self.other, export_reviews), {'mode': 'member', 'request': None})
        self.assertEqual(self.call(self.operator, export_reviews),
                         {'mode': 'operator', 'requests': [request], 'more': False})
        with patch.object(self.member, 'role', 'operator'):
            self.assertEqual(self.call(self.member, export_reviews)['requests'], [])
        with patch('workspace_export_approval.time.time', return_value=request['expires'] + 1):
            self.assertEqual(self.call(self.member, export_reviews)['request']['state'], 'expired')
            self.assertEqual(self.call(self.operator, export_reviews)['requests'], [])
        self.call(self.operator, review_export, request['id'], 'approved')
        self.assertEqual(self.call(self.member, export_reviews)['request']['state'], 'approved')
        self.assertEqual(self.call(self.operator, export_reviews)['requests'], [])
        self.call(self.member, consume_export)
        self.assertEqual(self.call(self.member, export_reviews)['request']['state'], 'used')

    def test_denial_and_expiry_block_export(self):
        request = self.call(self.member, request_export)
        self.call(self.operator, review_export, request['id'], 'denied')
        with self.assertRaisesRegex(WorkerError, 'review_invalid'):
            self.call(self.operator, review_export, request['id'], 'approved')
        with self.assertRaisesRegex(WorkerError, 'approval_required'):
            self.call(self.member, consume_export)
        approved = self.approve()
        with patch('workspace_export_approval.time.time', return_value=approved['expires']+1):
            with self.assertRaisesRegex(WorkerError, 'approval_required'):
                self.call(self.member, consume_export)

    def test_replaced_workspace_and_intervening_session_invalidate_scope(self):
        first = self.approve()
        self.volume['CreatedAt'] = 'two'
        with self.assertRaisesRegex(WorkerError, 'approval_required'):
            self.call(self.member, consume_export)
        second = self.approve()
        self.assertNotEqual(first['id'], second['id'])
        self.member.db.execute(
            'INSERT INTO sessions(id,state,created,owner) VALUES(?,?,?,?)',
            ('a'*32, 'stopped', 1, self.member.principal))
        self.member.db.commit()
        with self.assertRaisesRegex(WorkerError, 'approval_required'):
            self.call(self.member, consume_export)

    def test_audit_failure_rolls_back_consumption(self):
        self.approve()
        with patch('workspace_export_approval.audit', side_effect=sqlite3.OperationalError):
            with self.assertRaisesRegex(WorkerError, 'audit_unavailable'):
                self.call(self.member, consume_export)
        self.call(self.member, consume_export)

    def test_operator_export_needs_no_grant(self):
        self.call(self.operator, consume_export)


if __name__ == '__main__':
    unittest.main()
