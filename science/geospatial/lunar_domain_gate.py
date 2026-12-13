"""Offline Lunar Image Domain Validation Gate (CLIP + Spectral/Chromaticity)."""
from __future__ import annotations

import io
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from PIL import Image

ValidationOutcome = Literal["ACCEPTED", "REJECTED", "UNCERTAIN"]

_CLIP_MODEL_ID = "openai/clip-vit-base-patch32"

_LUNAR_PROMPTS: tuple[str, ...] = (
    "overhead orbital satellite photograph of the lunar surface with craters and boulders",
    "black and white lunar regolith terrain with impact craters and rocks from LROC",
    "monochrome moon surface aerial nadir view with cratered regolith",
    "high resolution lunar mare and highland cratered terrain",
)

_NON_LUNAR_PROMPTS: tuple[tuple[str, str], ...] = (
    ("human", "a photograph of a person, human face, or people"),
    ("animal", "a photograph of an animal, pet, dog, cat, or wildlife"),
    ("building", "a photograph of buildings, houses, architecture, or city streets"),
    ("vehicle", "a photograph of a car, truck, airplane, boat, or vehicle"),
    ("earth_landscape", "a photograph of Earth landscape, trees, forest, ocean, grass, or sky"),
    ("earth_satellite", "an Earth satellite image showing roads, rivers, cities, coastline, or green vegetation"),
    ("desert", "a photograph of an Earth desert with sand dunes or canyon"),
    ("terrestrial_rocks", "a close-up photograph of terrestrial rocks, gravel, concrete, or stone wall"),
    ("mars_terrain", "a photograph or orbital image of reddish-orange Mars surface terrain"),
    ("document_ui", "a screenshot, document, chart, text, or digital graphic"),
)

_MODEL_LOCK = threading.Lock()
_CACHED_CLIP: tuple[Any, Any, Any] | None = None


def _get_clip_bundle() -> tuple[Any, Any, Any]:
    """Lazily load offline CLIP model, processor, and precomputed normalized text embeddings."""
    global _CACHED_CLIP
    if _CACHED_CLIP is not None:
        return _CACHED_CLIP
    with _MODEL_LOCK:
        if _CACHED_CLIP is not None:
            return _CACHED_CLIP
        import torch
        from transformers import CLIPModel, CLIPProcessor

        model = CLIPModel.from_pretrained(_CLIP_MODEL_ID, local_files_only=True)
        processor = CLIPProcessor.from_pretrained(_CLIP_MODEL_ID, local_files_only=True)
        model.eval()
        all_prompts = list(_LUNAR_PROMPTS) + [p for _, p in _NON_LUNAR_PROMPTS]
        with torch.no_grad():
            text_inputs = processor(text=all_prompts, return_tensors="pt", padding=True)
            text_out = model.get_text_features(**text_inputs)
            text_feats = text_out.pooler_output if hasattr(text_out, "pooler_output") else text_out
            text_feats = text_feats / text_feats.norm(dim=-1, keepdim=True)
        _CACHED_CLIP = (model, processor, text_feats)
        return _CACHED_CLIP


@dataclass(frozen=True)
class LunarDomainValidationResult:
    """Result of the pre-analysis Lunar Image Validation Gate."""

    outcome: ValidationOutcome
    accepted: bool
    lunar_probability: float
    top_non_lunar_category: str
    top_non_lunar_probability: float
    mean_saturation: float
    mean_rgb_spread: float
    reason: str
    latency_ms: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _open_image_rgb(source: str | Path | bytes | Image.Image) -> Image.Image:
    if isinstance(source, Image.Image):
        img = source
    elif isinstance(source, (bytes, bytearray)):
        img = Image.open(io.BytesIO(bytes(source)))
    else:
        path = Path(source)
        try:
            img = Image.open(path)
        except Exception:
            import rasterio

            with rasterio.open(path) as ds:
                band = ds.read(1).astype(np.float32)
                finite = band[np.isfinite(band)]
                if finite.size == 0:
                    raise ValueError("Raster contains no finite pixels.")
                lo, hi = float(np.percentile(finite, 1)), float(np.percentile(finite, 99))
                scale = max(1e-6, hi - lo)
                norm = np.clip((band - lo) / scale, 0.0, 1.0)
                u8 = (np.nan_to_num(norm, nan=0.0) * 255.0).astype(np.uint8)
                img = Image.fromarray(u8, mode="L")
    if img.mode not in ("RGB", "L"):
        if img.mode in ("I;16", "I", "F"):
            arr = np.asarray(img, dtype=np.float32)
            lo, hi = float(np.percentile(arr, 1)), float(np.percentile(arr, 99))
            arr = np.clip((arr - lo) / max(1e-6, hi - lo), 0.0, 1.0)
            img = Image.fromarray((arr * 255.0).astype(np.uint8), mode="L")
        else:
            img = img.convert("RGB")
    return img.convert("RGB")


def validate_lunar_domain_image(
    source: str | Path | bytes | Image.Image,
    *,
    accept_lunar_prob: float = 0.72,
    reject_lunar_prob: float = 0.40,
    min_margin: float = 0.30,
    max_accept_saturation: float = 0.10,
    hard_reject_saturation: float = 0.14,
) -> LunarDomainValidationResult:
    """Validate whether an input image depicts supported lunar surface terrain."""
    import torch

    t0 = time.perf_counter()
    rgb = _open_image_rgb(source)
    # Resize large rasters for fast spectral & CLIP evaluation without altering source file
    rgb_eval = rgb.copy()
    rgb_eval.thumbnail((512, 512))

    arr = np.asarray(rgb_eval, dtype=np.float32) / 255.0
    max_c = arr.max(axis=2)
    min_c = arr.min(axis=2)
    sat = np.where(max_c > 1e-5, (max_c - min_c) / np.maximum(max_c, 1e-5), 0.0)
    mean_sat = float(sat.mean())
    mean_rgb_spread = float(
        (
            np.abs(arr[:, :, 0] - arr[:, :, 1])
            + np.abs(arr[:, :, 1] - arr[:, :, 2])
            + np.abs(arr[:, :, 0] - arr[:, :, 2])
        ).mean()
        / 3.0
    )

    model, processor, text_feats = _get_clip_bundle()
    with torch.no_grad():
        img_in = processor(images=rgb_eval, return_tensors="pt")
        img_out = model.get_image_features(**img_in)
        img_feats = img_out.pooler_output if hasattr(img_out, "pooler_output") else img_out
        img_feats = img_feats / img_feats.norm(dim=-1, keepdim=True)
        sims = (img_feats @ text_feats.T).squeeze(0)
        probs = torch.softmax(sims * 100.0, dim=-1).cpu().numpy()

    lunar_prob = float(probs[: len(_LUNAR_PROMPTS)].sum())
    nl_probs = probs[len(_LUNAR_PROMPTS) :]
    top_nl_idx = int(np.argmax(nl_probs))
    top_nl_cat = _NON_LUNAR_PROMPTS[top_nl_idx][0]
    top_nl_prob = float(nl_probs[top_nl_idx])
    margin = lunar_prob - top_nl_prob
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    if mean_sat >= hard_reject_saturation or mean_rgb_spread >= 0.08:
        return LunarDomainValidationResult(
            outcome="REJECTED",
            accepted=False,
            lunar_probability=round(lunar_prob, 4),
            top_non_lunar_category=top_nl_cat,
            top_non_lunar_probability=round(top_nl_prob, 4),
            mean_saturation=round(mean_sat, 4),
            mean_rgb_spread=round(mean_rgb_spread, 4),
            reason=(
                f"High chromaticity/color content (saturation={mean_sat:.2f}) inconsistent with "
                f"monochrome lunar orbital imagery; top semantic match: {top_nl_cat}."
            ),
            latency_ms=latency_ms,
        )

    if lunar_prob < reject_lunar_prob or top_nl_prob >= 0.50:
        return LunarDomainValidationResult(
            outcome="REJECTED",
            accepted=False,
            lunar_probability=round(lunar_prob, 4),
            top_non_lunar_category=top_nl_cat,
            top_non_lunar_probability=round(top_nl_prob, 4),
            mean_saturation=round(mean_sat, 4),
            mean_rgb_spread=round(mean_rgb_spread, 4),
            reason=(
                f"Image classified as non-lunar domain ({top_nl_cat}, p={top_nl_prob:.2f}; "
                f"lunar p={lunar_prob:.2f})."
            ),
            latency_ms=latency_ms,
        )

    if lunar_prob >= accept_lunar_prob and margin >= min_margin and mean_sat <= max_accept_saturation:
        return LunarDomainValidationResult(
            outcome="ACCEPTED",
            accepted=True,
            lunar_probability=round(lunar_prob, 4),
            top_non_lunar_category=top_nl_cat,
            top_non_lunar_probability=round(top_nl_prob, 4),
            mean_saturation=round(mean_sat, 4),
            mean_rgb_spread=round(mean_rgb_spread, 4),
            reason=f"Verified lunar surface terrain imagery (lunar p={lunar_prob:.2f}).",
            latency_ms=latency_ms,
        )

    return LunarDomainValidationResult(
        outcome="UNCERTAIN",
        accepted=False,
        lunar_probability=round(lunar_prob, 4),
        top_non_lunar_category=top_nl_cat,
        top_non_lunar_probability=round(top_nl_prob, 4),
        mean_saturation=round(mean_sat, 4),
        mean_rgb_spread=round(mean_rgb_spread, 4),
        reason=(
            f"Lunar surface imagery could not be reliably verified (lunar p={lunar_prob:.2f}, "
            f"nearest non-lunar={top_nl_cat} p={top_nl_prob:.2f})."
        ),
        latency_ms=latency_ms,
    )
