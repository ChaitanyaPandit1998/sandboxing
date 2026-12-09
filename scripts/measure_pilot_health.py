#!/usr/bin/env python3
"""Five-minute sampled health check; no workspace writes, credentials or model calls."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-pilot-check',action='store_true',required=True)
    parser.parse_args()
    if sys.platform!='linux' or os.uname().nodename!='lima-gvisor-poc':
        parser.error('Lima pilot only')
    sys.path.insert(0,str(Path.home()/'gvisor-managed-pilot/scripts'))
    from manage_codex_session import Worker
    from workspace_storage import describe
    import workspace_migration as migration
    w=Worker(Path.home()/'.local/state/gvisor-poc-worker','local-pilot','operator')
    with w.locked():
        data=describe(w)
        if data['active_sessions'] or not data['hard_quota_enforced']:
            raise SystemExit('idle_quota_backed_pilot_required')
        record=migration.read_record(w);migration.verify(w,record)
    tag='health-'+uuid.uuid4().hex
    keys=[f'{tag}-{i}' for i in range(5)]
    rows=[];samples=[];cleanup=[];error=None;restarted=False
    def probe(row):
        result=subprocess.run(['docker','exec',w.names(row['id'])['agent'],'node','-e',
            "if(process.getuid()!==10001)process.exit(2);require('fs').accessSync('/workspace',6);process.stdout.write('OK')"],capture_output=True,text=True,timeout=20)
        return result.returncode==0 and result.stdout=='OK'
    try:
        for key in keys:
            with w.locked():rows.append(w.create(key))
        begin=time.monotonic();previous=None
        for index in range(21):
            if index==10:
                result=subprocess.run(['systemctl','--user','restart','gvisor-poc-reconciler.service'],capture_output=True,timeout=30)
                if result.returncode:raise RuntimeError('reconciler_restart_failed')
                restarted=True
            sampled=time.monotonic()
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
                checks=list(pool.map(probe,rows))
            health=w.health()
            quota_active=subprocess.run(['systemctl','is-active','--quiet','gvisor-workspace-quota.service'],capture_output=True,timeout=10).returncode==0
            sample={'elapsed_seconds':round(sampled-begin,3),'gap_seconds':None if previous is None else round(sampled-previous,3),
                'healthy_sessions':sum(checks),'collector_active':health['active'],'collector_stale':health['stale'],
                'collector_error':health['error'],'quota_service_active':quota_active}
            samples.append(sample);print(json.dumps(sample),flush=True)
            if sum(checks)!=5 or not health['active'] or health['stale'] or health['error'] or not quota_active:
                raise RuntimeError('health_check_failed')
            if previous is not None and sampled-previous>45:raise RuntimeError('observation_gap_over_45_seconds')
            previous=sampled
            if index<20:time.sleep(max(0,begin+(index+1)*15-time.monotonic()))
    except Exception as exc:
        error=str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__
    finally:
        for key in keys:
            row=w.db.execute('SELECT id FROM sessions WHERE request_key=?',(hashlib.sha256(key.encode()).hexdigest(),)).fetchone()
            if row:
                try:
                    with w.locked():w.stop(row['id'])
                except Exception as exc:cleanup.append(type(exc).__name__)
    with w.locked():
        final=describe(w);migration.verify(w,record)
    result={'samples':samples,'sample_interval_seconds':15,'target_window_seconds':300,
        'reconciler_restarted':restarted,'error':error,'cleanup_errors':cleanup,
        'active_sessions_after_cleanup':final['active_sessions'],'hard_quota_enforced':final['hard_quota_enforced'],
        'original_and_target_still_match':True,'model_requests':0,'workspace_writes':0,
        'passed':len(samples)==21 and error is None and not cleanup and final['active_sessions']==0}
    path=w.root/'five-minute-health-result.json';path.write_text(json.dumps(result,indent=2)+'\n');path.chmod(0o600)
    print(json.dumps({'passed':result['passed'],'result':str(path)}),flush=True)
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
