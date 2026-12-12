"""Apollo 17 and planetary illumination provenance parser & observation schema (Tasks 02 & 10)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from science.geospatial.metadata import parse_pds3_lbl
from science.photometry.solar_geometry import SolarGeometrySpec

# Official NASA/ASU LROC NAC_DTM_APOLLO17_2M constituent source acquisitions
# Verified against:
#   - https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/APOLLO17_2M/NAC_DTM_APOLLO17_2M_README.TXT
#   - https://data.lroc.im-ldi.com/lroc/view_lroc/LRO-L-LROC-3-CDR-V1.0/<strip>
APOLLO17_NAC_MOSAIC_CONSTITUENTS: tuple[dict[str, Any], ...] = (
    {
        "strip": "NAC_DTM_APOLLO17_1_M134985003",
        "nac_pair": ["M134985003 L/R", "M134991788 L/R"],
        "if_multiplier": 2.149944202,
        "start_time_utc": "2010-07-28T19:35:36",
        "left_incidence_deg": 63.73,
        "emission_deg": 22.22,
        "phase_deg": 85.60,
        "north_azimuth_ccw_deg": 75.23,
        "sub_solar_azimuth_ccw_deg": 195.98,
        "approx_lon_span_e": [30.72, 30.89],
        "approx_lat_span_n": [19.47, 20.42],
        "cdr_url": "https://data.lroc.im-ldi.com/lroc/view_lroc/LRO-L-LROC-3-CDR-V1.0/M134985003LC",
    },
    {
        "strip": "NAC_DTM_APOLLO17_2_M137346262",
        "nac_pair": ["M137346262 L/R", "M137353046 L/R"],
        "if_multiplier": 1.242506123,
        "start_time_utc": "2010-08-25T03:29:54",
        "left_incidence_deg": 40.56,
        "emission_deg": 19.87,
        "phase_deg": 58.81,
        "north_azimuth_ccw_deg": 76.66,
        "sub_solar_azimuth_ccw_deg": 212.96,
        "approx_lon_span_e": [30.43, 30.52],
        "approx_lat_span_n": [19.46, 20.41],
        "cdr_url": "https://data.lroc.im-ldi.com/lroc/view_lroc/LRO-L-LROC-3-CDR-V1.0/M137346262LC",
    },
    {
        "strip": "NAC_DTM_APOLLO17_3_M144415885",
        "nac_pair": ["M144415885 L/R", "M144422670 L/R"],
        "if_multiplier": 0.986878055,
        "start_time_utc": "2010-11-14T23:16:58",
        "left_incidence_deg": 50.21,
        "emission_deg": 29.12,
        "phase_deg": 24.43,
        "north_azimuth_ccw_deg": 251.12,
        "sub_solar_azimuth_ccw_deg": 162.16,
        "approx_lon_span_e": [31.08, 31.18],
        "approx_lat_span_n": [19.83, 20.77],
        "cdr_url": "https://data.lroc.im-ldi.com/lroc/view_lroc/LRO-L-LROC-3-CDR-V1.0/M144415885LC",
    },
    {
        "strip": "NAC_DTM_APOLLO17_4_M150314689",
        "nac_pair": ["M150314689 L/R", "M150321473 L/R"],
        "if_multiplier": 2.121681353,
        "start_time_utc": "2011-01-22T05:50:21",
        "left_incidence_deg": 64.38,
        "emission_deg": 23.78,
        "phase_deg": 87.89,
        "north_azimuth_ccw_deg": 74.59,
        "sub_solar_azimuth_ccw_deg": 194.26,
        "approx_lon_span_e": [30.32, 30.48],
        "approx_lat_span_n": [19.80, 20.75],
        "cdr_url": "https://data.lroc.im-ldi.com/lroc/view_lroc/LRO-L-LROC-3-CDR-V1.0/M150314689LC",
    },
    {
        "strip": "NAC_DTM_APOLLO17_5_M152669024",
        "nac_pair": ["M152669024 L/R", "M152675807 L/R"],
        "if_multiplier": 1.310521111,
        "start_time_utc": "2011-02-18T11:49:16",
        "left_incidence_deg": 38.97,
        "emission_deg": 26.36,
        "phase_deg": 63.72,
        "north_azimuth_ccw_deg": 73.08,
        "sub_solar_azimuth_ccw_deg": 212.57,
        "approx_lon_span_e": [30.86, 31.02],
        "approx_lat_span_n": [19.67, 20.62],
        "cdr_url": "https://data.lroc.im-ldi.com/lroc/view_lroc/LRO-L-LROC-3-CDR-V1.0/M152669024LC",
    },
    {
        "strip": "NAC_DTM_APOLLO17_6_M159746082",
        "nac_pair": ["M159746082 L/R", "M159752868 L/R"],
        "if_multiplier": 0.984250856,
        "start_time_utc": "2011-05-11T09:40:14",
        "left_incidence_deg": 49.56,
        "emission_deg": 19.98,
        "phase_deg": 30.79,
        "north_azimuth_ccw_deg": 257.02,
        "sub_solar_azimuth_ccw_deg": 165.23,
        "approx_lon_span_e": [30.64, 30.73],
        "approx_lat_span_n": [19.53, 20.48],
        "cdr_url": "https://data.lroc.im-ldi.com/lroc/view_lroc/LRO-L-LROC-3-CDR-V1.0/M159746082LC",
    },
)


@dataclass(frozen=True)
class IlluminationProvenance:
    """Authoritative illumination provenance audit for a planetary observation."""

    image_id: str
    product_id: str
    solar_geometry: SolarGeometrySpec
    source_urls: tuple[str, ...]
    acquisition_time_window_utc: tuple[str | None, str | None]
    is_controlled_mosaic: bool
    has_pixel_seam_backplane: bool
    missing_fields: tuple[str, ...]
    constituent_acquisitions: tuple[dict[str, Any], ...] = ()
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


def inspect_apollo17_illumination_provenance(
    region_dir: str | Path,
) -> IlluminationProvenance:
    """Inspect actual Apollo 17 `orthomosaic.tif` metadata and LROC mosaic documentation.

    Confirmed findings:
    - Local `provenance.json` identifies `NAC_DTM_APOLLO17_2M_MOSAIC_60CM`.
    - Local `.LBL` (`NAC_DTM_APOLLO17_2M.LBL`) records a ~10-month mosaic time window
      (`2010-07-28T19:35:36` to `2011-05-11T11:33:38`) and zero local solar incidence/azimuth.
    - Official LROC README (`NAC_DTM_APOLLO17_2M_README.TXT`) establishes the orthophoto
      mosaic blends 6 NAC stereo pairs (`M134985003`..`M159746082`) across incompatible solar
      incidence angles (`38.97` to `65.22` deg) and opposite/mixed morning vs afternoon solar
      azimuths, with empirical I/F brightness equalization and NO per-pixel seam backplane.
    - Empirical pixel illumination around the 237 Apollo 17 boulders shows mean darkest shadow DN
      toward West (`270 deg`: `23.18 DN`, `225 deg`: `32.28 DN`), matching East-illuminated mosaic
      imagery rather than West-illuminated `M134985003` center CDR angles alone.

    Therefore, applying a single global solar vector to `orthomosaic.tif` is scientifically invalid,
    and Stage 03E explicitly returns `SOLAR_GEOMETRY_UNAVAILABLE`.
    """
    reg = Path(region_dir)
    prov_path = reg / "provenance.json"
    prov_json = json.loads(prov_path.read_text(encoding="utf-8")) if prov_path.exists() else {}
    lbl_path = reg / "labels" / "NAC_DTM_APOLLO17_2M.LBL"
    lbl = parse_pds3_lbl(lbl_path) if lbl_path.exists() else {}

    ortho_meta = (prov_json.get("products") or {}).get("orthomosaic") or {}
    product_id = str(ortho_meta.get("product_id", "NAC_DTM_APOLLO17_2M_MOSAIC_60CM"))
    source_urls = tuple(
        u for u in (
            prov_json.get("primary_rdr_page"),
            ortho_meta.get("url"),
            "https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/APOLLO17_2M/NAC_DTM_APOLLO17_2M_README.TXT",
        )
        if u
    )

    solar = SolarGeometrySpec.unavailable(
        status="SOLAR_GEOMETRY_UNAVAILABLE",
        source_product_id=product_id,
        is_multi_acquisition_mosaic=True,
        reason=(
            "NAC_DTM_APOLLO17_2M_MOSAIC_60CM is a 6-pair multi-orbit brightness-equalized mosaic "
            "(2010-07-28 to 2011-05-11; incidence 38.97..65.22 deg; mixed morning/afternoon azimuths) "
            "without a per-pixel acquisition/solar-geometry seam backplane."
        ),
    )

    return IlluminationProvenance(
        image_id="orthomosaic.tif",
        product_id=product_id,
        solar_geometry=solar,
        source_urls=source_urls,
        acquisition_time_window_utc=(lbl.get("start_time", "2010-07-28T19:35:36"), lbl.get("stop_time", "2011-05-11T11:33:38")),
        is_controlled_mosaic=True,
        has_pixel_seam_backplane=False,
        missing_fields=(
            "per_pixel_acquisition_seam_backplane",
            "verified_local_solar_incidence_deg",
            "verified_local_solar_azimuth_deg",
            "verified_emission_angle_deg",
            "verified_phase_angle_deg",
            "radiometric_if_scale_offset",
        ),
        constituent_acquisitions=APOLLO17_NAC_MOSAIC_CONSTITUENTS,
        notes=(
            "Single solar angle intentionally withheld to avoid mosaic illumination fabrication.",
            "README explicitly notes: 'ORTHOPHOTO NOTE: These orthophotos do not include scale and offset information.'",
        ),
    )


def build_illumination_observation_record(
    *,
    image_id: str,
    sha256: str,
    provenance: IlluminationProvenance,
    crs_id: str | None,
    gsd_m_per_px: float | None,
    shadow_count: int,
    association_counts: dict[str, int],
    height_counts: dict[str, int],
) -> dict[str, Any]:
    """Versioned schema supporting future multi-illumination cross-image comparison (Task 10)."""
    return {
        "schema_version": "3.1.0-stage03e",
        "image_id": image_id,
        "source_sha256": sha256,
        "product_id": provenance.product_id,
        "acquisition_time_window_utc": list(provenance.acquisition_time_window_utc),
        "solar_geometry": provenance.solar_geometry.to_dict(),
        "crs_id": crs_id,
        "gsd_m_per_px": gsd_m_per_px,
        "shadow_candidate_count": shadow_count,
        "association_counts": association_counts,
        "height_status_counts": height_counts,
        "provenance_notes": list(provenance.notes),
    }
