"""Live HTTP Acceptance & Performance Benchmark for Stage 04E (SHIELD) + Stage 04F (CORE READY)."""
from __future__ import annotations

import hashlib
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.run_stage04cd_apollo17_benchmark import _process_memory_mib

HOST = "127.0.0.1"
PORT = 8000
BASE_URL = f"http://{HOST}:{PORT}"


def _wait_ready(client: httpx.Client, timeout_s: float = 45.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            r = client.get(f"{BASE_URL}/health", timeout=2.0)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError("Live server did not respond on /health within timeout.")


def _spawn_uvicorn(rt_dir: Path, log_path: Path) -> tuple[subprocess.Popen[bytes], Any]:
    py_exe = REPO_ROOT / ".venv-ml" / "Scripts" / "python.exe"
    env = os.environ.copy()
    env["LUNARIS_DEPLOYMENT_PROFILE"] = "LOCAL_DEMO"
    env["LUNARIS_RUNTIME_DATA_DIR"] = str(rt_dir)
    env["LUNARIS_SQLITE_DB_PATH"] = str(rt_dir / "bench04ef.sqlite3")
    env["LUNARIS_ARTIFACT_STORAGE_DIR"] = str(rt_dir / "artifacts")
    env["LUNARIS_UPLOAD_STORAGE_DIR"] = str(rt_dir / "uploads")
    log_f = log_path.open("ab")
    proc = subprocess.Popen(
        [str(py_exe), "-m", "uvicorn", "backend.main:app", "--host", HOST, "--port", str(PORT)],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=log_f,
        stderr=subprocess.STDOUT,
    )
    return proc, log_f


def main() -> int:
    results: dict[str, Any] = {"host": HOST, "port": PORT}
    with tempfile.TemporaryDirectory(prefix="lunaris_s04ef_bench_") as td:
        rt_dir = Path(td)
        log_path = rt_dir / "uvicorn_04ef.log"

        proc, log_f = _spawn_uvicorn(rt_dir, log_path)
        try:
            with httpx.Client(timeout=120.0) as client:
                _wait_ready(client)

                # 1. Health + Cold vs Warm Readiness
                t0 = time.perf_counter()
                rh = client.get(f"{BASE_URL}/health")
                results["health_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                assert rh.status_code == 200

                t0 = time.perf_counter()
                r_cold = client.get(f"{BASE_URL}/ready?refresh=true")
                results["ready_cold_refresh_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                assert r_cold.status_code == 200

                warm_times = []
                for _ in range(5):
                    t0 = time.perf_counter()
                    rw = client.get(f"{BASE_URL}/ready")
                    warm_times.append((time.perf_counter() - t0) * 1000.0)
                    assert rw.status_code == 200
                    assert rw.json()["readiness_cache"]["cache_hit"] is True
                results["ready_warm_min_ms"] = round(min(warm_times), 2)
                results["ready_warm_median_ms"] = round(statistics.median(warm_times), 2)

                # 2. Apollo 17 Research Cached Run + Tile Cache + Export ZIP
                t0 = time.perf_counter()
                sub = client.post(
                    f"{BASE_URL}/v1/analyses",
                    json={
                        "dataset_id": "apollo17",
                        "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                        "inference_profile": "regional_scan",
                        "execution_mode": "research",
                        "reuse_cached_detections": True,
                        "is_demonstration": True,
                    },
                )
                assert sub.status_code == 202
                aid = sub.json()["analysis_id"]
                while True:
                    st = client.get(f"{BASE_URL}/v1/analyses/{aid}/status").json()
                    if st["execution_state"] in ("COMPLETED", "COMPLETED_WITH_LIMITATIONS", "FAILED"):
                        break
                    time.sleep(0.15)
                results["apollo17_research_exec_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                assert st["execution_state"] == "COMPLETED_WITH_LIMITATIONS"

                # Tile streaming miss vs hit
                t0 = time.perf_counter()
                t_miss = client.get(f"{BASE_URL}/v1/analyses/{aid}/layers/hazard_classification/tiles/0/0/0")
                results["tile_miss_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                assert t_miss.status_code == 200

                t0 = time.perf_counter()
                t_hit = client.get(f"{BASE_URL}/v1/analyses/{aid}/layers/hazard_classification/tiles/0/0/0")
                results["tile_hit_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                assert t_hit.headers.get("X-Tile-Cache") == "HIT"

                # Export ZIP generation + SHA-256 check
                exp = client.post(f"{BASE_URL}/v1/analyses/{aid}/exports", json={"create_zip": True})
                assert exp.status_code == 202
                ejid = exp.json()["job_id"]
                while True:
                    ej = client.get(f"{BASE_URL}/v1/jobs/{ejid}").json()
                    if ej["status"] in ("COMPLETED", "FAILED"):
                        break
                    time.sleep(0.15)
                assert ej["status"] == "COMPLETED"
                zresp = client.get(f"{BASE_URL}/v1/analyses/{aid}/exports?download_zip=true")
                assert zresp.status_code == 200
                zsha = hashlib.sha256(zresp.content).hexdigest()
                results["export_zip_bytes"] = len(zresp.content)
                results["export_zip_sha256_verified"] = (zsha == zresp.headers.get("X-Lunaris-Sha256"))

                # 3. Fresh EXP-C AI Inference (Quick Scan, reuse_cached_detections=False)
                t0 = time.perf_counter()
                sub_live = client.post(
                    f"{BASE_URL}/v1/analyses",
                    json={
                        "dataset_id": "apollo17",
                        "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                        "inference_profile": "quick_scan",
                        "execution_mode": "essential",
                        "reuse_cached_detections": False,
                        "is_demonstration": False,
                    },
                )
                assert sub_live.status_code == 202
                aid_live = sub_live.json()["analysis_id"]
                while True:
                    stl = client.get(f"{BASE_URL}/v1/analyses/{aid_live}/status").json()
                    if stl["execution_state"] in ("COMPLETED", "COMPLETED_WITH_LIMITATIONS", "FAILED"):
                        break
                    time.sleep(0.2)
                results["apollo17_fresh_quick_scan_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                assert stl["execution_state"] in ("COMPLETED", "COMPLETED_WITH_LIMITATIONS")
                live_b = client.get(f"{BASE_URL}/v1/analyses/{aid_live}/boulders?limit=5").json()
                results["apollo17_fresh_quick_scan_detections"] = live_b["total_filtered"]
                results["server_memory_after_ai"] = _process_memory_mib(proc.pid)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
            log_f.close()

        # 4. Restart server completely and measure Persistent Evidence Cache recovery latency!
        proc2, log_f2 = _spawn_uvicorn(rt_dir, log_path)
        try:
            with httpx.Client(timeout=120.0) as client2:
                _wait_ready(client2)
                t0 = time.perf_counter()
                rec = client2.post(
                    f"{BASE_URL}/v1/analyses/{aid}/hazards/recalculate",
                    json={"diameter_low_upper_m": 2.3, "diameter_high_above_m": 4.2},
                )
                results["post_restart_cached_recalc_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                assert rec.status_code == 200, rec.text
                rjson = rec.json()
                results["post_restart_cache_hit"] = rjson["hazard_summary"]["cache_hit"]
                results["post_restart_ai_reexecuted"] = rjson["ai_inference_reexecuted"]

                t0 = time.perf_counter()
                rec_warm = client2.post(
                    f"{BASE_URL}/v1/analyses/{aid}/hazards/recalculate",
                    json={"diameter_low_upper_m": 2.5, "diameter_high_above_m": 4.4},
                )
                results["warm_hazard_recalc_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                assert rec_warm.status_code == 200

                ops = client2.get(f"{BASE_URL}/v1/ops/metrics").json()
                results["ops_counters"] = ops["counters"]
        finally:
            proc2.terminate()
            try:
                proc2.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc2.kill()
            log_f2.close()

    out_path = REPO_ROOT / "docs" / "stage04" / "stage04ef_benchmark_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

