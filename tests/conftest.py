"""Test helpers.

api.py depends only on aiohttp, so it is loaded straight from its file
(importing the package would pull in Home Assistant).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

API_PATH = Path(__file__).parents[1] / "custom_components" / "trendnet_pdu" / "api.py"

_spec = importlib.util.spec_from_file_location("trendnet_pdu_api", API_PATH)
assert _spec and _spec.loader
api = importlib.util.module_from_spec(_spec)
sys.modules["trendnet_pdu_api"] = api
_spec.loader.exec_module(api)
