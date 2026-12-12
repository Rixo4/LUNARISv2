"""Stage 02A non-training software compatibility & reproducibility verification.

Runs inside the isolated AI training environment (.venv-train).
Performs ONLY non-training checks:
- OS, Python, CPU, RAM, GPU, CUDA capability detection
- Package imports (torch, torchvision, ultralytics, numpy, cv2, PIL, yaml, scipy, shapely, rasterio)
- Synthetic PyTorch tensor execution (CPU and CUDA if available)
- Ultralytics model parser import & segmentation label/YAML parser check (NO weight downloads, NO training)
- Deterministic random seed initialization
"""
from __future__ import annotations

import ctypes
import importlib
import json
import os
import platform
import random
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]


def _get_ram_gb() -> float | None:
    try:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return round(stat.ullTotalPhys / (1024 ** 3), 2)
    except Exception:
        pass
    return None


def _get_nvidia_smi() -> dict[str, Any]:
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=10,
        ).strip()
        if out:
            parts = [p.strip() for p in out.splitlines()[0].split(",")]
            return {
                "present": True,
                "gpu_name": parts[0],
                "vram_mib": int(float(parts[1])),
                "driver_version": parts[2],
            }
    except Exception:
        pass
    return {"present": False, "gpu_name": None, "vram_mib": None, "driver_version": None}


def verify_training_environment(
    output_env_report: Path | None = None,
    output_stage02a_report: Path | None = None,
) -> dict[str, Any]:
    """Run all non-training software compatibility & reproducibility checks."""
    packages = [
        ("torch", "torch"),
        ("torchvision", "torchvision"),
        ("ultralytics", "ultralytics"),
        ("numpy", "numpy"),
        ("cv2", "opencv-python-headless"),
        ("PIL", "pillow"),
        ("yaml", "pyyaml"),
        ("scipy", "scipy"),
        ("shapely", "shapely"),
    ]
    optional_packages = [
        ("rasterio", "rasterio"),
    ]
    versions: dict[str, str | None] = {}
    import_errors: dict[str, str] = {}
    optional_import_errors: dict[str, str] = {}
    for mod_name, pkg_label in packages:
        try:
            mod = importlib.import_module(mod_name)
            versions[pkg_label] = getattr(mod, "__version__", "unknown")
        except Exception as exc:
            versions[pkg_label] = None
            import_errors[pkg_label] = str(exc)
    for mod_name, pkg_label in optional_packages:
        try:
            mod = importlib.import_module(mod_name)
            versions[pkg_label] = getattr(mod, "__version__", "unknown")
        except Exception as exc:
            versions[pkg_label] = None
            optional_import_errors[pkg_label] = str(exc)

    torch_checks: dict[str, Any] = {
        "cpu_tensor_ok": False,
        "cuda_available": False,
        "cuda_version": None,
        "cuda_device_count": 0,
        "cuda_device_name": None,
        "cuda_tensor_ok": False,
        "deterministic_seed_ok": False,
    }
    if versions.get("torch"):
        import torch

        t_cpu = torch.tensor([1.0, 2.0, 3.0], dtype=torch.float32)
        torch_checks["cpu_tensor_ok"] = float(t_cpu.sum().item()) == 6.0
        torch_checks["cuda_available"] = bool(torch.cuda.is_available())
        torch_checks["cuda_version"] = torch.version.cuda
        if torch.cuda.is_available():
            torch_checks["cuda_device_count"] = torch.cuda.device_count()
            torch_checks["cuda_device_name"] = torch.cuda.get_device_name(0)
            t_gpu = t_cpu.to("cuda")
            torch_checks["cuda_tensor_ok"] = float((t_gpu * 2.0).sum().item()) == 12.0

        # Deterministic seed initialization test
        random.seed(42)
        torch.manual_seed(42)
        a = torch.rand(4).tolist()
        random.seed(42)
        torch.manual_seed(42)
        b = torch.rand(4).tolist()
        torch_checks["deterministic_seed_ok"] = a == b

    ultralytics_checks: dict[str, Any] = {
        "parser_import_ok": False,
        "seg_label_parser_ok": False,
        "yaml_parsing_ok": False,
        "weights_downloaded": False,
        "training_executed": False,
    }
    if versions.get("ultralytics") and versions.get("pyyaml"):
        import yaml
        from ultralytics import YOLO  # noqa: F401
        from ultralytics.data.utils import verify_image_label

        ultralytics_checks["parser_import_ok"] = True

        # Synthetic YAML parsing check (no training)
        cfg_path = REPO_ROOT / "ml/configs/dataset_manual.yaml"
        if cfg_path.is_file():
            parsed = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
            ultralytics_checks["yaml_parsing_ok"] = (
                isinstance(parsed, dict)
                and parsed.get("nc") == 1
                and parsed.get("names", {}).get(0) == "boulder"
            )

        # Synthetic segmentation label parser check using Ultralytics verify_image_label
        if versions.get("pillow"):
            from PIL import Image

            with tempfile.TemporaryDirectory() as tmp:
                tp = Path(tmp)
                img_p = tp / "synthetic.png"
                lbl_p = tp / "synthetic.txt"
                Image.new("RGB", (64, 64), (128, 128, 128)).save(img_p)
                lbl_p.write_text("0 0.1 0.1 0.5 0.1 0.5 0.5\n", encoding="utf-8")
                res = verify_image_label(
                    (str(img_p), str(lbl_p), "", False, 1, 0, 0, True)
                )
                # res[3] is segments list in Ultralytics verify_image_label
                ultralytics_checks["seg_label_parser_ok"] = res is not None and len(res[3]) == 1

    gpu_info = _get_nvidia_smi()
    all_imports_ok = len(import_errors) == 0
    reproducible = (
        all_imports_ok
        and torch_checks["cpu_tensor_ok"]
        and torch_checks["deterministic_seed_ok"]
        and ultralytics_checks["parser_import_ok"]
        and ultralytics_checks["seg_label_parser_ok"]
    )

    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "system": {
            "os": platform.platform(),
            "architecture": platform.machine(),
            "python_version": platform.python_version(),
            "cpu_count": os.cpu_count(),
            "ram_gb": _get_ram_gb(),
            "gpu": gpu_info,
        },
        "packages": versions,
        "import_errors": import_errors,
        "optional_import_errors": optional_import_errors,
        "torch_checks": torch_checks,
        "ultralytics_checks": ultralytics_checks,
        "reproducible_non_training_checks_passed": reproducible,
        "gpu_training_capable": bool(torch_checks["cuda_available"] and torch_checks["cuda_tensor_ok"]),
        "note": "Non-training compatibility verification only. No weights downloaded; no model training executed.",
    }

    if output_env_report is not None:
        output_env_report.parent.mkdir(parents=True, exist_ok=True)
        output_env_report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if output_stage02a_report is not None:
        output_stage02a_report.parent.mkdir(parents=True, exist_ok=True)
        output_stage02a_report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = verify_training_environment(
        output_env_report=REPO_ROOT / "ml/environment/environment_report.json",
        output_stage02a_report=REPO_ROOT / "docs/stage02a/environment_verification.json",
    )
    print(json.dumps({
        "python": rep["system"]["python_version"],
        "gpu": rep["system"]["gpu"]["gpu_name"],
        "cuda_available": rep["torch_checks"]["cuda_available"],
        "cuda_tensor_ok": rep["torch_checks"]["cuda_tensor_ok"],
        "reproducible_non_training_checks_passed": rep["reproducible_non_training_checks_passed"],
        "import_errors": rep["import_errors"],
    }, indent=2))
