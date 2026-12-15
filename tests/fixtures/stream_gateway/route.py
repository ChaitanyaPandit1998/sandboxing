"""TEST ONLY: route synthetic hostnames to a loopback TLS fixture.

The resolution case invokes the standard resolver and address-policy hook before
routing only approved synthetic destinations to the fixture.
The fixture container has only an internal Docker network and no real provider access.
"""
import os

from tls_gateway import Gateway

FIXTURE_HOSTS = set(os.environ.get('FIXTURE_HOSTS', 'fixture.test').split(','))


class FixtureGateway(Gateway):
    async def server_connect(self, data):
        host, port = data.server.address
        if host in self.allowed and host in FIXTURE_HOSTS and port == 443 and data.server.sni == host:
            data.server.address = ('127.0.0.1', 9443)
        else:
            data.server.error = 'fixture upstream denied'


class ResolutionGateway(Gateway):
    async def server_connect(self, data):
        await super().server_connect(data)
        if data.server.error:
            print('resolution fixture rejected upstream address', flush=True)
            return
        address, port = data.server.address
        if (address not in {'8.8.8.8', '1.1.1.1'} or port != 443
                or data.server.sni != 'fixture.test'):
            data.server.error = 'unexpected fixture address'
            return
        print(f'resolution fixture approved {address}', flush=True)
        # Exercise the production decision above without dialing the reported address.
        data.server.address = ('127.0.0.1', 9443)


addons = [ResolutionGateway() if os.environ.get('FIXTURE_RESOLUTION') == '1' else FixtureGateway()]
