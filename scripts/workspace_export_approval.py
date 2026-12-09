"""Trusted worker approval for member workspace exports. Call under worker.locked()."""
import re
import sqlite3
import time
import uuid

from manage_codex_session import WorkerError
from workspace_lifecycle import fingerprint, require_idle
from workspace_storage import checked_volume

APPROVAL_SECONDS = 300
REQUEST_SECONDS = 900


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS workspace_export_approvals (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, workspace TEXT NOT NULL,
        session_epoch INTEGER NOT NULL, created REAL NOT NULL, expires REAL NOT NULL,
        state TEXT NOT NULL, reviewer TEXT
    )""")
    db.execute("""CREATE INDEX IF NOT EXISTS workspace_export_approval_owner
        ON workspace_export_approvals(owner, created)""")


def scope(worker):
    volume = checked_volume(worker)
    if volume is None:
        raise WorkerError('workspace_not_found')
    require_idle(worker)
    epoch = worker.db.execute(
        'SELECT coalesce(max(rowid), 0) FROM sessions WHERE owner=?',
        (worker.principal,)).fetchone()[0]
    identity = volume.get('_quota', {}).get('identity', '')
    return fingerprint(volume) + ':' + identity, epoch


def audit(worker, request_id, outcome, now):
    worker.db.execute(
        'INSERT INTO authorization_audit(actor,action,target,outcome,at) VALUES(?,?,?,?,?)',
        (worker.principal, 'workspace_export_approval', request_id, outcome, now))


def latest(worker):
    return worker.db.execute(
        'SELECT * FROM workspace_export_approvals WHERE owner=? ORDER BY created DESC, rowid DESC LIMIT 1',
        (worker.principal,)).fetchone()


def public(row):
    return {key: row[key] for key in ('id', 'owner', 'state', 'expires')}


def export_reviews(worker):
    initialize(worker.db)
    now = time.time()
    if worker.role == 'member':
        row = latest(worker)
        if row is None:
            return {'mode': 'member', 'request': None}
        request = public(row)
        if request['state'] in ('pending', 'approved') and request['expires'] <= now:
            request['state'] = 'expired'
        return {'mode': 'member', 'request': request}

    rows = worker.db.execute(
        """SELECT id, owner, state, expires FROM workspace_export_approvals
           WHERE state='pending' AND expires>? AND owner<>?
           ORDER BY created, rowid LIMIT 51""",
        (now, worker.principal)).fetchall()
    return {'mode': 'operator', 'requests': [public(row) for row in rows[:50]], 'more': len(rows) > 50}


def request_export(worker):
    if worker.role != 'member':
        raise WorkerError('workspace_export_review_member_only')
    workspace, epoch = scope(worker)
    initialize(worker.db)
    now = time.time()
    row = latest(worker)
    if row and row['state'] in ('pending', 'approved') and row['expires'] > now and (
            row['workspace'], row['session_epoch']) == (workspace, epoch):
        return public(row)
    request_id = uuid.uuid4().hex
    expires = now + REQUEST_SECONDS
    try:
        with worker.db:
            worker.db.execute('UPDATE workspace_export_approvals SET state=? WHERE owner=? AND state IN (?,?)',
                              ('superseded', worker.principal, 'pending', 'approved'))
            worker.db.execute('INSERT INTO workspace_export_approvals VALUES(?,?,?,?,?,?,?,NULL)',
                              (request_id, worker.principal, workspace, epoch, now, expires, 'pending'))
            audit(worker, request_id, 'requested', now)
    except sqlite3.Error:
        raise WorkerError('workspace_audit_unavailable') from None
    return {'id':request_id, 'owner':worker.principal, 'state':'pending', 'expires':expires}


def review_record(worker, request_id):
    if worker.role != 'operator':
        raise WorkerError('operator_required')
    if not re.fullmatch(r'[a-f0-9]{32}', request_id):
        raise WorkerError('workspace_export_review_invalid')
    initialize(worker.db)
    row = worker.db.execute('SELECT * FROM workspace_export_approvals WHERE id=?', (request_id,)).fetchone()
    if row is None:
        raise WorkerError('workspace_export_review_invalid')
    return row


def inspect_export(worker, request_id):
    return public(review_record(worker, request_id))


def review_export(worker, request_id, decision):
    row = review_record(worker, request_id)
    now = time.time()
    if decision not in ('approved', 'denied') or row['state'] != 'pending' or row['expires'] <= now:
        raise WorkerError('workspace_export_review_invalid')
    if row['owner'] == worker.principal:
        raise WorkerError('workspace_export_self_review')
    expires = now + APPROVAL_SECONDS if decision == 'approved' else now
    try:
        with worker.db:
            worker.db.execute('UPDATE workspace_export_approvals SET state=?,reviewer=?,expires=? WHERE id=?',
                              (decision, worker.principal, expires, request_id))
            audit(worker, request_id, decision, now)
    except sqlite3.Error:
        raise WorkerError('workspace_audit_unavailable') from None
    return {'id':request_id, 'owner':row['owner'], 'state':decision, 'expires':expires}


def consume_export(worker):
    if worker.role == 'operator':
        return
    initialize(worker.db)
    row = latest(worker)
    if row is None or row['state'] != 'approved' or row['reviewer'] in (None, worker.principal):
        raise WorkerError('workspace_export_approval_required')
    if row['expires'] <= time.time():
        raise WorkerError('workspace_export_approval_required')
    if (row['workspace'], row['session_epoch']) != scope(worker):
        raise WorkerError('workspace_export_approval_required')
    now = time.time()
    if row['expires'] <= now:
        raise WorkerError('workspace_export_approval_required')
    try:
        with worker.db:
            cursor = worker.db.execute("""UPDATE workspace_export_approvals SET state='used'
                WHERE id=? AND state='approved' AND expires>?""", (row['id'], now))
            if cursor.rowcount != 1:
                raise WorkerError('workspace_export_approval_required')
            audit(worker, row['id'], 'used', now)
    except sqlite3.Error:
        raise WorkerError('workspace_audit_unavailable') from None
