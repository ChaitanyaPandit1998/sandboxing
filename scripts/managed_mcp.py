"""Operator-issued, expiring MCP assignments for the trusted local pilot."""
import json
import os
import re
import time
import uuid
from manage_codex_session import WorkerError

PROFILES = ('filesystem', 'github')
GITHUB_HOST = 'api.githubcopilot.com'


def initialize(worker):
    worker.db.execute('''CREATE TABLE IF NOT EXISTS mcp_grants
        (id TEXT PRIMARY KEY, owner TEXT NOT NULL, connector TEXT NOT NULL,
         expires REAL NOT NULL, revoked REAL)''')
    worker.db.execute('''CREATE TABLE IF NOT EXISTS session_mcp_grants
        (session_id TEXT NOT NULL, grant_id TEXT NOT NULL,
         PRIMARY KEY(session_id,grant_id))''')
    worker.db.commit()


def assignments(worker, sid=None):
    initialize(worker)
    if sid:
        owner = worker.get(sid)['owner']
        return [dict(row) for row in worker.db.execute('''SELECT g.* FROM mcp_grants g
            JOIN session_mcp_grants s ON s.grant_id=g.id WHERE s.session_id=? AND g.owner=?''', (sid, owner))]
    return [dict(row) for row in worker.db.execute(
        'SELECT * FROM mcp_grants WHERE owner=? AND revoked IS NULL AND expires>?', (worker.principal,time.time()))]


def issue(worker, connector, seconds, token=None):
    initialize(worker)
    if worker.role != 'operator':
        raise WorkerError('operator_required')
    if connector not in PROFILES or not 60 <= seconds <= 86400:
        raise WorkerError('invalid_mcp_grant')
    if connector == 'github' and (not token or not re.fullmatch(r'github_pat_[A-Za-z0-9_]{20,250}', token)):
        raise WorkerError('repository_scoped_token_required')
    if any(row['connector'] == connector for row in assignments(worker)):
        raise WorkerError('mcp_grant_already_active')
    grant = {'id':uuid.uuid4().hex, 'owner':worker.principal, 'connector':connector,
             'expires':time.time()+seconds, 'revoked':None}
    if connector == 'github':
        path = worker.root / ('mcp-token-' + grant['id'])
        with open(path, 'x', opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
            stream.write(token)
    worker.db.execute('INSERT INTO mcp_grants VALUES(:id,:owner,:connector,:expires,:revoked)',grant)
    worker.db.commit()
    worker.event(None, 'mcp_grant_issued', connector)
    return grant


def revoke(worker, grant_id):
    initialize(worker)
    if worker.role != 'operator':
        raise WorkerError('operator_required')
    grant = worker.db.execute('SELECT * FROM mcp_grants WHERE id=? AND owner=?',(grant_id,worker.principal)).fetchone()
    if grant is None:
        raise WorkerError('mcp_grant_not_found')
    worker.db.execute('UPDATE mcp_grants SET revoked=? WHERE id=?',(time.time(),grant_id))
    worker.db.commit()
    enforce(worker)
    worker.event(None, 'mcp_grant_revoked', grant['connector'])
    return {'revoked':True}


def enforce(worker):
    initialize(worker)
    for row in worker.visible_rows():
        if row['state'] in ('ready','provisioning','stopping') and any(
            grant['revoked'] is not None or grant['expires'] <= time.time() for grant in assignments(worker,row['id'])):
            worker.stop(row['id'], reason='mcp_grant_ended')
    for path in worker.root.glob('mcp-token-*'):
        identifier = path.name.removeprefix('mcp-token-')
        if not re.fullmatch('[a-f0-9]{32}', identifier):
            continue
        grant = worker.db.execute('SELECT owner,expires,revoked FROM mcp_grants WHERE id=?', (identifier,)).fetchone()
        if grant is None:
            if worker.role == 'operator':
                path.unlink(missing_ok=True)
        elif (worker.role == 'operator' or grant['owner'] == worker.principal) and (grant['revoked'] is not None or grant['expires'] <= time.time()):
            path.unlink(missing_ok=True)


def bind(worker, sid):
    for grant in assignments(worker):
        worker.db.execute('INSERT INTO session_mcp_grants VALUES(?,?)',(sid,grant['id']))
    worker.db.commit()


def allowed_hosts(worker, sid):
    from console_observability import ALLOWED_HOSTS
    hosts = list(ALLOWED_HOSTS)
    if any(g['connector'] == 'github' for g in assignments(worker,sid)):
        hosts.append(GITHUB_HOST)
    return hosts


def agent_image(worker, sid, default):
    if any(g['connector'] == 'filesystem' for g in assignments(worker,sid)):
        try:
            image = (worker.root / 'mcp-agent-image').read_text().strip()
        except OSError:
            raise WorkerError('mcp_image_not_installed') from None
        if not re.fullmatch('sha256:[a-f0-9]{64}',image):
            raise WorkerError('mcp_image_not_installed')
        return image
    return default


def configuration(worker, sid):
    result = ''
    for grant in assignments(worker,sid):
        if grant['revoked'] is not None or grant['expires'] <= time.time():
            raise WorkerError('mcp_grant_ended')
        if grant['connector'] == 'filesystem':
            result += '''
[mcp_servers.approved_filesystem]
command = "/opt/mcp-fixture/node"
args = ["/opt/mcp-fixture/node_modules/@modelcontextprotocol/server-filesystem/dist/index.js", "--read-only", "--confine-roots", "/opt/mcp-fixture/docs"]
enabled_tools = ["read_text_file"]
'''
        else:
            token = (worker.root / ('mcp-token-' + grant['id'])).read_text()
            result += '''
[mcp_servers.approved_github]
url = "https://api.githubcopilot.com/mcp/x/issues/readonly"
enabled_tools = ["issue_read"]
[mcp_servers.approved_github.http_headers]
Authorization = ''' + json.dumps('Bearer ' + token) + '\n'
    return result
