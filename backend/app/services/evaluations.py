from __future__ import annotations

import json
import threading
import time
import uuid
from typing import Any

import numpy as np

from ..codec.render import hex_rgb
from ..schemas import EvaluationConfig, Profile
from .models import (
    ModelManager,
    NeuralColorModel,
    crop_context_features,
    generate_barcode_context_dataset,
)

CLASS_NAMES = ["Ink Black", "Paper White", "Signal Red", "Lime Green", "Royal Blue", "Solar Yellow", "Aqua Cyan", "Hot Magenta"]


def _condition_matrix(config: EvaluationConfig) -> list[dict[str, Any]]:
    conditions: list[dict[str, Any]] = [
        {"id": "baseline", "label": "Reference", "family": "baseline", "severity": 0.0},
    ]

    def add(identifier: str, label: str, family: str, severity: float, **parameters: float) -> None:
        conditions.append({"id": identifier, "label": label, "family": family, "severity": severity, **parameters})

    for fraction in (0.25, 0.5, 0.75, 1.0):
        add(f"noise-{int(fraction * 100)}", f"Noise σ{config.max_noise * fraction:.0f}", "sensor noise", fraction,
            noise=config.max_noise * fraction)
    for value, severity, label in ((0.55, 1.0, "Underexposed 55%"), (0.75, 0.55, "Underexposed 75%"),
                                   (1.25, 0.5, "Overexposed 125%"), (1.50, 1.0, "Overexposed 150%")):
        add(f"brightness-{str(value).replace('.', '-')}", label, "exposure", severity, brightness=value)
    for sign, name in ((-1, "cool"), (1, "warm")):
        for fraction in (0.5, 1.0):
            value = sign * config.max_color_cast * fraction
            add(f"cast-{name}-{int(fraction * 100)}", f"{name.title()} cast {abs(value):.2f}", "white balance", fraction,
                temperature=value)
    for value, severity in ((0.65, 1.0), (0.82, 0.5), (1.25, 0.5), (1.55, 1.0)):
        add(f"gamma-{str(value).replace('.', '-')}", f"Gamma {value:.2f}", "gamma", severity, gamma=value)
    for fraction in (0.25, 0.5, 0.75, 1.0):
        value = config.max_contamination * fraction
        add(f"bleed-{int(fraction * 100)}", f"Cell bleed {value * 100:.0f}%", "blur / cell bleed", fraction,
            contamination=value)
    for fraction in (0.25, 0.5, 0.75, 1.0):
        value = config.max_calibration_error * fraction
        add(f"calibration-{int(fraction * 100)}", f"Calibration residual σ{value:.0f}", "calibration", fraction,
            calibration_error=value)
    for step, severity in ((8, 0.25), (16, 0.5), (32, 0.75), (64, 1.0)):
        add(f"quantization-{step}", f"RGB quantization {step}", "compression", severity, quantization=float(step))
    add("combined-mild", "Combined mild", "compound", 0.35,
        noise=config.max_noise * 0.25, brightness=0.85, temperature=config.max_color_cast * 0.25,
        gamma=1.12, contamination=config.max_contamination * 0.2,
        calibration_error=config.max_calibration_error * 0.2, quantization=8.0)
    add("combined-medium", "Combined medium", "compound", 0.68,
        noise=config.max_noise * 0.55, brightness=0.72, temperature=-config.max_color_cast * 0.55,
        gamma=1.30, contamination=config.max_contamination * 0.55,
        calibration_error=config.max_calibration_error * 0.55, quantization=16.0)
    add("combined-severe", "Combined severe", "compound", 1.0,
        noise=config.max_noise, brightness=0.58, temperature=config.max_color_cast,
        gamma=1.50, contamination=config.max_contamination,
        calibration_error=config.max_calibration_error, quantization=32.0)
    return conditions


def _make_condition_data(
    profile: Profile,
    condition: dict[str, Any],
    samples_per_class: int,
    radius: int,
    seed: int,
) -> tuple[np.ndarray, np.ndarray]:
    def camera_factory(_rng: np.random.Generator, resolution: int) -> dict[str, float]:
        # Cell contamination is represented by a true screen-space Gaussian PSF
        # applied before cell sampling; it is not an independent RGB mixture.
        contamination = float(condition.get("contamination", 0.0))
        return {
            "psf_sigma": contamination * resolution * 1.7,
            "gamma": float(condition.get("gamma", 1.0)),
            "brightness": float(condition.get("brightness", 1.0)),
            "temperature": float(condition.get("temperature", 0.0)),
            "gradient_x": float(condition.get("gradient_x", 0.0)),
            "gradient_y": float(condition.get("gradient_y", 0.0)),
            "noise": float(condition.get("noise", 0.0)),
            "calibration_error": float(condition.get("calibration_error", 0.0)),
            "quantization": float(condition.get("quantization", 0.0)),
        }

    return generate_barcode_context_dataset(
        profile=profile, samples_per_class=samples_per_class, radius=radius,
        seed=seed, camera_factory=camera_factory,
    )

def _probability_metrics(labels: np.ndarray, probabilities: np.ndarray, elapsed: float) -> dict[str, Any]:
    predictions = probabilities.argmax(axis=1)
    confidence = probabilities[np.arange(len(labels)), predictions]
    order = np.argsort(probabilities, axis=1)
    top2 = (order[:, -2:] == labels[:, None]).any(axis=1)
    confusion = np.zeros((8, 8), dtype=np.int64)
    np.add.at(confusion, (labels, predictions), 1)
    per_class: list[dict[str, Any]] = []
    precisions: list[float] = []
    recalls: list[float] = []
    f1s: list[float] = []
    for class_id in range(8):
        true_positive = int(confusion[class_id, class_id])
        support = int(confusion[class_id].sum())
        predicted = int(confusion[:, class_id].sum())
        precision = true_positive / predicted if predicted else 0.0
        recall = true_positive / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        false_positive = predicted - true_positive
        false_negative = support - true_positive
        per_class.append({
            "class_id": class_id,
            "name": CLASS_NAMES[class_id],
            "support": support,
            "correct": true_positive,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "false_positives": false_positive,
            "false_negatives": false_negative,
            "mean_confidence": float(confidence[labels == class_id].mean()) if support else 0.0,
        })
        precisions.append(precision)
        recalls.append(recall)
        f1s.append(f1)

    ece = 0.0
    calibration_bins: list[dict[str, Any]] = []
    correct = predictions == labels
    for lower in np.linspace(0, 0.9, 10):
        upper = lower + 0.1
        selected = (confidence >= lower) & (confidence < upper if upper < 1 else confidence <= upper)
        size = int(selected.sum())
        accuracy = float(correct[selected].mean()) if size else 0.0
        mean_confidence = float(confidence[selected].mean()) if size else 0.0
        ece += size / len(labels) * abs(accuracy - mean_confidence)
        calibration_bins.append({
            "lower": float(lower), "upper": float(upper), "count": size,
            "accuracy": accuracy, "confidence": mean_confidence,
        })
    one_hot = np.eye(8, dtype=np.float32)[labels]
    log_loss = float(-np.log(np.maximum(probabilities[np.arange(len(labels)), labels], 1e-9)).mean())
    brier = float(np.mean(np.sum((probabilities - one_hot) ** 2, axis=1)))
    sorted_probabilities = np.sort(probabilities, axis=1)
    latency_ms = elapsed * 1000.0
    return {
        "accuracy": float(correct.mean()),
        "balanced_accuracy": float(np.mean(recalls)),
        "macro_precision": float(np.mean(precisions)),
        "macro_recall": float(np.mean(recalls)),
        "macro_f1": float(np.mean(f1s)),
        "top2_accuracy": float(top2.mean()),
        "mean_confidence": float(confidence.mean()),
        "mean_margin": float((sorted_probabilities[:, -1] - sorted_probabilities[:, -2]).mean()),
        "ece": float(ece),
        "log_loss": log_loss,
        "brier_score": brier,
        "latency_ms": latency_ms,
        "microseconds_per_sample": elapsed * 1_000_000.0 / max(1, len(labels)),
        "samples_per_second": len(labels) / max(elapsed, 1e-9),
        "confusion": confusion.tolist(),
        "per_class": per_class,
        "calibration_bins": calibration_bins,
        "samples": int(len(labels)),
    }


def _deterministic_probabilities(corrected: np.ndarray, palette: np.ndarray) -> np.ndarray:
    distances = np.linalg.norm(corrected[:, None, :] - palette[None, :, :], axis=2)
    logits = -distances / 24.0
    logits -= logits.max(axis=1, keepdims=True)
    probabilities = np.exp(logits)
    return probabilities / np.maximum(probabilities.sum(axis=1, keepdims=True), 1e-9)


class EvaluationManager:
    def __init__(self, models: ModelManager):
        self.models = models
        self.jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    def start(self, config: EvaluationConfig) -> dict[str, Any]:
        selected: list[tuple[str, str, NeuralColorModel | None, dict[str, Any]]] = []
        if config.include_deterministic:
            selected.append(("deterministic", "Deterministic affine + nearest RGB", None, {
                "architecture": "deterministic", "parameters": 0, "depth": 0, "width": 0,
            }))
        for model_id in config.model_ids:
            model = self.models.get(model_id, config.profile.palette)
            assert model is not None
            selected.append((model_id, model.stats.get("name", model_id), model, model.stats))
        job_id = str(uuid.uuid4())
        job = {
            "id": job_id, "state": "queued", "progress": 0.0,
            "current_classifier": None, "current_condition": None,
            "completed_steps": 0, "total_steps": 0, "error": None,
            "result": None, "created_at": time.time(),
        }
        with self._lock:
            self.jobs[job_id] = job
        threading.Thread(target=self._run, args=(job_id, config, selected), daemon=True).start()
        return dict(job)

    def _run(
        self,
        job_id: str,
        config: EvaluationConfig,
        selected: list[tuple[str, str, NeuralColorModel | None, dict[str, Any]]],
    ) -> None:
        try:
            conditions = _condition_matrix(config)
            palette = np.array([hex_rgb(color) for color in config.profile.palette], dtype=np.float32)
            max_radius = max(
                (int(model.config.get("spatial_radius", 0)) for _, _, model, _ in selected if model is not None),
                default=0,
            )
            total_steps = len(selected) * len(conditions)
            state: dict[str, dict[str, Any]] = {
                classifier_id: {"conditions": {}, "labels": [], "probabilities": [], "elapsed": 0.0}
                for classifier_id, _, _, _ in selected
            }
            with self._lock:
                self.jobs[job_id].update({"state": "running", "total_steps": total_steps})

            # Generate each complete distorted barcode set once at the largest
            # requested radius. Smaller models receive exact center crops, so
            # every classifier is evaluated on identical physical captures.
            for condition_index, condition in enumerate(conditions):
                max_features, labels = _make_condition_data(
                    config.profile, condition, config.samples_per_class, max_radius,
                    config.seed + condition_index * 1009,
                )
                center_features = crop_context_features(max_features, max_radius, 0)
                corrected_center = center_features[:, 3:6] * 255.0
                for classifier_index, (classifier_id, name, model, _metadata) in enumerate(selected):
                    started = time.perf_counter()
                    if model is None:
                        probabilities = _deterministic_probabilities(corrected_center, palette)
                    else:
                        radius = int(model.config.get("spatial_radius", 0))
                        features = crop_context_features(max_features, max_radius, radius)
                        probabilities = model.probabilities(features)
                    elapsed = time.perf_counter() - started
                    metrics = _probability_metrics(labels, probabilities, elapsed)
                    classifier_state = state[classifier_id]
                    classifier_state["conditions"][condition["id"]] = metrics
                    classifier_state["labels"].append(labels)
                    classifier_state["probabilities"].append(probabilities)
                    classifier_state["elapsed"] += elapsed
                    completed = condition_index * len(selected) + classifier_index + 1
                    with self._lock:
                        self.jobs[job_id].update({
                            "progress": completed / total_steps,
                            "completed_steps": completed,
                            "current_classifier": name,
                            "current_condition": condition["label"],
                        })

            classifiers: list[dict[str, Any]] = []
            for classifier_id, name, model, metadata in selected:
                classifier_state = state[classifier_id]
                condition_results = classifier_state["conditions"]
                overall = _probability_metrics(
                    np.concatenate(classifier_state["labels"]),
                    np.concatenate(classifier_state["probabilities"]),
                    classifier_state["elapsed"],
                )
                degraded = [condition_results[item["id"]]["accuracy"] for item in conditions if item["id"] != "baseline"]
                worst_condition = min(conditions, key=lambda item: condition_results[item["id"]]["accuracy"])
                worst_class = min(overall["per_class"], key=lambda item: item["f1"])
                spatial_radius = int(model.config.get("spatial_radius", 0)) if model is not None else 0
                classifiers.append({
                    "id": classifier_id,
                    "name": name,
                    "architecture": metadata.get("architecture", "deterministic"),
                    "architecture_label": metadata.get("architecture_label", "Deterministic"),
                    "parameters": int(metadata.get("parameters", 0)),
                    "depth": int(metadata.get("depth", 0)),
                    "width": int(metadata.get("width", 0)),
                    "attention_heads": int(metadata.get("attention_heads", 0)),
                    "latent_dim": int(metadata.get("latent_dim", 0)),
                    "spatial_radius": spatial_radius,
                    "context_side": 2 * spatial_radius + 1,
                    "input_dim": (2 * spatial_radius + 1) ** 2 * 9,
                    "overall": overall,
                    "reference_accuracy": condition_results["baseline"]["accuracy"],
                    "robustness_score": float(np.mean(degraded)),
                    "worst_condition": {
                        "id": worst_condition["id"], "label": worst_condition["label"],
                        "accuracy": condition_results[worst_condition["id"]]["accuracy"],
                    },
                    "worst_class": worst_class,
                    "conditions": condition_results,
                })

            leaderboard = sorted(
                [{
                    "id": item["id"], "name": item["name"],
                    "spatial_radius": item["spatial_radius"],
                    "overall_accuracy": item["overall"]["accuracy"],
                    "robustness_score": item["robustness_score"],
                    "macro_f1": item["overall"]["macro_f1"],
                    "ece": item["overall"]["ece"],
                    "microseconds_per_sample": item["overall"]["microseconds_per_sample"],
                    "worst_accuracy": item["worst_condition"]["accuracy"],
                } for item in classifiers],
                key=lambda item: (item["robustness_score"], item["overall_accuracy"]),
                reverse=True,
            )
            pairwise = []
            for left in classifiers:
                for right in classifiers:
                    deltas = [
                        left["conditions"][condition["id"]]["accuracy"]
                        - right["conditions"][condition["id"]]["accuracy"]
                        for condition in conditions
                    ]
                    pairwise.append({
                        "row": left["id"], "column": right["id"],
                        "mean_delta": float(np.mean(deltas)),
                        "wins": sum(delta > 0.002 for delta in deltas),
                        "ties": sum(abs(delta) <= 0.002 for delta in deltas),
                        "losses": sum(delta < -0.002 for delta in deltas),
                    })
            best_by_condition = []
            for condition in conditions:
                ranked = sorted(
                    classifiers,
                    key=lambda item: item["conditions"][condition["id"]]["accuracy"],
                    reverse=True,
                )
                best_by_condition.append({
                    "condition_id": condition["id"], "classifier_id": ranked[0]["id"],
                    "classifier_name": ranked[0]["name"],
                    "accuracy": ranked[0]["conditions"][condition["id"]]["accuracy"],
                    "runner_up_delta": (
                        ranked[0]["conditions"][condition["id"]]["accuracy"]
                        - ranked[1]["conditions"][condition["id"]]["accuracy"]
                        if len(ranked) > 1 else 0.0
                    ),
                })
            result = {
                "evaluation_id": job_id,
                "created_at": time.time(),
                "profile": config.profile.model_dump(),
                "samples_per_class_per_condition": config.samples_per_class,
                "maximum_spatial_radius": max_radius,
                "total_predictions": len(selected) * len(conditions) * config.samples_per_class * 8,
                "classes": [
                    {"id": index, "name": CLASS_NAMES[index], "bits": f"{index:03b}", "color": config.profile.palette[index]}
                    for index in range(8)
                ],
                "conditions": conditions,
                "classifiers": classifiers,
                "leaderboard": leaderboard,
                "pairwise": pairwise,
                "best_by_condition": best_by_condition,
            }
            with self._lock:
                self.jobs[job_id].update({
                    "state": "complete", "progress": 1.0,
                    "current_classifier": None, "current_condition": None,
                    "result": result,
                })
        except Exception as exc:
            with self._lock:
                self.jobs[job_id].update({"state": "failed", "error": str(exc)})

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            if job_id not in self.jobs:
                raise KeyError(job_id)
            return json.loads(json.dumps(self.jobs[job_id]))
