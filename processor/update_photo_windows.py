#!/usr/bin/env python3
"""Refresh TOMZ photography twilight windows at 08:00 Europe/Copenhagen."""
from __future__ import annotations
import json, math
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "psc-live.json"
TZ = ZoneInfo("Europe/Copenhagen")
PLACES = {
    "gudbjerg": {"name": "Gudbjerg", "latitude": 55.153977, "longitude": 10.685859},
    "olstykke": {"name": "Ølstykke", "latitude": 55.781502, "longitude": 12.166170},
}

def solar_altitude(dt, lat, lon):
    utc = dt.astimezone(ZoneInfo("UTC"))
    n = utc.timetuple().tm_yday
    hour = utc.hour + utc.minute / 60 + utc.second / 3600
    g = 2 * math.pi / 365 * (n - 1 + (hour - 12) / 24)
    eq = 229.18 * (0.000075 + 0.001868*math.cos(g) - 0.032077*math.sin(g)
        - 0.014615*math.cos(2*g) - 0.040849*math.sin(2*g))
    dec = (0.006918 - 0.399912*math.cos(g) + 0.070257*math.sin(g)
        - 0.006758*math.cos(2*g) + 0.000907*math.sin(2*g)
        - 0.002697*math.cos(3*g) + 0.00148*math.sin(3*g))
    solar_min = (utc.hour*60 + utc.minute + utc.second/60 + eq + 4*lon) % 1440
    ha = math.radians(solar_min / 4 - 180)
    phi = math.radians(lat)
    cz = math.sin(phi)*math.sin(dec) + math.cos(phi)*math.cos(dec)*math.cos(ha)
    return 90 - math.degrees(math.acos(max(-1.0, min(1.0, cz))))

def crossing(day, lat, lon, target, direction):
    start = datetime(day.year, day.month, day.day, tzinfo=TZ)
    prev_t, prev_a = start, solar_altitude(start, lat, lon)
    for minute in range(1, 1441):
        cur_t = start + timedelta(minutes=minute)
        cur_a = solar_altitude(cur_t, lat, lon)
        crossed = (prev_a > target >= cur_a) if direction == "down" else (prev_a < target <= cur_a)
        if crossed:
            fraction = (target-prev_a)/(cur_a-prev_a) if cur_a != prev_a else 0
            return prev_t + (cur_t-prev_t)*fraction
        prev_t, prev_a = cur_t, cur_a
    return None

def make_window(day, place, morning):
    lat, lon = place["latitude"], place["longitude"]
    if morning:
        start = crossing(day, lat, lon, -6.0, "up")
        end = crossing(day, lat, lon, -1.0, "up")
    else:
        start = crossing(day, lat, lon, -1.0, "down")
        end = crossing(day, lat, lon, -6.0, "down")
    if not start or not end:
        return {"date": day.isoformat(), "start": None, "end": None,
                "label": "Intet beregneligt fotovindue denne dato"}
    return {"date": day.isoformat(), "start": start.isoformat(timespec="minutes"),
            "end": end.isoformat(timespec="minutes"),
            "label": f"{start:%H:%M}–{end:%H:%M}"}

def main():
    now = datetime.now(TZ)
    if now.hour != 8:
        print(f"Skip: Copenhagen time is {now:%H:%M}; only refresh at 08:00.")
        return 0
    data = json.loads(OUT.read_text(encoding="utf-8"))
    today, tomorrow = now.date(), now.date() + timedelta(days=1)
    result = {}
    for key, place in PLACES.items():
        result[key] = {
            "name": place["name"],
            "coordinates": {"latitude": place["latitude"], "longitude": place["longitude"]},
            "evening": make_window(today, place, False),
            "morning": make_window(tomorrow, place, True),
        }
    data["photo_windows"] = result
    data["photo_windows_updated_at"] = now.isoformat(timespec="seconds")
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Updated Gudbjerg and Ølstykke windows at", now.isoformat())
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
