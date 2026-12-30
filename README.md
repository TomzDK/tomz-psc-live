# TOMZ – Polar Stratospheric Clouds LIVE

Data pipeline and WordPress display for a 24-hour upper-stratosphere forecast over Denmark.

## What this version does

- Downloads hourly GFS forecast fields through the Open-Meteo GFS endpoint for one fixed reference point:
  - Denmark: 56.0°N, 10.0°E
- PSC point profile: uses the pressure levels currently requested from the Open-Meteo GFS endpoint.
- Polar vortex: separately uses NOAA GFS 0.25° global pressure-level temperature and wind at 10, 15, 20, 30, 40, 50, 70 and 100 hPa.
- Calculates an ice-saturation indicator from model temperature and dew point using Murphy–Koop saturation vapour-pressure equations.
- Publishes only the next 24 hours.
- Preserves separate morning (06:00) and evening (18:00) observation snapshots.
- Exposes a WordPress shortcode: `[tomz_psc_live]`.

## Important scientific limitation

This is a **model-derived PSC Type II potential indicator**, not satellite confirmation that nacreous clouds are physically present. GFS humidity and dew-point fields in the very dry upper stratosphere have substantial uncertainty. A model temperature threshold alone is not evidence of PSC formation. The dashboard therefore reports the thermodynamic estimate and its data quality separately.

The polar-vortex diagnosis is calculated separately from the PSC point forecast. The workflow downloads global Northern Hemisphere GFS temperature and wind fields at 10, 15, 20, 30, 40, 50, 70 and 100 hPa, calculates Ertel potential vorticity in pressure coordinates, interpolates PV and wind to the 450 K isentropic surface, and locates the vortex edge using a Nash et al. (1996)-style equivalent-latitude PV-gradient/wind criterion. Denmark is classified using the 450 K PV-equivalent-latitude at 56°N, 10°E relative to the diagnosed edge. Missing data, an absent 450 K crossing, or an indeterminate edge remains `ANALYSE AFVENTES`; the system never guesses. The result is a GFS model diagnosis, not an observation.

## Install

1. Let the GitHub Actions workflow run, or run it manually from **Actions → Build PSC forecast → Run workflow**.
2. Confirm that `data/psc-live.json` has been generated and committed.
3. In WordPress, add `wordpress/tomz-psc-live.php` through Code Snippets (PHP snippet; do not add an opening `<?php` tag).
4. Activate the snippet and insert `[tomz_psc_live]` on the page.

The PHP snippet reads the public JSON file from this repository. It caches the response locally in WordPress for 20 minutes and shows a clear unavailable state if the data file is missing or stale.

## Data source and attribution

Forecast sources: Open-Meteo GFS API for the PSC point forecast (https://open-meteo.com/en/docs/gfs-api) and NOAA/NCEP GFS 0.25° GRIB2 via NOMADS for the hemispheric polar-vortex analysis (https://nomads.ncep.noaa.gov/gribfilter.php?ds=gfs_0p25).

## Workflow cadence

The workflow runs four times daily, shortly after the nominal 00, 06, 12 and 18 UTC model cycles, and can also be started manually. GitHub scheduled workflows can be delayed. The JSON includes the model retrieval time and forecast timestamps so the website can show data age.

## Validation

Run locally:

```bash
python -m pip install -r processor/requirements.txt
python -m unittest discover -s processor/tests -v
```


## KNMI regional cloud cover in WordPress

The WordPress shortcode requests the latest MTG-CPP cloud-mask coverage from KNMI WCS for two local square areas, each 150 × 150 km and centred on the configured GPS point:

- Gudbjerg: 55.153977, 10.685859
- Ølstykke: 55.781502, 12.166170

The WordPress server must have `TOMZ_KNMI_API_KEY` defined in `wp-config.php`. The API key is sent only from WordPress to KNMI and is not stored in this repository or exposed in page HTML. KNMI raster values are counted as clear (0) or cloudy (1); NoData values are excluded. The displayed cloud percentage is cloudy valid pixels divided by all valid pixels in the requested area. The result is cached in WordPress for 10 minutes.

Display thresholds: 0–40% green; above 40% red. If the KNMI response, key, or valid raster pixels are missing, the page displays a data-unavailable message rather than inventing a percentage. The 150 km square is a local regional estimate around each site, not a whole-island average for Funen or Zealand.
