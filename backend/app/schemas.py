from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

from .codec.constants import PALETTE, SHAPES


class Profile(BaseModel):
    """Rendering and wire-codec profile.

    The wire format remains the CHROMACODE 8-color/3-bit v1 format. Palette
    colors and visual data-cell shape may be customized; finder semantics and
    calibration indices are fixed, which keeps custom profiles decodable when
    the receiver is given the same profile.
    """

    version: Literal[1, 2, 3, 4] = 1
    ecc: Literal["L", "M", "Q", "H"] = "M"
    mask: int = Field(default=-1, ge=-1, le=3)
    palette: list[str] = Field(default_factory=lambda: list(PALETTE), min_length=8, max_length=8)
    cell_px: int = Field(default=10, ge=3, le=40)
    quiet_zone: int = Field(default=2, ge=2, le=8)
    shape: str = "solid"

    @field_validator("palette")
    @classmethod
    def validate_palette(cls, colors: list[str]) -> list[str]:
        normalized: list[str] = []
        for color in colors:
            value = color.upper()
            if len(value) != 7 or value[0] != "#":
                raise ValueError("palette colors must use #RRGGBB")
            try:
                int(value[1:], 16)
            except ValueError as exc:
                raise ValueError("palette colors must use #RRGGBB") from exc
            normalized.append(value)
        if len(set(normalized)) != 8:
            raise ValueError("all eight palette colors must be unique")
        return normalized

    @field_validator("shape")
    @classmethod
    def validate_shape(cls, value: str) -> str:
        if value not in SHAPES:
            raise ValueError(f"shape must be one of {', '.join(SHAPES)}")
        return value


class TrainConfig(BaseModel):
    profile: Profile
    architecture: Literal["mlp", "residual_ffn", "mha_transformer", "mla_transformer"] = "mlp"
    depth: int = Field(default=2, ge=1, le=12)
    width: int = Field(default=48, ge=8, le=256)
    ffn_ratio: float = Field(default=4.0, ge=1.0, le=8.0)
    attention_heads: int = Field(default=4, ge=1, le=16)
    latent_dim: int = Field(default=16, ge=4, le=128)
    activation: Literal["relu", "gelu", "silu"] = "gelu"
    spatial_radius: int = Field(default=0, ge=0, le=5)
    psf_sigma: float = Field(default=2.0, ge=0, le=8.0)
    epochs: int = Field(default=30, ge=5, le=200)
    samples_per_class: int = Field(default=500, ge=50, le=5000)
    batch_size: int = Field(default=256, ge=32, le=2048)
    learning_rate: float = Field(default=0.01, gt=0, le=0.2)
    weight_decay: float = Field(default=0.0001, ge=0, le=0.1)
    gradient_clip: float = Field(default=5.0, gt=0, le=100.0)
    noise: float = Field(default=24.0, ge=0, le=100)
    brightness: float = Field(default=0.3, ge=0, le=0.8)
    temperature: float = Field(default=0.2, ge=0, le=0.8)
    seed: int = 1337

    @model_validator(mode="after")
    def validate_architecture(self) -> "TrainConfig":
        if self.architecture in {"mha_transformer", "mla_transformer"}:
            if self.width % self.attention_heads:
                raise ValueError("transformer width must be divisible by attention_heads")
            if self.latent_dim > self.width * 2:
                raise ValueError("latent_dim is unreasonably large for the selected width")
        return self


class EvaluationConfig(BaseModel):
    profile: Profile
    model_ids: list[str] = Field(default_factory=list, max_length=12)
    include_deterministic: bool = True
    samples_per_class: int = Field(default=200, ge=25, le=2000)
    seed: int = 4242
    max_noise: float = Field(default=64.0, ge=0, le=120)
    max_color_cast: float = Field(default=0.35, ge=0, le=0.8)
    max_contamination: float = Field(default=0.40, ge=0, le=0.7)
    max_calibration_error: float = Field(default=40.0, ge=0, le=100)

    @model_validator(mode="after")
    def validate_models(self) -> "EvaluationConfig":
        if not self.include_deterministic and not self.model_ids:
            raise ValueError("select at least one model or the deterministic baseline")
        if len(set(self.model_ids)) != len(self.model_ids):
            raise ValueError("model_ids must be unique")
        return self


class ReceiverCreate(BaseModel):
    profile: Profile = Field(default_factory=Profile)
    model_id: str | None = None


class DecodeOptions(BaseModel):
    profile: Profile = Field(default_factory=Profile)
    model_id: str | None = None
    corners: list[list[float]] | None = None

    @model_validator(mode="after")
    def validate_corners(self) -> "DecodeOptions":
        if self.corners is not None:
            if len(self.corners) != 4 or any(len(point) != 2 for point in self.corners):
                raise ValueError("corners must contain four [x,y] points")
        return self
