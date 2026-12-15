import copy
import importlib.util
import json
import pathlib
import sqlite3
import unittest
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('observability', ROOT / 'scripts/console_observability.py')
monitor = importlib.util.module_from_spec(spec); spec.loader.exec_module(monitor)


class MonitoringTests(unittest.TestCase):
    def test_gateway_output_never_exposes_extra_fields_or_counts_nonpolicy_lines(self):
        lines = '\n'.join([json.dumps({'event': 'tls_policy', 'decision': 'deny', 'reason': 'connect_authority', 'authorization': 'PRIVATE', 'url': 'PRIVATE'}),
                           json.dumps({'event': 'tls_policy', 'decision': 'allow', 'reason': 'connect_tls_http_match'}),
                           json.dumps({'event': 'tls_policy', 'decision': 'deny', 'reason': 'PRIVATE'}),
                           '504 PRIVATE', 'null', '[]', '{malformed'])
        result = monitor.decisions(lines)
        self.assertEqual(result['counts'], {'allow': 1, 'deny': 1})
        self.assertNotIn('PRIVATE', json.dumps(result))
        self.assertEqual(result['deny_reasons'], {'connect_authority': 1})

    def test_unavailable_resources_remain_unknown_and_failures_are_only_review_signals(self):
        db = sqlite3.connect(':memory:'); db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE sessions(id,state,created)')
        db.execute('CREATE TABLE events(sequence,session_id,action,state,at)')
        db.execute('INSERT INTO sessions VALUES(?,?,?)', ('a'*32, 'ready', 1))
        db.execute('INSERT INTO events VALUES(?,?,?,?,?)', (1, 'b'*32, 'state_change', 'failed', 1))
        def unavailable(*args):
            raise RuntimeError('private internal exception must not escape')
        worker = SimpleNamespace(db=db, names=lambda sid: {'agent':'a','gateway':'g','internal':'n'},
                                 exists=lambda *args: None, ensure_owned=unavailable)
        sample = monitor.snapshot(worker)
        self.assertEqual(sample['sessions'][0]['error'], 'sample_unavailable')
        self.assertEqual(sample['sessions'][0]['checks'], [])
        self.assertIsNone(sample['sessions'][0]['telemetry'])
        self.assertEqual(sample['signals'][0]['severity'], 'review')
        self.assertNotIn('private internal', json.dumps(sample))
        db.execute('DELETE FROM sessions')
        self.assertEqual(monitor.snapshot(worker)['sessions'], [])
        db.close()

    def test_persistent_deny_records_hash_only_known_flow_metadata(self):
        line=json.dumps({'event':'tls_policy','flow_id':'abcd1234-1234-1234-1234-123456789abc','decision':'deny','reason':'connect_authority','authorization':'PRIVATE'})
        rows=monitor.decision_records('a'*32,line+'\n'+line)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0],rows[1])
        self.assertEqual(len(rows[0]['fingerprint']),64)
        self.assertNotIn('PRIVATE',json.dumps(rows))
        self.assertNotIn('abcd1234-',json.dumps(rows))
        self.assertEqual(monitor.decision_records('a'*32,line.replace('connect_authority','SECRET')),[])

    def fixtures(self):
        worker = SimpleNamespace(root=pathlib.Path('/private-state'), volume='owned-volume',
                                 names=lambda sid: {'internal': 'isolated-network', 'egress': 'session-egress'})
        agent = {'Id': 'agent-id', 'Config': {'User': '10001:10001'}, 'HostConfig': {'Runtime': 'runsc-stable-20261109', 'ReadonlyRootfs': True,
                  'SecurityOpt': ['no-new-privileges=true'], 'CapDrop': ['ALL'], 'CapAdd': [], 'Privileged': False,
                  'NanoCpus': 1000000000, 'Memory': 1073741824, 'PidsLimit': 128,
                  'Tmpfs': {'/tmp': 'size=256m,uid=10001,gid=10001,nosuid,nodev',
                            '/home/agent': 'size=512m,uid=10001,gid=10001,nosuid,nodev'}},
                 'NetworkSettings': {'Networks': {'isolated-network': {}}},
                 'Mounts': [{'Type': 'volume', 'Name': 'owned-volume', 'Destination': '/workspace', 'RW': True},
                            {'Type': 'bind', 'Source': '/private-state/session/ca.pem', 'Destination': '/trust/ca.pem', 'RW': False}]}
        gateway = {'Id': 'gateway-id',
                   'NetworkSettings': {'Networks': {'isolated-network': {}, 'session-egress': {}}},
                   'Config': {'Env': ['POC_ALLOWED_HOSTS=auth.openai.com,chatgpt.com,api.openai.com'],
                              'Entrypoint': ['mitmdump'],
                              'Cmd': ['-q', '--listen-port', '3128', '--set', 'confdir=/tmp/ca',
                                      '--set', 'connection_strategy=lazy', '--set', 'upstream_cert=false',
                                      '--set', 'rawtcp=false', '--set', 'http2=false',
                                      '--set', 'ssl_insecure=false', '--set', 'validate_inbound_headers=true',
                                      '-s', '/opt/addon.py']}}
        network = {'Name': 'isolated-network', 'Internal': True,
                   'Containers': {'agent-id': {}, 'gateway-id': {}}}
        return worker, agent, gateway, network

    def test_mount_boundary_requires_private_tmpfs_and_exact_mounts(self):
        worker, agent, gateway, network = self.fixtures()

        def status(candidate):
            checks = monitor.policy_checks(worker, 'session', candidate, gateway, network)
            return next(check['status'] for check in checks if check['name'] == 'Workspace / CA mount boundary')

        self.assertEqual(status(agent), 'pass')
        mutations = {
            'missing temporary home': lambda a: a['HostConfig']['Tmpfs'].pop('/home/agent'),
            'unsafe temporary home flags': lambda a: a['HostConfig']['Tmpfs'].update({'/home/agent': 'size=512m'}),
            'unexpected tmpfs target': lambda a: a['HostConfig']['Tmpfs'].update({'/etc': 'nodev,nosuid'}),
            'duplicate workspace mount': lambda a: a['Mounts'].append(dict(a['Mounts'][0])),
            'read-only workspace': lambda a: a['Mounts'][0].update(RW=False),
            'CA mount missing read-only flag': lambda a: a['Mounts'][1].pop('RW'),
            'inherited mounts': lambda a: a['HostConfig'].update(VolumesFrom=['other']),
            'host device': lambda a: a['HostConfig'].update(Devices=[{'PathOnHost': '/dev/null'}]),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                candidate = copy.deepcopy(agent)
                mutate(candidate)
                self.assertEqual(status(candidate), 'fail')

    def test_gateway_detects_weakened_https_configuration(self):
        worker, agent, gateway, network = self.fixtures()
        changes = {'ssl_insecure=false': 'ssl_insecure=true',
                   'validate_inbound_headers=true': 'validate_inbound_headers=false',
                   'rawtcp=false': 'rawtcp=true',
                   'connection_strategy=lazy': 'connection_strategy=eager'}
        for approved, altered in changes.items():
            with self.subTest(option=altered):
                candidate = copy.deepcopy(gateway)
                args = candidate['Config']['Cmd']
                args[args.index(approved)] = altered
                checks = monitor.policy_checks(worker, 'session', agent, candidate, network)
                result = next(c for c in checks if c['name'] == 'Gateway domain configuration')
                self.assertEqual(result['status'], 'fail')

    def test_weakened_configurations_are_detected(self):
        w, agent, gateway, network = self.fixtures()
        self.assertTrue(all(c['status'] == 'pass' for c in monitor.policy_checks(w, 'session', agent, gateway, network)))
        mutations = [lambda a,g,n: a['HostConfig'].update(Privileged=True),
                     lambda a,g,n: a['HostConfig'].update(SecurityOpt=['no-new-privileges=false']),
                     lambda a,g,n: a['Mounts'].append({'Type':'bind','Source':'/','Destination':'/host','RW':False}),
                     lambda a,g,n: a['HostConfig'].update(Runtime='runc'),
                     lambda a,g,n: a['NetworkSettings']['Networks'].update({'external': {}}),
                     lambda a,g,n: g['Config'].update(Env=['POC_ALLOWED_HOSTS=example.com']),
                     lambda a,g,n: n.update(Internal=False)]
        for mutate in mutations:
            a,g,n = copy.deepcopy((agent,gateway,network)); mutate(a,g,n)
            self.assertTrue(any(c['status'] == 'fail' for c in monitor.policy_checks(w,'session',a,g,n)))

    def test_internal_network_requires_only_the_session_agent_and_gateway(self):
        worker, agent, gateway, network = self.fixtures()
        mutations = {
            'missing agent peer': lambda g, n: n['Containers'].pop('agent-id'),
            'unexpected internal peer': lambda g, n: n['Containers'].update({'unexpected-id': {}}),
            'wrong network inspected': lambda g, n: n.update(Name='other-network'),
            'missing gateway private attachment': lambda g, n: g['NetworkSettings']['Networks'].pop('isolated-network'),
            'missing gateway egress attachment': lambda g, n: g['NetworkSettings']['Networks'].pop('session-egress'),
            'unexpected gateway attachment': lambda g, n: g['NetworkSettings']['Networks'].update({'other': {}}),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                candidate, peers = copy.deepcopy((gateway, network))
                mutate(candidate, peers)
                checks = monitor.policy_checks(worker, 'session', agent, candidate, peers)
                statuses = {check['name']: check['status'] for check in checks}
                self.assertEqual(statuses['Internal agent network'], 'fail')


if __name__ == '__main__':
    unittest.main()
