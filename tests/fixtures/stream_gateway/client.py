import http.client
import json
import os
import pathlib
import socket
import ssl
import sys
import time
from urllib.error import URLError
from urllib.request import HTTPSHandler, ProxyHandler, build_opener


def read(path, cancel=False, timeout=0.8, ready=False, host='fixture.test'):
    begin = time.monotonic()
    row = {'status': None, 'done': False, 'events': [], 'error': None}
    try:
        with socket.create_connection((os.environ['GATEWAY_IP'], 3128), timeout=timeout) as sock:
            sock.sendall(f'CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n'.encode())
            header = b''
            while not header.endswith(b'\r\n\r\n'):
                b = sock.recv(1)
                if not b:
                    raise OSError('closed CONNECT')
                header += b
            if int(header.split()[1]) != 200:
                raise OSError('CONNECT failed')
            context = ssl.create_default_context(cafile='/trust/ca.pem')
            with context.wrap_socket(sock, server_hostname=host) as stream:
                stream.sendall(f'GET {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n'.encode())
                response = http.client.HTTPResponse(stream)
                response.begin()
                row['status'] = response.status
                while True:
                    line = response.readline()
                    if not line:
                        break
                    if line.startswith(b'data:'):
                        row['events'].append(round(time.monotonic() - begin, 3))
                        if ready:
                            pathlib.Path('/tmp/first-event').touch()
                        if b'[DONE]' in line:
                            row['done'] = True
                        if cancel:
                            break
    except (OSError, http.client.HTTPException) as exc:
        row['error'] = type(exc).__name__
    return row


def navigation_checks():
    gateway = os.environ['GATEWAY_IP']
    context = ssl.create_default_context(cafile='/trust/ca.pem')
    opener = build_opener(ProxyHandler({'https': f'http://{gateway}:3128'}), HTTPSHandler(context=context))
    checks = {}
    for name, destination in {'same': 'fixture.test', 'approved': 'second.test'}.items():
        with opener.open(f'https://fixture.test/redirect-{name}', timeout=3) as response:
            checks[f'{name}_host_redirect_followed'] = (
                response.status == 200 and response.url == f'https://{destination}/navigation-target')
    connection = http.client.HTTPSConnection(gateway, 3128, timeout=3, context=context)
    connection.set_tunnel('fixture.test', 443)
    try:
        connection.request('GET', '/navigation-target')
        first = connection.getresponse()
        upstream = first.getheader('X-Fixture-Connection')
        socket_before = connection.sock
        first.read()
        try:
            with opener.open('https://fixture.test/redirect-denied', timeout=3):
                checks['unapproved_redirect_denied'] = False
        except URLError as error:
            checks['unapproved_redirect_denied'] = str(error.reason).startswith('Tunnel connection failed: 403')
        connection.request('GET', '/navigation-target')
        second = connection.getresponse()
        second.read()
        reuse = {
            'both_requests_succeeded': first.status == second.status == 200,
            'client_tunnel_reused': socket_before is not None and connection.sock is socket_before,
            'upstream_socket_reused': bool(upstream) and second.getheader('X-Fixture-Connection') == upstream,
        }
        checks['approved_client_tunnel_usable_after_denial'] = (
            reuse['both_requests_succeeded'] and reuse['client_tunnel_reused'])
    finally:
        connection.close()
    return {'checks': checks, 'observations': reuse}


mode = sys.argv[1]
if mode == 'certificates':
    cases = {
        'trusted': 'fixture.test',
        'wrong_hostname': 'wrong-hostname.test',
        'untrusted_issuer': 'untrusted.test',
        'expired': 'expired.test',
        'trusted_after_failures': 'fixture.test',
    }
    rows = {name: read('/certificate-check', timeout=3, host=host) for name, host in cases.items()}
    checks = {}
    for name, row in rows.items():
        if cases[name] == 'fixture.test':
            checks[name] = row['status'] == 200 and row['done']
        else:
            checks[name] = row['status'] == 502 and not row['events'] and not row['done']
    print(json.dumps({'checks': checks, 'observations': rows}))
elif mode == 'resolution':
    print(json.dumps(read('/certificate-check', timeout=3)))
elif mode == 'navigation':
    print(json.dumps(navigation_checks()))
elif mode == 'suite':
    rows = {name: read(path, cancel=cancel) for name, path, cancel in [
        ('normal', '/normal', False), ('truncated', '/truncate', False),
        ('stalled', '/stall', False), ('client_cancel', '/slow', True),
        ('after_client_cancel', '/normal', False), ('reset', '/reset', False),
        ('provider_503', '/503', False)]}
    normal = rows['normal']
    checks = {
        'progressive_stream': normal['done'] and len(normal['events']) == 3 and normal['events'][-1] - normal['events'][0] >= 0.3,
        'truncated_not_complete': bool(rows['truncated']['events']) and not rows['truncated']['done'],
        'stall_timeout': bool(rows['stalled']['events']) and not rows['stalled']['done'] and rows['stalled']['error'] == 'TimeoutError',
        'client_cancel': len(rows['client_cancel']['events']) == 1 and not rows['client_cancel']['done'],
        'recovery_after_cancel': rows['after_client_cancel']['done'],
        'upstream_reset_detected': (rows['reset']['error'] is not None or rows['reset']['status'] == 502) and not rows['reset']['done'],
        'provider_503_preserved': rows['provider_503']['status'] == 503,
    }
    print(json.dumps({'passed': all(checks.values()), 'checks': checks, 'observations': rows}))
    sys.exit(0 if all(checks.values()) else 1)
else:
    print(json.dumps(read('/slow' if mode == 'interrupt' else '/normal', ready=mode == 'interrupt')))
