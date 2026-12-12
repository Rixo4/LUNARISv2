"""Hardware, GPU, Python, and ML dependency environment detection."""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def get_repo_root(start: Path | None = None) -> Path:
    """Resolve repository root portably (works on Windows, Linux, and Colab)."""
    candidate = (start or Path(__file__).resolve()).resolve()
    if candidate.is_file():
        candidate = candidate.parent
    for parent in (candidate, *candidate.parents):
        if (parent / "docs" / "TECHNICAL_LOCK.md").is_file() or (parent / ".git").exists():
            return parent
    return Path.cwd().resolve()


def _detect_nvidia_smi() -> dict[str, Any]:
    """Query nvidia-smi if present; never raises on CPU-only machines."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {"available": False, "reason": "nvidia-smi executable not found in PATH", "gpus": [], "driver_version": None}
    try:
        res = subprocess.run(
            [
                exe,
                "--query-gpu=name,memory.total,memory.free,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode != 0:
            return {
                "available": False,
                "reason": res.stderr.strip() or f"nvidia-smi exited with {res.returncode}",
                "gpus": [],
                "driver_version": None,
            }
        gpus = []
        driver = None
        for line in res.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 4:
                driver = parts[3]
                gpus.append(
                    {
                        "name": parts[0],
                        "vram_total_mb": float(parts[1]),
                        "vram_free_mb": float(parts[2]),
                        "driver_version": parts[3],
                    }
                )
        return {"available": bool(gpus), "gpus": gpus, "driver_version": driver}
    except Exception as exc:
        return {"available": False, "reason": str(exc), "gpus": [], "driver_version": None}


def _detect_windows_display_adapters() -> list[dict[str, Any]]:
    """Detect display adapters on Windows via CIM/WMI without failing elsewhere."""
    if platform.system() != "Windows":
        return []
    try:
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion,Status | ConvertTo-Json -Compress",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0 and res.stdout.strip():
            data = json.loads(res.stdout.strip())
            return data if isinstance(data, list) else [data]
    except Exception:
        pass
    return []


def _detect_cpu_info() -> dict[str, Any]:
    info: dict[str, Any] = {
        "architecture": platform.machine(),
        "processor": platform.processor(),
        "logical_cores": os.cpu_count(),
        "physical_cores": None,
        "name": platform.processor(),
    }
    try:
        import psutil

        info["physical_cores"] = psutil.cpu_count(logical=False)
        info["logical_cores"] = psutil.cpu_count(logical=True)
        freq = psutil.cpu_freq()
        if freq:
            info["max_freq_mhz"] = round(freq.max, 2)
    except ImportError:
        pass

    if platform.system() == "Windows":
        try:
            res = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed | ConvertTo-Json -Compress",
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if res.returncode == 0 and res.stdout.strip():
                d = json.loads(res.stdout.strip())
                if isinstance(d, list):
                    d = d[0]
                info["name"] = d.get("Name", info["name"])
                info["physical_cores"] = d.get("NumberOfCores", info["physical_cores"])
                info["logical_cores"] = d.get("NumberOfLogicalProcessors", info["logical_cores"])
                info["max_freq_mhz"] = d.get("MaxClockSpeed", info.get("max_freq_mhz"))
        except Exception:
            pass
    return info


def _detect_ram_gb() -> float | None:
    try:
        import psutil

        return round(psutil.virtual_memory().total / (1024**3), 2)
    except ImportError:
        return None


def _detect_torch_cuda() -> dict[str, Any]:
    try:
        import torch

        cuda_avail = bool(torch.cuda.is_available())
        devices = []
        if cuda_avail:
            for i in range(torch.cuda.device_count()):
                props = torch.cuda.get_device_properties(i)
                devices.append(
                    {
                        "index": i,
                        "name": props.name,
                        "vram_gb": round(props.total_memory / (1024**3), 2),
                        "major": props.major,
                        "minor": props.minor,
                    }
                )
        return {
            "torch_installed": True,
            "torch_version": torch.__version__,
            "cuda_available": cuda_avail,
            "cuda_version": torch.version.cuda,
            "cudnn_version": torch.backends.cudnn.version() if torch.backends.cudnn.is_available() else None,
            "device_count": torch.cuda.device_count() if cuda_avail else 0,
            "devices": devices,
            "recommended_device": "cuda:0" if cuda_avail else "cpu",
        }
    except ImportError:
        return {
            "torch_installed": False,
            "torch_version": None,
            "cuda_available": False,
            "cuda_version": None,
            "cudnn_version": None,
            "device_count": 0,
            "devices": [],
            "recommended_device": "cpu",
        }


def _detect_available_pythons(repo_root: Path) -> dict[str, Any]:
    found: dict[str, Any] = {
        "current_executable": sys.executable,
        "current_version": platform.python_version(),
        "venvs": {},
    }
    for venv_name in (".venv", ".venv-geo", ".venv-ml"):
        win_py = repo_root / venv_name / "Scripts" / "python.exe"
        nix_py = repo_root / venv_name / "bin" / "python"
        py_exe = win_py if win_py.is_file() else (nix_py if nix_py.is_file() else None)
        if py_exe:
            try:
                res = subprocess.run([str(py_exe), "--version"], capture_output=True, text=True, timeout=5)
                ver = (res.stdout or res.stderr).strip()
            except Exception:
                ver = "unknown"
            found["venvs"][venv_name] = {"executable": str(py_exe.as_posix()), "version": ver}
    return found


def detect_installed_ml_packages() -> dict[str, str | None]:
    """Collect exact versions of required Stage 02 ML packages in the active Python."""
    packages = {
        "torch": "torch",
        "torchvision": "torchvision",
        "ultralytics": "ultralytics",
        "sahi": "sahi",
        "cv2": "opencv-python",
        "numpy": "numpy",
        "scipy": "scipy",
        "shapely": "shapely",
        "PIL": "pillow",
        "pandas": "pandas",
        "yaml": "pyyaml",
        "matplotlib": "matplotlib",
        "sklearn": "scikit-learn",
        "skimage": "scikit-image",
        "tensorboard": "tensorboard",
        "pytest": "pytest",
        "psutil": "psutil",
    }
    versions: dict[str, str | None] = {}
    import importlib
    import importlib.metadata as md

    for mod_name, dist_name in packages.items():
        try:
            ver = md.version(dist_name)
        except md.PackageNotFoundError:
            try:
                mod = importlib.import_module(mod_name)
                ver = getattr(mod, "__version__", "installed")
            except ImportError:
                ver = None
        versions[dist_name] = ver
    return versions


def collect_hardware_report(repo_root: Path | None = None) -> dict[str, Any]:
    """Build a complete hardware & runtime report for Stage 02A."""
    root = repo_root or get_repo_root()
    usage = shutil.disk_usage(root)
    nvidia = _detect_nvidia_smi()
    torch_cuda = _detect_torch_cuda()
    ram_gb = _detect_ram_gb()
    has_gpu = bool(torch_cuda["cuda_available"] and nvidia["available"])
    vram_gb = None
    gpu_model = None
    if torch_cuda["devices"]:
        gpu_model = torch_cuda["devices"][0]["name"]
        vram_gb = torch_cuda["devices"][0]["vram_gb"]
    elif nvidia["gpus"]:
        gpu_model = nvidia["gpus"][0]["name"]
        vram_gb = round(nvidia["gpus"][0]["vram_total_mb"] / 1024.0, 2)

    adapters = _detect_windows_display_adapters()
    if gpu_model is None and adapters:
        gpu_model = adapters[0].get("Name")

    if has_gpu and (vram_gb or 0) >= 8.0:
        recommendation = "local_gpu_training"
        rec_reason = f"Local CUDA GPU detected ({gpu_model}, {vram_gb} GB VRAM) sufficient for YOLO26s-seg."
    elif has_gpu:
        recommendation = "google_colab_or_small_batch_local"
        rec_reason = f"CUDA GPU detected ({gpu_model}, {vram_gb} GB VRAM); use small batch or Colab for imgsz=1024."
    else:
        recommendation = "google_colab"
        rec_reason = (
            "No NVIDIA CUDA GPU detected locally (CPU-only workstation). "
            "Use Google Colab GPU (T4/L4/A100) for E01-E07 training; restrict local CPU to "
            "preflight, unit tests, and E00 synthetic smoke test."
        )

    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "os": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "platform": platform.platform(),
        },
        "cpu": _detect_cpu_info(),
        "ram_gb": ram_gb,
        "disk": {
            "path": str(root.as_posix()),
            "total_gb": round(usage.total / (1024**3), 2),
            "used_gb": round(usage.used / (1024**3), 2),
            "free_gb": round(usage.free / (1024**3), 2),
        },
        "gpu": {
            "cuda_gpu_available": has_gpu,
            "gpu_model": gpu_model,
            "vram_gb": vram_gb,
            "nvidia_driver": nvidia.get("driver_version"),
            "nvidia_smi": nvidia,
            "display_adapters": adapters,
        },
        "python": _detect_available_pythons(root),
        "pytorch_cuda": torch_cuda,
        "ml_packages": detect_installed_ml_packages(),
        "training_recommendation": {
            "target": recommendation,
            "reason": rec_reason,
            "allow_full_cpu_training": False,
        },
    }
