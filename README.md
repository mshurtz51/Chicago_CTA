# Chicago Transit Data

A Python data pipeline for the Chicago ridership dashboard on
`madisynshurtz.com/analytics/cta`. It refreshes CTA-published datasets from the
City of Chicago Data Portal and writes a small manifest plus one JSON snapshot
per year. The dashboard fetches only the selected year's file, then lets users
filter by month. Daily route and station series are fetched from the portal only
when a specific route or station is selected.

## What the counts mean

- Daily systemwide, bus, and rail totals are boarding/rides counts, not unique
  people. A person can be counted more than once.
- Bus routes are ranked by `monthtotal`, the dataset's monthly route total.
  The source also contains average weekday rides, but the dashboard does not
  use that measure.
- Rail station totals sum the source's daily station entries by station and
  month. These are entry/boarding events, not unique passengers.

## Data sources and freshness

- Daily bus and rail totals: [dataset 6iiy-9s97](https://data.cityofchicago.org/d/6iiy-9s97)
- Monthly bus route totals: [dataset bynn-gwxy](https://data.cityofchicago.org/d/bynn-gwxy)
- Daily rail station entries: [dataset 5neh-572f](https://data.cityofchicago.org/d/5neh-572f)
- Daily bus-route rides: [dataset jyb9-n7fm](https://data.cityofchicago.org/d/jyb9-n7fm)
- CTA rail stop-to-line mapping: [dataset 8pix-ypme](https://data.cityofchicago.org/d/8pix-ypme)

The manifest includes the current station-to-line mapping. Line memberships are
combined across directional stop records, so transfer stations can show more
than one line. Historical stations no longer in the current stop list remain
unmapped. The dashboard's chart can show all CTA, bus, or rail totals and can
drill down to one bus route, rail line, or rail station. Transfer stations are
included in each line they serve, so line totals overlap and should not be added
together. Missing daily bus-route records are shown as zero for dates present
in the systemwide daily series.

The schema-version-3 manifest records each dataset's latest available period
and last portal update time. A period older than 45 days is flagged as stale;
this is a warning, not a claim about CTA's publication schedule. At initial
setup, daily and station records ended on September 30, 2026, while the
bus-route data ended in September 2026. Scheduled refreshes can detect new
records but cannot fill in data the source has not released.

## Run locally

Requires Python 3.10 or later; there are no third-party packages.

```powershell
python refresh_data.py
python refresh_exploration.py
python -m unittest discover -s tests -v
```

The pipeline writes `data/cta-ridership.json` as a manifest and files named
`data/cta-ridership-YYYY.json` for each year present in the source.
`refresh_exploration.py` also writes `data/cta-exploration.json`, combining
CTA bus and heavy-rail monthly data from the
[Federal Transit Administration](https://data.transportation.gov/d/5ti2-5uiv)
with counts of trips from CTA's [GTFS Schedule](https://www.transitchicago.com/developers/gtfs/).
Both sources are public and require no key. The schedule download is large.

CTA Pulse compares unlinked trips and vehicle revenue hours for the latest
month available for both modes with the same month in 2019; these are not
reliability measures. Recovery stories compare station entries or route rides
against 2019 using matching months, excluding entities missing a month or with
fewer than 1,000 baseline rides. A partially published latest station month
is excluded. Changes can reflect many factors, including station or route
changes; entries are not unique people.
The day-type view averages published daily records for the chart selection.
CTA groups Sundays and holidays together. Missing route or station records
are excluded from the averages rather than assumed to be zero.

The schedule snapshot counts GTFS trips in both directions for the next
weekday, Saturday, and Sunday relative to the refresh date, applying calendar
exceptions. Dates are shown explicitly and past dates are flagged. The first
and last times are trip starts across both directions, including times after
midnight assigned to the service day; they are not stop-specific opening or
closing times. These are planned trips, not delivered service or wait times. If CTA introduces
frequency-based trips, the refresh fails explicitly rather than miscounting
them; support must be added before publishing a new schedule snapshot.

## GitHub repository

The public repository is [mshurtz51/Chicago_CTA](https://github.com/mshurtz51/Chicago_CTA).

The dashboard uses:

- Manifest: `https://raw.githubusercontent.com/mshurtz51/Chicago_CTA/main/data/cta-ridership.json`
- Yearly data: `https://raw.githubusercontent.com/mshurtz51/Chicago_CTA/main/data/cta-ridership-YYYY.json`

If the repository owner or name changes, update `snapshotBase` in the website's
`cta.js`.

## Scheduled refreshes

The GitHub Actions workflow runs daily and can also be started manually from
the repository's **Actions** tab. It commits changed manifests and yearly
snapshots and the exploration snapshot, avoiding empty commits. The workflow needs the
`contents: write` permission, already declared in its workflow settings.

No secrets or API keys are needed for these historical datasets. If the next
phase adds CTA's live Bus Tracker or Train Tracker APIs, keep the issued key in
GitHub Actions Secrets and use a persistent collector for frequent sampling;
scheduled GitHub Actions are not a real-time data service.
