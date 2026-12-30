# TOMZ – Polar Stratospheric Clouds LIVE

Data pipeline and WordPress display for a 24-hour upper-stratosphere forecast over Denmark and South Scandinavia.

## What this version does

- Downloads hourly GFS forecast fields through the Open-Meteo GFS endpoint for two fixed reference points:
  - Denmark: 56.0°N, 10.0°E
  - South Scandinavia: 59.0°N, 12.0°E
- Evaluates the pressure levels documented by the Open-Meteo GFS endpoint in the upper stratosphere: 100, 70, 50 and 30 hPa. The endpoint documentation does not list 40, 20, 15 or 10 hPa.
- Calculates an ice-saturation indicator from model temperature and dew point using Murphy–Koop saturation vapour-pressure equations.
- Publishes only the next 24 hours.
- Preserves separate morning (06:00) and evening (18:00) observation snapshots.
- Exposes a WordPress shortcode: `[tomz_psc_live]`.

## Important scientific limitation

This is a **model-derived PSC Type II potential indicator**, not satellite confirmation that nacreous clouds are physically present. GFS humidity and dew-point fields in the very dry upper stratosphere have substantial uncertainty. A model temperature threshold alone is not evidence of PSC formation. The dashboard therefore reports the thermodynamic estimate and its data quality separately.

The polar-vortex location is deliberately returned as `ANALYSE AFVENTES` in this release. A defensible vortex-edge diagnosis requires a hemispheric 3-D wind/temperature analysis (for example Ertel potential vorticity on an isentropic surface and a validated vortex-edge algorithm). Two local forecast points cannot establish whether the vortex is over Denmark. The interface does not guess.

## Install

1. Let the GitHub Actions workflow run, or run it manually from **Actions → Build PSC forecast → Run workflow**.
2. Confirm that `data/psc-live.json` has been generated and committed.
3. In WordPress, add `wordpress/tomz-psc-live.php` through Code Snippets (PHP snippet; do not add an opening `<?php` tag).
4. Activate the snippet and insert `[tomz_psc_live]` on the page.

The PHP snippet reads the public JSON file from this repository. It caches the response locally in WordPress for 20 minutes and shows a clear unavailable state if the data file is missing or stale.

## Data source and attribution

Forecast source: Open-Meteo GFS API, which provides global forecast model data. See https://open-meteo.com/en/docs/gfs-api. Follow the provider's current terms and attribution requirements before public deployment.

## Workflow cadence

The workflow runs four times daily, shortly after the nominal 00, 06, 12 and 18 UTC model cycles, and can also be started manually. GitHub scheduled workflows can be delayed. The JSON includes the model retrieval time and forecast timestamps so the website can show data age.

## Validation

Run locally:

```bash
python -m pip install -r processor/requirements.txt
python -m unittest discover -s processor/tests -v
```
