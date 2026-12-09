#!/usr/bin/env python3
"""Build the CTA Pulse federal and scheduled-service snapshot."""

import csv
import io
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile

from refresh_data import write_json


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "data" / "cta-exploration.json"
NTD_URL = "https://data.transportation.gov/resource/5ti2-5uiv.json"
GTFS_URL = "https://www.transitchicago.com/downloads/sch_data/google_transit.zip"
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def federal_rows():
    query = urlencode({
        "$select": "month_year,mode,ridership,vehicle_revenue_hours",
        "$where": "_5_digit_ntd_id='50066' AND type_of_service='DO' AND mode in ('MB','HR') AND month_year >= '2019-01-01'",
        "$order": "month_year ASC,mode ASC",
        "$limit": "10000",
    })
    request = Request(f"{NTD_URL}?{query}", headers={"User-Agent": "ChicagoTransitData/1.0"})
    with urlopen(request, timeout=60) as response:
        rows = json.load(response)
    if not isinstance(rows, list) or not rows:
        raise ValueError("No CTA federal monthly records returned")
    result = []
    seen = set()
    for row in rows:
        month = row["month_year"][:7]
        mode = row["mode"]
        key = (month, mode)
        if key in seen:
            raise ValueError(f"Duplicate federal monthly record: {key}")
        seen.add(key)
        result.append({
            "month": month,
            "mode": mode,
            "rides": int(row["ridership"]) if row.get("ridership") is not None else None,
            "hours": int(row["vehicle_revenue_hours"]) if row.get("vehicle_revenue_hours") is not None else None,
        })
    return result


def read_csv(archive, filename):
    with archive.open(filename) as source:
        return list(csv.DictReader(io.TextIOWrapper(source, encoding="utf-8-sig", newline="")))


def trip_start_times(archive):
    starts = {}
    with archive.open("stop_times.txt") as source:
        rows = csv.DictReader(io.TextIOWrapper(source, encoding="utf-8-sig", newline=""))
        for row in rows:
            value = row["departure_time"]
            if not value:
                continue
            parts = value.split(":")
            if len(parts) != 3 or not all(part.isdigit() for part in parts):
                raise ValueError(f"Invalid GTFS departure time: {value!r}")
            hour, minute, second = map(int, parts)
            if minute > 59 or second > 59:
                raise ValueError(f"Invalid GTFS departure time: {value!r}")
            seconds = hour * 3600 + minute * 60 + second
            trip_id = row["trip_id"]
            starts[trip_id] = min(starts.get(trip_id, seconds), seconds)
    return starts


def schedule_summary(archive, today):
    calendars = read_csv(archive, "calendar.txt")
    exceptions = read_csv(archive, "calendar_dates.txt")
    routes = {row["route_id"]: row for row in read_csv(archive, "routes.txt")}
    trips = read_csv(archive, "trips.txt")
    if "frequencies.txt" in archive.namelist() and read_csv(archive, "frequencies.txt"):
        raise ValueError("GTFS frequency-based trips require expansion before counting")
    starts = trip_start_times(archive)

    def active_services(day):
        key = day.strftime("%Y%m%d")
        active = {
            row["service_id"] for row in calendars
            if row["start_date"] <= key <= row["end_date"] and row[WEEKDAYS[day.weekday()]] == "1"
        }
        for row in exceptions:
            if row["date"] != key:
                continue
            if row["exception_type"] == "1":
                active.add(row["service_id"])
            elif row["exception_type"] == "2":
                active.discard(row["service_id"])
            else:
                raise ValueError(f"Unknown GTFS calendar exception: {row['exception_type']}")
        return active

    days = {}
    for label, weekdays in (("weekday", range(5)), ("saturday", (5,)), ("sunday", (6,))):
        day = next(today + timedelta(days=offset) for offset in range(7)
                   if (today + timedelta(days=offset)).weekday() in weekdays)
        services = active_services(day)
        active_trips = [trip for trip in trips if trip["service_id"] in services]
        counts = Counter(trip["route_id"] for trip in active_trips)
        start_times = {}
        for trip in active_trips:
            if trip["trip_id"] not in starts:
                raise ValueError(f"GTFS trip has no departure time: {trip['trip_id']}")
            start_times.setdefault(trip["route_id"], []).append(starts[trip["trip_id"]])
        entries = []
        for route_id, count in counts.items():
            route = routes[route_id]
            if route["route_type"] not in ("1", "3"):
                continue
            entries.append({
                "id": route_id,
                "name": route["route_short_name"] or route["route_long_name"],
                "description": route["route_long_name"],
                "mode": "rail" if route["route_type"] == "1" else "bus",
                "trips": count,
                "first_start": min(start_times[route_id]),
                "last_start": max(start_times[route_id]),
            })
        days[label] = {"date": day.isoformat(), "routes": sorted(entries, key=lambda row: row["id"])}
    if not any(day["routes"] for day in days.values()):
        raise ValueError("GTFS has no scheduled service for the upcoming week")
    return days


def main():
    rows = federal_rows()
    request = Request(GTFS_URL, headers={"User-Agent": "ChicagoTransitData/1.0"})
    with urlopen(request, timeout=180) as response:
        archive_data = response.read()
        last_modified = response.headers.get("Last-Modified")
    with ZipFile(io.BytesIO(archive_data)) as archive:
        schedule = schedule_summary(archive, date.today())
    write_json(OUTPUT, {
        "schema_version": 1,
        "federal_monthly": rows,
        "schedule": schedule,
        "schedule_last_modified": last_modified,
    })
    print(f"Published {len(rows)} federal monthly records and scheduled-service comparisons to {OUTPUT}")


if __name__ == "__main__":
    main()
