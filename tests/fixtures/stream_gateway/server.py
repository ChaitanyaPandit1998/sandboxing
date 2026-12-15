"""Synthetic TLS/SSE backend and supervised gateway; no model or credential access."""
import datetime
import ipaddress
import os
import pathlib
import socketserver
import ssl
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from mitmproxy import dns
from mitmproxy.certs import CertStore
from mcp_fixture import handle_mcp_post

root = pathlib.Path('/tmp/ca')
fixture_hosts = os.environ.get('FIXTURE_HOSTS', 'fixture.test').split(',')
CertStore.from_store(root, 'mitmproxy', 2048)
material = (root / 'mitmproxy-ca.pem').read_bytes()
ca_key = serialization.load_pem_private_key(material, password=None)
ca_cert = x509.load_pem_x509_certificate(material)
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
now = datetime.datetime.now(datetime.timezone.utc)
leaf_key = root / 'fixture-key.pem'
leaf_key.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
leaf_key.chmod(0o600)


def server_context(hosts, *, trusted=True, expired=False):
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hosts[0])])
    cert = (x509.CertificateBuilder().subject_name(subject)
            .issuer_name(ca_cert.subject if trusted else subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=2))
            .not_valid_after(now + datetime.timedelta(days=-1 if expired else 1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(host) for host in hosts]), critical=False)
            .sign(ca_key if trusted else key, hashes.SHA256()))
    cert_path = root / f'{hosts[0]}-cert.pem'
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, leaf_key)
    return context


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_args):
        pass

    def do_POST(self):
        handle_mcp_post(self)

    def do_GET(self):
        redirects = {
            '/redirect-same': '/navigation-target',
            '/redirect-approved': 'https://second.test/navigation-target',
            '/redirect-denied': 'https://unapproved.test/navigation-target',
        }
        if self.path in redirects:
            self.send_response(302)
            self.send_header('Location', redirects[self.path])
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        if self.path == '/navigation-target':
            print('navigation fixture received target request', flush=True)
            body = b'fixture target\n'
            self.send_response(200)
            # Each accepted fixture socket has its own peer port while it is open.
            self.send_header('X-Fixture-Connection', str(self.client_address[1]))
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == '/certificate-check':
            print('certificate fixture received HTTP request', flush=True)
        if self.path == '/reset':
            self.close_connection = True
            return
        if self.path == '/503':
            self.send_response(503)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Transfer-Encoding', 'chunked')
        self.end_headers()
        try:
            count = 100 if self.path == '/slow' else 2
            for i in range(count):
                data = f'data: event-{i}\n\n'.encode()
                self.wfile.write(f'{len(data):x}\r\n'.encode() + data + b'\r\n')
                self.wfile.flush()
                if self.path == '/truncate':
                    self.close_connection = True
                    return
                time.sleep(2 if self.path == '/stall' else 0.2)
            data = b'data: [DONE]\n\n'
            self.wfile.write(f'{len(data):x}\r\n'.encode() + data + b'\r\n0\r\n\r\n')
            self.wfile.flush()
        except (OSError, ssl.SSLError):
            pass
        self.close_connection = True


class ResolutionHandler(socketserver.BaseRequestHandler):
    def handle(self):
        payload, transport = self.request
        request = dns.DNSMessage.unpack(payload)
        answers = []
        for question in request.questions:
            if question.name != 'fixture.test' or question.type != dns.types.A or question.class_ != dns.classes.IN:
                continue
            addresses = pathlib.Path('/fixture/fixture-addresses.txt').read_text().splitlines()
            answers.extend(dns.ResourceRecord(question.name, dns.types.A, dns.classes.IN, 0,
                                              ipaddress.IPv4Address(address).packed) for address in addresses)
        transport.sendto(request.succeed(answers).packed, self.client_address)
        print('resolution fixture answered DNS', flush=True)


if os.environ.get('FIXTURE_RESOLUTION') == '1':
    resolver = socketserver.UDPServer(('127.0.0.1', 53), ResolutionHandler)
    threading.Thread(target=resolver.serve_forever, daemon=True).start()

server = ThreadingHTTPServer(('127.0.0.1', 9443), Handler)
if os.environ.get('FIXTURE_CERTIFICATES') == '1':
    context = server_context(['fixture.test'])
    alternate_contexts = {
        'untrusted.test': server_context(['untrusted.test'], trusted=False),
        'expired.test': server_context(['expired.test'], expired=True),
    }

    def select_certificate(connection, server_name, _initial_context):
        connection.context = alternate_contexts.get(server_name, context)

    context.sni_callback = select_certificate
else:
    context = server_context(fixture_hosts)
server.socket = context.wrap_socket(server.socket, server_side=True)
threading.Thread(target=server.serve_forever, daemon=True).start()
args = ['mitmdump', '-q', '--listen-port', '3128', '--set', 'confdir=/tmp/ca',
        '--set', 'ssl_verify_upstream_trusted_ca=/tmp/ca/mitmproxy-ca-cert.pem',
        '--set', 'connection_strategy=lazy', '--set', 'upstream_cert=false',
        '--set', 'rawtcp=false', '--set', 'http2=false', '--set', 'ssl_insecure=false',
        '--set', 'validate_inbound_headers=true', '-s', '/fixture/route.py']
while True:
    child = subprocess.Popen(args)
    pathlib.Path('/tmp/gateway.pid').write_text(str(child.pid))
    child.wait()
    time.sleep(0.2)
