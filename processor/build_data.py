#!/usr/bin/env python3
"""Build a cautious, model-derived PSC Type II potential forecast."""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "psc-live.json"
API = "https://api.open-meteo.com/v1/gfs"
TZ = ZoneInfo("Europe/Copenhagen")
LEVELS = (70, 50, 30)  # PSC dashboard levels (hPa)
ALTITUDE_KM = {30: 24.0, 50: 21.0, 70: 19.0}  # approximate geopotential heights
LOCATIONS = {
    "denmark": {"label": "Danmark", "latitude": 56.0, "longitude": 10.0},
}

def saturation_vapour_pressure_water(t: float) -> float:
    """Murphy & Koop (2005), liquid water saturation vapour pressure, Pa."""
    return math.exp(54.842763 - 6763.22 / t - 4.210 * math.log(t)
                    + 0.000367 * t
                    + math.tanh(0.0415 * (t - 218.8))
                    * (53.878 - 1331.22 / t - 9.44523 * math.log(t)
                       + 0.014025 * t))

def saturation_vapour_pressure_ice(t: float) -> float:
    """Murphy & Koop (2005), ice saturation vapour pressure, Pa."""
    return math.exp(9.550426 - 5723.265 / t + 3.53068 * math.log(t)
                    - 0.00728332 * t)

def ice_relative_humidity(temp_c: float, rh_water_pct: float) -> float:
    """Convert model RH (assumed relative to liquid water) to RH over ice."""
    t = temp_c + 273.15
    if not (150.0 < t < 273.16 and math.isfinite(rh_water_pct)):
        raise ValueError("Temperature or humidity outside calculation domain")
    return rh_water_pct * saturation_vapour_pressure_water(t) / saturation_vapour_pressure_ice(t)

def temperature_class(temp_c: float | None) -> dict:
    """Three operational temperature-potential categories; not cloud detection."""
    if temp_c is None:
        return {"code": "unknown", "label": "TEMPERATURDATA MANGLER", "color": "grey"}
    if temp_c > -80.0:
        return {"code": "inactive", "label": "INAKTIV", "color": "red"}
    if temp_c > -83.0:
        return {"code": "increasing", "label": "TILTAGENDE", "color": "orange"}
    return {"code": "active", "label": "AKTIV", "color": "green"}

