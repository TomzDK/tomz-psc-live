#!/usr/bin/env python3
"""Send one PSC email alert when forecast conditions overlap a photo window."""
from __future__ import annotations

import json
import os
import smtplib
import ssl
import sys
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "data" / "psc-live.json"
STATE_FILE = ROOT / "data" / "psc-alert-state.json"
TZ = ZoneInfo("Europe/Copenhagen")
THRESHOLD_C = -85.15
RECIPIENTS = ["rasa.ohmann@live.dk", "kontakt@tomz.dk"]
SUBJECT = "Mulige observationsforhold for perlemorsskyer!"
TEST_SUBJECT = "TEST – TOMZ PSC LIVE mail-alarm"


def parse_time(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return dt.replace(tzinfo=TZ) if dt.tzinfo is None else dt.astimezone(TZ)


def find_window_matches(data: dict) -> list[dict]:
    matches = []
    windows_by_location = data.get("photo_windows") or {}
    locations = data.get("locations") or {}
    for key, windows in windows_by_location.items():
        forecast = (locations.get("denmark") or {}).get("forecast") or []
        for period in ("morning", "evening"):
            window = windows.get(period) or {}
            start_raw, end_raw = window.get("start"), window.get("end")
            if not start_raw or not end_raw:
                continue
            start, end = parse_time(start_raw), parse_time(end_raw)
            # Hourly model timestamps are representative values; allow a 30-minute
            # margin at either edge so a 45-minute twilight window is not missed.
            candidates = []
            for item in forecast:
                raw_time = item.get("time")
                temp = item.get("coldest_temperature_c")
                if raw_time is None or temp is None:
                    continue
                valid = parse_time(raw_time)
                if start - timedelta(minutes=30) <= valid <= end + timedelta(minutes=30):
                    candidates.append((valid, float(temp)))
            qualifying = [(valid, temp) for valid, temp in candidates if temp < THRESHOLD_C]
            if qualifying:
                matches.append({
                    "location": windows.get("name", key),
                    "period": "Morgen" if period == "morning" else "Aften",
                    "label": window.get("label") or f"{start:%H:%M}–{end:%H:%M}",
                    "date": window.get("date") or start.strftime("%d-%m-%Y"),
                    "temperature": min(temp for _, temp in qualifying),
                    "forecast_time": min(valid for valid, _ in qualifying),
                })
    return matches


def make_message(matches: list[dict], vortex: dict) -> str:
    lines = [
        'Aktiv "Polar Vortex" og perfekt temperatur i Stratosfæren.',
        "",
        "PSC Type II-temperaturen er under −85,15 °C i mindst ét af TOMZ’ beregnede observationsvinduer.",
        "",
        "OBSERVATIONSVINDUER (Solen −1° til −6° under horisonten):",
    ]
    for item in matches:
        lines.append(
            f"- {item['location']} – {item['period']} {item['date']}: "
            f"{item['label']} (beregnet temperatur {item['temperature']:.2f} °C)"
        )
    lines.extend([
        "",
        "Check dine lokale skyforhold på https://www.tomz.dk/perlemorsskyer/ "
        "- eller anden vejrtjeneste.",
        "",
        "Bemærk: Temperatur og Polar Vortex er modelberegnede indikatorer. "
        "Kontrollér altid de lokale skyforhold før observation.",
    ])
    return "\n".join(lines)


def send_email(body: str) -> None:
    host = os.environ.get("SMTP_HOST", "mail.tomz.dk").strip()
    username = os.environ.get("SMTP_USERNAME", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "")
    sender = os.environ.get("MAIL_FROM", "kontakt@tomz.dk").strip()
    port = int(os.environ.get("SMTP_PORT", "465"))
    security = os.environ.get("SMTP_SECURITY", "ssl").strip().lower()
    missing = [name for name, value in {
        "SMTP_HOST": host, "SMTP_USERNAME": username,
        "SMTP_PASSWORD": password, "MAIL_FROM": sender
    }.items() if not value]
    if missing:
        raise RuntimeError("Missing GitHub Actions secrets/environment: " + ", ".join(missing))

    msg = EmailMessage()
    msg["Subject"] = SUBJECT
    msg["From"] = sender
    msg["To"] = ", ".join(RECIPIENTS)
    msg.set_content(body)
    context = ssl.create_default_context()
    if security == "ssl":
        with smtplib.SMTP_SSL(host, port, context=context, timeout=30) as server:
            server.login(username, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as server:
            server.ehlo()
            if security == "starttls":
                server.starttls(context=context)
                server.ehlo()
            server.login(username, password)
            server.send_message(msg)


def send_test_email() -> None:
    now = datetime.now(TZ).strftime("%d.%m.%Y kl. %H:%M")
    body = "\\n".join([
        "Dette er en TESTMAIL fra TOMZ – POLARE STRATOSFÆRISKE SKYER · LIVE.",
        "",
        "Mail-systemets SMTP-forbindelse og modtagerliste testes.",
        "Dette er ikke en reel PSC-alarm. De normale alarmbetingelser er ikke gennemtvunget,",
        "og denne test ændrer ikke alarmens tilstand eller registrerer en alarm som sendt.",
        "",
        f"Test afsendt: {now} (dansk tid)",
        "",
        "TOMZ PSC LIVE: https://www.tomz.dk/perlemorsskyer/",
    ])
    global SUBJECT
    original = SUBJECT
    try:
        SUBJECT = TEST_SUBJECT
        send_email(body)
    finally:
        SUBJECT = original


def main() -> int:
    if "--test" in sys.argv:
        send_test_email()
        print("TEST email sent to both configured recipients.")
        return 0
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    vortex = data.get("polar_vortex") or {}
    active = (
        str(vortex.get("status_code", "")).lower() == "active"
        or str(vortex.get("status", "")).upper() == "AKTIV"
    )
    matches = find_window_matches(data) if active else []

    state = {"alert_active": False}
    if STATE_FILE.exists():
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass

    triggered = bool(active and matches)
    if triggered and not state.get("alert_active", False):
        send_email(make_message(matches, vortex))
        state = {
            "alert_active": True,
            "sent_at_utc": datetime.now(ZoneInfo("UTC")).isoformat(),
            "matched_windows": [
                {"location": x["location"], "period": x["period"], "date": x["date"]}
                for x in matches
            ],
        }
        print("PSC alert sent to both configured recipients.")
    elif not triggered:
        state = {"alert_active": False}
        print("Alert conditions not met; alert state reset.")
    else:
        print("Alert already sent for this continuous event; no duplicate email.")

    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
