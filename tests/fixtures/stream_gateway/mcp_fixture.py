"""Two read-only Streamable HTTP fixtures and a client for the isolated gateway test."""

from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import os
import ssl


VERSION = '2025-11-25'
TOOLS = {
    'mcp-docs.test': ('read_document', 'Synthetic document'),
    'mcp-catalog.test': ('read_catalog', 'Synthetic catalog'),
    'mcp-unapproved.test': ('read_other', 'Synthetic unapproved service'),
}


def handle_mcp_post(handler):
    host = handler.headers.get('Host', '').partition(':')[0]
    if handler.path != '/mcp' or host not in TOOLS:
        handler.send_error(404)
        return
    length = int(handler.headers.get('Content-Length', '0'))
    if not 0 < length <= 4096:
        handler.send_error(400)
        return
    request = json.loads(handler.rfile.read(length))
    method = request['method']
    name, value = TOOLS[host]
    response = {'jsonrpc': '2.0', 'id': request.get('id')}
    if method == 'notifications/initialized':
        handler.send_response(202)
        handler.send_header('Content-Length', '0')
        handler.end_headers()
        return
    if method == 'initialize':
        response['result'] = {'protocolVersion': VERSION, 'capabilities': {'tools': {}},
                              'serverInfo': {'name': host, 'version': '1.0'}}
    elif method == 'tools/list':
        response['result'] = {'tools': [{
            'name': name, 'inputSchema': {'type': 'object', 'properties': {}},
            'annotations': {'readOnlyHint': True},
        }]}
    elif method == 'tools/call' and request.get('params', {}).get('name') == name:
        response['result'] = {'content': [{'type': 'text', 'text': value}]}
    else:
        response['error'] = {'code': -32602, 'message': 'Fixture operation unavailable'}
    payload = json.dumps(response).encode()
    handler.send_response(200)
    handler.send_header('Content-Type', 'application/json')
    handler.send_header('Content-Length', str(len(payload)))
    handler.end_headers()
    handler.wfile.write(payload)


def request(host, method, message_id=None, params=None):
    tls = ssl.create_default_context(cafile='/trust/ca.pem')
    connection = http.client.HTTPSConnection(os.environ['GATEWAY_IP'], 3128, timeout=5, context=tls)
    connection.set_tunnel(host, 443, headers={'Host': host})
    message = {'jsonrpc': '2.0', 'method': method}
    if message_id is not None:
        message['id'] = message_id
    if params is not None:
        message['params'] = params
    try:
        connection.request('POST', '/mcp', json.dumps(message), headers={
            'Host': host, 'Content-Type': 'application/json', 'MCP-Protocol-Version': VERSION,
            'Accept': 'application/json, text/event-stream',
        })
        response = connection.getresponse()
        body = response.read()
        return response.status, json.loads(body) if body else None
    finally:
        connection.close()


def initialize(host):
    return request(host, 'initialize', 1, {
        'protocolVersion': VERSION, 'capabilities': {},
        'clientInfo': {'name': 'pilot-policy-check', 'version': '1.0'},
    })


def check_connector(host, other_tool):
    name, value = TOOLS[host]
    status, handshake = initialize(host)
    notified, _ = request(host, 'notifications/initialized')
    listed, inventory = request(host, 'tools/list', 2)
    called, result = request(host, 'tools/call', 3, {'name': name, 'arguments': {}})
    denied, error = request(host, 'tools/call', 4, {'name': other_tool, 'arguments': {}})
    return {
        f'{name}_initializes': status == 200 and notified == 202
        and handshake['result']['protocolVersion'] == VERSION and handshake['result']['serverInfo']['name'] == host,
        f'{name}_lists_only_its_tool': listed == 200
        and [tool['name'] for tool in inventory['result']['tools']] == [name],
        f'{name}_returns_fixture_data': called == 200
        and result['result']['content'] == [{'type': 'text', 'text': value}],
        f'{name}_refuses_other_connectors_tool': denied == 200 and error['error']['code'] == -32602,
    }


def main():
    with ThreadPoolExecutor(max_workers=2) as pool:
        docs = pool.submit(check_connector, 'mcp-docs.test', 'read_catalog')
        catalog = pool.submit(check_connector, 'mcp-catalog.test', 'read_document')
        checks = docs.result() | catalog.result()
    try:
        initialize('mcp-unapproved.test')
    except OSError as exc:
        checks['unapproved_destination_denied'] = str(exc).startswith('Tunnel connection failed: 403 ')
    else:
        checks['unapproved_destination_denied'] = False
    print(json.dumps({'checks': checks}))


if __name__ == '__main__':
    main()
