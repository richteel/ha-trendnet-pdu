"""Home Assistant tests: run the integration against the fake PDU.

These need pytest-homeassistant-custom-component (requirements-test-ha.txt), so
they live apart from the plain API tests in tests/.
"""

from __future__ import annotations

from aiohttp.test_utils import TestServer
import pytest

from tests.fake_pdu import FakePdu

pytest_plugins = ["pytest_homeassistant_custom_component"]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load custom_components/ in these tests."""
    return


@pytest.fixture
async def fake_pdu(socket_enabled):
    """Start the fake PDU on localhost."""
    fake = FakePdu()
    server = TestServer(fake.app(), host="127.0.0.1")
    await server.start_server()
    fake.server = server
    yield fake
    await server.close()
