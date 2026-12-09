#!/usr/bin/env python3
"""Bounded login-ready measurement on the idle, quota-backed local pilot.
No login, model requests, workspace writes, volume deletion or VM restart.
"""
import argparse
import concurrent.futures
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

INSTALLED = Path.home() / 'gvisor-managed-pilot/scripts'
sys.path.insert(0, str(INSTALLED))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-pilot-check', action='store_true', required=True)
    args = parser.parse_args()
    if sys.platform != 'linux' or os.uname().nodename != 'lima-gvisor-poc':
        parser.error('Run only inside lima-gvisor-poc')
    from manage_codex_session import Worker
    from workspace_storage import describe
    import workspace_migration as migration
    state = Path.home()/'.local/state/gvisor-poc-worker'
    w = Worker(state, 'local-pilot', 'operator')
    with w.locked():
        before = describe(w)
        if before['active_sessions'] or not before['hard_quota_enforced']:
            raise SystemExit('idle_quota_backed_pilot_required')
        record = migration.read_record(w)
        migration.verify(w, record)
    tag = 'readiness-'+uuid.uuid4().hex
    observations, samples, keys, cleanup_errors = [], [], [], []
    error = None
    started = time.time()

    def create(key):
        begin = time.monotonic()
        p = subprocess.run([sys.executable, str(INSTALLED/'manage_codex_session.py'), 'create', '--key', key], capture_output=True, text=True, timeout=180)
        seconds = round(time.monotonic()-begin, 4)
        if p.returncode:
            return {'seconds': seconds, 'error': 'create_failed'}
        row = json.loads(p.stdout)
        return {'id': row['id'], 'state': row['state'], 'seconds': seconds}

    def probe(sid):
        name = w.names(sid)['agent']
        p = subprocess.run(['docker', 'exec', name, 'node', '-e',
            "const fs=require('fs');if(process.getuid()!==10001)process.exit(2);fs.accessSync('/workspace',fs.constants.R_OK|fs.constants.W_OK);process.stdout.write('READY')"], capture_output=True, text=True, timeout=30)
        return p.returncode == 0 and p.stdout == 'READY'

    def stop_owned():
        for key in keys:
            row = w.db.execute('SELECT id FROM sessions WHERE request_key=?', (hashlib.sha256(key.encode()).hexdigest(),)).fetchone()
            if row:
                with w.locked():
                    w.stop(row['id'])

    try:
        for batch in range(10):
            stop_owned()
            batchkeys = [f'{tag}-{batch}-{i}' for i in range(5)]
            keys.extend(batchkeys)
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
                rows = list(pool.map(create, batchkeys))
            observations.extend({'batch': batch+1, **row} for row in rows)
            if len(rows) != 5 or any(row.get('state') != 'ready' for row in rows):
                raise RuntimeError('five_login_ready_sessions_required')
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
                checks = list(pool.map(probe, [row['id'] for row in rows]))
            if not all(checks):
                raise RuntimeError('workspace_access_probe_failed')
            print(json.dumps({'progress': 'batch_complete', 'batch': batch+1, 'ready': 5, 'max_seconds': max(row['seconds'] for row in rows)}), flush=True)
        # Observe the final five sessions for two minutes, including a collector restart.
        begin = time.monotonic()
        for sample in range(9):
            if sample == 4:
                p = subprocess.run(['systemctl', '--user', 'restart', 'gvisor-poc-reconciler.service'], capture_output=True, timeout=30)
                if p.returncode:
                    raise RuntimeError('reconciler_restart_failed')
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
                healthy = all(pool.map(probe, [row['id'] for row in rows]))
            services = all(subprocess.run(cmd, capture_output=True, timeout=15).returncode == 0 for cmd in [
                ['systemctl', '--user', 'is-active', '--quiet', 'gvisor-poc-reconciler.service'],
                ['systemctl', 'is-active', '--quiet', 'gvisor-workspace-quota.service']])
            samples.append({'elapsed_seconds': round(time.monotonic()-begin, 3), 'five_sessions_healthy': healthy, 'services_active': services})
            print(json.dumps({'progress': 'soak_sample', **samples[-1]}), flush=True)
            if not healthy or not services:
                raise RuntimeError('soak_health_failed')
            if sample < 8:
                time.sleep(15)
    except Exception as exc:
        error = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
    finally:
        try:
            stop_owned()
        except Exception as exc:
            cleanup_errors.append(type(exc).__name__)
    with w.locked():
        after = describe(w)
        migration.verify(w, record)
    times = sorted(row['seconds'] for row in observations if row.get('state') == 'ready')
    result = {'started_at_unix': started, 'completed_at_unix': time.time(),
        'scope': '10 sequential batches of 5 concurrent CLI creates, cached images and existing migrated quota volume; queue included; no browser/PTY/provider authentication/model readiness',
        'observations': observations, 'ready_samples': len(times),
        'p50_seconds': times[math.ceil(len(times)*.5)-1] if times else None,
        'p95_seconds': times[math.ceil(len(times)*.95)-1] if times else None,
        'max_seconds': max(times) if times else None, 'percentile_method': 'nearest rank',
        'soak_samples': samples, 'reconciler_restart_during_soak': len(samples) >= 5,
        'postcheck': {k: after[k] for k in ['active_sessions','hard_quota_enforced','quota_bytes']},
        'original_and_target_still_match': True, 'original_rollback_copy_retained': True,
        'model_requests': 0, 'workspace_writes': 0, 'error': error, 'cleanup_errors': cleanup_errors,
        'passed': error is None and not cleanup_errors and len(times)==50 and after['active_sessions']==0}
    destination = state/'readiness-quota-result.json'
    destination.write_text(json.dumps(result, indent=2)+'\n'); destination.chmod(0o600)
    print(json.dumps({'result': str(destination), 'passed': result['passed']}), flush=True)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
