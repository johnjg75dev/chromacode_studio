from __future__ import annotations

import time

import pytest

from app.schemas import EvaluationConfig, Profile, TrainConfig
from app.services.evaluations import EvaluationManager
from app.services.models import ModelManager, NeuralColorModel, spatial_input_dim


@pytest.mark.parametrize("architecture", ["mlp", "residual_ffn", "mha_transformer", "mla_transformer"])
def test_all_configurable_architectures_train_save_and_reload(tmp_path, architecture: str):
    manager = ModelManager(tmp_path)
    config = TrainConfig(
        profile=Profile(),
        architecture=architecture,
        depth=2,
        width=32,
        ffn_ratio=2.0,
        attention_heads=4,
        latent_dim=12,
        activation="gelu",
        epochs=5,
        samples_per_class=50,
        batch_size=64,
        learning_rate=0.01,
    )
    started = manager.start(config)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        status = manager.get_job(started["id"])
        if status["state"] in {"complete", "failed"}:
            break
        time.sleep(0.01)
    assert status["state"] == "complete", status.get("error")
    assert status["history"][-1]["test_accuracy"] >= 0.70

    model_id = status["model_id"]
    info = manager.list()[0]
    assert info["architecture"] == architecture
    assert info["depth"] == 2
    assert info["width"] == 32
    assert info["parameters"] > 0

    reloaded = ModelManager(tmp_path)
    model = reloaded.get(model_id, Profile().palette)
    assert model is not None
    assert model.config["architecture"] == architecture


def test_attention_width_must_divide_into_heads():
    with pytest.raises(ValueError, match="divisible"):
        TrainConfig(profile=Profile(), architecture="mha_transformer", width=30, attention_heads=8)


def test_spatial_radius_scales_input_and_full_grid_dataset():
    config = TrainConfig(
        profile=Profile(), architecture="mlp", depth=1, width=24,
        spatial_radius=2, psf_sigma=2.0, epochs=5, samples_per_class=50,
    )
    model = NeuralColorModel.initialize(config)
    assert spatial_input_dim(2) == 5 * 5 * 9 == 225
    assert model.params["layer0_w"].shape == (225, 24)
    assert model.w1.shape == (225, 24)
    x, y = ModelManager._dataset(config)
    assert x.shape == (400, 225)
    assert y.shape == (400,)
    assert [int((y == class_id).sum()) for class_id in range(8)] == [50] * 8


def test_condition_evaluation_has_detailed_comparative_metrics(tmp_path):
    profile = Profile()
    manager = ModelManager(tmp_path)
    config = TrainConfig(
        profile=profile, architecture="mha_transformer", depth=1, width=16,
        attention_heads=4, ffn_ratio=2, spatial_radius=1, epochs=5, samples_per_class=50,
    )
    model = NeuralColorModel.initialize(config, "test-model")
    model.stats = {
        "id": "test-model", "name": "Untrained test MHA", "architecture": "mha_transformer",
        "architecture_label": "MHA Transformer", "parameters": sum(value.size for value in model.params.values()),
        "depth": 1, "width": 16, "attention_heads": 4, "latent_dim": 0,
    }
    manager.models[model.model_id] = model
    evaluations = EvaluationManager(manager)
    started = evaluations.start(EvaluationConfig(
        profile=profile, model_ids=[model.model_id], include_deterministic=True,
        samples_per_class=25,
    ))
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        status = evaluations.get(started["id"])
        if status["state"] in {"complete", "failed"}:
            break
        time.sleep(0.01)
    assert status["state"] == "complete", status.get("error")
    result = status["result"]
    assert len(result["conditions"]) == 32
    assert len(result["classifiers"]) == 2
    assert result["maximum_spatial_radius"] == 1
    assert result["classifiers"][1]["spatial_radius"] == 1
    assert result["classifiers"][1]["input_dim"] == 81
    assert len(result["pairwise"]) == 4
    assert len(result["best_by_condition"]) == 32
    condition_metrics = result["classifiers"][0]["conditions"]["combined-severe"]
    assert len(condition_metrics["confusion"]) == 8
    assert len(condition_metrics["per_class"]) == 8
    assert len(condition_metrics["calibration_bins"]) == 10
    assert {"accuracy", "macro_f1", "ece", "brier_score", "microseconds_per_sample"} <= condition_metrics.keys()
