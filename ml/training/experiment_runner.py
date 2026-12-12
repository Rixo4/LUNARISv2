"""Configurable experiment registry loader, framework argument translator, and runner."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from ml.training.checkpoint_manager import CheckpointManager
from ml.training.colab_preflight import run_preflight
from ml.utils.env import get_repo_root
from ml.utils.provenance import build_run_provenance, write_provenance
from ml.utils.seeding import set_deterministic_seed


def load_experiment_registry(repo_root: Path | None = None) -> dict[str, Any]:
    root = repo_root or get_repo_root()
    path = root / "ml" / "configs" / "experiments" / "experiment_registry.json"
    return json.loads(path.read_text(encoding="utf-8"))


def load_experiment_bundle(experiment_id: str, repo_root: Path | None = None) -> dict[str, Any]:
    """Load experiment YAML + referenced model & augmentation configs."""
    root = repo_root or get_repo_root()
    registry = load_experiment_registry(root)
    entry = registry.get("experiments", {}).get(experiment_id)
    if not entry:
        raise KeyError(f"Experiment '{experiment_id}' not found in registry.")

    exp_cfg = yaml.safe_load((root / entry["config_path"]).read_text(encoding="utf-8"))
    model_cfg = {}
    if exp_cfg.get("model_config"):
        model_cfg = yaml.safe_load((root / exp_cfg["model_config"]).read_text(encoding="utf-8"))
    aug_cfg = {}
    if exp_cfg.get("augmentation_config"):
        aug_cfg = yaml.safe_load((root / exp_cfg["augmentation_config"]).read_text(encoding="utf-8"))

    return {
        "experiment": exp_cfg,
        "model": model_cfg,
        "augmentation": aug_cfg,
    }


def resolve_device(requested_device: str | None = None) -> tuple[str, bool]:
    """Resolve runtime device ('0' / 'cuda:0' vs 'cpu') and CUDA availability."""
    import torch

    cuda_avail = bool(torch.cuda.is_available())
    if requested_device:
        if requested_device != "cpu" and not cuda_avail:
            raise RuntimeError(f"Requested device '{requested_device}' but CUDA is unavailable.")
        return requested_device, cuda_avail
    return ("0" if cuda_avail else "cpu"), cuda_avail


def translate_ultralytics_args(
    bundle: dict[str, Any],
    *,
    data_yaml: Path | str,
    project_dir: Path | str,
    run_name: str,
    device: str | None = None,
    resume: bool = False,
    epochs_override: int | None = None,
    batch_override: int | float | None = None,
    imgsz_override: int | None = None,
) -> dict[str, Any]:
    """Translate LUNARIS experiment/model/augmentation YAML into valid Ultralytics kwargs.

    Handles framework-specific constraints verified against Ultralytics 8.4.x:
    - ``batch: auto`` is not a valid Ultralytics string arg; translates to ``-1`` (AutoBatch)
      on CUDA GPUs or ``2`` on CPU.
    - ``amp: true`` is automatically disabled on CPU to avoid unsupported fp16 warnings/errors.
    - Augmentation keys are filtered to valid Ultralytics hyperparameters.
    """
    exp = bundle["experiment"]
    train_cfg = dict(exp.get("training", {}))
    aug_cfg = dict(bundle.get("augmentation", {}))

    resolved_dev, cuda_avail = resolve_device(device)

    raw_batch = batch_override if batch_override is not None else train_cfg.get("batch", 16)
    if isinstance(raw_batch, str) and raw_batch.lower() == "auto":
        batch_val: int | float = -1 if cuda_avail else 2
    else:
        batch_val = raw_batch

    amp_val = bool(train_cfg.get("amp", True)) and cuda_avail
    imgsz_val = int(imgsz_override or train_cfg.get("imgsz", 640))
    epochs_val = int(epochs_override or train_cfg.get("epochs", 100))

    args: dict[str, Any] = {
        "data": str(Path(data_yaml).as_posix()),
        "imgsz": imgsz_val,
        "epochs": epochs_val,
        "patience": int(train_cfg.get("patience", 20)),
        "batch": batch_val,
        "optimizer": train_cfg.get("optimizer", "auto"),
        "seed": int(train_cfg.get("seed", 42)),
        "max_det": int(train_cfg.get("max_det", 1000)),
        "mask_ratio": int(train_cfg.get("mask_ratio", 2)),
        "amp": amp_val,
        "pretrained": bool(train_cfg.get("pretrained", True)),
        "single_cls": bool(train_cfg.get("single_cls", True)),
        "overlap_mask": bool(train_cfg.get("overlap_mask", False)),
        "device": resolved_dev,
        "project": str(Path(project_dir).as_posix()),
        "name": run_name,
        "exist_ok": True,
        "deterministic": True,
        "plots": True,
        "save": True,
        "resume": bool(resume),
    }
    if "workers" in train_cfg:
        args["workers"] = int(train_cfg["workers"])
    for opt_key, cast_fn in (("lr0", float), ("lrf", float), ("cos_lr", bool), ("warmup_epochs", float)):
        if opt_key in train_cfg and train_cfg[opt_key] is not None:
            args[opt_key] = cast_fn(train_cfg[opt_key])

    valid_aug_keys = (
        "degrees",
        "translate",
        "scale",
        "shear",
        "perspective",
        "flipud",
        "fliplr",
        "hsv_h",
        "hsv_s",
        "hsv_v",
        "mosaic",
        "mixup",
        "copy_paste",
        "close_mosaic",
        "erasing",
    )
    for k in valid_aug_keys:
        if k in aug_cfg:
            args[k] = aug_cfg[k]

    return args


def apply_head_max_det(model: Any, max_det: int = 1000) -> dict[str, Any]:
    """Ensure YOLO Detect/Segment/Segment26 head limits match requested ``max_det``.

    In YOLO26 (end2end=True), ``Detect.postprocess`` slices raw anchors to
    ``self.max_det`` before predictor/validator NMS runs. Setting ``args.max_det``
    alone is insufficient if a model head was initialized with a lower cap.
    """
    updated = []
    inner_model = getattr(model, "model", model)
    modules = inner_model.modules() if hasattr(inner_model, "modules") else []
    for idx, mod in enumerate(modules):
        if hasattr(mod, "max_det"):
            prev = getattr(mod, "max_det")
            setattr(mod, "max_det", int(max_det))
            updated.append(
                {
                    "module_idx": idx,
                    "class": mod.__class__.__name__,
                    "end2end": bool(getattr(mod, "end2end", False)),
                    "prev_max_det": prev,
                    "new_max_det": int(max_det),
                }
            )
    return {"requested_max_det": int(max_det), "heads_updated": updated}


def resolve_portable_data_yaml(data_yaml: Path, out_dir: Path) -> Path:
    """Create a runtime-resolved data.yaml pointing ``path`` to ``data_yaml.parent``.

    Leaves original dataset manifests and exported ``data.yaml`` untouched while
    guaranteeing portable execution across Windows and Linux/Google Colab.
    """
    raw = yaml.safe_load(data_yaml.read_text(encoding="utf-8")) or {}
    ds_root = data_yaml.resolve().parent
    raw["path"] = ds_root.as_posix()
    out_dir.mkdir(parents=True, exist_ok=True)
    resolved = out_dir / "resolved_data.yaml"
    resolved.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return resolved


def _train_with_oom_backoff(model: Any, train_args: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    """Run Ultralytics training with transparent lower-batch retry on CUDA OOM."""
    args = dict(train_args)
    while True:
        try:
            res = model.train(**args)
            return res, args
        except RuntimeError as exc:
            msg = str(exc).lower()
            if "out of memory" not in msg:
                raise
            cur_batch = args.get("batch", 16)
            next_batch = 8 if (not isinstance(cur_batch, int) or cur_batch <= 0) else cur_batch // 2
            if next_batch < 2:
                raise
            try:
                import torch

                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass
            args["batch"] = next_batch


def run_experiment(
    experiment_id: str,
    *,
    repo_root: Path | None = None,
    data_yaml_override: Path | None = None,
    device: str | None = None,
    resume: bool = False,
    epochs_override: int | None = None,
    batch_override: int | float | None = None,
    imgsz_override: int | None = None,
    allow_cpu_training: bool = False,
    weights_dir: Path | None = None,
) -> dict[str, Any]:
    """Execute a registered experiment with strict G0 preflight, seeding, and provenance."""
    root = repo_root or get_repo_root()
    bundle = load_experiment_bundle(experiment_id, root)
    exp = bundle["experiment"]
    framework = exp.get("framework", "ultralytics")
    if framework != "ultralytics":
        raise NotImplementedError(
            f"Experiment {experiment_id} requires optional framework '{framework}' which is not enabled in the core Ultralytics runner."
        )

    requires_g0 = bool(exp.get("requires_g0", True))

    preflight = run_preflight(
        experiment_id,
        repo_root=root,
        allow_cpu_smoke=(not requires_g0),
        allow_cpu_training=allow_cpu_training,
    )
    if not preflight["can_launch_training"]:
        raise PermissionError(
            f"Experiment {experiment_id} blocked by preflight ({preflight['status']}): "
            + "; ".join(preflight["blockers"])
        )

    seed = int(exp.get("training", {}).get("seed", 42))
    set_deterministic_seed(seed)

    runs_root = root / "ml" / "runs"
    run_name = f"{experiment_id}_{exp['name']}"
    run_dir = runs_root / run_name
    ckpt_mgr = CheckpointManager(run_dir)

    from ultralytics import YOLO

    def _resolve_model_ref(ref: str) -> str:
        p = Path(ref)
        if not p.is_absolute() and (root / p).is_file():
            return str((root / p).as_posix())
        if weights_dir and (weights_dir / ref).is_file():
            return str((weights_dir / ref).as_posix())
        return ref

    def _load_yolo_model(resume_path: Path | None) -> Any:
        if resume_path:
            return YOLO(str(resume_path.as_posix()))
        m_ref = _resolve_model_ref(exp["training"]["model"])
        m = YOLO(m_ref)
        pre_w = exp["training"].get("pretrained_weights")
        if pre_w and m_ref.endswith((".yaml", ".yml")):
            m = m.load(_resolve_model_ref(pre_w))
        return m

    curriculum_stages = exp.get("curriculum_stages")
    if curriculum_stages and not data_yaml_override:
        stage_outputs = []
        current_weights = _resolve_model_ref(exp["training"]["model"])
        for stage in curriculum_stages:
            s_name = stage["stage_name"]
            s_data = root / stage["data_yaml"]
            if not s_data.is_file():
                raise FileNotFoundError(f"Curriculum stage dataset YAML missing: {s_data}")
            s_run_name = f"{run_name}_{s_name}"
            s_run_dir = runs_root / s_run_name
            s_ckpt = CheckpointManager(s_run_dir)
            s_resume = s_ckpt.find_resume_checkpoint() if resume else None
            model = YOLO(str(s_resume.as_posix()) if s_resume else current_weights)
            s_resolved_data = resolve_portable_data_yaml(s_data, s_run_dir)
            s_args = translate_ultralytics_args(
                bundle,
                data_yaml=s_resolved_data,
                project_dir=runs_root,
                run_name=s_run_name,
                device=device,
                resume=bool(s_resume),
                epochs_override=epochs_override or stage.get("epochs"),
                batch_override=batch_override,
                imgsz_override=imgsz_override,
            )
            for st_key, cast_fn in (("patience", int), ("lr0", float), ("lrf", float), ("cos_lr", bool), ("warmup_epochs", float)):
                if st_key in stage and stage[st_key] is not None:
                    s_args[st_key] = cast_fn(stage[st_key])
            head_report = apply_head_max_det(model, int(s_args["max_det"]))
            s_res, s_args = _train_with_oom_backoff(model, s_args)
            s_metrics = getattr(s_res, "results_dict", {}) if s_res is not None else {}
            s_ckpt.record_checkpoint_state(experiment_id, status="completed", extra={"stage": s_name, "head_max_det": head_report})
            best_or_last = s_ckpt.find_best_or_last()
            if best_or_last:
                current_weights = str(best_or_last.as_posix())
            stage_outputs.append({"stage": s_name, "run_dir": str(s_run_dir.as_posix()), "weights": current_weights, "metrics": {k: float(v) if isinstance(v, (int, float)) else v for k, v in s_metrics.items()}})

        prov = build_run_provenance(
            experiment_id=experiment_id,
            config={"bundle": bundle, "curriculum_stages": stage_outputs},
            dataset_files=[root / s["data_yaml"] for s in curriculum_stages],
            weights_path=Path(current_weights) if Path(current_weights).is_file() else None,
            metrics=stage_outputs[-1]["metrics"] if stage_outputs else {},
            repo_root=root,
        )
        prov_path = write_provenance(run_dir / "provenance.json", prov)
        return {
            "experiment_id": experiment_id,
            "run_dir": str(run_dir.as_posix()),
            "curriculum_stages": stage_outputs,
            "provenance_path": str(prov_path.as_posix()),
            "metrics": prov["metrics"],
        }

    data_yaml = data_yaml_override or (root / exp["data_yaml"] if exp.get("data_yaml") else None)
    if data_yaml is None or not Path(data_yaml).is_file():
        raise FileNotFoundError(f"Dataset YAML not found for {experiment_id}: {data_yaml}")

    # Enforce strict test-set isolation during model training & selection
    requested_split = str(exp.get("training", {}).get("split", "val"))
    if requested_split == "test":
        raise ValueError("Scientific policy violation: 'test' split cannot be used during training or model selection.")

    resume_ckpt = ckpt_mgr.find_resume_checkpoint() if resume else None
    model = _load_yolo_model(resume_ckpt)
    resolved_data_yaml = resolve_portable_data_yaml(Path(data_yaml), run_dir)

    train_args = translate_ultralytics_args(
        bundle,
        data_yaml=resolved_data_yaml,
        project_dir=runs_root,
        run_name=run_name,
        device=device,
        resume=bool(resume_ckpt),
        epochs_override=epochs_override,
        batch_override=batch_override,
        imgsz_override=imgsz_override,
    )
    head_report = apply_head_max_det(model, int(train_args["max_det"]))

    # Persist resolved training config & dataset fingerprints prior to launch
    from ml.utils.provenance import file_sha256
    from ml.utils.env import collect_hardware_report

    ds_manifest_path = Path(data_yaml).resolve().parent / "manifest.csv"
    eval_fp_file = root / "docs" / "stage02a" / "evaluation_fingerprint.json"
    eval_fp_sha = None
    if eval_fp_file.is_file():
        eval_fp_sha = json.loads(eval_fp_file.read_text(encoding="utf-8")).get("fingerprint_sha256")
    fingerprint_record = {
        "experiment_id": experiment_id,
        "data_yaml": str(Path(data_yaml).as_posix()),
        "dataset_manifest_sha256": file_sha256(ds_manifest_path) if ds_manifest_path.is_file() else None,
        "shared_evaluation_fingerprint": eval_fp_sha,
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "resolved_config.yaml").write_text(
        yaml.safe_dump({"bundle": bundle, "train_args": train_args, "hardware": collect_hardware_report(root)}, sort_keys=False),
        encoding="utf-8",
    )
    (run_dir / "dataset_fingerprint.json").write_text(json.dumps(fingerprint_record, indent=2), encoding="utf-8")

    results, final_train_args = _train_with_oom_backoff(model, train_args)
    metrics_dict = getattr(results, "results_dict", {}) if results is not None else {}

    # Run validation strictly on split='val' (never touch 'test' during experiment runs)
    val_summary: dict[str, Any] = {
        "split": "val",
        "test_split_used_for_selection": False,
        "metrics": {k: float(v) if isinstance(v, (int, float)) else v for k, v in metrics_dict.items()},
    }
    best_or_last = ckpt_mgr.find_best_or_last()
    if best_or_last and best_or_last.is_file():
        val_model = YOLO(str(best_or_last.as_posix()), task="segment")
        apply_head_max_det(val_model, int(final_train_args["max_det"]))
        try:
            val_res = val_model.val(
                data=str(resolved_data_yaml.as_posix()),
                split="val",
                imgsz=int(final_train_args["imgsz"]),
                max_det=int(final_train_args["max_det"]),
                device=final_train_args["device"],
            )
            val_summary["frozen_val_results_dict"] = {
                k: float(v) if isinstance(v, (int, float)) else v
                for k, v in (getattr(val_res, "results_dict", {}) or {}).items()
            }
        except Exception as exc:
            val_summary["frozen_val_error"] = str(exc)
    (run_dir / "validation_results.json").write_text(json.dumps(val_summary, indent=2), encoding="utf-8")

    state = ckpt_mgr.record_checkpoint_state(
        experiment_id,
        status="completed",
        extra={"head_max_det": head_report, "train_args": final_train_args, "dataset_fingerprint": fingerprint_record},
    )
    prov = build_run_provenance(
        experiment_id=experiment_id,
        config={"bundle": bundle, "train_args": final_train_args, "head_max_det": head_report, "dataset_fingerprint": fingerprint_record},
        dataset_files=[p for p in (Path(data_yaml), ds_manifest_path, eval_fp_file) if p.is_file()],
        weights_path=best_or_last,
        metrics=val_summary.get("frozen_val_results_dict") or val_summary["metrics"],
        repo_root=root,
    )
    prov_path = write_provenance(run_dir / "provenance.json", prov)
    return {
        "experiment_id": experiment_id,
        "run_dir": str(run_dir.as_posix()),
        "resolved_config_path": str((run_dir / "resolved_config.yaml").as_posix()),
        "dataset_fingerprint": fingerprint_record,
        "validation_results_path": str((run_dir / "validation_results.json").as_posix()),
        "checkpoint_state": state,
        "provenance_path": str(prov_path.as_posix()),
        "metrics": prov["metrics"],
    }
