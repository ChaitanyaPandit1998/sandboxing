#!/usr/bin/env python3
"""Sample five disposable sandboxes through natural expiry on the local pilot VM."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

from manage_codex_session import Worker, WorkerError
from test_security_alerts_live import deny
from workspace_lifecycle import delete_workspace, prepare_deletion

OWNERS = ('reliability-a', 'reliability-a', 'reliability-b', 'reliability-b', 'reliability-c')
MANAGER = Path.home() / 'gvisor-managed-pilot/scripts/manage_codex_session.py'
RECONCILER = MANAGER.with_name('run_worker_reconciler.py')
SAMPLE_SECONDS = 30
MAX_SAMPLE_GAP_SECONDS = 90
EXPIRY_GRACE_SECONDS = 120
PROBE = """
const fs = require('node:fs');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
assert.equal(process.getuid(), 10001);
const name = '/workspace/' + process.argv[1];
const bytes = Buffer.alloc(4096, 42);
const digest = (buffer) => crypto.createHash('sha256').update(buffer).digest('hex');
fs.writeFileSync(name, bytes);
assert.equal(digest(fs.readFileSync(name)), digest(bytes));
"""


def record(data):
    print(json.dumps(data), flush=True)


def create(state, owner):
    started = time.monotonic()
    output = subprocess.check_output(
        [sys.executable, str(MANAGER), '--state-dir', str(state), '--principal',
         owner, '--role', 'member', 'create', '--key', uuid.uuid4().hex],
        stderr=subprocess.DEVNULL, timeout=180)
    row = json.loads(output)
    return row | {'ready_seconds': round(time.monotonic() - started, 3)}


def probe(worker, sid):
    name = worker.names(sid)['agent']
    worker.docker('exec', name, 'node', '-e', PROBE, 'probe-'+sid)


def resources_removed(worker, sid):
    names = worker.names(sid)
    return all(worker.exists(kind, names[name]) is None for kind, name in
               [('container', 'agent'), ('container', 'gateway'),
                ('network', 'internal'), ('network', 'egress')])


def cleanup(state, worker):
    with worker.locked():
        for row in worker.visible_rows():
            if row['state'] != 'stopped':
                worker.stop(row['id'])
    for owner in sorted(set(OWNERS)):
        fixture = Worker(state, owner, 'member')
        try:
            with fixture.locked():
                if fixture.exists('volume', fixture.volume) is not None:
                    ticket = prepare_deletion(fixture)
                    delete_workspace(fixture, ticket['token'], ticket['confirmation'])
        finally:
            fixture.db.close()


def run(state, minutes):
    worker = Worker(state)
    if worker.docker('ps', '-q'):
        raise RuntimeError('idle_VM_required_for_five_session_drill')
    process = subprocess.Popen(
        [sys.executable, str(RECONCILER), '--state-dir', str(state), '--interval', str(SAMPLE_SECONDS)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    samples = []
    result = {'samples': samples, 'passed': False, 'duration_minutes': minutes}
    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            sessions = list(pool.map(lambda owner: create(state, owner), OWNERS))
        assert all(row['state'] == 'ready' and row['expires'] - row['created'] == 3600
                   for row in sessions), 'expected_five_one_hour_sessions'
        result['readiness_seconds'] = [row['ready_seconds'] for row in sessions]
        record({'phase': 'ready', 'readiness_seconds': result['readiness_seconds']})

        alert_sid = sessions[0]['id']
        assert all(deny(worker, alert_sid) for _ in range(5)), 'expected_five_policy_denials'
        latest_expiry = max(row['expires'] for row in sessions)
        if minutes < 60:
            with worker.locked():
                latest_expiry = time.time() + minutes * 60
                with worker.db:
                    worker.db.executemany('UPDATE sessions SET expires=? WHERE id=?',
                                          [(latest_expiry, row['id']) for row in sessions])
        record({'phase': 'observing', 'duration_minutes': minutes, 'latest_expiry': latest_expiry})
        start = time.monotonic()
        deadline = start + max(0, latest_expiry - time.time()) + EXPIRY_GRACE_SECONDS
        previous_wall = time.time()
        previous_elapsed = 0
        coverage_gaps = []
        grace_extended = False
        while True:
            now = time.time()
            elapsed = time.monotonic() - start
            wall_gap = now - previous_wall
            elapsed_gap = elapsed - previous_elapsed
            if wall_gap < 0 or max(wall_gap, elapsed_gap) > MAX_SAMPLE_GAP_SECONDS:
                coverage_gaps.append({
                    'wall_seconds': round(wall_gap, 2), 'elapsed_seconds': round(elapsed_gap, 2),
                })
                if now >= latest_expiry and not grace_extended:
                    # Let the resident reconciler finish a sweep after the guest resumes.
                    deadline = time.monotonic() + EXPIRY_GRACE_SECONDS
                    grace_extended = True
            previous_wall, previous_elapsed = now, elapsed
            assert process.poll() is None, 'fixture_reconciler_exited'
            current = [dict(worker.get(row['id'])) for row in sessions]
            ready = [row['id'] for row in current if row['state'] == 'ready' and row['expires'] > now]
            assert all(row['state'] == 'ready' or (row['state'] in ('stopping', 'stopped') and
                       row['stop_reason'] == 'expired') for row in current), 'unexpected_session_state'
            with ThreadPoolExecutor(max_workers=5) as pool:
                # Skip probes close to expiry, where the resident sweep can race a Docker exec.
                list(pool.map(lambda sid: probe(worker, sid), [
                    sid for sid in ready if worker.get(sid)['expires'] - time.time() > 10]))
            alerts = worker.db.execute(
                "SELECT kind, event_count FROM security_alerts WHERE session_id=?",
                (alert_sid,)).fetchall()
            kinds = {row['kind']: row['event_count'] for row in alerts}
            result['fixture_alert_counts'] = kinds
            sample = {'seconds': round(elapsed, 2), 'ready': len(ready),
                      'expired': sum(row['state'] == 'stopped' and row['stop_reason'] == 'expired'
                                     for row in current)}
            samples.append(sample)
            record({'phase': 'sample', **sample, 'alert_kinds': sorted(kinds)})
            if sample['expired'] == 5 or time.monotonic() >= deadline:
                break
            time.sleep(SAMPLE_SECONDS)
        result['coverage_gaps'] = coverage_gaps
        assert all(row['state'] == 'stopped' and row['stop_reason'] == 'expired'
                   for row in current), 'natural_expiry_timed_out'
        assert all(resources_removed(worker, row['id']) for row in current), 'expired_resources_remain'
        result['expiry_verified'] = True
        assert kinds.get('egress_denied') == 5 and kinds.get('egress_burst') == 1, 'expected_operator_alerts_missing'
        result['expiry_cleanup_seconds'] = [round(row['stopped'] - row['expires'], 3) for row in current]
        assert not coverage_gaps, 'sample_coverage_interrupted'
        result['passed'] = True
    except (AssertionError, OSError, subprocess.SubprocessError, WorkerError) as exc:
        result['error'] = str(exc) if isinstance(exc, (AssertionError, WorkerError)) else type(exc).__name__
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        try:
            cleanup(state, worker)
        except (OSError, WorkerError) as exc:
            result.update(passed=False, cleanup_error=type(exc).__name__)
        worker.db.close()
        (state / 'reliability-result.json').write_text(json.dumps(result, indent=2)+'\n')
        record({'phase': 'complete', 'passed': result['passed'], 'samples': len(samples),
                'error': result.get('error')})
    return 0 if result['passed'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture-dir', type=Path, required=True, help='New parent for the isolated worker state')
    parser.add_argument('--minutes', type=int, choices=(5, 10, 60), default=60,
                        help='Shorten expiry only for this disposable fixture')
    args = parser.parse_args()
    if sys.platform != 'linux':
        parser.error('run inside the local Linux pilot VM')
    args.fixture_dir.mkdir(mode=0o700)
    return run(args.fixture_dir / 'worker', args.minutes)


if __name__ == '__main__':
    raise SystemExit(main())
