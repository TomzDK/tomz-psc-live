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
    """Temperature indicator only; independent of Polar Vortex status."""
    if temp_c is None:
        return {"code": "unknown", "label": "TEMPERATURDATA MANGLER", "color": "grey"}
    # Classify to the nearest whole degree so the specified integer bands
    # cover decimal-valued model temperatures without gaps.
    rounded = math.floor(float(temp_c) + 0.5)
    if -82 >= rounded >= -78:
        return {"code": "inactive", "label": "INAKTIV", "color": "red"}
    if -86 <= rounded <= -83:
        return {"code": "good_activity", "label": "GOD AKTIVITET", "color": "green"}
    if -90 <= rounded <= -87:
        return {"code": "extreme_activity", "label": "EKSTREM AKTIVITET", "color": "orange"}
    return {"code": "outside_range", "label": "UDEN FOR TEMPERATURSKALA", "color": "grey"}

def fetch_location(key: str, loc: dict) -> dict:
    hourly = []
    for level in LEVELS:
        hourly += [f"temperature_{level}hPa", f"relative_humidity_{level}hPa"]
    params = {
        "latitude": loc["latitude"], "longitude": loc["longitude"],
        "hourly": ",".join(hourly), "forecast_hours": 24,
        "timezone": "Europe/Copenhagen", "temperature_unit": "celsius",
        "wind_speed_unit": "ms"
    }
    response = requests.get(API, params=params, timeout=45)
    response.raise_for_status()
    payload = response.json()
    h = payload.get("hourly") or {}
    times = h.get("time") or []
    if not times:
        raise RuntimeError(f"No hourly timestamps returned for {key}")
    count = min(24, len(times))
    forecast = []
    for i in range(count):
        profile = []
        for level in LEVELS:
            tv = (h.get(f"temperature_{level}hPa") or [None] * count)[i]
            rhv = (h.get(f"relative_humidity_{level}hPa") or [None] * count)[i]
            if tv is None:
                continue
            try:
                rh_ice = ice_relative_humidity(float(tv), float(rhv)) if rhv is not None else None
            except (TypeError, ValueError, OverflowError):
                rh_ice = None
            profile.append({
                "pressure_hpa": level,
                "altitude_approx_km": ALTITUDE_KM[level],
                "temperature_c": round(float(tv), 2),
                "temperature_potential": temperature_class(float(tv)),
                "relative_humidity_model_pct": round(float(rhv), 2) if rhv is not None else None,
                "relative_humidity_ice_pct": round(rh_ice, 1) if rh_ice is not None else None,
                "ice_supersaturated": bool(rh_ice is not None and rh_ice >= 100.0)
            })
        valid_temps = [p["temperature_c"] for p in profile]
        coldest = min(valid_temps) if valid_temps else None
        coldest_level = next((p["pressure_hpa"] for p in profile
                              if p["temperature_c"] == coldest), None)
        supersaturated = [p for p in profile if p["ice_supersaturated"]]
        dt = datetime.fromisoformat(times[i])
        forecast.append({
            "time": dt.isoformat(),
            "profile": profile,
            "coldest_temperature_c": round(coldest, 2) if coldest is not None else None,
            "coldest_pressure_hpa": coldest_level,
            "temperature_class": temperature_class(coldest),
            "ice_supersaturation_detected": bool(supersaturated),
            "ice_supersaturated_levels_hpa": [p["pressure_hpa"] for p in supersaturated],
            "psc_type_ii_model_potential": bool(coldest is not None and coldest <= -85.15 and supersaturated),
            "quality": "limited" if len(profile) < len(LEVELS) else "model_estimate"
        })
    # Retain only timestamps in the next 24-hour window relative to retrieval.
    now = datetime.now(TZ)
    start = now.replace(minute=0, second=0, microsecond=0)
    end = start + timedelta(hours=24)
    forecast = [
        x for x in forecast
        if start <= datetime.fromisoformat(x["time"]).replace(tzinfo=TZ) <= end
    ]
    return {
        "key": key, "label": loc["label"],
        "coordinates": {"latitude": loc["latitude"], "longitude": loc["longitude"]},
        "current": forecast[0] if forecast else {},
        "forecast": forecast,
        "observations": [x for x in forecast if datetime.fromisoformat(x["time"]).hour in (6, 18)]
    }

def main() -> int:
    generated = datetime.now(timezone.utc).isoformat()
    result = {
        "schema_version": 2,
        "generated_at_utc": generated,
        "source": "Open-Meteo GFS",
        "source_url": "https://open-meteo.com/en/docs/gfs-api",
        "forecast_hours": 24,
        "pressure_levels_hpa": list(LEVELS),
        "altitude_approx_km": {str(k): v for k, v in ALTITUDE_KM.items()},
        "temperature_indicator_bands_c": {
            "inactive_red": [-78, -82],
            "good_activity_green": [-83, -86],
            "extreme_activity_orange": [-87, -90],
            "classification": "nearest_whole_degree"
        },
        "scientific_note": (
            "Model-derived potential only; not satellite confirmation. Upper-stratospheric "
            "humidity is uncertain. RH over ice is estimated by converting model RH assumed "
            "relative to liquid water using Murphy-Koop saturation vapour pressures."
        ),
        "locations": {}
    }
    errors = []
    for key, loc in LOCATIONS.items():
        try:
            result["locations"][key] = fetch_location(key, loc)
        except Exception as exc:
            errors.append(f"{key}: {type(exc).__name__}: {exc}")
            result["locations"][key] = {
                "key": key, "label": loc["label"],
                "coordinates": {"latitude": loc["latitude"], "longitude": loc["longitude"]},
                "current": {}, "forecast": [], "observations": [], "error": str(exc)
            }
    result["polar_vortex"] = {
        "denmark": "ANALYSE AFVENTES",
        "reason": "A validated hemispheric PV-gradient analysis is not implemented in this release."
    }
    result["warnings"] = errors
    # Preserve the separately scheduled daily astronomy calculation when the
    # regular 6-hour PSC forecast rebuilds the shared JSON document.
    if OUT.exists():
        try:
            previous = json.loads(OUT.read_text(encoding="utf-8"))
            for key in ("photo_windows", "photo_windows_updated_at"):
                if key in previous:
                    result[key] = previous[key]
        except (OSError, json.JSONDecodeError):
            pass
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {OUT}")
    if errors:
        print("\\n".join(errors), file=sys.stderr)
        return 0  # JSON includes explicit per-location error state; workflow can publish it.
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
