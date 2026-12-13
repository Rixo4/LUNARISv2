"""Dataset & Imagery Validation, Ingestion & Preview Service (Task 06)."""
from __future__ import annotations

import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from PIL import Image

from backend.core.config import BackendSettings
from backend.infrastructure.storage import ArtifactStorageBackend
from backend.repositories.base import DatasetRepository
from science.geospatial.raster import TIER_C_EXTENSIONS, load_raster_product


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _detect_magic_format(data: bytes, filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext in TIER_C_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unsupported Tier C raw planetary product extension '{ext}'. "
                "Calibrate/map-project via ISIS3 (lronaccal -> spiceinit -> cam2map) or GDAL to Lunar GeoTIFF before upload."
            ),
        )
    if data[:4] in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
        return "tiff"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail="Invalid file content: uploaded bytes do not match TIFF, PNG, or JPEG headers.",
    )


class DatasetService:
    """Manages immutable registered & uploaded lunar imagery without exposing internal paths."""

    def __init__(
        self,
        *,
        settings: BackendSettings,
        dataset_repo: DatasetRepository,
        storage: ArtifactStorageBackend,
    ) -> None:
        self._settings = settings
        self._repo = dataset_repo
        self._storage = storage
        self._builtin_paths: dict[str, dict[str, Path | None]] = {}
        self.bootstrap_apollo17()

    def _builtin_apollo17_paths(self) -> dict[str, Path]:
        base = self._settings.repo_root / "scientific_data" / "sample_regions" / "apollo17"
        return {
            "builtin://apollo17/imagery": base / "imagery" / "orthomosaic.tif",
            "builtin://apollo17/dem": base / "terrain" / "dem.tif",
            "builtin://apollo17/coverage": base / "masks" / "coverage.tif",
        }

    def _resolve_storage_or_builtin(self, storage_key: str | None, *, required: bool = False) -> Path | None:
        if not storage_key:
            return None
        if storage_key.startswith("builtin://"):
            resolved = self._builtin_apollo17_paths().get(storage_key)
            if resolved is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Unknown built-in dataset asset key: {storage_key}",
                )
            if resolved.is_file():
                return resolved
            if required:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Built-in dataset asset missing on disk: {resolved}",
                )
            return None
        return self._storage.resolve_local_path(storage_key)

    def bootstrap_apollo17(self) -> None:
        """Register bundled Apollo 17 Taurus-Littrow AOI using server-managed identifiers."""
        builtin_map = self._builtin_apollo17_paths()
        base = self._settings.repo_root / "scientific_data" / "sample_regions" / "apollo17"
        ortho = builtin_map["builtin://apollo17/imagery"]
        dem = builtin_map["builtin://apollo17/dem"]
        cov = builtin_map["builtin://apollo17/coverage"]
        meta_path = base / "metadata.json"
        if not ortho.is_file():
            return

        self._builtin_paths["apollo17"] = {
            "imagery": ortho,
            "dem": dem if dem.is_file() else None,
            "coverage": cov if cov.is_file() else None,
        }
        if self._repo.get("apollo17") is not None:
            return

        rp = load_raster_product(ortho, expected_role="orthomosaic_imagery")
        extra_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
        self._repo.upsert(
            {
                "dataset_id": "apollo17",
                "name": "Apollo 17 Taurus-Littrow AOI (60 cm NAC DTM Mosaic)",
                "tier": rp.tier,
                "coordinate_system_mode": rp.coordinate_system_mode,
                "crs_id": rp.crs.crs_id if rp.crs else None,
                "width_px": rp.width,
                "height_px": rp.height,
                "gsd_m_per_px": rp.nominal_gsd_m_per_px,
                "imagery_sha256": rp.sha256,
                "imagery_storage_key": "builtin://apollo17/imagery",
                "dem_storage_key": "builtin://apollo17/dem" if dem.is_file() else None,
                "coverage_storage_key": "builtin://apollo17/coverage" if cov.is_file() else None,
                "metadata": {
                    "planetary_body": "moon",
                    "lunar_radius_m": 1_737_400.0,
                    "product_id": "NAC_DTM_APOLLO17_2M_MOSAIC_60CM",
                    "dem_gsd_m_per_px": 2.0 if dem.is_file() else None,
                    "aoi_bounds_lonlat_deg": extra_meta.get("bounds_lonlat_deg"),
                    "warnings": [
                        "Blended 6-strip multi-acquisition mosaic without pixel solar seam backplane (solar geometry unavailable for height inversion)."
                    ],
                },
                "is_immutable": True,
                "created_utc": _utc_now(),
            }
        )

    def resolve_internal_files(self, dataset_id: str) -> dict[str, Path | None]:
        """Resolve server-side filesystem Paths for Science Engine execution (never serialized publicly)."""
        row = self._repo.get(dataset_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown dataset_id: {dataset_id}")
        if dataset_id in self._builtin_paths:
            return dict(self._builtin_paths[dataset_id])

        img_path = self._resolve_storage_or_builtin(row["imagery_storage_key"], required=True)
        dem_path = self._resolve_storage_or_builtin(row.get("dem_storage_key"), required=False)
        cov_path = self._resolve_storage_or_builtin(row.get("coverage_storage_key"), required=False)
        return {"imagery": img_path, "dem": dem_path, "coverage": cov_path}

    def list_datasets(self) -> list[dict[str, Any]]:
        return [self._to_summary(r) for r in self._repo.list_all()]

    def get_dataset(self, dataset_id: str) -> dict[str, Any]:
        row = self._repo.get(dataset_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown dataset_id: {dataset_id}")
        return self._to_summary(row)

    def get_dataset_metadata(self, dataset_id: str) -> dict[str, Any]:
        row = self._repo.get(dataset_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown dataset_id: {dataset_id}")
        return {
            **self._to_summary(row),
            "planetary_body": "moon",
            "lunar_radius_m": 1_737_400.0,
            "metadata": row["metadata"],
            "preview_available": True,
        }

    def get_preview_png(self, dataset_id: str, *, max_dim: int = 512) -> bytes:
        files = self.resolve_internal_files(dataset_id)
        img_path = files["imagery"]
        if img_path is None or not img_path.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Imagery asset missing.")
        rp = load_raster_product(img_path, expected_role="orthomosaic_imagery")
        rgb = rp.to_rgb_uint8()
        pil = Image.fromarray(rgb)
        pil.thumbnail((max_dim, max_dim))
        buf = io.BytesIO()
        pil.save(buf, format="PNG")
        return buf.getvalue()

    def upload_imagery(
        self,
        *,
        filename: str,
        content_bytes: bytes,
        dataset_name: str | None = None,
        assumed_gsd_m_per_px: float | None = None,
        project_id: str = "proj_local_demo",
        owner_user_id: str = "local_demo",
    ) -> dict[str, Any]:
        """Validate uploaded bytes safely, deduplicate within owner/project scope, and store immutably."""
        if len(content_bytes) == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
        if len(content_bytes) > self._settings.max_upload_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Upload exceeds limit ({len(content_bytes)} > {self._settings.max_upload_bytes} bytes).",
            )

        magic_fmt = _detect_magic_format(content_bytes, filename)
        sha = hashlib.sha256(content_bytes).hexdigest()

        existing = self._repo.get_by_sha256(sha)
        if existing is not None and (
            existing.get("dataset_id") == "apollo17"
            or (existing.get("project_id") == project_id and existing.get("owner_user_id") == owner_user_id)
        ):
            return {
                "dataset": self._to_summary(existing),
                "deduplicated": True,
                "warnings": ["Identical imagery SHA-256 already registered in this project; returning deduplicated dataset."],
            }

        # Decode pixel header safely first for PNG/JPEG to enforce pixel bomb, band & dimension limits before raster load
        if magic_fmt in ("png", "jpeg"):
            try:
                old_max = Image.MAX_IMAGE_PIXELS
                Image.MAX_IMAGE_PIXELS = self._settings.max_decoded_pixels
                with Image.open(io.BytesIO(content_bytes)) as im:
                    w, h = im.size
                    raw_bands = len(im.getbands())
                    im.verify()
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Corrupt or oversized image upload rejected: {exc}",
                ) from exc
            finally:
                Image.MAX_IMAGE_PIXELS = old_max
            if raw_bands > self._settings.max_raster_bands:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Image band count ({raw_bands}) exceeds max_raster_bands={self._settings.max_raster_bands}.",
                )
            if (w * h) > self._settings.max_decoded_pixels:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Image pixel count ({w * h}) exceeds maximum {self._settings.max_decoded_pixels}.",
                )
            if w > self._settings.max_raster_dimension_px or h > self._settings.max_raster_dimension_px:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=(
                        f"Image dimension ({w}x{h}) exceeds max_raster_dimension_px="
                        f"{self._settings.max_raster_dimension_px}."
                    ),
                )

        if existing is not None:
            scope_tag = hashlib.sha256(f"{project_id}:{owner_user_id}".encode("utf-8")).hexdigest()[:6]
            ds_id = f"ds_{sha[:12]}_{scope_tag}"
        else:
            ds_id = f"ds_{sha[:12]}"
        ext = ".tif" if magic_fmt == "tiff" else (".png" if magic_fmt == "png" else ".jpg")
        storage_key = f"datasets/{ds_id}/imagery{ext}"
        self._storage.put_bytes(storage_key, content_bytes)
        stored_path = self._storage.resolve_local_path(storage_key)

        try:
            rp = load_raster_product(
                stored_path,
                expected_role="orthomosaic_imagery",
                assumed_gsd_m_per_px=assumed_gsd_m_per_px,
            )
            if (rp.width * rp.height) > self._settings.max_decoded_pixels:
                raise ValueError(f"Raster exceeds max decoded pixel cap ({rp.width * rp.height}).")
            if rp.width > self._settings.max_raster_dimension_px or rp.height > self._settings.max_raster_dimension_px:
                raise ValueError(
                    f"Raster dimensions ({rp.width}x{rp.height}) exceed max_raster_dimension_px="
                    f"{self._settings.max_raster_dimension_px}."
                )
            if rp.count > self._settings.max_raster_bands:
                raise ValueError(f"Raster band count ({rp.count}) exceeds max_raster_bands={self._settings.max_raster_bands}.")
        except Exception as exc:
            # Remove invalid file from managed store
            if stored_path.exists():
                stored_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Raster validation failed: {exc}",
            ) from exc

        # Lunar Image Domain Validation Gate (before persisting dataset)
        from science.geospatial.lunar_domain_gate import validate_lunar_domain_image

        domain_res = validate_lunar_domain_image(stored_path)
        if not domain_res.accepted:
            if stored_path.exists():
                stored_path.unlink(missing_ok=True)
            is_rejected = domain_res.outcome == "REJECTED"
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "UNSUPPORTED_IMAGERY" if is_rejected else "LUNAR_IMAGERY_UNCERTAIN",
                    "outcome": domain_res.outcome,
                    "message": (
                        "This image does not appear to contain supported lunar surface imagery. "
                        "Please upload a valid lunar terrain image and try again."
                        if is_rejected
                        else "Lunar surface imagery could not be reliably verified for this file. "
                        "Please upload a clearer orbital lunar terrain image and try again."
                    ),
                    "reason": domain_res.reason,
                    "lunar_probability": domain_res.lunar_probability,
                    "top_non_lunar_category": domain_res.top_non_lunar_category,
                },
            )

        warnings: list[str] = list(rp.warnings)
        if not rp.georeferenced:
            warnings.append("Image-local Tier B upload: no Lunar GeoTIFF CRS; coordinates remain pixel-local.")

        record = {
            "dataset_id": ds_id,
            "project_id": project_id,
            "owner_user_id": owner_user_id,
            "name": (dataset_name or Path(filename).stem)[:120],
            "tier": rp.tier,
            "coordinate_system_mode": rp.coordinate_system_mode,
            "crs_id": rp.crs.crs_id if rp.crs else None,
            "width_px": rp.width,
            "height_px": rp.height,
            "gsd_m_per_px": rp.nominal_gsd_m_per_px,
            "imagery_sha256": rp.sha256,
            "imagery_storage_key": storage_key,
            "dem_storage_key": None,
            "coverage_storage_key": None,
            "metadata": {
                "planetary_body": "moon" if rp.georeferenced else "image_local",
                "lunar_radius_m": 1_737_400.0 if rp.georeferenced else None,
                "dtypes": list(rp.dtypes),
                "band_count": rp.count,
                "warnings": warnings,
                "lunar_domain_validation": domain_res.to_dict(),
            },
            "is_immutable": True,
            "created_utc": _utc_now(),
        }
        self._repo.upsert(record)
        return {
            "dataset": self._to_summary(record),
            "deduplicated": False,
            "warnings": warnings,
        }

    def attach_dem(
        self,
        *,
        dataset_id: str,
        dem_filename: str,
        dem_bytes: bytes,
    ) -> dict[str, Any]:
        """Validate and attach a planetary DEM GeoTIFF to an existing dataset."""
        row = self._repo.get(dataset_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Dataset '{dataset_id}' not found.")
        if len(dem_bytes) == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded DEM file is empty.")
        if len(dem_bytes) > self._settings.max_upload_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"DEM upload exceeds limit ({len(dem_bytes)} > {self._settings.max_upload_bytes} bytes).",
            )
        fmt = _detect_magic_format(dem_bytes, dem_filename)
        if fmt != "tiff":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="DEM upload must be a valid GeoTIFF/TIFF raster (.tif/.tiff).",
            )

        dem_key = f"datasets/{dataset_id}/dem.tif"
        self._storage.put_bytes(dem_key, dem_bytes)
        dem_path = self._storage.resolve_local_path(dem_key)
        try:
            rp = load_raster_product(dem_path, expected_role="terrain_dem")
            if (rp.width * rp.height) > self._settings.max_decoded_pixels:
                raise ValueError(f"DEM exceeds max decoded pixel cap ({rp.width * rp.height}).")
            if rp.width > self._settings.max_raster_dimension_px or rp.height > self._settings.max_raster_dimension_px:
                raise ValueError(
                    f"DEM dimensions ({rp.width}x{rp.height}) exceed max_raster_dimension_px="
                    f"{self._settings.max_raster_dimension_px}."
                )
        except Exception as exc:
            if dem_path.exists():
                dem_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"DEM raster validation failed: {exc}",
            ) from exc

        updated = dict(row)
        updated["dem_storage_key"] = dem_key
        meta = dict(updated.get("metadata") or {})
        meta["dem_width_px"] = rp.width
        meta["dem_height_px"] = rp.height
        meta["dem_gsd_m_per_px"] = rp.nominal_gsd_m_per_px
        updated["metadata"] = meta
        self._repo.upsert(updated)
        return self._to_summary(updated)

    def _to_summary(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "dataset_id": row["dataset_id"],
            "name": row["name"],
            "tier": row["tier"],
            "coordinate_system_mode": row["coordinate_system_mode"],
            "crs_id": row.get("crs_id"),
            "width_px": int(row["width_px"]),
            "height_px": int(row["height_px"]),
            "gsd_m_per_px": row.get("gsd_m_per_px"),
            "imagery_sha256": row["imagery_sha256"],
            "has_dem": bool(row.get("dem_storage_key")),
            "has_coverage_mask": bool(row.get("coverage_storage_key")),
            "is_immutable": bool(row.get("is_immutable", True)),
            "created_utc": row["created_utc"],
        }
