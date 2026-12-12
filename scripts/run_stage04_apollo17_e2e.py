"""Live HTTP End-to-End Verification & Performance Benchmark for Stage 04A+04B (Tasks 19 & 20)."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
import io
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
PORT = 8000
BASE_URL = f"http://{HOST}:{PORT}"


def _descendant_pids(root_pid: int) -> list[int]:
    """Return `[root_pid, ...descendant_pids]` via Windows Toolhelp32 snapshot (tracks uv shim -> real python.exe)."""
    pids = [int(root_pid)]
    if os.name != "nt":
        return pids
    try:
        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.POINTER(wintypes.ULONG)),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        TH32CS_SNAPPROCESS = 0x00000002
        snap = ctypes.windll.kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snap == wintypes.HANDLE(-1).value:
            return pids
        try:
            edges: dict[int, list[int]] = {}
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = ctypes.windll.kernel32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                edges.setdefault(int(entry.th32ParentProcessID), []).append(int(entry.th32ProcessID))
                ok = ctypes.windll.kernel32.Process32NextW(snap, ctypes.byref(entry))
            queue = [int(root_pid)]
            seen = {int(root_pid)}
            while queue:
                cur = queue.pop(0)
                for ch in edges.get(cur, []):
                    if ch not in seen:
                        seen.add(ch)
                        pids.append(ch)
                        queue.append(ch)
        finally:
            ctypes.windll.kernel32.CloseHandle(snap)
    except Exception:
        pass
    return pids


def _process_memory_mib(pid: int) -> dict[str, Any]:
    """Query actual Windows Working Set & Commit memory across the launcher shim and its real Uvicorn child."""
    if os.name != "nt":
        return {"working_set_mib": None, "private_commit_mib": None}
    try:
        class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
                ("PrivateUsage", ctypes.c_size_t),
            ]

        PROCESS_QUERY_INFORMATION = 0x0400
        PROCESS_VM_READ = 0x0010
        mib = 1024.0 * 1024.0
        ws_total = 0.0
        peak_ws_total = 0.0
        priv_total = 0.0
        measured_pids: list[int] = []
        for target_pid in _descendant_pids(pid):
            hproc = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, int(target_pid))
            if not hproc:
                continue
            try:
                counters = PROCESS_MEMORY_COUNTERS_EX()
                counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS_EX)
                if ctypes.windll.psapi.GetProcessMemoryInfo(hproc, ctypes.byref(counters), counters.cb):
                    measured_pids.append(target_pid)
                    ws_total += counters.WorkingSetSize / mib
                    peak_ws_total += counters.PeakWorkingSetSize / mib
                    priv_total += counters.PrivateUsage / mib
            finally:
                ctypes.windll.kernel32.CloseHandle(hproc)
        if not measured_pids:
            return {"working_set_mib": None, "private_commit_mib": None}
        return {
            "measured_pids": measured_pids,
            "working_set_mib": round(ws_total, 2),
            "peak_working_set_mib": round(peak_ws_total, 2),
            "private_commit_mib": round(priv_total, 2),
        }
    except Exception:
        return {"working_set_mib": None, "private_commit_mib": None}


def _start_uvicorn(runtime_dir: Path, log_path: Path) -> tuple[subprocess.Popen[bytes], Any]:
    env = dict(os.environ)
    env["LUNARIS_RUNTIME_DATA_DIR"] = str(runtime_dir)
    env["LUNARIS_ENVIRONMENT"] = "development"
    env["LUNARIS_HOST"] = HOST
    env["LUNARIS_PORT"] = str(PORT)
    env["LUNARIS_AUTH_MODE"] = "local_demo"
    env["LUNARIS_RATE_LIMIT_REQUESTS_PER_MIN"] = "1200"
    log_fh = open(log_path, "wb")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", HOST, "--port", str(PORT), "--log-level", "info"],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
    )
    deadline = time.perf_counter() + 45.0
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            log_fh.close()
            raise RuntimeError(
                f"Uvicorn exited prematurely rc={proc.returncode}:\n"
                + log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
            )
        try:
            r = httpx.get(f"{BASE_URL}/health", timeout=2.0)
            if r.status_code == 200:
                return proc, log_fh
        except Exception:
            time.sleep(0.3)
    proc.kill()
    proc.wait(timeout=5)
    log_fh.close()
    raise TimeoutError("Timed out waiting for Uvicorn /health readiness.")


def _stop_uvicorn(proc: subprocess.Popen[bytes], log_fh: Any) -> None:
    pids_to_stop = _descendant_pids(proc.pid) if proc.poll() is None else []
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=8)
        if os.name == "nt":
            for cp in reversed(pids_to_stop):
                if cp != proc.pid:
                    subprocess.run(["taskkill", "/PID", str(cp), "/F"], capture_output=True, check=False)
    finally:
        try:
            log_fh.close()
        except Exception:
            pass


def _wait_job(client: httpx.Client, job_id: str, timeout_sec: float = 120.0) -> tuple[dict[str, Any], float]:
    t0 = time.perf_counter()
    deadline = t0 + timeout_sec
    while time.perf_counter() < deadline:
        r = client.get(f"/v1/jobs/{job_id}")
        r.raise_for_status()
        payload = r.json()
        if payload["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            return payload, round((time.perf_counter() - t0) * 1000.0, 2)
        time.sleep(0.15)
    raise TimeoutError(f"Job {job_id} exceeded {timeout_sec}s")


def _bench_get(client: httpx.Client, path: str, n_warm: int = 10) -> dict[str, Any]:
    t_cold = time.perf_counter()
    r0 = client.get(path)
    cold_ms = (time.perf_counter() - t_cold) * 1000.0
    r0.raise_for_status()
    warm_samples = []
    for _ in range(n_warm):
        t0 = time.perf_counter()
        rw = client.get(path)
        ms = (time.perf_counter() - t0) * 1000.0
        rw.raise_for_status()
        warm_samples.append(ms)
    return {
        "cold_ms": round(cold_ms, 2),
        "warm_mean_ms": round(statistics.mean(warm_samples), 2),
        "warm_median_ms": round(statistics.median(warm_samples), 2),
        "warm_p95_ms": round(sorted(warm_samples)[max(0, int(0.95 * len(warm_samples)) - 1)], 2),
        "samples": len(warm_samples),
    }


def _make_synthetic_png() -> bytes:
    rng = np.random.default_rng(7)
    arr = np.clip(rng.normal(112, 12, size=(192, 192)), 20, 225).astype(np.uint8)
    im = Image.fromarray(arr, mode="L").convert("RGB")
    draw = ImageDraw.Draw(im)
    draw.ellipse([50, 60, 82, 92], fill=(32, 32, 32))
    draw.ellipse([46, 56, 74, 84], fill=(200, 200, 200))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def main() -> int:
    report: dict[str, Any] = {
        "host": BASE_URL,
        "python_executable": Path(sys.executable).name,
        "e2e_checks": {},
        "benchmarks": {},
        "restart_persistence": {},
        "process_memory_mib": {},
    }

    with tempfile.TemporaryDirectory(prefix="lunaris_stage04_live_", ignore_cleanup_errors=True) as tmp:
        rt_dir = Path(tmp) / "runtime_data"

        # ------------------------------------------------------------------
        # Process 1: Live E2E Apollo 17 + Fresh Inference + Benchmarks
        # ------------------------------------------------------------------
        proc1, log1 = _start_uvicorn(rt_dir, Path(tmp) / "uvicorn_1.log")
        try:
            with httpx.Client(base_url=BASE_URL, timeout=60.0) as c:
                # Basic endpoints & readiness
                root = c.get("/").json()
                health = c.get("/health").json()
                ready = c.get("/ready").json()
                assert ready["ready"] is True
                assert ready["g1_detector_passed"] is False
                assert ready["g2_scientific_release_passed"] is False
                report["e2e_checks"]["root"] = root
                report["e2e_checks"]["ready"] = ready

                # Models & Datasets
                models = c.get("/v1/models").json()
                datasets = c.get("/v1/datasets").json()
                meta = c.get("/v1/datasets/apollo17/metadata").json()
                prev = c.get("/v1/datasets/apollo17/preview?max_dim=256")
                assert prev.status_code == 200 and prev.content[:8] == b"\x89PNG\r\n\x1a\n"
                report["e2e_checks"]["model_ids"] = [m["model_id"] for m in models]
                report["e2e_checks"]["apollo17_shape"] = [meta["width_px"], meta["height_px"]]

                # Submit Apollo 17 Cached Analysis (Research Mode)
                t_a17_submit = time.perf_counter()
                a17_resp = c.post(
                    "/v1/analyses",
                    json={
                        "dataset_id": "apollo17",
                        "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                        "inference_profile": "regional_scan",
                        "execution_mode": "research",
                        "reuse_cached_detections": True,
                    },
                )
                a17_http_ms = round((time.perf_counter() - t_a17_submit) * 1000.0, 2)
                assert a17_resp.status_code == 202
                aid = a17_resp.json()["analysis_id"]
                jid = a17_resp.json()["job_id"]

                a17_job, a17_job_wait_ms = _wait_job(c, jid, timeout_sec=120.0)
                assert a17_job["status"] == "COMPLETED", a17_job

                detail = c.get(f"/v1/analyses/{aid}").json()
                rev1_id = detail["active_revision_id"]
                caps = c.get(f"/v1/analyses/{aid}/capabilities").json()
                boulders = c.get(f"/v1/analyses/{aid}/boulders?limit=25&offset=0&sort_by=equivalent_diameter_m&sort_dir=desc").json()
                assert boulders["total_filtered"] == 237
                top_bid = boulders["records"][0]["boulder_id"]
                top_b = c.get(f"/v1/analyses/{aid}/boulders/{top_bid}").json()
                assert top_b["record"]["height_m"] is None

                # Cached hazard recalculation: Cold + 5 Warm runs
                recalc_payload = {
                    "config_version": "v3.1-live-bench",
                    "mode": "terrain_inclusive",
                    "diameter_low_upper_m": 1.6,
                    "diameter_high_above_m": 3.8,
                }
                t_rc_cold = time.perf_counter()
                rc0 = c.post(f"/v1/analyses/{aid}/hazards/recalculate", json=recalc_payload)
                rc_cold_ms = round((time.perf_counter() - t_rc_cold) * 1000.0, 2)
                rc0.raise_for_status()
                assert rc0.json()["ai_inference_reexecuted"] is False

                rc_warm_samples = []
                for idx in range(5):
                    t_rw = time.perf_counter()
                    rwi = c.post(
                        f"/v1/analyses/{aid}/hazards/recalculate",
                        json={**recalc_payload, "config_version": f"v3.1-warm-{idx}"},
                    )
                    ms = (time.perf_counter() - t_rw) * 1000.0
                    rwi.raise_for_status()
                    rc_warm_samples.append(ms)

                # Inspect cell, evidence, uncertainty, photometry, population, missions
                cell = c.get(f"/v1/analyses/{aid}/hazards/inspect?row=10&col=10").json()
                c.get(f"/v1/analyses/{aid}/evidence").raise_for_status()
                c.get(f"/v1/analyses/{aid}/uncertainty").raise_for_status()
                c.get(f"/v1/analyses/{aid}/photometry").raise_for_status()
                c.get(f"/v1/analyses/{aid}/population").raise_for_status()

                rover_m = c.post(
                    f"/v1/analyses/{aid}/missions/assess",
                    json={"mission_id": "rover_03m", "min_hazardous_diameter_m": 0.3, "min_required_recall": 0.9},
                ).json()
                lander_m = c.post(
                    f"/v1/analyses/{aid}/missions/assess",
                    json={"mission_id": "lander_2m", "min_hazardous_diameter_m": 2.0, "min_required_recall": 0.65},
                ).json()

                # Review revision + 409 + restore + export ZIP
                rev_acc = c.post(
                    f"/v1/analyses/{aid}/reviews",
                    json={
                        "expected_parent_revision_id": rev1_id,
                        "summary_reason": "Live E2E demo review",
                        "actions": [{"action": "accept_detection", "target_boulder_id": top_bid, "reason": "Verified"}],
                        "is_demonstration_only": True,
                    },
                )
                assert rev_acc.status_code == 202
                rev_job, rev_job_ms = _wait_job(c, rev_acc.json()["job_id"], timeout_sec=60.0)
                assert rev_job["status"] == "COMPLETED"
                revs = c.get(f"/v1/analyses/{aid}/revisions").json()
                rev2_id = revs[-1]["revision_id"]

                exp_acc = c.post(f"/v1/analyses/{aid}/exports", json={"create_zip": True, "include_visualizations": False})
                assert exp_acc.status_code == 202
                exp_job, exp_job_ms = _wait_job(c, exp_acc.json()["job_id"], timeout_sec=60.0)
                assert exp_job["status"] == "COMPLETED"
                exp_list = c.get(f"/v1/analyses/{aid}/exports").json()
                zip_dl = c.get(exp_list["latest_zip"]["download_url"])
                assert zip_dl.status_code == 200
                zip_sha = hashlib.sha256(zip_dl.content).hexdigest()
                assert zip_sha == exp_list["latest_zip"]["sha256"]

                # Real Fresh Inference run (192x192 Tier-B PNG, reuse_cached_detections=False)
                png_bytes = _make_synthetic_png()
                up = c.post(
                    "/v1/datasets/upload",
                    data={"dataset_name": "Live E2E Fresh Patch", "assumed_gsd_m_per_px": "0.5"},
                    files={"file": ("live_patch.png", png_bytes, "image/png")},
                )
                assert up.status_code == 201
                ds2_id = up.json()["dataset"]["dataset_id"]

                t_fr = time.perf_counter()
                fr_acc = c.post(
                    "/v1/analyses",
                    json={
                        "dataset_id": ds2_id,
                        "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                        "inference_profile": "quick_scan",
                        "execution_mode": "essential",
                        "reuse_cached_detections": False,
                        "confidence_threshold": 0.15,
                    },
                )
                assert fr_acc.status_code == 202
                fr_job, fr_wait_ms = _wait_job(c, fr_acc.json()["job_id"], timeout_sec=120.0)
                fr_total_ms = round((time.perf_counter() - t_fr) * 1000.0, 2)
                assert fr_job["status"] == "COMPLETED", fr_job

                # HTTP GET latency microbenchmarks
                report["benchmarks"] = {
                    "get_health": _bench_get(c, "/health", 10),
                    "get_ready": _bench_get(c, "/ready", 5),
                    "get_models": _bench_get(c, "/v1/models", 10),
                    "get_apollo17_metadata": _bench_get(c, "/v1/datasets/apollo17/metadata", 10),
                    "get_boulders_page50": _bench_get(c, f"/v1/analyses/{aid}/boulders?limit=50&offset=0", 10),
                    "get_boulders_spatial_geojson": _bench_get(c, f"/v1/analyses/{aid}/boulders/spatial", 5),
                    "get_hazard_inspect_cell": _bench_get(c, f"/v1/analyses/{aid}/hazards/inspect?row=10&col=10", 10),
                    "apollo17_cached_analysis_submit_http_ms": a17_http_ms,
                    "apollo17_cached_research_job_e2e_ms": a17_job_wait_ms,
                    "fresh_192px_exp_c_quick_scan_e2e_ms": fr_total_ms,
                    "hazard_recalculate_sync_cached_cold_inproc_ms": rc_cold_ms,
                    "hazard_recalculate_sync_cached_warm_mean_ms": round(statistics.mean(rc_warm_samples), 2),
                    "hazard_recalculate_sync_cached_warm_median_ms": round(statistics.median(rc_warm_samples), 2),
                    "review_revision_job_ms": rev_job_ms,
                    "export_bundle_job_ms": exp_job_ms,
                }
                report["e2e_checks"].update(
                    {
                        "apollo17_analysis_id": aid,
                        "apollo17_boulder_count": 237,
                        "capabilities_entries": {k: v["status"] for k, v in caps["entries"].items()},
                        "cell_10_10_classification": cell["hazard_classification"],
                        "rover_03m_compatibility": rover_m["mission_compatibility"].get("overall_status"),
                        "lander_2m_compatibility": lander_m["mission_compatibility"].get("overall_status"),
                        "review_revisions_count": len(revs),
                        "export_artifact_count": exp_list["export_artifact_count"],
                        "export_zip_sha256": zip_sha,
                        "fresh_inference_analysis_id": fr_acc.json()["analysis_id"],
                        "fresh_inference_ai_runs": fr_job["result"]["ai_inference_runs"],
                    }
                )
                report["process_memory_mib"]["after_apollo17_and_fresh_inference"] = _process_memory_mib(proc1.pid)
        finally:
            _stop_uvicorn(proc1, log1)

        # ------------------------------------------------------------------
        # Process 2: Full Process Restart Durability & Post-Restart Recalc
        # ------------------------------------------------------------------
        proc2, log2 = _start_uvicorn(rt_dir, Path(tmp) / "uvicorn_2.log")
        try:
            with httpx.Client(base_url=BASE_URL, timeout=60.0) as c2:
                listed = c2.get("/v1/analyses").json()
                assert any(x["analysis_id"] == aid for x in listed)
                revs_after = c2.get(f"/v1/analyses/{aid}/revisions").json()
                assert len(revs_after) == 2

                # Measure cold post-restart cached hazard recalculation (includes SQLite reconstruction)
                t_restart_rc = time.perf_counter()
                rc_restart = c2.post(
                    f"/v1/analyses/{aid}/hazards/recalculate",
                    json={"config_version": "v3.1-post-restart", "mode": "terrain_inclusive", "diameter_low_upper_m": 1.9},
                )
                restart_rc_cold_ms = round((time.perf_counter() - t_restart_rc) * 1000.0, 2)
                assert rc_restart.status_code == 200
                assert rc_restart.json()["ai_inference_reexecuted"] is False

                report["restart_persistence"] = {
                    "survived_analyses_count": len(listed),
                    "apollo17_revisions_preserved": len(revs_after),
                    "active_revision_id": revs_after[-1]["revision_id"],
                    "post_restart_cold_recalculate_ms": restart_rc_cold_ms,
                    "post_restart_hazard_version": rc_restart.json()["hazard_version"],
                }
                report["process_memory_mib"]["process2_after_restart_recalc"] = _process_memory_mib(proc2.pid)
        finally:
            _stop_uvicorn(proc2, log2)

    out_path = REPO_ROOT / "docs" / "stage04" / "stage04_apollo17_benchmark_results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("LIVE E2E + BENCHMARK PASSED. Results saved to", out_path)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
