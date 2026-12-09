import hashlib
import base64
import http.client
import importlib.util
import json
import os
import pathlib
import subprocess
import threading
import time
import unittest
from unittest.mock import patch
import uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('console', ROOT / 'scripts/serve_session_console.py')
console = importlib.util.module_from_spec(spec)
spec.loader.exec_module(console)
SID = 'a' * 32


class FakeAdapter:
    def __init__(self):
        self.reconciles = 0
        self.calls = []

    def run(self, action, *args):
        self.calls.append((action, args))
        if action == 'reconcile':
            self.reconciles += 1
        row = {'id': SID, 'state': 'ready', 'runtime': 'runsc-stable-20261109', 'created': 1}
        return {'health': {'active': True, 'stale': False, 'last_success': 1, 'error': None},
                'prepare-workspace-deletion': {'token':'b'*64,'owner':'local-pilot','expires':time.time()+60,'confirmation':'DELETE WORKSPACE','irreversible':True},
                'delete-workspace': {'deleted':True,'owner':'local-pilot','audit_id':1},
                'export-workspace': {'archive_base64':base64.b64encode(b'bounded-test-archive').decode()},
                'request-workspace-export': {'id':'a'*32,'owner':'member-one','state':'pending','expires':time.time()+900},
                'workspace-export-reviews': {'mode': 'operator', 'requests': [], 'more': False},
                'approve-workspace-export': {'state': 'approved'},
                'deny-workspace-export': {'state': 'denied'},
                'workspace': {'owner':'local-pilot','state':'retained','allocated_bytes':4096,'budget_bytes':5*1024**3,'hard_quota_enforced':False},
                'monitor': {'sampled_at': 1, 'allowed_hosts': ['auth.openai.com'], 'sessions': [], 'signals': []},
                'alert-rules': {'version':'pilot-review-v1','rules':[],'enforcement':'review_only','editable_in_ui':False,'automatic_session_stop':False},
                'alerts': {'alerts': [], 'counts': {'open':0,'acknowledged':0,'resolved':0},'last_collection':None,'collection_errors':0,'audit':[]},
                'security-events': {'events': [], 'next_before':None,'retention_days':30,'max_events':10000},
                'acknowledge-alert': {'id': SID, 'status':'acknowledged'}, 'resolve-alert': {'id': SID, 'status':'resolved'},
                'reconcile': {}, 'list': [row], 'create': row, 'stop': row,
                'authorize-attach': row, 'inspect': row, 'events': [{'sequence': 1, 'action': 'create', 'state': 'ready', 'at': 1}]}[action]


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.server = console.Server(('127.0.0.1', 0), FakeAdapter())
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.cookie = None
        self.csrf = None

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, path, method='GET', body=None, headers=None):
        values = dict(headers or {})
        if self.cookie:
            values.setdefault('Cookie', self.cookie)
        if method == 'POST':
            values.setdefault('Content-Type', 'application/json')
            values.setdefault('Origin', self.server.origin)
            if self.csrf:
                values.setdefault('X-POC-CSRF', self.csrf)
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=120)
        conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=values)
        response = conn.getresponse()
        data = response.read()
        status, response_headers = response.status, dict(response.getheaders())
        conn.close()
        return status, response_headers, data

    def bootstrap(self):
        status, headers, data = self.request('/api/bootstrap')
        self.assertEqual(status, 200)
        self.cookie = headers['Set-Cookie'].split(';')[0]
        self.csrf = json.loads(data)['csrf']
        return headers

    def test_authentication_required(self):
        self.assertEqual(self.request('/api/sessions')[0], 401)

    def test_workspace_deletion_requires_exact_consent_and_csrf(self):
        from unittest.mock import patch
        self.assertEqual(self.request('/api/workspace/deletion-prepare','POST',{})[0],403)
        self.bootstrap()
        self.assertEqual(self.request('/api/workspace/delete')[0],405)
        self.assertEqual(self.request('/api/workspace/deletion-prepare','POST',{'owner':'foreign'})[0],400)
        self.assertEqual(self.request('/api/workspace/deletion-prepare?owner=foreign','POST',{})[0],400)
        self.assertEqual(self.request('/api/workspace/delete','POST',{'token':'b'*64,'confirmation':'DELETE WORKSPACE'},headers={'X-POC-CSRF':'bad'})[0],403)
        for body in [{},{'token':'bad','confirmation':'DELETE WORKSPACE'},{'token':'b'*64,'confirmation':'delete'},{'token':'b'*64,'confirmation':'DELETE WORKSPACE','owner':'foreign'}]:
            self.assertEqual(self.request('/api/workspace/delete','POST',body)[0],400)
        status,headers,data=self.request('/api/workspace/deletion-prepare','POST',{})
        self.assertEqual(status,200);self.assertTrue(json.loads(data)['irreversible'])
        self.assertEqual(headers['Cache-Control'],'no-store')
        body={'token':'b'*64,'confirmation':'DELETE WORKSPACE'}
        self.assertEqual(self.request('/api/workspace/delete','POST',body)[0],200)
        self.assertEqual(self.server.adapter.calls[-1],('delete-workspace',('--confirmation-token','b'*64,'--confirmation','DELETE WORKSPACE')))
        for error in ['workspace_in_use','workspace_changed','workspace_confirmation_invalid']:
            with patch.object(self.server.adapter,'run',side_effect=RuntimeError(error)):
                self.assertEqual(self.request('/api/workspace/delete','POST',body)[0],409)

    def test_workspace_export_requires_authenticated_csrf_post(self):
        self.assertEqual(self.request('/api/workspace/export','POST',{})[0],403)
        self.bootstrap()
        self.assertEqual(self.request('/api/workspace/export')[0],405)
        self.assertEqual(self.request('/api/workspace/export','POST',{'owner':'foreign'})[0],400)
        self.assertEqual(self.request('/api/workspace/export?path=/','POST',{})[0],400)
        self.assertEqual(self.request('/api/workspace/export','POST',{},headers={'X-POC-CSRF':'bad'})[0],403)
        status,headers,data=self.request('/api/workspace/export','POST',{})
        self.assertEqual(status,200);self.assertEqual(data,b'bounded-test-archive')
        self.assertEqual(headers['Content-Type'],'application/x-tar')
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertEqual(headers['Content-Disposition'],'attachment; filename="workspace.tar"')
        self.assertEqual(self.server.adapter.calls[-1],('export-workspace',()))

    def test_workspace_export_review_request_is_owner_bound(self):
        path = '/api/workspace/export-request'
        self.assertEqual(self.request(path, 'POST', {})[0], 403)
        self.bootstrap()
        self.assertEqual(self.request(path)[0], 405)
        self.assertEqual(self.request(path, 'POST', {'owner':'foreign'})[0], 400)
        code, _, body = self.request(path, 'POST', {})
        self.assertEqual(code, 202)
        self.assertEqual(json.loads(body)['state'], 'pending')
        self.assertEqual(self.server.adapter.calls[-1], ('request-workspace-export', ()))
        with patch.object(self.server.adapter, 'run', side_effect=RuntimeError('workspace_export_approval_required')):
            self.assertEqual(self.request('/api/workspace/export', 'POST', {})[0], 403)

    def test_export_review_queue_and_decisions_require_trusted_identity(self):
        queue = '/api/workspace/export-reviews'
        decision = f'{queue}/{SID}'
        self.assertEqual(self.request(queue)[0], 401)
        self.bootstrap()
        code, headers, body = self.request(queue)
        self.assertEqual(code, 200)
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.assertEqual(json.loads(body)['mode'], 'operator')
        self.assertEqual(self.server.adapter.calls[-1], ('workspace-export-reviews', ()))
        calls = len(self.server.adapter.calls)
        self.assertEqual(self.request(queue + '?owner=foreign')[0], 400)
        self.assertEqual(self.request(queue, 'POST', {})[0], 405)
        self.assertEqual(self.request(decision)[0], 405)
        self.assertEqual(self.request(decision, 'POST', {'decision': 'approve'},
                                      headers={'X-POC-CSRF': 'bad'})[0], 403)
        for bad in ({}, {'decision': 'yes'}, {'decision': 'approve', 'reviewer': 'foreign'}):
            self.assertEqual(self.request(decision, 'POST', bad)[0], 400)
        self.assertEqual(len(self.server.adapter.calls), calls)
        for verb in ('approve', 'deny'):
            self.assertEqual(self.request(decision, 'POST', {'decision': verb})[0], 200)
            self.assertEqual(self.server.adapter.calls[-1], (f'{verb}-workspace-export', (SID,)))
        for error, expected in (('operator_required', 403),
                                ('workspace_export_self_review', 403),
                                ('workspace_export_review_invalid', 409)):
            with patch.object(self.server.adapter, 'run', side_effect=RuntimeError(error)):
                self.assertEqual(self.request(decision, 'POST', {'decision': 'approve'})[0], expected)

    def test_workspace_requires_auth_and_rejects_owner_selection_and_mutation(self):
        self.assertEqual(self.request('/api/workspace')[0],401)
        self.bootstrap()
        status, _, raw = self.request('/api/workspace')
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw)['allocated_bytes'],4096)
        self.assertEqual(self.server.adapter.calls[-1],('workspace',()))
        calls=len(self.server.adapter.calls)
        self.assertEqual(self.request('/api/workspace?owner=someone-else')[0],400)
        self.assertEqual(self.request('/api/workspace','POST',{})[0],405)
        self.assertEqual(len(self.server.adapter.calls),calls)

    def test_cookie_is_private_and_no_store(self):
        headers = self.bootstrap()
        self.assertIn('HttpOnly', headers['Set-Cookie'])
        self.assertIn('SameSite=Strict', headers['Set-Cookie'])
        self.assertEqual(headers['Cache-Control'], 'no-store')

    def test_host_rebinding_denied(self):
        self.assertEqual(self.request('/api/bootstrap', headers={'Host': 'attacker.invalid'})[0], 403)

    def test_cross_origin_and_cross_site_denied(self):
        self.assertEqual(self.request('/api/bootstrap', headers={'Origin': 'https://attacker.invalid'})[0], 403)
        self.assertEqual(self.request('/api/bootstrap', headers={'Sec-Fetch-Site': 'cross-site'})[0], 403)

    def test_csrf_required(self):
        self.bootstrap()
        self.csrf = None
        self.assertEqual(self.request('/api/sessions', 'POST', {'policy_id': console.POLICY})[0], 403)

    def test_policy_tampering_rejected(self):
        self.bootstrap()
        self.assertEqual(self.request('/api/sessions', 'POST', {'policy_id': console.POLICY, 'image': 'unapproved'}, {'Idempotency-Key': 'test-key-123'})[0], 400)

    def test_create_requires_idempotency(self):
        self.bootstrap()
        self.assertEqual(self.request('/api/sessions', 'POST', {'policy_id': console.POLICY})[0], 400)

    def test_create_and_stop(self):
        self.bootstrap()
        self.assertEqual(self.request('/api/sessions', 'POST', {'policy_id': console.POLICY}, {'Idempotency-Key': 'test-key-123'})[0], 201)
        self.assertEqual(self.request(f'/api/sessions/{SID}/stop', 'POST', {})[0], 200)
        self.assertEqual(self.request(f'/api/sessions/{SID}/stop')[0], 405)

    def test_terminal_handoff_is_fixed(self):
        self.bootstrap()
        status, _, data = self.request(f'/api/sessions/{SID}/terminal')
        self.assertEqual(status, 200)
        self.assertIn('manage_codex_session.py', json.loads(data)['attach'])
        self.assertNotIn('docker exec', data.decode())

    def test_invalid_session_and_path_traversal(self):
        self.bootstrap()
        self.assertEqual(self.request('/api/sessions/not-an-id')[0], 404)
        self.assertEqual(self.request('/docs/%2e%2e/.git/config')[0], 404)

    def test_static_assets_and_frame_policy(self):
        status, headers, data = self.request('/')
        self.assertEqual(status, 200)
        self.assertEqual(headers['X-Frame-Options'], 'DENY')
        self.assertIn(b'id="worker-indicator"', data)
        for path in ['/app.js', '/styles.css', '/console.css', '/docs/README.md']:
            self.assertEqual(self.request(path)[0], 200)

    def test_identity_is_bound_by_server_not_headers_or_body(self):
        self.assertEqual(self.request('/api/identity')[0],401)
        self.bootstrap()
        self.server.adapter.principal='member-a';self.server.adapter.role='member'
        status,_,body=self.request('/api/identity',headers={'X-Principal':'member-b','X-Role':'operator'})
        self.assertEqual(status,200)
        data=json.loads(body);self.assertEqual(data['principal'],'member-a');self.assertEqual(data['role'],'member')
        self.assertFalse(data['organization_sso'])
        self.assertEqual(self.request('/api/identity','POST',{'principal':'member-b'})[0],404)
        status,_,body=self.request('/api/sessions');self.assertEqual(json.loads(body)['quota'],2)

    def test_rules_are_authenticated_read_only_and_new_history_filters_valid(self):
        self.assertEqual(self.request('/api/alert-rules')[0],401)
        self.bootstrap()
        status,_,body=self.request('/api/alert-rules')
        self.assertEqual(status,200)
        self.assertFalse(json.loads(body)['automatic_session_stop'])
        self.assertEqual(self.request('/api/alert-rules','POST',{})[0],404)
        for kind in ['egress_burst','resource_pressure','sample_unavailable','collector_gap']:
            self.assertEqual(self.request('/api/security-events?kind='+kind)[0],200)

    def test_alert_actions_require_auth_csrf_and_fixed_body(self):
        self.assertEqual(self.request('/api/alerts')[0],401)
        self.assertEqual(self.request('/api/security-events')[0],401)
        self.bootstrap()
        self.assertEqual(self.request('/api/alerts')[0],200)
        for operation in ['acknowledge','resolve']:
            path = f'/api/alerts/{SID}/{operation}'
            self.assertEqual(self.request(path)[0],405)
            self.assertEqual(self.request(path,'POST',{}, {'X-POC-CSRF':'wrong'})[0],403)
            self.assertEqual(self.request(path,'POST',{'actor':'admin'})[0],400)
            self.assertEqual(self.request(path,'POST',{})[0],200)
        self.assertEqual(self.request('/api/alerts/not-id/resolve','POST',{})[0],404)

    def test_history_query_is_bounded_and_forwarded_as_arguments(self):
        self.bootstrap()
        self.assertEqual(self.request('/api/security-events?before=100&kind=egress_denied')[0],200)
        self.assertIn(('security-events',('--before','100','--kind','egress_denied')),self.server.adapter.calls)
        for query in ['before=-1','before=1%3Bwhoami','before=','before=1&before=2','kind=secret','limit=99999']:
            self.assertEqual(self.request('/api/security-events?'+query)[0],400)

    def test_monitor_requires_auth_and_is_read_only(self):
        self.assertEqual(self.request('/api/monitor')[0], 401)
        self.bootstrap()
        status, _, data = self.request('/api/monitor')
        self.assertEqual(status, 200)
        snapshot = json.loads(data)
        self.assertEqual(snapshot['sessions'], [])
        self.assertIn('recorded_timings', snapshot)
        self.assertEqual(self.request('/api/monitor', 'POST', {})[0], 404)

    def test_resident_health_is_returned(self):
        self.bootstrap()
        status, _, data = self.request('/api/sessions')
        self.assertEqual(status, 200)
        health = json.loads(data)['resident_cleanup']
        self.assertTrue(health['active'])
        self.assertFalse(health['stale'])
        self.assertIsNotNone(health['last_success'])

    def test_background_sweep_without_page_request(self):
        background = console.Server(('127.0.0.1', 0), FakeAdapter(), sweep_seconds=0.02)
        try:
            deadline = time.monotonic() + 2
            while background.cleanup_status['last_success'] is None and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertGreater(background.adapter.reconciles, 0)
            self.assertIsNotNone(background.cleanup_status['last_success'])
        finally:
            background.server_close()


@unittest.skipUnless(os.environ.get('POC_LIVE_CONSOLE') == '1', 'live Lima test explicitly enabled separately')
class LiveConsoleTests(unittest.TestCase):
    setUp = ConsoleTests.setUp
    tearDown = ConsoleTests.tearDown
    request = ConsoleTests.request
    bootstrap = ConsoleTests.bootstrap

    def test_live_worker_lifecycle(self):
        state = '/tmp/poc-console-api-test-' + uuid.uuid4().hex
        adapter = console.Adapter(state)
        self.server.adapter = adapter
        sid = None
        checks = {}
        try:
            self.bootstrap()
            create = lambda: self.request('/api/sessions', 'POST', {'policy_id': console.POLICY}, {'Idempotency-Key': 'live-api-create-123'})
            status, _, data = create(); self.assertEqual(status, 201)
            session = json.loads(data); sid = session['id']
            checks['created_login_ready'] = session['state'] == 'ready'
            checks['idempotent_create'] = json.loads(create()[2])['id'] == sid
            checks['listed'] = any(s['id'] == sid for s in json.loads(self.request('/api/sessions')[2])['sessions'])
            checks['inspect'] = json.loads(self.request(f'/api/sessions/{sid}')[2])['policy'] == console.POLICY
            checks['events'] = bool(json.loads(self.request(f'/api/sessions/{sid}/events')[2]))
            checks['terminal_handoff'] = sid in json.loads(self.request(f'/api/sessions/{sid}/terminal')[2])['login']
            # Inject an elapsed deadline; no one-hour wall-clock wait or active user data is involved.
            code = 'import sqlite3,sys,time; c=sqlite3.connect(sys.argv[1]+"/sessions.sqlite",timeout=30); c.execute("UPDATE sessions SET expires=? WHERE id=?",(time.time()-1,sys.argv[2])); c.commit()'
            subprocess.run(['limactl', 'shell', 'gvisor-poc', '--', 'python3', '-c', code, state, sid], check=True, capture_output=True)
            background = console.Server(('127.0.0.1', 0), adapter, sweep_seconds=0.1)
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    expired = json.loads(self.request(f'/api/sessions/{sid}')[2])
                    if expired['state'] == 'stopped' and background.cleanup_status['last_success'] is not None:
                        break
                    time.sleep(0.1)
                checks['background_expired_session'] = expired['state'] == 'stopped' and expired['stop_reason'] == 'expired'
                checks['background_sweep_recorded'] = background.cleanup_status['last_success'] is not None
            finally:
                background.server_close()
            checks['stopped'] = json.loads(self.request(f'/api/sessions/{sid}/stop', 'POST', {})[2])['state'] == 'stopped'
            checks['repeat_stop'] = json.loads(self.request(f'/api/sessions/{sid}/stop', 'POST', {})[2])['state'] == 'stopped'
            self.assertTrue(all(checks.values()), checks)
            print('LIVE_CHECKS ' + json.dumps(checks), flush=True)
        finally:
            if sid:
                adapter.run('stop', sid)
            namespace = hashlib.sha256(state.encode()).hexdigest()[:10]
            volume = f'poc-managed-{namespace}-pilot-workspace'
            command = ['limactl', 'shell', 'gvisor-poc', '--', 'docker']
            result = subprocess.run([*command, 'volume', 'inspect', volume], capture_output=True, text=True)
            if result.returncode == 0:
                self.assertEqual(json.loads(result.stdout)[0]['Labels']['poc.worker'], namespace)
                subprocess.run([*command, 'volume', 'rm', volume], capture_output=True, check=True)


if __name__ == '__main__':
    unittest.main()
