"""U03 + U07 comparable inference benchmarking harness."""
from __future__ import annotations

import os
import time
from typing import Any, Callable, Sequence

import numpy as np
import psutil

from ml.evaluation.metrics import evaluate_detections


def benchmark_inference_method(
    method_name: str,
    infer_fn: Callable[[np.ndarray], dict[str, Any]],
    images: Sequence[np.ndarray],
    ground_truths: Sequence[Sequence[dict[str, Any]]],
    *,
    gsd_list: Sequence[float | None] | None = None,
) -> dict[str, Any]:
    """Benchmark an inference method across images for latency, memory, duplicate rate, and recall."""
    if len(images) != len(ground_truths):
        raise ValueError("images and ground_truths must have equal length.")

    proc = psutil.Process(os.getpid())
    latencies_ms: list[float] = []
    rss_deltas_mb: list[float] = []
    dup_rates: list[float] = []
    eval_summaries: list[dict[str, Any]] = []

    peak_vram_mb: float | None = None
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
    except ImportError:
        pass

    for idx, (img, gt) in enumerate(zip(images, ground_truths)):
        gsd = gsd_list[idx] if gsd_list is not None else None
        rss_before = proc.memory_info().rss / (1024**2)
        t0 = time.perf_counter()
        out = infer_fn(img)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        rss_after = proc.memory_info().rss / (1024**2)

        latencies_ms.append(elapsed_ms)
        rss_deltas_mb.append(max(0.0, rss_after - rss_before))
        dup_rates.append(float(out.get("dedup_stats", {}).get("duplicate_rate", 0.0)))
        eval_summaries.append(evaluate_detections(out.get("detections", []), gt, gsd_m_per_px=gsd))

    try:
        import torch

        if torch.cuda.is_available():
            peak_vram_mb = round(torch.cuda.max_memory_allocated() / (1024**2), 2)
    except ImportError:
        pass

    recalls = [e["recall"] for e in eval_summaries]
    precisions = [e["precision"] for e in eval_summaries]
    return {
        "method": method_name,
        "image_count": len(images),
        "mean_recall": round(float(np.mean(recalls)), 4) if recalls else None,
        "mean_precision": round(float(np.mean(precisions)), 4) if precisions else None,
        "mean_duplicate_rate": round(float(np.mean(dup_rates)), 4) if dup_rates else 0.0,
        "mean_latency_ms": round(float(np.mean(latencies_ms)), 2) if latencies_ms else None,
        "p95_latency_ms": round(float(np.percentile(latencies_ms, 95)), 2) if latencies_ms else None,
        "max_rss_delta_mb": round(float(max(rss_deltas_mb)), 2) if rss_deltas_mb else 0.0,
        "peak_gpu_vram_mb": peak_vram_mb,
        "per_image_evaluations": eval_summaries,
    }
