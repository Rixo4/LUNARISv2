"""Live HTTP Verification & Benchmarking for Stage 04C (VAULT) + Stage 04D (STREAM) on Apollo 17."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import ctypes
from ctypes import wintypes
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

HOST = "127.0.0.1"
PORT = 8000
BASE_URL = f"http://{HOST}:{PORT}"


def _descendant_pids(root_pid: int) -> list[int]:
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

        snap = ctypes.windll.kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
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
    if os.name != "nt":
        return {"working_set_mib": None}
    class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]

    mib = 1024.0 * 1024.0
    ws = peak = priv = 0.0
    pids = []
    for p in _descendant_pids(pid):
        hp = ctypes.windll.kernel32.OpenProcess(0x0400 | 0x0010, False, int(p))
        if not hp:
            continue
        try:
            c = PROCESS_MEMORY_COUNTERS_EX()
            c.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS_EX)
            if ctypes.windll.psapi.GetProcessMemoryInfo(hp, ctypes.byref(c), c.cb):
                pids.append(p)
                ws += c.WorkingSetSize / mib
                peak += c.PeakWorkingSetSize / mib
                priv += c.PrivateUsage / mib
        finally:
            ctypes.windll.kernel32.CloseHandle(hp)
    return {
        "measured_pids": pids,
        "working_set_mib": round(ws, 2),
        "peak_working_set_mib": round(peak, 2),
        "private_commit_mib": round(priv, 2),
    }


def _start_uvicorn(runtime_dir: Path, log_path: Path) -> tuple[subprocess.Popen[bytes], Any]:
    env = dict(os.environ)
    env["LUNARIS_RUNTIME_DATA_DIR"] = str(runtime_dir)
    env["LUNARIS_DEPLOYMENT_PROFILE"] = "LOCAL_DEMO"
    env["LUNARIS_ENVIRONMENT"] = "development"
    env["LUNARIS_HOST"] = HOST
    env["LUNARIS_PORT"] = str(PORT)
    env["LUNARIS_AUTH_MODE"] = "local_demo"
    env["LUNARIS_RATE_LIMIT_REQUESTS_PER_MIN"] = "2000"
    lf = open(log_path, "wb")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", HOST, "--port", str(PORT), "--log-level", "info"],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=lf,
        stderr=subprocess.STDOUT,
    )
    deadline = time.perf_counter() + 45.0
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            lf.close()
            raise RuntimeError(log_path.read_text(encoding="utf-8", errors="replace")[-1500:])
        try:
            if httpx.get(f"{BASE_URL}/health", timeout=2.0).status_code == 200:
                return proc, lf
        except Exception:
            time.sleep(0.25)
    proc.kill()
    lf.close()
    raise TimeoutError("Timed out starting Uvicorn.")


def _stop_uvicorn(proc: subprocess.Popen[bytes], lf: Any) -> None:
    pids = _descendant_pids(proc.pid) if proc.poll() is None else []
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=8)
        if os.name == "nt":
            for cp in reversed(pids):
                if cp != proc.pid:
                    subprocess.run(["taskkill", "/PID", str(cp), "/F"], capture_output=True, check=False)
    finally:
        try:
            lf.close()
        except Exception:
            pass


def _wait_job(client: httpx.Client, job_id: str) -> dict[str, Any]:
    deadline = time.perf_counter() + 120.0
    while time.perf_counter() < deadline:
        r = client.get(f"/v1/jobs/{job_id}")
        r.raise_for_status()
        j = r.json()
        if j["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            return j
        time.sleep(0.15)
    raise TimeoutError(job_id)


def _bench(client: httpx.Client, path: str, n_warm: int = 10, headers: dict | None = None) -> dict[str, Any]:
    t0 = time.perf_counter()
    r0 = client.get(path, headers=headers or {})
    cold = (time.perf_counter() - t0) * 1000.0
    r0.raise_for_status()
    samples = []
    for _ in range(n_warm):
        tw = time.perf_counter()
        rw = client.get(path, headers=headers or {})
        samples.append((time.perf_counter() - tw) * 1000.0)
        rw.raise_for_status()
    return {
        "cold_ms": round(cold, 2),
        "warm_mean_ms": round(statistics.mean(samples), 2),
        "warm_median_ms": round(statistics.median(samples), 2),
        "warm_p95_ms": round(sorted(samples)[max(0, int(0.95 * len(samples)) - 1)], 2),
        "samples": n_warm,
        "last_headers": dict(rw.headers),
    }


def main() -> int:
    out: dict[str, Any] = {"host": BASE_URL, "stream_checks": {}, "benchmarks": {}, "storage_usage": {}, "concurrency": {}}
    with tempfile.TemporaryDirectory(prefix="lunaris_04cd_", ignore_cleanup_errors=True) as tmp:
        rt_dir = Path(tmp) / "runtime_data"
        proc1, log1 = _start_uvicorn(rt_dir, Path(tmp) / "uv1.log")
        try:
            with httpx.Client(base_url=BASE_URL, timeout=60.0) as c:
                # 1. Create Apollo 17 research analysis
                acc = c.post(
                    "/v1/analyses",
                    json={
                        "dataset_id": "apollo17",
                        "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                        "inference_profile": "regional_scan",
                        "execution_mode": "research",
                        "reuse_cached_detections": True,
                    },
                ).json()
                aid = acc["analysis_id"]
                assert _wait_job(c, acc["job_id"])["status"] == "COMPLETED"

                # 2. COG Conversions (Orthomosaic continuous, Hazard categorical nearest, DEM continuous average)
                cogs: dict[str, Any] = {}
                for lid in ("orthomosaic", "hazard_classification", "dem_elevation"):
                    t0 = time.perf_counter()
                    rcog = c.post(f"/v1/analyses/{aid}/layers/{lid}/cog")
                    dt = round((time.perf_counter() - t0) * 1000.0, 2)
                    rcog.raise_for_status()
                    val = rcog.json()["validation"]
                    cogs[lid] = {
                        "duration_ms": dt,
                        "size_bytes": val["file_size_bytes"],
                        "overviews": val["overviews"],
                        "overview_resampling": val["overview_resampling"],
                        "exact_numeric_match": val["exact_numeric_match"],
                        "crs_preserved": val["crs_preserved"],
                        "artifact_id": rcog.json()["artifact"]["artifact_id"],
                    }
                out["stream_checks"]["cog_conversions"] = cogs

                # 3. Export bundle + Byte-range artifact streaming check
                exp_acc = c.post(f"/v1/analyses/{aid}/exports", json={"create_zip": True, "include_visualizations": True}).json()
                assert _wait_job(c, exp_acc["job_id"])["status"] == "COMPLETED"
                exp_list = c.get(f"/v1/analyses/{aid}/exports").json()
                zip_id = exp_list["latest_zip"]["artifact_id"]
                t_dl0 = time.perf_counter()
                r_full = c.get(f"/v1/artifacts/{zip_id}/download")
                dl_ms = round((time.perf_counter() - t_dl0) * 1000.0, 2)
                r_full.raise_for_status()
                r_rng = c.get(f"/v1/artifacts/{zip_id}/download", headers={"Range": "bytes=0-1023"})
                assert r_rng.status_code == 206 and len(r_rng.content) == 1024

                # 4. Benchmarks across Layer Registry, Tiles, Vector, Inspection, Terrain, and DB spatial query
                reg_b = _bench(c, f"/v1/analyses/{aid}/layers", 10)
                t_ortho = _bench(c, f"/v1/analyses/{aid}/layers/orthomosaic/tiles/2/0/0", 10)
                t_haz = _bench(c, f"/v1/analyses/{aid}/layers/hazard_classification/tiles/0/0/0", 10)
                prev_b = _bench(c, f"/v1/analyses/{aid}/layers/boulder_density/preview?max_dim=256", 10)
                insp_b = _bench(c, f"/v1/analyses/{aid}/layers/dem_elevation/inspect?row=20&col=20", 10)
                vec_full = _bench(c, f"/v1/analyses/{aid}/boulders/spatial?geometry_mode=full&limit=250", 10)
                vec_simp = _bench(c, f"/v1/analyses/{aid}/boulders/spatial?geometry_mode=simplified&limit=250", 10)
                terr_meta = _bench(c, f"/v1/analyses/{aid}/terrain/metadata", 10)
                terr_grid = _bench(c, f"/v1/analyses/{aid}/terrain/grid?stride=2", 5)

                # Hazard threshold refresh -> tile invalidation benchmark
                t_ref0 = time.perf_counter()
                rr = c.post(
                    f"/v1/analyses/{aid}/hazards/recalculate",
                    json={"config_version": "bench-stream-v2", "diameter_low_upper_m": 1.4},
                )
                refresh_ms = round((time.perf_counter() - t_ref0) * 1000.0, 2)
                rr.raise_for_status()
                t_haz_re = c.get(f"/v1/analyses/{aid}/layers/hazard_classification/tiles/0/0/0")
                assert t_haz_re.headers.get("X-Tile-Cache") == "MISS"

                # 5. Concurrent HTTP request stress (8 parallel requests across layers/tiles/boulders)
                paths = [
                    f"/v1/analyses/{aid}/layers",
                    f"/v1/analyses/{aid}/layers/orthomosaic/tiles/2/0/0",
                    f"/v1/analyses/{aid}/layers/orthomosaic/tiles/2/1/1",
                    f"/v1/analyses/{aid}/layers/hazard_classification/tiles/0/0/0",
                    f"/v1/analyses/{aid}/boulders/spatial?geometry_mode=simplified",
                    f"/v1/analyses/{aid}/layers/dem_elevation/inspect?row=10&col=10",
                    f"/v1/analyses/{aid}/terrain/metadata",
                    f"/v1/artifacts/{zip_id}/download",
                ]
                t_con0 = time.perf_counter()
                with ThreadPoolExecutor(max_workers=8) as pool:
                    statuses = list(pool.map(lambda p: c.get(p).status_code, paths))
                con_ms = round((time.perf_counter() - t_con0) * 1000.0, 2)
                assert all(s == 200 for s in statuses), statuses

                def _strip(b: dict[str, Any]) -> dict[str, Any]:
                    return {k: v for k, v in b.items() if k != "last_headers"}

                out["benchmarks"] = {
                    "layer_registry_19_layers": _strip(reg_b),
                    "tile_orthomosaic_256px": _strip(t_ortho),
                    "tile_hazard_256px": _strip(t_haz),
                    "preview_density_256px": _strip(prev_b),
                    "point_inspection": _strip(insp_b),
                    "boulders_spatial_full_237": _strip(vec_full),
                    "boulders_spatial_simplified_237": _strip(vec_simp),
                    "terrain_metadata": _strip(terr_meta),
                    "terrain_grid_stride2": _strip(terr_grid),
                    "hazard_threshold_refresh_ms": refresh_ms,
                    "export_zip_full_download_ms": dl_ms,
                    "export_zip_size_bytes": len(r_full.content),
                }
                out["concurrency"] = {"parallel_requests": len(paths), "statuses": statuses, "wall_ms": con_ms}
                out["stream_checks"]["apollo17_analysis_id"] = aid
                out["stream_checks"]["total_layers"] = c.get(f"/v1/analyses/{aid}/layers").json()["total_layers"]
                out["process_memory_mib"] = _process_memory_mib(proc1.pid)
        finally:
            _stop_uvicorn(proc1, log1)

        # 6. Storage footprint audit across runtime artifacts
        db_bytes = (rt_dir / "lunaris_core.sqlite3").stat().st_size
        art_files = list((rt_dir / "artifacts").rglob("*")) if (rt_dir / "artifacts").exists() else []
        tile_bytes = sum(f.stat().st_size for f in art_files if f.is_file() and "tiles" in f.parts)
        cog_bytes = sum(f.stat().st_size for f in art_files if f.is_file() and f.name.endswith("_cog.tif"))
        total_store_bytes = sum(f.stat().st_size for f in art_files if f.is_file())
        out["storage_usage"] = {
            "sqlite_db_bytes": db_bytes,
            "total_artifact_store_bytes": total_store_bytes,
            "derived_cog_bytes": cog_bytes,
            "cached_tile_bytes": tile_bytes,
        }

        # 7. Restart recovery verification
        proc2, log2 = _start_uvicorn(rt_dir, Path(tmp) / "uv2.log")
        try:
            with httpx.Client(base_url=BASE_URL, timeout=60.0) as c2:
                # Orthomosaic cached tile hits disk immediately after restart (src_only key!)
                t_after = c2.get(f"/v1/analyses/{aid}/layers/orthomosaic/tiles/2/0/0")
                assert t_after.status_code == 200 and t_after.headers["X-Tile-Cache"] == "HIT"
                out["stream_checks"]["post_restart_orthomosaic_tile_cache"] = t_after.headers["X-Tile-Cache"]
        finally:
            _stop_uvicorn(proc2, log2)

    # Also measure standalone local SQLite Vault spatial query benchmark directly
    from backend.database import SQLiteDatabase, apply_sqlite_migrations
    from backend.repositories import SQLiteBoulderSpatialRepository
    with tempfile.TemporaryDirectory() as td_db:
        db = SQLiteDatabase(Path(td_db) / "bench_vault.sqlite3")
        apply_sqlite_migrations(db)
        sp_repo = SQLiteBoulderSpatialRepository(db)
        recs = [
            {
                "boulder_id": f"B{i:04d}",
                "crs": {"crs_id": "IAU_2015:30100"},
                "pixel_centroid": [float(i), float(i)],
                "projected_centroid_m": [float(i), float(i)],
                "lunar_lon_lat_deg": [30.0 + i * 1e-4, 20.0 + i * 1e-4],
                "polygon_px": [[i - 1, i - 1], [i + 1, i - 1], [i + 1, i + 1], [i - 1, i + 1]],
                "polygon_projected_m": [[i - 1.0, i - 1.0], [i + 1.0, i - 1.0], [i + 1.0, i + 1.0], [i - 1.0, i + 1.0]],
                "polygon_lunar_lon_lat_deg": [[30.0 + i * 1e-4, 20.0 + i * 1e-4], [30.0001 + i * 1e-4, 20.0 + i * 1e-4], [30.0001 + i * 1e-4, 20.0001 + i * 1e-4], [30.0 + i * 1e-4, 20.0001 + i * 1e-4]],
                "area_m2": 4.0,
                "equivalent_diameter_m": 2.256,
                "feret_max_m": 2.828,
                "height_m": None,
                "confidence_raw": 0.9,
            }
            for i in range(237)
        ]
        t_ins0 = time.perf_counter()
        sp_repo.upsert_boulders_for_revision(analysis_id="an_bench", revision_id="rev_0", records=recs)
        ins_ms = round((time.perf_counter() - t_ins0) * 1000.0, 2)
        q_times = []
        for _ in range(10):
            tq0 = time.perf_counter()
            res = sp_repo.query_spatial("an_bench", "rev_0", bbox=(20.0, 20.0, 60.0, 60.0), coord_space="projected_m")
            q_times.append((time.perf_counter() - tq0) * 1000.0)
            assert res["total_matched"] > 0
        out["benchmarks"]["sqlite_vault_upsert_237_boulders_ms"] = ins_ms
        out["benchmarks"]["sqlite_vault_shapely_bbox_mean_ms"] = round(statistics.mean(q_times), 2)
        db.close()

    res_path = REPO_ROOT / "docs" / "stage04" / "stage04cd_benchmark_results.json"
    res_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("STAGE 04CD LIVE BENCHMARK PASSED ->", res_path)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
