import importlib.util
import os
from pathlib import Path
import socket
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch


HOST = 'approved.example'
PUBLIC_IPV4 = '8.8.8.8'
PUBLIC_IPV6 = '2001:4860:4860::8888'


class GatewayDnsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        mitmproxy = ModuleType('mitmproxy')
        mitmproxy.ctx = SimpleNamespace()
        mitmproxy.exceptions = SimpleNamespace()
        mitmproxy.http = SimpleNamespace()
        source = Path(__file__).resolve().parents[1] / 'tls_gateway.py'
        spec = importlib.util.spec_from_file_location('gateway_under_test', source)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'mitmproxy': mitmproxy}):
            with patch.dict(os.environ, {'POC_ALLOWED_HOSTS': HOST}):
                spec.loader.exec_module(module)
        self.gateway = module.addons[0]
        self.resolver = AsyncMock()
        loop = SimpleNamespace(getaddrinfo=self.resolver)
        self.enterContext(patch.object(module, 'asyncio', SimpleNamespace(get_running_loop=lambda: loop)))
        self.server = SimpleNamespace(address=(HOST, 443), sni=HOST, error=None)

    @staticmethod
    def answer(ip):
        if ':' in ip:
            return socket.AF_INET6, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', (ip, 443, 0, 0)
        return socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', (ip, 443)

    async def test_pins_one_resolved_public_address_and_keeps_tls_hostname(self):
        self.resolver.return_value = [self.answer(PUBLIC_IPV4), self.answer(PUBLIC_IPV6)]

        await self.gateway.server_connect(SimpleNamespace(server=self.server))

        self.resolver.assert_awaited_once_with(HOST, 443, type=socket.SOCK_STREAM)
        self.assertEqual(self.server.address, (PUBLIC_IPV4, 443))
        self.assertEqual(self.server.sni, HOST)
        self.assertIsNone(self.server.error)

    async def test_rejects_mixed_answers_even_when_first_address_is_public(self):
        for nonpublic_ip in ('10.0.0.10', '169.254.169.254', '::1'):
            with self.subTest(ip=nonpublic_ip):
                self.server.error = None
                self.resolver.return_value = [self.answer(PUBLIC_IPV4), self.answer(nonpublic_ip)]

                await self.gateway.server_connect(SimpleNamespace(server=self.server))

                self.assertEqual(self.server.address, (HOST, 443))
                self.assertEqual(self.server.error, 'egress upstream policy denied')

    async def test_rejects_missing_or_unavailable_dns_answers(self):
        self.resolver.side_effect = [[], OSError('resolver unavailable')]
        for case in ('empty response', 'resolver error'):
            with self.subTest(case=case):
                self.server.error = None

                await self.gateway.server_connect(SimpleNamespace(server=self.server))

                self.assertEqual(self.server.address, (HOST, 443))
                self.assertEqual(self.server.error, 'egress upstream policy denied')

    async def test_rejects_unapproved_tls_hostname_before_resolving(self):
        self.server.sni = 'other.example'

        await self.gateway.server_connect(SimpleNamespace(server=self.server))

        self.resolver.assert_not_awaited()
        self.assertEqual(self.server.error, 'egress upstream policy denied')
