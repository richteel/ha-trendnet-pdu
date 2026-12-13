# TRENDnet PDU for Home Assistant

[![Release](https://img.shields.io/github/v/release/richteel/ha-trendnet-pdu)](https://github.com/richteel/ha-trendnet-pdu/releases)
[![Validate](https://github.com/richteel/ha-trendnet-pdu/actions/workflows/validate.yml/badge.svg)](https://github.com/richteel/ha-trendnet-pdu/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/github/license/richteel/ha-trendnet-pdu)](LICENSE)
[![Home Assistant 2025.3+](https://img.shields.io/badge/Home%20Assistant-2025.3%2B-41BDF5?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![Community forum](https://img.shields.io/badge/Community-forum-41BDF5?logo=discourse&logoColor=white)](https://community.home-assistant.io/t/trendnet-tpi-06-networked-pdu-local-control-no-hive-cloud-needed/1039472)

A Home Assistant integration for the **TRENDnet TPI-06** 6-outlet networked
rackmount PDU. It talks to the PDU's **local web API**, so it needs no
TRENDnet Hive cloud subscription and no internet access.

> **Unofficial.** TRENDnet does not publish this API. The integration uses the
> same calls as the PDU's own web interface. A firmware update could change
> them. Tested on firmware **1.1.0.27**. This project is not affiliated with
> or endorsed by TRENDnet, Inc.

## What you get

One device per PDU with:

| Entity | Example entity ID | Notes |
|---|---|---|
| Outlet switches (×6) | `switch.tpi_06_outlet_1` | Turns the outlet's relay on/off. On firmware that reports it, the `powered` attribute shows whether the outlet is actually live (1.1.0.27 does not). |
| Outlet power (×6) | `sensor.tpi_06_outlet_1_power` | W |
| Outlet voltage (×6) | `sensor.tpi_06_outlet_1_voltage` | V |
| Outlet current (×6) | `sensor.tpi_06_outlet_1_current` | A |
| Outlet energy (×6) | `sensor.tpi_06_outlet_1_energy` | kWh, for the Energy dashboard (see below) |
| Outlet name (×6) | `sensor.tpi_06_outlet_1_name` | The name set on the PDU, for example "Genesis" |
| Outlet power cycle (×6) | `button.tpi_06_outlet_1_power_cycle` | Same as the web interface's Reboot button |
| Total power | `sensor.tpi_06_total_power` | W |
| Total energy | `sensor.tpi_06_total_energy` | kWh |
| Total current | `sensor.tpi_06_total_current` | A |
| Input voltage | `sensor.tpi_06_input_voltage` | V |
| Frequency | `sensor.tpi_06_frequency` | Hz |
| Temperature, available power | | Diagnostic |
| Maximum power, uptime, power cycle all outlets | | Disabled by default |

### Entities are named by outlet number, not outlet name

Every entity is named and identified by its **outlet number** (`outlet_1` to
`outlet_6`). The names stored on the PDU are only shown as the values of the
`Outlet N name` sensors. If you rename an outlet on the PDU, no entity ID,
display name, automation or dashboard changes.

If you want friendlier names in Home Assistant, rename the entities in Home
Assistant itself. Or show the `Outlet N name` sensor next to the switch on a
dashboard.

## Installation

### Marketplace (Home Assistant 2026.11 and newer, recommended)

[![Open in your Home Assistant Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=richteel&repository=ha-trendnet-pdu&category=integration)

1. Go to **Settings → Marketplace** and select **Add from link** (upper right).
2. Enter `richteel/ha-trendnet-pdu`, then select **Add**. The first time, Home
   Assistant asks you to connect GitHub with a device code.
3. Open **TRENDnet PDU**, select **Install**, and restart if asked.

### HACS (Home Assistant before 2026.11)

1. In HACS, open the menu → **Custom repositories**.
2. Add `https://github.com/richteel/ha-trendnet-pdu` with type **Integration**.
3. Install **TRENDnet PDU**, then restart Home Assistant.

### Manual

Copy `custom_components/trendnet_pdu` into your Home Assistant
`config/custom_components/` folder and restart.

## Setup

**Settings → Devices & services → Add integration → TRENDnet PDU**, then enter:

- **Host**: the PDU's IP address, for example `192.168.10.80`. Give the PDU a
  DHCP reservation or a static IP. If the address changes, use **Reconfigure**
  on the integration.
- **Username / password**: the web interface's admin login.

Options: **Poll interval** (default 15 s).

The device is named after the PDU's *System Name* when you add it. Renaming
the PDU later does not rename the device in Home Assistant.

## Example dashboard

[`examples/tpi-06-dashboard.yaml`](examples/tpi-06-dashboard.yaml) is a
ready-made dashboard. It uses only built-in cards (Sections view):

- Badges for total power, current, input voltage, frequency and temperature.
- A load gauge (0–1440 W), headroom, total current and a 24-hour total power graph.
- One section per outlet. Each has the PDU's outlet name as a heading badge,
  the on/off tile, power draw with a trend line, voltage, current, and a
  power-cycle button.
- 24-hour and 7-day power graphs for all outlets, and a 7-day temperature and
  input-voltage graph.

![Overview and outlets](docs/images/dashboard-outlets.png)
![Power by outlet](docs/images/dashboard-power-by-outlet.png)
![Diagnostics](docs/images/dashboard-diagnostics.png)

To use it, create a new dashboard from scratch, open the **Raw configuration
editor**, and paste the file in. Before you save:

- **Entity ID prefix.** The file uses `office_tpi_06`, because that PDU is in
  an area called Office. Home Assistant puts the area in entity IDs. Find and
  replace `office_tpi_06` with your own prefix, for example `tpi_06`.
- **Locked and confirmed outlets.** Outlet 1 is read-only: its tile does
  nothing and it has no power-cycle button, because in this setup it feeds the
  machine running Home Assistant. Outlets 2 and 5 ask for confirmation before
  switching. Every power-cycle button asks for confirmation. Adjust these to
  match what is plugged into your outlets.

A dashboard lock does not stop automations or voice assistants from using a
switch. To protect an outlet that feeds Home Assistant itself, also disable its
power-cycle button entity and keep the switch out of voice assistants.

## Energy dashboard

The PDU reports only instantaneous power, so the integration adds up the power
readings itself into **energy sensors** in kWh: one per outlet
(`Outlet N energy`) and one for the whole PDU (`Total energy`). They are ready
for the Energy dashboard with no helpers:

1. Settings → Dashboards → **Energy** → *Individual devices* → **Add device**.
2. Pick the `Outlet N energy` sensors you want to track.

Notes:

- Energy is counted from when the sensors are first created (upgrading does
  not fill in past history). The running total is kept across restarts.
- Time while Home Assistant is stopped or the PDU is unreachable is not
  counted, so totals can read slightly low, never high.
- Add **either** the outlet sensors **or** `Total energy` as individual
  devices, not both, or the same energy is counted twice. Alternatively, add
  `Total energy` and set it as the *upstream device* of each outlet.
- The PDU is not your utility meter, so do not add these under *Electricity
  grid*.
- Accuracy depends on the PDU's power readings and the poll interval (15 s by
  default). Short spikes between polls are not seen.

## Notes and caveats

- Turning an outlet off cuts power to whatever is plugged into it. Consider
  requiring confirmation on dashboard cards (`tap_action` → `confirmation`) for
  outlets that feed servers.
- The PDU's own power-on/off delay (Outlet → Settings) still applies to
  commands from Home Assistant.
- All communication is plain HTTP on the local network, the same as the web
  interface with HTTPS disabled.
- The integration logs in with the web interface's account. The PDU is a small
  device, so keep the poll interval reasonable. If you find that using the web
  interface logs the integration out (or the reverse), please open an issue.
  The integration logs in again automatically when its session is rejected.

## Checking a PDU without Home Assistant

`scripts/probe.py` uses only the Python standard library. It logs in and prints
what the integration would read. It is read-only unless you pass `--toggle`.

```
python scripts/probe.py 192.168.10.80
python scripts/probe.py 192.168.10.80 --save probe-output.json
```

If the integration misbehaves on your firmware, please open an issue with the
probe output. Remove the serial number and MAC first.

## Support and discussion

- **Questions, ideas, and sharing your setup:** the
  [Home Assistant Community forum thread](https://community.home-assistant.io/t/trendnet-tpi-06-networked-pdu-local-control-no-hive-cloud-needed/1039472).
- **Bugs and firmware compatibility reports:**
  [GitHub issues](https://github.com/richteel/ha-trendnet-pdu/issues).

## Development

```
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
pytest
```

`tests/` runs the API client against a fake PDU (`tests/fake_pdu.py`) built
from the response formats used by the PDU's web interface.

`tests_ha/` loads the whole integration into a test Home Assistant instance
against the same fake PDU. These tests need Linux (or WSL):

```
pip install -r requirements-test-ha.txt
pytest tests_ha
```

## License

MIT

## Trademarks

TRENDnet is a trademark of TRENDnet, Inc. It is used here only to identify the
hardware this integration works with. This project is not affiliated with,
sponsored by, or endorsed by TRENDnet, Inc.
