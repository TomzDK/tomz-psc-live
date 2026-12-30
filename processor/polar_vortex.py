#!/usr/bin/env python3
"""Nash-style Northern Hemisphere polar-vortex edge diagnosis on 450 K.

Uses NOAA GFS 0.25-degree pressure-level T/U/V fields. This is a
model-derived diagnosis, not a direct observation. The calculation fails
closed: missing levels, no 450 K crossing, or no defensible PV-gradient
edge yields ANALYSE AFVENTES rather than a guessed regional PSC status.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
import requests
import xarray as xr
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parents[1]
JSON_PATH = ROOT / "data" / "psc-live.json"
NOMADS_FILTER = "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl"
PRESSURE_LEVELS_HPA = np.array([10, 15, 20, 30, 40, 50, 70, 100], dtype=float)
THETA_TARGET_K = 450.0
SOUTH_SCANDINAVIA_LAT = 59.0
SOUTH_SCANDINAVIA_LON = 12.0
PSC_ICE_THRESHOLD_C = -85.15
PSC_REFERENCE_LEVEL_HPA = 30.0
EARTH_RADIUS_M = 6_371_000.0
OMEGA = 7.292115e-5
GRAVITY = 9.80665
RD_CP = 287.05 / 1004.0
GRID_STRIDE = 2  # 0.5-degree analysis grid from the 0.25-degree GFS source
MIN_EQ_LAT = 45.0
MAX_EQ_LAT = 85.0
EDGE_BAND_DEG = 2.0
MIN_VALID_FRACTION = 0.65
REQUEST_TIMEOUT = 180


def choose_cycle(now: datetime | None = None) -> tuple[datetime, int]:
    """Choose a conservative recent GFS cycle and the latest safe 3-hour fh."""
    now = now or datetime.now(timezone.utc)
    now = now.astimezone(timezone.utc)
    cutoff = now - timedelta(hours=3)
    cycle_hour = (cutoff.hour // 6) * 6
    cycle = cutoff.replace(hour=cycle_hour, minute=0, second=0, microsecond=0)
    elapsed_hours = (now - cycle).total_seconds() / 3600.0
    forecast_hour = max(0, int(elapsed_hours // 3) * 3)
    forecast_hour = min(forecast_hour, 384)
    return cycle, forecast_hour


def download_gfs(cycle: datetime, forecast_hour: int, destination: Path) -> dict:
    cycle_text = cycle.strftime("%Y%m%d")
    hh = cycle.strftime("%H")
    filename = f"gfs.t{hh}z.pgrb2.0p25.f{forecast_hour:03d}"
    params = {
        "file": filename,
        "var_TMP": "on",
        "var_UGRD": "on",
        "var_VGRD": "on",
        "subregion": "",
        "leftlon": "0",
        "rightlon": "359.75",
        "toplat": "89",
        "bottomlat": "20",
        "dir": f"/gfs.{cycle_text}/{hh}/atmos",
    }
    for level in PRESSURE_LEVELS_HPA.astype(int):
        params[f"lev_{level}_mb"] = "on"

    response = requests.get(
        NOMADS_FILTER,
        params=params,
        timeout=REQUEST_TIMEOUT,
        headers={"User-Agent": "TOMZ-PSC-LIVE/1.0 (polar vortex analysis)"},
    )
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "").lower()
    if "text/html" in content_type or len(response.content) < 100_000:
        raise RuntimeError(
            f"NOAA did not return a usable GRIB2 file (HTTP {response.status_code}, "
            f"Content-Type={content_type}, bytes={len(response.content)}). "
            f"URL: {response.url}"
        )
    destination.write_bytes(response.content)
    return {
        "source": "NOAA GFS 0.25 degree",
        "filename": filename,
        "cycle_utc": cycle.isoformat(),
        "forecast_hour": forecast_hour,
        "valid_time_utc": (cycle + timedelta(hours=forecast_hour)).isoformat(),
        "download_bytes": len(response.content),
    }


def open_pressure_fields(grib_path: Path):
    ds = xr.open_dataset(
        grib_path,
        engine="cfgrib",
        backend_kwargs={
            "filter_by_keys": {"typeOfLevel": "isobaricInhPa"},
            "indexpath": "",
        },
    )
    required = ("t", "u", "v")
    missing = [name for name in required if name not in ds.data_vars]
    if missing:
        ds.close()
        raise RuntimeError(f"GRIB is missing required fields: {missing}")

    levels = np.asarray(ds["isobaricInhPa"].values, dtype=float)
    wanted = PRESSURE_LEVELS_HPA
    indices = []
    for level in wanted:
        matches = np.where(np.isclose(levels, level, atol=0.01))[0]
        if not len(matches):
            ds.close()
            raise RuntimeError(f"Required pressure level {level:g} hPa missing; found {levels.tolist()}")
        indices.append(int(matches[0]))

    lat = np.asarray(ds["latitude"].values, dtype=float)
    lon = np.asarray(ds["longitude"].values, dtype=float)
    if lat.ndim != 1 or lon.ndim != 1:
        ds.close()
        raise RuntimeError("Expected a regular latitude/longitude grid")

    # Sort latitude ascending and longitude ascending, then decimate to 0.5°.
    lat_order = np.argsort(lat)
    lon_order = np.argsort(lon)
    lat = lat[lat_order]
    lon = lon[lon_order]
    lat_idx = np.arange(0, len(lat), GRID_STRIDE)
    lon_idx = np.arange(0, len(lon), GRID_STRIDE)
    lat = lat[lat_idx]
    lon = lon[lon_idx]

    arrays = {}
    for name in required:
        arr = ds[name].isel(isobaricInhPa=indices, latitude=lat_order, longitude=lon_order)
        arr = arr.isel(latitude=lat_idx, longitude=lon_idx)
        arrays[name] = np.asarray(arr.values, dtype=np.float64)
    ds.close()

    # Ensure levels run from 100 hPa toward 10 hPa (bottom to top).
    order = np.argsort(wanted)[::-1]
    pressure_hpa = wanted[order]
    for name in arrays:
        arrays[name] = arrays[name][order, :, :]

    if arrays["t"].shape[0] != len(PRESSURE_LEVELS_HPA):
        raise RuntimeError("Unexpected vertical dimension in GFS fields")
    return pressure_hpa, lat, lon, arrays["t"], arrays["u"], arrays["v"]


def periodic_lon_gradient(field: np.ndarray, dlon_rad: float) -> np.ndarray:
    return (np.roll(field, -1, axis=-1) - np.roll(field, 1, axis=-1)) / (2.0 * dlon_rad)


def theta_and_ertel_pv(
    pressure_hpa: np.ndarray,
    lat_deg: np.ndarray,
    lon_deg: np.ndarray,
    temperature_k: np.ndarray,
    u_ms: np.ndarray,
    v_ms: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Calculate Ertel PV in pressure coordinates; output PV in PVU and theta."""
    p_pa = pressure_hpa * 100.0
    theta = temperature_k * (100000.0 / p_pa[:, None, None]) ** RD_CP

    lat_rad = np.deg2rad(lat_deg)
    lon_rad = np.deg2rad(lon_deg)
    dlon = float(np.median(np.diff(lon_rad)))
    coslat = np.cos(lat_rad)[:, None]
    sinlat = np.sin(lat_rad)[:, None]

    dtheta_dp = np.gradient(theta, p_pa, axis=0, edge_order=2)
    du_dp = np.gradient(u_ms, p_pa, axis=0, edge_order=2)
    dv_dp = np.gradient(v_ms, p_pa, axis=0, edge_order=2)

    dtheta_dlambda = periodic_lon_gradient(theta, dlon)
    dtheta_dphi = np.gradient(theta, lat_rad, axis=1, edge_order=2)
    dtheta_dx = dtheta_dlambda / (EARTH_RADIUS_M * coslat[None, :, :])
    dtheta_dy = dtheta_dphi / EARTH_RADIUS_M

    dv_dlambda = periodic_lon_gradient(v_ms, dlon)
    d_ucos_dphi = np.gradient(u_ms * coslat[None, :, :], lat_rad, axis=1, edge_order=2)
    relative_vorticity = (
        dv_dlambda - d_ucos_dphi
    ) / (EARTH_RADIUS_M * coslat[None, :, :])
    coriolis = 2.0 * OMEGA * sinlat
    absolute_vorticity = relative_vorticity + coriolis[None, :, :]

    pv_si = -GRAVITY * (
        absolute_vorticity * dtheta_dp
        + dv_dp * dtheta_dx
        - du_dp * dtheta_dy
    )
    return pv_si * 1.0e6, theta


def interpolate_to_theta(
    field: np.ndarray, theta: np.ndarray, target_k: float
) -> np.ndarray:
    """Interpolate a 3-D field to an isentropic surface, first valid crossing."""
    out = np.full(theta.shape[1:], np.nan, dtype=np.float64)
    assigned = np.zeros(out.shape, dtype=bool)
    for k in range(theta.shape[0] - 1):
        a = theta[k]
        b = theta[k + 1]
        crosses = (
            np.isfinite(a) & np.isfinite(b) &
            ((a - target_k) * (b - target_k) <= 0.0) &
            (~assigned) & (np.abs(b - a) > 1e-8)
        )
        if not np.any(crosses):
            continue
        fraction = (target_k - a[crosses]) / (b[crosses] - a[crosses])
        out[crosses] = field[k][crosses] + fraction * (
            field[k + 1][crosses] - field[k][crosses]
        )
        assigned[crosses] = True
    return out


def equivalent_latitude_grid(
    pv_pvu: np.ndarray, lat_deg: np.ndarray, lon_deg: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Assign each grid cell an equivalent latitude from its polar-cap PV rank."""
    lat2d = np.broadcast_to(lat_deg[:, None], pv_pvu.shape)
    valid = np.isfinite(pv_pvu) & (lat2d >= 20.0) & (lat2d < 89.5)
    if valid.sum() < 10_000:
        raise RuntimeError(f"Insufficient valid 450 K PV cells: {int(valid.sum())}")

    dlat = np.deg2rad(float(np.median(np.diff(lat_deg))))
    dlon = np.deg2rad(float(np.median(np.diff(lon_deg))))
    cell_area = EARTH_RADIUS_M**2 * dlat * dlon * np.cos(np.deg2rad(lat2d))
    values = pv_pvu[valid]
    areas = cell_area[valid]
    order = np.argsort(values)[::-1]
    cumulative_area = np.cumsum(areas[order])
    equivalent_lat_sorted = np.rad2deg(
        np.arcsin(np.clip(1.0 - cumulative_area / (2.0 * math.pi * EARTH_RADIUS_M**2), -1.0, 1.0))
    )
    eq_grid = np.full(pv_pvu.shape, np.nan, dtype=np.float64)
    flat_indices = np.flatnonzero(valid)
    eq_grid.flat[flat_indices[order]] = equivalent_lat_sorted
    return eq_grid, valid, cell_area


def diagnose_edge(
    pv_450: np.ndarray,
    wind_450: np.ndarray,
    lat_deg: np.ndarray,
    lon_deg: np.ndarray,
    temperature_30hpa_k: np.ndarray,
) -> dict:
    """Find the Nash-style PV-gradient/wind maximum in equivalent latitude."""
    # Smooth small-scale filaments before identifying the large-scale vortex edge.
    valid = np.isfinite(pv_450)
    if valid.mean() < MIN_VALID_FRACTION:
        raise RuntimeError(f"Only {valid.mean():.0%} of the 450 K surface is valid")
    filled = np.where(valid, pv_450, np.nanmedian(pv_450[valid]))
    pv_smooth = gaussian_filter(filled, sigma=1.5, mode=("nearest", "wrap"))
    wind_filled = np.where(np.isfinite(wind_450), wind_450, np.nanmedian(wind_450[np.isfinite(wind_450)]))
    wind_smooth = gaussian_filter(wind_filled, sigma=1.5, mode=("nearest", "wrap"))

    eq_grid, valid, area = equivalent_latitude_grid(pv_smooth, lat_deg, lon_deg)
    bins = np.arange(30.0, 90.0, 1.0)
    bin_index = np.digitize(eq_grid[valid], bins) - 1
    weights = area[valid]
    pv_values = pv_smooth[valid]
    wind_values = wind_smooth[valid]
    pv_mean = np.full(len(bins) - 1, np.nan)
    wind_mean = np.full(len(bins) - 1, np.nan)
    wind_p90 = np.full(len(bins) - 1, np.nan)
    for i in range(len(pv_mean)):
        mask = bin_index == i
        if np.any(mask):
            pv_mean[i] = np.average(pv_values[mask], weights=weights[mask])
            wind_mean[i] = np.average(wind_values[mask], weights=weights[mask])
            # Robust approximation of the strongest wind along each PV contour.
            wind_p90[i] = float(np.nanpercentile(wind_values[mask], 90))

    centres = (bins[:-1] + bins[1:]) / 2.0
    good = np.isfinite(pv_mean) & np.isfinite(wind_mean)
    if good.sum() < 20:
        raise RuntimeError("Too few populated equivalent-latitude bins to locate the vortex edge")
    pv_interp = np.interp(centres, centres[good], pv_mean[good])
    wind_interp = np.interp(centres, centres[good], wind_mean[good])
    wind_p90_interp = np.interp(centres, centres[good], wind_p90[good])
    gradient = np.gradient(pv_interp, centres)
    # Nash criterion: strongest PV gradient, constrained/weighted by the wind jet.
    score = np.abs(gradient) * np.maximum(wind_p90_interp, 0.0)
    candidate = (centres >= MIN_EQ_LAT) & (centres <= MAX_EQ_LAT)
    score[~candidate] = -np.inf
    edge_i = int(np.argmax(score))
    if not np.isfinite(score[edge_i]) or score[edge_i] <= 0:
        raise RuntimeError("No robust PV-gradient/westerly-wind edge found")

    edge_lat = float(centres[edge_i])
    edge_pv = float(pv_interp[edge_i])
    edge_wind = float(wind_p90_interp[edge_i])
    if edge_wind < 15.2:
        raise RuntimeError(
            f"PV-gradient edge wind is {edge_wind:.1f} m/s, below the "
            "15.2 m/s 450 K vortex onset/breakup reference in Nash et al. (1996); "
            "the vortex edge is not considered sufficiently established for a Denmark classification."
        )
    region_i = int(np.argmin(np.abs(lat_deg - SOUTH_SCANDINAVIA_LAT)))
    # Handle longitudes that may be represented as 0..360.
    lon_wrapped = np.mod(lon_deg, 360.0)
    region_j = int(np.argmin(np.abs(((lon_wrapped - SOUTH_SCANDINAVIA_LON + 180.0) % 360.0) - 180.0)))
    region_pv = float(pv_smooth[region_i, region_j])
    region_eq_lat = float(eq_grid[region_i, region_j])
    region_temp_c = float(temperature_30hpa_k[region_i, region_j] - 273.15)

    delta = region_eq_lat - edge_lat
    if not all(math.isfinite(x) for x in (region_eq_lat, region_pv, region_temp_c)):
        status = "AFVENTER"
        code = "pending"
    elif delta >= EDGE_BAND_DEG and region_temp_c <= PSC_ICE_THRESHOLD_C:
        status = "AKTIV"
        code = "active"
    else:
        status = "INAKTIV"
        code = "inactive"

    # PV-excess-weighted spherical centroid of the vortex interior.
    inside = valid & (eq_grid >= edge_lat)
    if np.any(inside):
        lat_grid = np.broadcast_to(lat_deg[:, None], pv_smooth.shape)
        lon_grid = np.broadcast_to(lon_deg[None, :], pv_smooth.shape)
        w = np.where(inside, np.maximum(pv_smooth - edge_pv, 0.0) * area, 0.0)
        if np.nansum(w) > 0:
            lat_r = np.deg2rad(lat_grid)
            lon_r = np.deg2rad(lon_grid)
            x = np.nansum(w * np.cos(lat_r) * np.cos(lon_r))
            y = np.nansum(w * np.cos(lat_r) * np.sin(lon_r))
            z = np.nansum(w * np.sin(lat_r))
            centre_lat = math.degrees(math.atan2(z, math.hypot(x, y)))
            centre_lon = (math.degrees(math.atan2(y, x)) + 360.0) % 360.0
        else:
            centre_lat = centre_lon = None
    else:
        centre_lat = centre_lon = None

    return {
        "status": status,
        "status_code": code,
        "analysis_surface_k": THETA_TARGET_K,
        "method": "Nash et al. (1996) equivalent-latitude PV-gradient/wind criterion",
        "vortex_edge_equivalent_latitude_deg": round(edge_lat, 2),
        "vortex_edge_pv_pvu": round(edge_pv, 2),
        "vortex_edge_wind_p90_ms": round(edge_wind, 2),
        "nash_15_2_ms_reference_exceeded": True,
        "south_scandinavia_reference": {"latitude": SOUTH_SCANDINAVIA_LAT, "longitude": SOUTH_SCANDINAVIA_LON},
        "south_scandinavia_pv_pvu": round(region_pv, 2),
        "south_scandinavia_equivalent_latitude_deg": round(region_eq_lat, 2),
        "south_scandinavia_vs_edge_equivalent_latitude_deg": round(delta, 2),
        "south_scandinavia_temperature_30hpa_c": round(region_temp_c, 2),
        "psc_temperature_threshold_c": PSC_ICE_THRESHOLD_C,
        "psc_conditions": {
            "vortex_covers_reference_region": bool(delta >= EDGE_BAND_DEG),
            "temperature_threshold_met": bool(region_temp_c <= PSC_ICE_THRESHOLD_C),
            "combined_indicator": code,
        },
        "vortex_centre": (
            {"latitude": round(centre_lat, 2), "longitude": round(centre_lon, 2)}
            if centre_lat is not None else None
        ),
        "quality": "model_diagnosis",
        "note": (
            "Geografisk placering er klassificeret ved PV på 450 K ved referencepunktet "
            "56°N, 10°E. Det er en modeldiagnose, ikke en direkte observation."
        ),
    }


def run_analysis() -> dict:
    cycle, fh = choose_cycle()
    valid_time = cycle + timedelta(hours=fh)
    with tempfile.TemporaryDirectory(prefix="tomz-pv-") as tmp:
        grib = Path(tmp) / "gfs-pv.grib2"
        source = download_gfs(cycle, fh, grib)
        p, lat, lon, t, u, v = open_pressure_fields(grib)
        pv_3d, theta_3d = theta_and_ertel_pv(p, lat, lon, t, u, v)
        pv_450 = interpolate_to_theta(pv_3d, theta_3d, THETA_TARGET_K)
        u_450 = interpolate_to_theta(u, theta_3d, THETA_TARGET_K)
        v_450 = interpolate_to_theta(v, theta_3d, THETA_TARGET_K)
        wind_450 = np.hypot(u_450, v_450)
        temp_30_index = int(np.argmin(np.abs(p - PSC_REFERENCE_LEVEL_HPA)))
        temperature_30hpa_k = t[temp_30_index, :, :]
        diagnosis = diagnose_edge(pv_450, wind_450, lat, lon, temperature_30hpa_k)
        diagnosis["source_data"] = source
        diagnosis["valid_time_utc"] = valid_time.isoformat()
        diagnosis["computed_at_utc"] = datetime.now(timezone.utc).isoformat()
        diagnosis["grid_spacing_deg"] = 0.5
        diagnosis["pressure_levels_hpa"] = p.astype(float).tolist()
        return diagnosis


def main() -> int:
    data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    try:
        diagnosis = run_analysis()
        data["polar_vortex"] = {
            "status": diagnosis["status"],
            "status_code": diagnosis["status_code"],
            "analysis": diagnosis,
            "reason": "Status is based on a hemispheric 450 K Ertel-PV vortex-edge diagnosis."
        }
        print(json.dumps(diagnosis, ensure_ascii=False, indent=2))
    except Exception as exc:
        data["polar_vortex"] = {
            "status": "AFVENTER",
            "status_code": "pending",
            "reason": f"{type(exc).__name__}: {exc}",
            "method": "Nash et al. (1996), 450 K Ertel-PV analysis",
            "computed_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        print(f"Polar-vortex analysis unavailable: {type(exc).__name__}: {exc}")
    JSON_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    # Keep workflow green for a safely reported unavailable diagnosis; inspect JSON warning.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
