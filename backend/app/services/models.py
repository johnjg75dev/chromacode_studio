from __future__ import annotations

import hashlib
import json
import math
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np

from ..codec.constants import CALIBRATION
from ..codec.layout import GridLayout
from ..codec.render import hex_rgb
from ..schemas import Profile, TrainConfig


ARCHITECTURE_LABELS = {
    "mlp": "Deep MLP",
    "residual_ffn": "Residual FFN",
    "mha_transformer": "MHA Transformer",
    "mla_transformer": "MLA Transformer",
}


def palette_signature(palette: list[str]) -> str:
    return hashlib.sha256("|".join(color.upper() for color in palette).encode()).hexdigest()[:16]


def color_features(raw_rgb: np.ndarray, corrected_rgb: np.ndarray) -> np.ndarray:
    """Nine decoder features: raw RGB, affine-corrected RGB, chromaticity."""
    raw = np.asarray(raw_rgb, dtype=np.float32) / 255.0
    corrected = np.asarray(corrected_rgb, dtype=np.float32) / 255.0
    norm = corrected / np.maximum(corrected.sum(axis=-1, keepdims=True), 1e-5)
    return np.concatenate([raw, corrected, norm], axis=-1).astype(np.float32)


def spatial_input_dim(radius: int) -> int:
    """Flattened (2r+1)×(2r+1) neighborhood of nine-feature cells."""
    side = 2 * radius + 1
    return side * side * 9


def spatial_feature_windows(feature_grid: np.ndarray, radius: int) -> np.ndarray:
    """Return an edge-padded flattened context vector for every grid cell."""
    if feature_grid.ndim != 3 or feature_grid.shape[-1] != 9:
        raise ValueError("feature_grid must have shape (rows, cols, 9)")
    if radius == 0:
        return feature_grid.astype(np.float32, copy=False)
    side = 2 * radius + 1
    padded = np.pad(feature_grid, ((radius, radius), (radius, radius), (0, 0)), mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded, (side, side), axis=(0, 1))
    # NumPy returns (row, col, feature, patch-row, patch-col).
    return windows.transpose(0, 1, 3, 4, 2).reshape(feature_grid.shape[0], feature_grid.shape[1], -1).astype(np.float32)


def crop_context_features(features: np.ndarray, source_radius: int, target_radius: int) -> np.ndarray:
    """Crop flattened max-radius contexts without regenerating camera samples."""
    if target_radius > source_radius:
        raise ValueError("target radius cannot exceed source radius")
    if target_radius == source_radius:
        return features
    source_side = 2 * source_radius + 1
    target_side = 2 * target_radius + 1
    offset = source_radius - target_radius
    shaped = features.reshape(-1, source_side, source_side, 9)
    return shaped[:, offset : offset + target_side, offset : offset + target_side, :].reshape(
        -1, target_side * target_side * 9
    )


CameraFactory = Callable[[np.random.Generator, int], dict[str, float]]


def generate_barcode_context_dataset(
    profile: Profile,
    samples_per_class: int,
    radius: int,
    seed: int,
    camera_factory: CameraFactory,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate labels from complete barcodes distorted as whole screen images.

    A valid structural grid is rendered with a quiet zone at sub-cell pixel
    resolution. PSF blur, global/gradient illumination, gamma, white balance,
    quantization and sensor noise are then applied to the entire image before
    any cell is sampled. This allows finder/timing/data energy to bleed across
    real boundaries instead of synthesizing independent color points.
    """
    rng = np.random.default_rng(seed)
    layout = GridLayout(profile.version)
    palette = np.array([hex_rgb(color) for color in profile.palette], dtype=np.float32)
    resolution = max(4, min(8, profile.cell_px))
    quiet = max(2, profile.quiet_zone)
    target_counts = np.full(8, samples_per_class, dtype=np.int64)
    counts = np.zeros(8, dtype=np.int64)
    collected_x: list[np.ndarray] = []
    collected_y: list[np.ndarray] = []
    data_rows = np.array([position[0] for position in layout.data_positions], dtype=np.int64)
    data_cols = np.array([position[1] for position in layout.data_positions], dtype=np.int64)
    max_grids = max(32, math.ceil(samples_per_class * 8 / len(layout.data_positions)) * 12)

    for grid_index in range(max_grids):
        symbols = rng.integers(0, 8, size=len(layout.data_positions), dtype=np.int64).tolist()
        _, cells = layout.choose_mask(symbols, profile.ecc, profile.mask, seed + grid_index)
        color_indices = np.array([[cell.value for cell in row] for row in cells], dtype=np.int64)
        full_indices = np.pad(color_indices, ((quiet, quiet), (quiet, quiet)), mode="constant", constant_values=1)
        image = np.repeat(np.repeat(palette[full_indices], resolution, axis=0), resolution, axis=1) / 255.0
        camera = camera_factory(rng, resolution)

        sigma = max(0.0, float(camera.get("psf_sigma", 0.0)))
        if sigma > 0:
            kernel = max(3, int(math.ceil(sigma * 6)) | 1)
            image = cv2.GaussianBlur(image, (kernel, kernel), sigmaX=sigma, sigmaY=sigma, borderType=cv2.BORDER_REPLICATE)
        gamma = max(0.2, float(camera.get("gamma", 1.0)))
        brightness = float(camera.get("brightness", 1.0))
        temperature = float(camera.get("temperature", 0.0))
        gradient_x = float(camera.get("gradient_x", 0.0))
        gradient_y = float(camera.get("gradient_y", 0.0))
        yy, xx = np.mgrid[-1:1:complex(image.shape[0]), -1:1:complex(image.shape[1])]
        illumination = brightness * np.clip(1.0 + gradient_x * xx + gradient_y * yy, 0.25, 2.0)
        gains = np.array([1.0 + temperature, 1.0, 1.0 - temperature], dtype=np.float32)
        image = np.power(np.clip(image, 0, 1), gamma) * illumination[:, :, None] * gains[None, None, :]
        noise = max(0.0, float(camera.get("noise", 0.0)))
        if noise:
            image += rng.normal(0, noise / 255.0, size=image.shape)
        raw_image = np.clip(image * 255.0, 0, 255)
        quantization = float(camera.get("quantization", 0.0))
        if quantization > 0:
            raw_image = np.round(raw_image / quantization) * quantization

        total_cells = layout.n + 2 * quiet
        raw_cells_full = raw_image.reshape(
            total_cells, resolution, total_cells, resolution, 3
        ).mean(axis=(1, 3))
        raw_cells = raw_cells_full[quiet : quiet + layout.n, quiet : quiet + layout.n].astype(np.float32)

        # Recreate the decoder's per-channel affine fit from the complete
        # distorted calibration patch, then retain a configurable residual.
        observed: list[np.ndarray] = []
        expected: list[np.ndarray] = []
        for row in range(7):
            for col in range(7):
                observed.append(raw_cells[layout.n - 7 + row, layout.n - 7 + col])
                expected.append(palette[CALIBRATION[row][col]])
        observed_array = np.asarray(observed, dtype=np.float32)
        expected_array = np.asarray(expected, dtype=np.float32)
        corrected_cells = np.empty_like(raw_cells)
        for channel in range(3):
            design = np.column_stack([observed_array[:, channel], np.ones(len(observed_array))])
            coefficients, *_ = np.linalg.lstsq(design, expected_array[:, channel], rcond=None)
            corrected_cells[:, :, channel] = coefficients[0] * raw_cells[:, :, channel] + coefficients[1]
        calibration_error = max(0.0, float(camera.get("calibration_error", 0.0)))
        if calibration_error:
            corrected_cells += rng.normal(0, calibration_error, size=corrected_cells.shape)
        corrected_cells = np.clip(corrected_cells, 0, 255)
        feature_grid = color_features(raw_cells, corrected_cells)
        windows = spatial_feature_windows(feature_grid, radius)
        labels = color_indices[data_rows, data_cols]
        candidates = windows[data_rows, data_cols]

        selected_indices: list[int] = []
        order = rng.permutation(len(labels))
        for index in order:
            label = int(labels[index])
            if counts[label] < target_counts[label]:
                selected_indices.append(int(index))
                counts[label] += 1
            if np.all(counts >= target_counts):
                break
        if selected_indices:
            chosen = np.asarray(selected_indices, dtype=np.int64)
            collected_x.append(candidates[chosen])
            collected_y.append(labels[chosen])
        if np.all(counts >= target_counts):
            break
    if not np.all(counts >= target_counts):
        raise RuntimeError(f"could not balance full-grid dataset; collected {counts.tolist()}")
    x = np.concatenate(collected_x).astype(np.float32)
    y = np.concatenate(collected_y).astype(np.int64)
    order = rng.permutation(len(y))
    return x[order], y[order]


def _activation(x: np.ndarray, name: str) -> np.ndarray:
    if name == "relu":
        return np.maximum(0.0, x)
    if name == "silu":
        sigmoid = 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))
        return x * sigmoid
    # Tanh approximation to GELU.
    c = math.sqrt(2.0 / math.pi)
    return 0.5 * x * (1.0 + np.tanh(c * (x + 0.044715 * x**3)))


def _activation_grad(x: np.ndarray, name: str) -> np.ndarray:
    if name == "relu":
        return (x > 0).astype(np.float32)
    if name == "silu":
        sigmoid = 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))
        return sigmoid * (1.0 + x * (1.0 - sigmoid))
    c = math.sqrt(2.0 / math.pi)
    inner = c * (x + 0.044715 * x**3)
    tanh_inner = np.tanh(inner)
    return 0.5 * (1.0 + tanh_inner) + 0.5 * x * (1.0 - tanh_inner**2) * c * (1.0 + 3 * 0.044715 * x**2)


@dataclass
class NeuralColorModel:
    """Small configurable NumPy network used by the optical color decoder.

    Attention architectures treat the three feature groups (raw RGB,
    calibrated RGB and chromaticity) as a three-token sequence. MLA uses a
    shared low-rank key/value latent before expansion into attention heads.
    """

    params: dict[str, np.ndarray]
    config: dict[str, Any]
    palette_sig: str
    model_id: str
    stats: dict[str, Any]

    @classmethod
    def initialize(cls, config: TrainConfig, model_id: str = "") -> "NeuralColorModel":
        rng = np.random.default_rng(config.seed + 17)
        params: dict[str, np.ndarray] = {}

        def dense(name: str, input_size: int, output_size: int, relu_scale: bool = True) -> None:
            scale = math.sqrt((2.0 if relu_scale else 1.0) / max(1, input_size))
            params[f"{name}_w"] = rng.normal(0, scale, size=(input_size, output_size)).astype(np.float32)
            params[f"{name}_b"] = np.zeros(output_size, dtype=np.float32)

        width = config.width
        hidden = max(width, int(round(width * config.ffn_ratio)))
        input_dim = spatial_input_dim(config.spatial_radius)
        token_count = (2 * config.spatial_radius + 1) ** 2
        token_feature_dim = 9
        if config.architecture == "mlp":
            for layer in range(config.depth):
                dense(f"layer{layer}", input_dim if layer == 0 else width, width)
            dense("head", width, 8, False)
        elif config.architecture == "residual_ffn":
            dense("input", input_dim, width)
            for layer in range(config.depth):
                dense(f"block{layer}_up", width, hidden)
                dense(f"block{layer}_down", hidden, width, False)
            dense("head", width, 8, False)
        else:
            dense("token", token_feature_dim, width)
            params["token_pos"] = rng.normal(0, 0.02, size=(token_count, width)).astype(np.float32)
            for layer in range(config.depth):
                prefix = f"block{layer}"
                dense(f"{prefix}_q", width, width, False)
                if config.architecture == "mha_transformer":
                    dense(f"{prefix}_k", width, width, False)
                    dense(f"{prefix}_v", width, width, False)
                else:
                    dense(f"{prefix}_latent", width, config.latent_dim, False)
                    dense(f"{prefix}_k_up", config.latent_dim, width, False)
                    dense(f"{prefix}_v_up", config.latent_dim, width, False)
                dense(f"{prefix}_o", width, width, False)
                dense(f"{prefix}_ff_up", width, hidden)
                dense(f"{prefix}_ff_down", hidden, width, False)
            dense("head", width, 8, False)
        public_config = {
            "architecture": config.architecture,
            "depth": config.depth,
            "width": config.width,
            "ffn_ratio": config.ffn_ratio,
            "attention_heads": config.attention_heads,
            "latent_dim": config.latent_dim,
            "activation": config.activation,
            "spatial_radius": config.spatial_radius,
            "input_dim": input_dim,
            "token_count": token_count,
            "token_feature_dim": token_feature_dim,
            "pooling": "center",
        }
        return cls(params, public_config, palette_signature(config.profile.palette), model_id, {})

    def _linear(self, x: np.ndarray, name: str) -> np.ndarray:
        return x @ self.params[f"{name}_w"] + self.params[f"{name}_b"]

    def _linear_back(
        self, gradient: np.ndarray, x: np.ndarray, name: str, grads: dict[str, np.ndarray]
    ) -> np.ndarray:
        flat_x = x.reshape(-1, x.shape[-1])
        flat_gradient = gradient.reshape(-1, gradient.shape[-1])
        grads[f"{name}_w"] = flat_x.T @ flat_gradient
        grads[f"{name}_b"] = flat_gradient.sum(axis=0)
        return gradient @ self.params[f"{name}_w"].T

    def _attention_forward(self, x: np.ndarray, layer: int) -> tuple[np.ndarray, dict[str, Any]]:
        prefix = f"block{layer}"
        batch, tokens, width = x.shape
        heads = int(self.config["attention_heads"])
        head_dim = width // heads
        q = self._linear(x, f"{prefix}_q")
        latent = None
        if self.config["architecture"] == "mha_transformer":
            k = self._linear(x, f"{prefix}_k")
            v = self._linear(x, f"{prefix}_v")
        else:
            latent = self._linear(x, f"{prefix}_latent")
            k = self._linear(latent, f"{prefix}_k_up")
            v = self._linear(latent, f"{prefix}_v_up")
        qh = q.reshape(batch, tokens, heads, head_dim).transpose(0, 2, 1, 3)
        kh = k.reshape(batch, tokens, heads, head_dim).transpose(0, 2, 1, 3)
        vh = v.reshape(batch, tokens, heads, head_dim).transpose(0, 2, 1, 3)
        scores = (qh @ kh.transpose(0, 1, 3, 2)) / math.sqrt(head_dim)
        scores -= scores.max(axis=-1, keepdims=True)
        weights = np.exp(scores)
        weights /= np.maximum(weights.sum(axis=-1, keepdims=True), 1e-9)
        attended = weights @ vh
        concat = attended.transpose(0, 2, 1, 3).reshape(batch, tokens, width)
        output = self._linear(concat, f"{prefix}_o")
        cache = {"x": x, "q": qh, "k": kh, "v": vh, "weights": weights, "concat": concat, "latent": latent}
        return output, cache

    def _attention_back(
        self, gradient: np.ndarray, cache: dict[str, Any], layer: int, grads: dict[str, np.ndarray]
    ) -> np.ndarray:
        prefix = f"block{layer}"
        x = cache["x"]
        qh, kh, vh, weights = cache["q"], cache["k"], cache["v"], cache["weights"]
        batch, heads, tokens, head_dim = qh.shape
        grad_concat = self._linear_back(gradient, cache["concat"], f"{prefix}_o", grads)
        grad_attended = grad_concat.reshape(batch, tokens, heads, head_dim).transpose(0, 2, 1, 3)
        grad_weights = grad_attended @ vh.transpose(0, 1, 3, 2)
        grad_vh = weights.transpose(0, 1, 3, 2) @ grad_attended
        grad_scores = weights * (grad_weights - (grad_weights * weights).sum(axis=-1, keepdims=True))
        scale = math.sqrt(head_dim)
        grad_qh = (grad_scores @ kh) / scale
        grad_kh = (grad_scores.transpose(0, 1, 3, 2) @ qh) / scale

        def merge(value: np.ndarray) -> np.ndarray:
            return value.transpose(0, 2, 1, 3).reshape(batch, tokens, heads * head_dim)

        grad_x = self._linear_back(merge(grad_qh), x, f"{prefix}_q", grads)
        if self.config["architecture"] == "mha_transformer":
            grad_x += self._linear_back(merge(grad_kh), x, f"{prefix}_k", grads)
            grad_x += self._linear_back(merge(grad_vh), x, f"{prefix}_v", grads)
        else:
            latent = cache["latent"]
            grad_latent = self._linear_back(merge(grad_kh), latent, f"{prefix}_k_up", grads)
            grad_latent += self._linear_back(merge(grad_vh), latent, f"{prefix}_v_up", grads)
            grad_x += self._linear_back(grad_latent, x, f"{prefix}_latent", grads)
        return grad_x

    def forward(self, features: np.ndarray, with_cache: bool = False) -> tuple[np.ndarray, Any]:
        x = np.atleast_2d(features).astype(np.float32)
        expected_dim = int(self.config.get("input_dim", 9))
        if x.shape[1] != expected_dim:
            raise ValueError(f"model expects {expected_dim} spatial features, got {x.shape[1]}")
        architecture = self.config["architecture"]
        activation = self.config["activation"]
        depth = int(self.config["depth"])
        if architecture == "mlp":
            layers = []
            hidden = x
            for layer in range(depth):
                z = self._linear(hidden, f"layer{layer}")
                layers.append((hidden, z))
                hidden = _activation(z, activation)
            return self._linear(hidden, "head"), {"layers": layers, "head": hidden} if with_cache else None
        if architecture == "residual_ffn":
            input_z = self._linear(x, "input")
            hidden = _activation(input_z, activation)
            blocks = []
            residual_scale = 1.0 / math.sqrt(depth)
            for layer in range(depth):
                z = self._linear(hidden, f"block{layer}_up")
                activated = _activation(z, activation)
                down = self._linear(activated, f"block{layer}_down")
                blocks.append((hidden, z, activated))
                hidden = hidden + down * residual_scale
            cache = {"input": x, "input_z": input_z, "blocks": blocks, "head": hidden, "scale": residual_scale}
            return self._linear(hidden, "head"), cache if with_cache else None

        token_count = int(self.config.get("token_count", 3))
        token_feature_dim = int(self.config.get("token_feature_dim", 3))
        tokens = x.reshape(-1, token_count, token_feature_dim)
        token_z = self._linear(tokens, "token")
        hidden = _activation(token_z, activation) + self.params["token_pos"][None, :, :]
        blocks = []
        residual_scale = 1.0 / math.sqrt(depth)
        for layer in range(depth):
            attention, attention_cache = self._attention_forward(hidden, layer)
            after_attention = hidden + attention * residual_scale
            ffn_z = self._linear(after_attention, f"block{layer}_ff_up")
            ffn_activated = _activation(ffn_z, activation)
            ffn_down = self._linear(ffn_activated, f"block{layer}_ff_down")
            blocks.append((hidden, attention_cache, after_attention, ffn_z, ffn_activated))
            hidden = after_attention + ffn_down * residual_scale
        # New spatial models pool the center (target) token after it gathers
        # neighboring evidence. Legacy attention artifacts retain mean pooling.
        center_index = token_count // 2
        pooling = self.config.get("pooling", "mean")
        pooled = hidden[:, center_index, :] if pooling == "center" else hidden.mean(axis=1)
        cache = {
            "tokens": tokens, "token_z": token_z, "blocks": blocks,
            "head": pooled, "final_shape": hidden.shape, "scale": residual_scale,
            "center_index": center_index, "pooling": pooling,
        }
        return self._linear(pooled, "head"), cache if with_cache else None

    def backward(self, gradient: np.ndarray, cache: Any) -> dict[str, np.ndarray]:
        grads: dict[str, np.ndarray] = {}
        architecture = self.config["architecture"]
        activation = self.config["activation"]
        depth = int(self.config["depth"])
        grad_hidden = self._linear_back(gradient, cache["head"], "head", grads)
        if architecture == "mlp":
            for layer in reversed(range(depth)):
                layer_input, z = cache["layers"][layer]
                grad_z = grad_hidden * _activation_grad(z, activation)
                grad_hidden = self._linear_back(grad_z, layer_input, f"layer{layer}", grads)
            return grads
        if architecture == "residual_ffn":
            scale = cache["scale"]
            for layer in reversed(range(depth)):
                block_input, z, activated = cache["blocks"][layer]
                grad_activated = self._linear_back(
                    grad_hidden * scale, activated, f"block{layer}_down", grads
                )
                grad_z = grad_activated * _activation_grad(z, activation)
                grad_hidden = grad_hidden + self._linear_back(
                    grad_z, block_input, f"block{layer}_up", grads
                )
            grad_input_z = grad_hidden * _activation_grad(cache["input_z"], activation)
            self._linear_back(grad_input_z, cache["input"], "input", grads)
            return grads

        batch, tokens, width = cache["final_shape"]
        if cache["pooling"] == "center":
            grad_tokens = np.zeros((batch, tokens, width), dtype=np.float32)
            grad_tokens[:, cache["center_index"], :] = grad_hidden
        else:
            grad_tokens = np.repeat((grad_hidden / tokens)[:, None, :], tokens, axis=1)
        scale = cache["scale"]
        for layer in reversed(range(depth)):
            block_input, attention_cache, after_attention, ffn_z, ffn_activated = cache["blocks"][layer]
            grad_ffn_activated = self._linear_back(
                grad_tokens * scale, ffn_activated, f"block{layer}_ff_down", grads
            )
            grad_ffn_z = grad_ffn_activated * _activation_grad(ffn_z, activation)
            grad_after_attention = grad_tokens + self._linear_back(
                grad_ffn_z, after_attention, f"block{layer}_ff_up", grads
            )
            grad_tokens = grad_after_attention + self._attention_back(
                grad_after_attention * scale, attention_cache, layer, grads
            )
        grads["token_pos"] = grad_tokens.sum(axis=0)
        grad_token_z = grad_tokens * _activation_grad(cache["token_z"], activation)
        self._linear_back(grad_token_z, cache["tokens"], "token", grads)
        return grads

    def probabilities(self, features: np.ndarray) -> np.ndarray:
        logits, _ = self.forward(features)
        logits -= logits.max(axis=1, keepdims=True)
        exp = np.exp(logits)
        return exp / np.maximum(exp.sum(axis=1, keepdims=True), 1e-9)

    def predict(self, features: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        probs = self.probabilities(features)
        labels = probs.argmax(axis=1)
        confidence = probs[np.arange(len(probs)), labels]
        return labels, confidence

    @property
    def spatial_radius(self) -> int:
        return int(self.config.get("spatial_radius", 0))

    @property
    def input_dim(self) -> int:
        return int(self.config.get("input_dim", 9))

    # Backward-compatible names for callers of the original TinyMLP. For a
    # Deep MLP, w1 is exactly (spatial_input_dim, hidden_width).
    @property
    def w1(self) -> np.ndarray:
        key = "layer0_w" if self.config["architecture"] == "mlp" else "input_w"
        return self.params[key]

    @property
    def b1(self) -> np.ndarray:
        key = "layer0_b" if self.config["architecture"] == "mlp" else "input_b"
        return self.params[key]


# Existing integrations imported TinyMLP directly before architecture families
# were introduced. Keep that public name while using the configurable engine.
TinyMLP = NeuralColorModel


class ModelManager:
    def __init__(self, root: Path):
        self.root = root / "models"
        self.root.mkdir(parents=True, exist_ok=True)
        self.models: dict[str, NeuralColorModel] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._load()

    def _load(self) -> None:
        for path in self.root.glob("*.npz"):
            try:
                data = np.load(path, allow_pickle=False)
                stats = json.loads(str(data["stats"].item()))
                model_id = str(data["model_id"].item())
                if "config" in data.files:
                    config = json.loads(str(data["config"].item()))
                    names = json.loads(str(data["param_names"].item()))
                    params = {name: data[f"param_{name}"] for name in names}
                else:
                    # Import the original one-hidden-layer TinyMLP artifact.
                    width = int(data["w1"].shape[1])
                    config = {
                        "architecture": "mlp", "depth": 1, "width": width,
                        "ffn_ratio": 1.0, "attention_heads": 1,
                        "latent_dim": 0, "activation": "relu",
                    }
                    params = {
                        "layer0_w": data["w1"], "layer0_b": data["b1"],
                        "head_w": data["w2"], "head_b": data["b2"],
                    }
                    stats.update({
                        "architecture": "mlp", "architecture_label": "Legacy MLP",
                        "depth": 1, "width": width, "ffn_ratio": 1.0,
                        "attention_heads": 0, "latent_dim": 0, "activation": "relu",
                        "batch_size": stats.get("samples", 0),
                        "learning_rate": 0.0, "weight_decay": 0.0,
                    })
                config.setdefault("spatial_radius", 0)
                config.setdefault("input_dim", 9)
                config.setdefault("token_count", 3)
                config.setdefault("token_feature_dim", 3)
                config.setdefault("pooling", "mean")
                stats.setdefault("spatial_radius", 0)
                stats.setdefault("context_side", 1)
                stats.setdefault("input_dim", 9)
                stats.setdefault("psf_sigma", 0.0)
                self.models[model_id] = NeuralColorModel(
                    params=params,
                    config=config,
                    palette_sig=str(data["palette_sig"].item()),
                    model_id=model_id,
                    stats=stats,
                )
            except Exception:
                # Incompatible/partial artifacts are ignored rather than
                # preventing the decoder service from starting.
                continue

    @staticmethod
    def _dataset(config: TrainConfig) -> tuple[np.ndarray, np.ndarray]:
        def camera_factory(rng: np.random.Generator, _resolution: int) -> dict[str, float]:
            return {
                "psf_sigma": float(rng.uniform(0, config.psf_sigma)),
                "gamma": float(rng.uniform(0.70, 1.45)),
                "brightness": float(rng.uniform(1 - config.brightness, 1 + config.brightness)),
                "gradient_x": float(rng.uniform(-config.brightness * 0.55, config.brightness * 0.55)),
                "gradient_y": float(rng.uniform(-config.brightness * 0.55, config.brightness * 0.55)),
                "temperature": float(rng.uniform(-config.temperature, config.temperature)),
                "noise": float(rng.uniform(0, config.noise)),
                "calibration_error": float(rng.uniform(0, max(2.0, config.noise * 0.30))),
                "quantization": float(rng.choice([0.0, 0.0, 8.0, 16.0])),
            }

        return generate_barcode_context_dataset(
            profile=config.profile,
            samples_per_class=config.samples_per_class,
            radius=config.spatial_radius,
            seed=config.seed,
            camera_factory=camera_factory,
        )

    def start(self, config: TrainConfig) -> dict[str, Any]:
        job_id = str(uuid.uuid4())
        job = {
            "id": job_id,
            "state": "queued",
            "progress": 0.0,
            "epoch": 0,
            "epochs": config.epochs,
            "architecture": config.architecture,
            "history": [],
            "error": None,
            "model_id": None,
            "created_at": time.time(),
        }
        with self._lock:
            self.jobs[job_id] = job
        threading.Thread(target=self._train, args=(job_id, config), daemon=True).start()
        return dict(job)

    @staticmethod
    def _metrics(model: NeuralColorModel, x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
        probabilities = model.probabilities(x)
        loss = float(-np.log(np.maximum(probabilities[np.arange(len(y)), y], 1e-8)).mean())
        accuracy = float((probabilities.argmax(axis=1) == y).mean())
        return loss, accuracy

    def _train(self, job_id: str, config: TrainConfig) -> None:
        try:
            with self._lock:
                self.jobs[job_id]["state"] = "generating"
            x, y = self._dataset(config)
            split = max(1, int(len(y) * 0.85))
            x_train, y_train = x[:split], y[:split]
            x_test, y_test = x[split:], y[split:]
            rng = np.random.default_rng(config.seed + 1)
            model = NeuralColorModel.initialize(config)
            moment1 = {name: np.zeros_like(value) for name, value in model.params.items()}
            moment2 = {name: np.zeros_like(value) for name, value in model.params.items()}
            beta1, beta2 = 0.9, 0.999
            step = 0
            batch_size = min(config.batch_size, len(y_train))
            if "transformer" in config.architecture:
                tokens = (2 * config.spatial_radius + 1) ** 2
                attention_elements = config.attention_heads * tokens * tokens * config.depth
                memory_safe_batch = max(4, int(20_000_000 / max(1, attention_elements)))
                batch_size = min(batch_size, memory_safe_batch)
            with self._lock:
                self.jobs[job_id]["state"] = "training"

            for epoch in range(config.epochs):
                order = rng.permutation(len(y_train))
                for start in range(0, len(order), batch_size):
                    ids = order[start : start + batch_size]
                    xb, yb = x_train[ids], y_train[ids]
                    logits, cache = model.forward(xb, with_cache=True)
                    logits -= logits.max(axis=1, keepdims=True)
                    probabilities = np.exp(logits)
                    probabilities /= np.maximum(probabilities.sum(axis=1, keepdims=True), 1e-9)
                    gradient = probabilities
                    gradient[np.arange(len(yb)), yb] -= 1
                    gradient /= len(yb)
                    grads = model.backward(gradient, cache)
                    for name, parameter in model.params.items():
                        if name.endswith("_w"):
                            grads[name] += config.weight_decay * parameter
                    norm = math.sqrt(sum(float(np.sum(grad * grad)) for grad in grads.values()))
                    if norm > config.gradient_clip:
                        factor = config.gradient_clip / max(norm, 1e-9)
                        grads = {name: grad * factor for name, grad in grads.items()}
                    step += 1
                    for name, parameter in model.params.items():
                        grad = grads[name]
                        moment1[name] = beta1 * moment1[name] + (1 - beta1) * grad
                        moment2[name] = beta2 * moment2[name] + (1 - beta2) * (grad * grad)
                        m_hat = moment1[name] / (1 - beta1**step)
                        v_hat = moment2[name] / (1 - beta2**step)
                        parameter -= config.learning_rate * m_hat / (np.sqrt(v_hat) + 1e-8)

                # Metric subsets keep very large custom runs responsive.
                train_ids = np.arange(min(len(y_train), 6000))
                test_ids = np.arange(min(len(y_test), 3000))
                train_loss, train_accuracy = self._metrics(model, x_train[train_ids], y_train[train_ids])
                _, test_accuracy = self._metrics(model, x_test[test_ids], y_test[test_ids]) if len(test_ids) else (train_loss, train_accuracy)
                point = {
                    "epoch": epoch + 1,
                    "loss": train_loss,
                    "train_accuracy": train_accuracy,
                    "test_accuracy": test_accuracy,
                }
                with self._lock:
                    job = self.jobs[job_id]
                    job["epoch"] = epoch + 1
                    job["progress"] = (epoch + 1) / config.epochs
                    job["history"].append(point)

            model_id = str(uuid.uuid4())
            parameter_count = int(sum(value.size for value in model.params.values()))
            stats = {
                "id": model_id,
                "name": f"{ARCHITECTURE_LABELS[config.architecture]} {time.strftime('%Y-%m-%d %H:%M')}",
                "palette_signature": palette_signature(config.profile.palette),
                "palette": config.profile.palette,
                "architecture": config.architecture,
                "architecture_label": ARCHITECTURE_LABELS[config.architecture],
                "depth": config.depth,
                "width": config.width,
                "ffn_ratio": config.ffn_ratio,
                "attention_heads": config.attention_heads if "transformer" in config.architecture else 0,
                "latent_dim": config.latent_dim if config.architecture == "mla_transformer" else 0,
                "activation": config.activation,
                "spatial_radius": config.spatial_radius,
                "context_side": 2 * config.spatial_radius + 1,
                "input_dim": spatial_input_dim(config.spatial_radius),
                "psf_sigma": config.psf_sigma,
                "parameters": parameter_count,
                "samples": int(len(y)),
                "epochs": config.epochs,
                "batch_size": config.batch_size,
                "effective_batch_size": batch_size,
                "learning_rate": config.learning_rate,
                "weight_decay": config.weight_decay,
                "train_accuracy": train_accuracy,
                "test_accuracy": test_accuracy,
                "history": list(self.jobs[job_id]["history"]),
                "created_at": time.time(),
            }
            model.model_id = model_id
            model.stats = stats
            names = list(model.params)
            payload: dict[str, Any] = {
                "format_version": np.array(2),
                "palette_sig": np.array(model.palette_sig),
                "model_id": np.array(model_id),
                "config": np.array(json.dumps(model.config)),
                "stats": np.array(json.dumps(stats)),
                "param_names": np.array(json.dumps(names)),
            }
            payload.update({f"param_{name}": value for name, value in model.params.items()})
            np.savez_compressed(self.root / f"{model_id}.npz", **payload)
            with self._lock:
                self.models[model_id] = model
                self.jobs[job_id]["state"] = "complete"
                self.jobs[job_id]["model_id"] = model_id
        except Exception as exc:
            with self._lock:
                self.jobs[job_id]["state"] = "failed"
                self.jobs[job_id]["error"] = str(exc)

    def get_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            if job_id not in self.jobs:
                raise KeyError(job_id)
            return json.loads(json.dumps(self.jobs[job_id]))

    def get(self, model_id: str | None, palette: list[str] | None = None) -> NeuralColorModel | None:
        if not model_id:
            return None
        with self._lock:
            model = self.models.get(model_id)
        if model is None:
            raise KeyError(model_id)
        if palette is not None and model.palette_sig != palette_signature(palette):
            raise ValueError("AI model palette does not match decoder profile")
        return model

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                model.stats
                for model in sorted(
                    self.models.values(), key=lambda item: item.stats.get("created_at", 0), reverse=True
                )
            ]

    def delete(self, model_id: str) -> None:
        with self._lock:
            if model_id not in self.models:
                raise KeyError(model_id)
            self.models.pop(model_id)
        (self.root / f"{model_id}.npz").unlink(missing_ok=True)
