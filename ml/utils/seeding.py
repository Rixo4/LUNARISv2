"""Deterministic random seeding utilities for reproducible ML experiments."""
from __future__ import annotations

import os
import random


def set_deterministic_seed(seed: int = 42, deterministic_torch: bool = True) -> dict[str, int | bool]:
    """Seed Python, NumPy, and PyTorch (if installed) deterministically."""
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    torch_seeded = False
    cuda_seeded = False

    try:
        import numpy as np

        np.random.seed(seed)
    except ImportError:
        pass

    try:
        import torch

        torch.manual_seed(seed)
        torch_seeded = True
        if torch.cuda.is_available():
            torch.cuda.manual_seed(seed)
            torch.cuda.manual_seed_all(seed)
            cuda_seeded = True
        if deterministic_torch:
            try:
                torch.use_deterministic_algorithms(True, warn_only=True)
            except Exception:
                pass
            if hasattr(torch.backends, "cudnn"):
                torch.backends.cudnn.deterministic = True
                torch.backends.cudnn.benchmark = False
    except ImportError:
        pass

    return {
        "seed": seed,
        "torch_seeded": torch_seeded,
        "cuda_seeded": cuda_seeded,
        "deterministic_torch": deterministic_torch,
    }
