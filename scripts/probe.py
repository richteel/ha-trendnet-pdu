#!/usr/bin/env python3
"""Check a TRENDnet PDU's local API before (or without) installing the integration.

Uses only the Python standard library. It asks for the password interactively
(or reads TRENDNET_PDU_PASSWORD), logs in, and prints what the integration
would see. By default it only READS from the PDU.

    python scripts/probe.py 192.168.10.80
    python scripts/probe.py 192.168.10.80 --save probe-output.json
    python scripts/probe.py 192.168.10.80 --toggle 6    # turns outlet 6 off, then on again

The --save file contains the raw API responses (serial number, MAC, outlet
names). Review it before sharing it in a bug report.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request


def call(base: str, method: str, path: str, token: str = "", payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Authorization", f"bearer {token}")
    if data is not None:
        req.add_header("Content-Type", "text/plain;charset=UTF-8")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8", "replace")
            status = resp.status
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", "replace")
        status = err.code
    try:
        return status, json.loads(body) if body else None
    except ValueError:
        return status, body


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("host", help="PDU IP address or host name")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--save", metavar="FILE", help="write raw responses to FILE")
    parser.add_argument(
        "--toggle",
        type=int,
        metavar="N",
        help="turn outlet N off, wait, and turn it back on (CUTS POWER to that outlet)",
    )
    args = parser.parse_args()

    base = "http://" + args.host.removeprefix("http://").rstrip("/")
    password = os.environ.get("TRENDNET_PDU_PASSWORD") or getpass.getpass(
        f"Password for {args.username}@{args.host}: "
    )

    status, login = call(
        base, "POST", "/api/sys/login", payload={"userLogin": {"usr": args.username, "pwd": password}}
    )
    print(f"login: HTTP {status}, errCode={login.get('errCode') if isinstance(login, dict) else login!r}")
    if not isinstance(login, dict) or not login.get("token"):
        print("Login failed.")
        return 1
    token = login["token"]
    print(f"  token timeout: {login.get('timeout')} s, first_login: {login.get('first_login')}")

    results = {"login": {k: v for k, v in login.items() if k != "token"}}
    for name, path in (
        ("dashboard", "/api/dashboard/agent"),
        ("switchview", "/api/dashboard/switchview"),
        ("outlet_general", "/api/outlet/config/general"),
    ):
        status, data = call(base, "GET", path, token)
        results[name] = {"http": status, "body": data}
        print(f"{name}: HTTP {status}")

    dash = results["dashboard"]["body"] or {}
    system = dash.get("dashSystemStatus", {})
    power = dash.get("dashPowerConsumption", {})
    print("\nPDU totals")
    print(
        f"  voltage={system.get('voltage')!r} total_current={system.get('total_current')!r} "
        f"frequency={system.get('frequency')!r} temperature={system.get('temperature')!r}"
    )
    print(
        f"  used={power.get('total_used_watts')!r} max={power.get('total_max_watts')!r} "
        f"available={power.get('total_available_watts')!r}"
    )

    outlets = (results["switchview"]["body"] or {}).get("switchOutletStatus", {})
    print("\nOutlets")
    for n in range(1, 7):
        p = f"outlet{n}_"
        print(
            f"  {n}: name={outlets.get(p + 'name')!r} enable={outlets.get(p + 'enable')!r} "
            f"status={outlets.get(p + 'status')!r} power={outlets.get(p + 'power')!r} "
            f"voltage={outlets.get(p + 'voltage')!r} current={outlets.get(p + 'current')!r}"
        )

    if args.toggle:
        n = args.toggle
        answer = input(
            f"\nThis will cut power to outlet {n} ({outlets.get(f'outlet{n}_name')!r}). Type YES: "
        )
        if answer == "YES":
            for value in (0, 1):
                status, data = call(
                    base,
                    "PUT",
                    "/api/overview/outlet/enable",
                    token,
                    {"outletEnConfs": {"outlet_id": n, "outlet_enable": value}},
                )
                print(f"set outlet {n} -> {value}: HTTP {status}, {data!r}")
                time.sleep(8)
                _, sv = call(base, "GET", "/api/dashboard/switchview", token)
                o = (sv or {}).get("switchOutletStatus", {})
                print(f"  now enable={o.get(f'outlet{n}_enable')!r} status={o.get(f'outlet{n}_status')!r}")
            results["toggle"] = "done"
        else:
            print("Skipped.")

    if args.save:
        with open(args.save, "w", encoding="utf-8") as fh:
            json.dump(results, fh, indent=2)
        print(f"\nRaw responses written to {args.save}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
