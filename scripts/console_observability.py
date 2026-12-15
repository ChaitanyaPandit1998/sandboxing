"""Bounded, read-only monitoring for the trusted local pilot; no raw Docker/log data returned."""
import json
import hashlib
import re
import subprocess
import time

ALLOWED_HOSTS = ['auth.openai.com', 'chatgpt.com', 'api.openai.com']
REASONS = {'connect_authority', 'connect_tls_http_match'}
GATEWAY_ENTRYPOINT = 'mitmdump'
GATEWAY_ARGS = (
    '-q', '--listen-port', '3128', '--set', 'confdir=/tmp/ca',
    '--set', 'connection_strategy=lazy', '--set', 'upstream_cert=false',
    '--set', 'rawtcp=false', '--set', 'http2=false',
    '--set', 'ssl_insecure=false', '--set', 'validate_inbound_headers=true',
    '-s', '/opt/addon.py',
)
AGENT_TMPFS = {
    '/tmp': 'size=256m,uid=10001,gid=10001,nosuid,nodev',
    '/home/agent': 'size=512m,uid=10001,gid=10001,nosuid,nodev',
}


def decisions(lines):
    counts = {'allow': 0, 'deny': 0}
    reasons = {}
    for line in lines.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(event, dict) or event.get('event') != 'tls_policy':
            continue
        decision, reason = event.get('decision'), event.get('reason')
        if decision in counts and reason in REASONS:
            counts[decision] += 1
            if decision == 'deny':
                reasons[reason] = reasons.get(reason, 0) + 1
    return {'counts': counts, 'deny_reasons': reasons}


def decision_records(sid, lines):
    records = []
    for line in lines.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get('event') != 'tls_policy' or event.get('decision') != 'deny' or event.get('reason') not in REASONS:
            continue
        flow = event.get('flow_id')
        if not isinstance(flow, str) or not re.fullmatch('[a-f0-9-]{36}', flow):
            continue
        fingerprint = hashlib.sha256((flow + ':' + event['reason']).encode()).hexdigest()
        records.append({'session_id': sid, 'fingerprint': fingerprint})
    return records


def workspace_mounts_ok(worker, sid, agent):
    host = agent.get('HostConfig') or {}
    if host.get('Privileged') or any(host.get(key) for key in
            ('VolumesFrom', 'Devices', 'DeviceRequests', 'DeviceCgroupRules')):
        return False
    tmpfs = host.get('Tmpfs') or {}
    if tmpfs.keys() != AGENT_TMPFS.keys() or any(
        sorted(tmpfs[path].split(',')) != sorted(options.split(','))
        for path, options in AGENT_TMPFS.items()
    ):
        return False

    mounts = agent.get('Mounts') or []
    by_destination = {mount.get('Destination'): mount for mount in mounts}
    required = {'/workspace', '/trust/ca.pem'}
    if len(by_destination) != len(mounts) or not required <= by_destination.keys():
        return False
    if any(path not in AGENT_TMPFS or by_destination[path].get('Type') != 'tmpfs'
           for path in by_destination.keys() - required):
        return False

    workspace, ca = by_destination['/workspace'], by_destination['/trust/ca.pem']
    expected_volume = worker.session_volume(sid) if hasattr(worker, 'session_volume') else worker.volume
    expected_ca = str(worker.root / sid / 'ca.pem')
    return (
        workspace.get('Type') == 'volume' and workspace.get('Name') == expected_volume
        and workspace.get('RW') is True and ca.get('Type') == 'bind'
        and ca.get('Source') == expected_ca and ca.get('RW') is False
        and ca.get('Propagation') in (None, '', 'private', 'rprivate')
    )


def gateway_policy_ok(gateway, allowed_hosts=None):
    config = gateway.get('Config') or {}
    env = config.get('Env') or []
    approved = [value.split('=', 1)[1] for value in env if value.startswith('POC_ALLOWED_HOSTS=')]
    return (
        len(approved) == 1 and sorted(approved[0].split(',')) == sorted(ALLOWED_HOSTS if allowed_hosts is None else allowed_hosts)
        and config.get('Entrypoint') == [GATEWAY_ENTRYPOINT]
        and config.get('Cmd') == list(GATEWAY_ARGS)
    )


def session_network_ok(names, agent, gateway, network):
    internal = names['internal']
    agent_networks = (agent.get('NetworkSettings') or {}).get('Networks') or {}
    gateway_networks = (gateway.get('NetworkSettings') or {}).get('Networks') or {}
    peers = {agent.get('Id'), gateway.get('Id')}
    return (
        network.get('Name') == internal and network.get('Internal') is True
        and len(peers) == 2 and all(peers)
        and set(agent_networks) == {internal}
        and set(gateway_networks) == {internal, names['egress']}
        and set(network.get('Containers') or {}) == peers
    )


def policy_checks(worker, sid, agent, gateway, network):
    hosts = worker.session_allowed_hosts(sid) if hasattr(worker, 'session_allowed_hosts') else ALLOWED_HOSTS
    host, config = agent.get('HostConfig', {}), agent.get('Config', {})
    options = host.get('SecurityOpt') or []
    values = [
        ('Runtime', host.get('Runtime') == 'runsc-stable-20261109'),
        ('Non-root user', config.get('User') == '10001:10001'),
        ('Read-only root', host.get('ReadonlyRootfs') is True),
        ('No new privileges', any(v in ('no-new-privileges', 'no-new-privileges=true', 'no-new-privileges:true') for v in options)),
        ('Dropped capabilities', not host.get('Privileged') and 'ALL' in [v.upper() for v in host.get('CapDrop') or []] and not host.get('CapAdd')),
        ('Resource limits', host.get('NanoCpus') == 1000000000 and host.get('Memory') == 1073741824 and host.get('PidsLimit') == 128),
        ('Internal agent network', session_network_ok(worker.names(sid), agent, gateway, network)),
        ('Workspace / CA mount boundary', workspace_mounts_ok(worker, sid, agent)),
        ('Gateway domain configuration', gateway_policy_ok(gateway, hosts)),
    ]
    return [{'name': name, 'status': 'pass' if passed else 'fail'} for name, passed in values]


def snapshot(worker, include_telemetry=True, collect_decisions=False):
    rows = [dict(r) for r in worker.visible_rows()] if hasattr(worker,'visible_rows') else [dict(r) for r in worker.db.execute('SELECT * FROM sessions ORDER BY created DESC')]
    output = {'sampled_at': time.time(), 'policy_id': 'codex-tls-pilot-v1', 'allowed_hosts': ALLOWED_HOSTS,
              'domain_mode': 'default_deny', 'sessions': [], 'signals': [],
              'events': worker.visible_events() if hasattr(worker,'visible_events') else [dict(r) for r in worker.db.execute('SELECT session_id,action,state,at FROM events ORDER BY sequence DESC LIMIT 50')],
              'coverage': {'prompt_injection': 'not_implemented', 'malware_detection': 'not_implemented', 'central_alerts': 'not_implemented'},
              'log_scope': 'up to 200 log lines per active gateway from last 15 minutes; decisions, not unique requests; no blocked hostname capture',
              'telemetry_scope': 'current agent containers only; Docker CPU/memory/PIDs; no historical utilization or uptime SLO'}
    for row in rows:
        if row['state'] not in ('ready', 'provisioning', 'stopping'):
            continue
        sid = row['id']; names = worker.names(sid)
        item = {'id': sid, 'state': row['state'],
                'allowed_hosts': worker.session_allowed_hosts(sid) if hasattr(worker, 'session_allowed_hosts') else ALLOWED_HOSTS, 'checks': [], 'telemetry': None, 'egress': None, 'error': None}
        try:
            agent = worker.exists('container', names['agent']); gateway = worker.exists('container', names['gateway']); network = worker.exists('network', names['internal'])
            worker.ensure_owned(agent, sid); worker.ensure_owned(gateway, sid); worker.ensure_owned(network, sid)
            item['checks'] = policy_checks(worker, sid, agent, gateway, network)
            if any(c['status'] == 'fail' for c in item['checks']):
                output['signals'].append({'session_id': sid, 'kind': 'policy_drift', 'severity': 'high', 'detail': 'Selected configuration differs from the approved pilot policy.'})
            if include_telemetry:
                stats = json.loads(worker.docker('stats', '--no-stream', '--format', '{{json .}}', names['agent']))
                cpu = stats.get('CPUPerc', ''); memory = stats.get('MemPerc', ''); pids = stats.get('PIDs', '')
                item['telemetry'] = {'cpu_percent': float(cpu[:-1]) if re.fullmatch(r'\d+(\.\d+)?%', cpu) else None,
                                     'memory_percent': float(memory[:-1]) if re.fullmatch(r'\d+(\.\d+)?%', memory) else None,
                                     'pids': int(pids) if re.fullmatch(r'\d+', pids) else None}
            logs = subprocess.run(['docker', 'logs', '--since', '15m', '--tail', '200', names['gateway']], capture_output=True, text=True, timeout=10)
            if logs.returncode == 0:
                item['egress'] = decisions(logs.stdout)
                if collect_decisions:
                    output.setdefault('_decision_records', []).extend(decision_records(sid, logs.stdout))
                if item['egress']['counts']['deny']:
                    output['signals'].append({'session_id': sid, 'kind': 'egress_denied', 'severity': 'review', 'detail': 'Gateway rejected sampled traffic; validation probes may also cause denials.'})
            else:
                item['error'] = 'gateway_decisions_unavailable'
        except Exception:
            item['error'] = 'sample_unavailable'
        output['sessions'].append(item)
    # Operational failures are review signals, not attribution of malicious behavior.
    for event in output['events']:
        if event['action'] == 'cleanup_incomplete' or event['state'] == 'failed':
            output['signals'].append({'session_id': event['session_id'], 'kind': 'lifecycle_failure', 'severity': 'review',
                                      'detail': 'Worker recorded an operational failure; inspect lifecycle events.', 'at': event['at']})
    output['signals'] = output['signals'][:50]
    return output
