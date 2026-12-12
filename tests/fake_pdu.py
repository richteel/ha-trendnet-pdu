"""A fake TPI-06 web API.

Response shapes come from the PDU's web UI; value formats (padded strings, no
`outletN_status` key, "℉") match a real TPI-06 on firmware 1.1.0.27.
"""

from __future__ import annotations

import json
from typing import Any

from aiohttp import web

USERNAME = "admin"
PASSWORD = "test-password"


def dashboard_body() -> dict[str, Any]:
    return {
        "dashSwitchInfo": {"uptime": "0 day(s),0 hr(s),59 min(s),52 sec(s)", "fw_version": "1.1.0.27"},
        "dashSystemStatus": {
            "voltage": "110.0",
            "current": "0.6",
            "frequency": "60.0",
            "temperature": " 94.8 ℉",  # firmware 1.1.0.27 uses U+2109
            "total_current": "2.1",
        },
        "dashAdminInfo": {
            "system_name": "TPI-06",
            "system_location": "MyLocation",
            "system_contact": "MyContact",
            "serial_no": "TESTSERIAL01",
        },
        "dashEtherInfo": {"mac_addr": "AA:BB:CC:DD:EE:FF", "ipv4_addr": "127.0.0.1"},
        "dashPowerConsumption": {
            "total_used_watts": "138.8 ",
            "total_max_watts": "1440.0",
            "total_available_watts": "1301.2",
            "out1_watts": "65.0",
            "out2_watts": "66.5",
            "out3_watts": "0.0",
            "out4_watts": "0.0",
            "out5_watts": "68.5",
            "out6_watts": "1.6",
        },
        "errCode": 0,
        "message": "OK",
    }


class FakePdu:
    """State and handlers for the fake PDU."""

    def __init__(self) -> None:
        self.tokens: set[str] = set()
        self.logins = 0
        self.names = {1: "Genesis", 2: "Exodus", 3: "Atlas", 4: "Mercury", 5: "pxe01", 6: "KVM Switch"}
        self.enabled = {1: True, 2: True, 3: False, 4: False, 5: True, 6: True}
        self.power = {1: "  65.0", 2: "  66.5", 3: "   0.0", 4: "   0.0", 5: "  68.5", 6: "   1.6"}
        self.reboots: list[int] = []
        self.requests: list[tuple[str, str, Any]] = []

    def app(self) -> web.Application:
        app = web.Application()
        app.router.add_post("/api/sys/login", self.login)
        app.router.add_get("/api/dashboard/agent", self.dashboard)
        app.router.add_get("/api/dashboard/switchview", self.switchview)
        app.router.add_put("/api/overview/outlet/enable", self.outlet_enable)
        app.router.add_put("/api/overview/outlet/reboot", self.outlet_reboot)
        return app

    def _authorised(self, request: web.Request) -> bool:
        header = request.headers.get("Authorization", "")
        return header.startswith("bearer ") and header[7:] in self.tokens

    async def _body(self, request: web.Request) -> Any:
        text = await request.text()
        body = json.loads(text) if text else None
        self.requests.append((request.method, request.path, body))
        return body

    async def login(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        creds = (body or {}).get("userLogin", {})
        if creds.get("usr") != USERNAME or creds.get("pwd") != PASSWORD:
            return web.json_response({"errCode": 1, "message": "Login failed"})
        self.logins += 1
        token = f"token-{self.logins}"
        self.tokens.add(token)
        return web.json_response(
            {"first_login": False, "token": token, "timeout": 3600, "errCode": 0, "message": "OK"}
        )

    async def dashboard(self, request: web.Request) -> web.Response:
        await self._body(request)
        if not self._authorised(request):
            return web.Response(status=403)
        return web.json_response(dashboard_body())

    async def switchview(self, request: web.Request) -> web.Response:
        await self._body(request)
        if not self._authorised(request):
            return web.Response(status=403)
        status: dict[str, Any] = {}
        for n in range(1, 7):
            on = self.enabled[n]
            status.update(
                {
                    f"outlet{n}_id": str(n),
                    f"outlet{n}_name": self.names[n],
                    f"outlet{n}_enable": on,
                    f"outlet{n}_power": self.power[n] if on else "   0.0",
                    f"outlet{n}_voltage": " 123" if on else "   0",
                    f"outlet{n}_current": "   0.6" if on else "   0.0",
                    f"outlet{n}_powrb_btn_en": True,
                }
            )
        status["outlet_power_reboot_en"] = True
        return web.json_response({"switchOutletStatus": status, "errCode": 0, "message": "OK"})

    async def outlet_enable(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        if not self._authorised(request):
            return web.Response(status=403)
        conf = body["outletEnConfs"]
        self.enabled[int(conf["outlet_id"])] = bool(conf["outlet_enable"])
        return web.json_response({"errCode": 0, "message": "OK"})

    async def outlet_reboot(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        if not self._authorised(request):
            return web.Response(status=403)
        self.reboots.append(int(body["outletRBConfs"]["outlet_id"]))
        return web.json_response({"errCode": 0, "message": "OK"})
