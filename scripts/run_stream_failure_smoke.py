#!/usr/bin/env python3
"""Run synthetic streaming, MCP and network-policy checks without credentials or model calls."""
import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import time
import uuid


def command(args):
    return subprocess.check_output(args, text=True, timeout=40).strip()


def resolution_checks(gateway, client, answers):
    cases = {
        'public_initial': (['8.8.8.8'], 'resolution fixture approved 8.8.8.8', 200),
        'changed_to_private': (['10.0.0.10'], 'resolution fixture rejected upstream address', 502),
        'mixed_public_and_private': (['8.8.8.8', '10.0.0.10'], 'resolution fixture rejected upstream address', 502),
        'no_addresses': ([], 'resolution fixture rejected upstream address', 502),
        'changed_to_other_public': (['1.1.1.1'], 'resolution fixture approved 1.1.1.1', 200),
    }
    checks, rows = {}, {}
    logs = ['docker', 'logs', gateway]
    requests = 'certificate fixture received HTTP request'
    for name, (addresses, decision, status) in cases.items():
        answers.write_text('\n'.join(addresses))
        before = command(logs)
        row = json.loads(command(['docker', 'exec', client, 'python3', '/fixture/client.py', 'resolution']))
        after = command(logs)
        allowed = status == 200
        checks[name] = (row['status'] == status and row['done'] == allowed
                        and bool(row['events']) == allowed
                        and after.count('resolution fixture answered DNS') > before.count('resolution fixture answered DNS')
                        and after.count(decision) == before.count(decision) + 1
                        and after.count(requests) == before.count(requests) + int(allowed))
        rows[name] = row
    return {'checks': checks, 'observations': rows}


def fixture_checks(gateway, client, mcp):
    logs = ['docker', 'logs', gateway]
    if mcp:
        invoke = ['/fixture/mcp_fixture.py']
        marker = '"decision": "deny", "reason": "connect_authority"'
        expected_count = 1
        check = 'gateway_audits_unapproved_destination'
    else:
        invoke = ['/fixture/client.py', 'certificates']
        marker = 'certificate fixture received HTTP request'
        expected_count = 2
        check = 'only_trusted_requests_reached_upstream_http'
    previous_count = command(logs).count(marker)
    result = json.loads(command(['docker', 'exec', client, 'python3', *invoke]))
    result['checks'][check] = command(logs).count(marker) == previous_count + expected_count
    return result


def navigation_checks(gateway, client):
    logs = ['docker', 'logs', gateway]
    denial = '"decision": "deny", "reason": "connect_authority"'
    target = 'navigation fixture received target request'
    before = command(logs)
    result = json.loads(command(['docker', 'exec', client, 'python3', '/fixture/client.py', 'navigation']))
    after = command(logs)
    result['checks']['redirect_denial_audited'] = after.count(denial) == before.count(denial) + 1
    result['checks']['only_approved_requests_reached_target'] = after.count(target) == before.count(target) + 4
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--mcp', action='store_true', help='run the read-only MCP policy checks')
    mode.add_argument('--certificates', action='store_true', help='verify upstream certificate trust')
    mode.add_argument('--resolution', action='store_true', help='verify policy after controlled resolution changes')
    mode.add_argument('--navigation', action='store_true', help='verify redirects and HTTPS connection reuse')
    args = parser.parse_args()
    output = pathlib.Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    root = pathlib.Path(__file__).resolve().parent.parent
    work = pathlib.Path(tempfile.mkdtemp(prefix='poc-stream-'))
    work.chmod(0o755)
    for name in ['server.py', 'route.py', 'client.py', 'mcp_fixture.py']:
        shutil.copyfile(root / 'tests/fixtures/stream_gateway' / name, work / name)
    shutil.copyfile(root / 'tls_gateway.py', work / 'tls_gateway.py')
    for p in work.iterdir():
        p.chmod(0o644)
    prefix = 'poc-stream-' + uuid.uuid4().hex[:10]
    gateway, client, network = prefix + '-gateway', prefix + '-client', prefix + '-net'
    image = 'mitmproxy/mitmproxy:12.3.1@sha256:2711066c855659b5af8b1dbb84494ed3eff69b42ece439c60b4fe09a2db829d4'
    allowed = 'mcp-docs.test,mcp-catalog.test' if args.mcp else 'fixture.test'
    if args.certificates:
        allowed = 'fixture.test,wrong-hostname.test,untrusted.test,expired.test'
    if args.navigation:
        allowed = 'fixture.test,second.test'
    fixture_hosts = allowed + ',mcp-unapproved.test' if args.mcp else allowed
    if args.navigation:
        fixture_hosts += ',unapproved.test'
    answers = work / 'fixture-addresses.txt'
    resolution_args = []
    if args.resolution:
        answers.touch()
        resolv_conf = work / 'fixture-resolv.conf'
        resolv_conf.write_text('nameserver 127.0.0.1\noptions timeout:1 attempts:1\n')
        resolution_args = ['-e', 'FIXTURE_RESOLUTION=1', '-v', f'{resolv_conf}:/etc/resolv.conf:ro']
    summary = {}
    try:
        command(['docker', 'network', 'create', '--internal', network])
        command(['docker', 'run', '-d', '--name', gateway, '--network', network, '--user', '10001:10001',
                 '--read-only', '--tmpfs', '/tmp:size=64m,nosuid,nodev', '--cap-drop', 'ALL',
                 '--security-opt', 'no-new-privileges', '--cpus=1', '--memory=512m', '--pids-limit=128',
                 '-e', f'POC_ALLOWED_HOSTS={allowed}', '-e', f'FIXTURE_HOSTS={fixture_hosts}',
                 '-e', f'FIXTURE_CERTIFICATES={int(args.certificates)}',
                 *resolution_args,
                 '-v', f'{work}:/fixture:ro',
                 '--entrypoint', 'python3', image, '/fixture/server.py'])
        cert = None
        for _ in range(40):
            result = subprocess.run(['docker', 'exec', gateway, 'cat', '/tmp/ca/mitmproxy-ca-cert.pem'], capture_output=True)
            if result.returncode == 0:
                cert = result.stdout
                break
            time.sleep(0.25)
        if not cert:
            raise RuntimeError('fixture startup failed: ' + command(['docker', 'logs', gateway]))
        (work / 'ca.pem').write_bytes(cert)
        (work / 'ca.pem').chmod(0o644)
        ip = json.loads(command(['docker', 'inspect', gateway]))[0]['NetworkSettings']['Networks'][network]['IPAddress']
        # Wait for the initial gateway listener, independently of CA generation.
        ready = ['docker', 'exec', gateway, 'python3', '-c',
                 'import socket;s=socket.create_connection(("127.0.0.1",3128),timeout=1);s.close()']
        for _ in range(40):
            if subprocess.run(ready, capture_output=True).returncode == 0:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError('gateway listener failed: ' + command(['docker', 'logs', gateway]))
        scope = ('loopback DNS through the production address policy; only loopback upstream dialing'
                 if args.resolution else
                 'test-only loopback upstream routing; internal network; no model/auth; not production DNS/public-IP validation')
        metadata = {'scope': scope,
                    'fixture_id': prefix,
                    'gateway_image_id': command(['docker', 'image', 'inspect', image, '--format', '{{.Id}}']),
                    'client_image_id': command(['docker', 'image', 'inspect', 'local/gvisor-poc:latest', '--format', '{{.Id}}']),
                    'sources': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in work.glob('*.py')}}
        (output / 'environment.json').write_text(json.dumps(metadata, indent=2) + '\n')
        for runtime in ['runc', 'runsc-stable-20261109']:
            command(['docker', 'run', '-d', '--name', client, '--runtime', runtime, '--network', network,
                     '--user', '10001:10001', '--read-only', '--tmpfs', '/tmp:size=32m', '--cap-drop', 'ALL',
                     '--security-opt', 'no-new-privileges', '--memory=256m', '--pids-limit=128',
                     '-e', f'GATEWAY_IP={ip}', '-v', f'{work}:/fixture:ro', '-v', f'{work}/ca.pem:/trust/ca.pem:ro',
                     '--entrypoint', 'sleep', 'local/gvisor-poc:latest', 'infinity'])
            if args.resolution or args.navigation or args.mcp or args.certificates:
                if args.resolution:
                    result = resolution_checks(gateway, client, answers)
                elif args.navigation:
                    result = navigation_checks(gateway, client)
                else:
                    result = fixture_checks(gateway, client, args.mcp)
                result['passed'] = all(result['checks'].values())
                (output / f'{runtime}.json').write_text(json.dumps(result, indent=2) + '\n')
                summary[runtime] = {'passed': result['passed'], 'checks': len(result['checks'])}
                command(['docker', 'rm', '-f', client])
                print(json.dumps({runtime: summary[runtime]}), flush=True)
                continue
            invoke = ['docker', 'exec', client, 'python3', '/fixture/client.py']
            suite = json.loads(command(invoke + ['suite']))
            interrupted = subprocess.Popen(invoke + ['interrupt'], stdout=subprocess.PIPE, text=True)
            for _ in range(100):
                if subprocess.run(['docker', 'exec', client, 'test', '-f', '/tmp/first-event'], capture_output=True).returncode == 0:
                    break
                time.sleep(0.1)
            else:
                interrupted.kill()
                raise RuntimeError('stream never started')
            kill = 'import os,signal;os.kill(int(open("/tmp/gateway.pid").read()),signal.SIGKILL)'
            command(['docker', 'exec', gateway, 'python3', '-c', kill])
            cut = json.loads(interrupted.communicate(timeout=10)[0])
            time.sleep(1)
            recovery = json.loads(command(invoke + ['normal']))
            pause = 'import os,signal;os.kill(int(open("/tmp/gateway.pid").read()),signal.SIGSTOP)'
            resume = pause.replace('SIGSTOP', 'SIGCONT')
            command(['docker', 'exec', gateway, 'python3', '-c', pause])
            try:
                unavailable = json.loads(command(invoke + ['normal']))
            finally:
                command(['docker', 'exec', gateway, 'python3', '-c', resume])
            after_resume = json.loads(command(invoke + ['normal']))
            checks = dict(suite['checks'])
            checks.update({'gateway_kill_interrupts_stream': bool(cut['events']) and not cut['done'],
                           'recovery_after_restart': recovery['done'],
                           'unavailable_fails_closed': not unavailable['done'] and not unavailable['events'] and unavailable['error'] is not None,
                           'recovery_after_resume': after_resume['done']})
            result = {'passed': all(checks.values()), 'checks': checks, 'suite': suite,
                      'interrupted': cut, 'restart_recovery': recovery, 'unavailable': unavailable, 'resume_recovery': after_resume}
            (output / f'{runtime}.json').write_text(json.dumps(result, indent=2) + '\n')
            summary[runtime] = {'passed': result['passed'], 'checks': len(checks)}
            command(['docker', 'rm', '-f', client])
            print(json.dumps({runtime: summary[runtime]}), flush=True)
        (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
        if not all(s['passed'] for s in summary.values()):
            raise SystemExit(1)
    finally:
        for name in [client, gateway]:
            subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=20)
        subprocess.run(['docker', 'network', 'rm', network], capture_output=True, timeout=20)
        shutil.rmtree(work)


if __name__ == '__main__':
    main()
