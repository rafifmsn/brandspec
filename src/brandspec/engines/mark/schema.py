"""Pydantic DSL schema for deterministic mark specifications."""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, model_validator

from ...core.grid import GridSpec, Point2D
from ...core.paths import FillSpec, PostProcessSpec, SymmetrySpec


class GridPathShape(BaseModel):
    type: Literal["grid_path"]
    points: list[Point2D] = Field(min_length=2)
    closed: bool = False
    width: float = Field(default=1.0, ge=0.0)
    corner_radius: float = Field(default=0.0, ge=0.0)
    cap: Literal["butt", "round", "square"] = "butt"
    join: Literal["miter", "round", "bevel"] = "miter"
    miter_limit: float = Field(default=4.0, ge=1.0, le=20.0)


class ArcBandShape(BaseModel):
    type: Literal["arc_band"]
    center: Point2D = (0.0, 0.0)
    radius: float = Field(gt=0.0)
    start_deg: float
    end_deg: float
    width: float = Field(default=1.0, gt=0.0)
    fill_sector: bool = False
    cap: Literal["butt", "round", "square"] = "butt"


class CircleShape(BaseModel):
    type: Literal["circle"]
    center: Point2D = (0.0, 0.0)
    radius: float = Field(gt=0.0)


class RingShape(BaseModel):
    type: Literal["ring"]
    center: Point2D = (0.0, 0.0)
    outer_radius: float = Field(gt=0.0)
    inner_radius: float = Field(gt=0.0)

    @model_validator(mode="after")
    def _validate_radii(self) -> "RingShape":
        if self.inner_radius >= self.outer_radius:
            raise ValueError("ring inner_radius must be less than outer_radius")
        return self


class EllipseShape(BaseModel):
    type: Literal["ellipse"]
    center: Point2D = (0.0, 0.0)
    rx: float = Field(gt=0.0)
    ry: float = Field(gt=0.0)
    angle_deg: float = 0.0
    inner_rx: float | None = Field(default=None, gt=0.0)
    inner_ry: float | None = Field(default=None, gt=0.0)

    @model_validator(mode="after")
    def _validate_inner(self) -> "EllipseShape":
        if (self.inner_rx is None) != (self.inner_ry is None):
            raise ValueError("ellipse requires both inner_rx and inner_ry when hollow")
        if self.inner_rx is not None and self.inner_ry is not None:
            if self.inner_rx >= self.rx or self.inner_ry >= self.ry:
                raise ValueError("ellipse inner_rx/inner_ry must be less than rx/ry")
        return self


class SquircleShape(BaseModel):
    type: Literal["squircle"]
    center: Point2D = (0.0, 0.0)
    width: float = Field(gt=0.0)
    height: float = Field(gt=0.0)
    exponent: float = Field(default=4.0, ge=2.0, le=12.0)
    angle_deg: float = 0.0


class CurvePathShape(BaseModel):
    type: Literal["curve_path"]
    points: list[Point2D] = Field(min_length=2)
    mode: Literal["smooth", "cubic"] = "smooth"
    closed: bool = False
    tension: float = Field(default=0.5, ge=0.0, le=1.0)
    width: float = Field(default=0.0, ge=0.0)
    end_width: float | None = Field(default=None, ge=0.0)
    cap: Literal["butt", "round", "square"] = "round"
    join: Literal["miter", "round", "bevel"] = "round"
    miter_limit: float = Field(default=4.0, ge=1.0, le=20.0)

    @model_validator(mode="after")
    def _validate_curve(self) -> "CurvePathShape":
        if self.mode == "cubic":
            n = len(self.points)
            if self.closed:
                if n < 3 or (n % 3 != 0 and (n - 1) % 3 != 0):
                    raise ValueError(
                        "closed cubic curve_path requires 3k or 3k+1 points (k >= 1)"
                    )
            elif n < 4 or (n - 1) % 3 != 0:
                raise ValueError("open cubic curve_path requires 3k+1 points (k >= 1)")
        if self.end_width is not None:
            if self.width <= 0.0:
                raise ValueError("curve_path end_width requires width > 0")
            if self.closed:
                raise ValueError("curve_path tapered end_width is only supported on open paths")
        return self


class RectShape(BaseModel):
    type: Literal["rect"]
    center: Point2D = (0.0, 0.0)
    width: float = Field(gt=0.0)
    height: float = Field(gt=0.0)
    corner_radius: float = Field(default=0.0, ge=0.0)
    angle_deg: float = 0.0


class PolygonShape(BaseModel):
    type: Literal["polygon"]
    center: Point2D = (0.0, 0.0)
    sides: int = Field(ge=3, le=32)
    radius: float = Field(gt=0.0)
    angle_deg: float = 0.0
    corner_radius: float = Field(default=0.0, ge=0.0)


class LineScreenShape(BaseModel):
    type: Literal["line_screen"]
    center: Point2D = (0.0, 0.0)
    angle_deg: float = 0.0
    count: int = Field(default=11, ge=2, le=80)
    pitch: float = Field(default=0.6, gt=0.05)
    length: float = Field(default=12.0, gt=0.1)
    min_width: float = Field(default=0.12, gt=0.01)
    max_width: float = Field(default=0.48, gt=0.01)
    profile: Literal[
        "constant",
        "linear",
        "center_bulge",
        "center_pinch",
        "sine",
        "exponential",
    ] = "linear"
    phase: float = 0.0
    wave_cycles: float = Field(default=1.0, gt=0.0)
    invert_profile: bool = False

    @model_validator(mode="after")
    def _validate_widths(self) -> "LineScreenShape":
        if self.min_width > self.max_width:
            raise ValueError("line_screen min_width must be <= max_width")
        return self


class RadialBladesShape(BaseModel):
    type: Literal["radial_blades"]
    center: Point2D = (0.0, 0.0)
    count: int = Field(default=6, ge=2, le=36)
    inner_radius: float = Field(default=0.6, gt=0.0)
    outer_radius: float = Field(default=3.5, gt=0.1)
    angle_deg: float = 0.0
    twist_deg: float = 35.0
    inner_width_deg: float = Field(default=28.0, gt=1.0, lt=180.0)
    outer_width_deg: float = Field(default=16.0, gt=1.0, lt=180.0)
    curve_bias: float = Field(default=0.55, ge=0.1, le=0.95)

    @model_validator(mode="after")
    def _validate_radii(self) -> "RadialBladesShape":
        if self.inner_radius >= self.outer_radius:
            raise ValueError("radial_blades inner_radius must be less than outer_radius")
        return self


class HalftoneGridShape(BaseModel):
    type: Literal["halftone_grid"]
    center: Point2D = (0.0, 0.0)
    cols: int = Field(default=7, ge=2, le=25)
    rows: int = Field(default=7, ge=2, le=25)
    pitch: float = Field(default=0.8, gt=0.1)
    shape: Literal["circle", "square", "diamond"] = "circle"
    min_size: float = Field(default=0.14, gt=0.01)
    max_size: float = Field(default=0.72, gt=0.01)
    field: Literal[
        "radial_decay",
        "radial_grow",
        "linear_x",
        "linear_y",
        "diagonal",
        "sine_ripple",
    ] = "radial_decay"
    mask: Literal["none", "circle", "diamond", "triangle", "hexagon"] = "none"

    @model_validator(mode="after")
    def _validate_sizes(self) -> "HalftoneGridShape":
        if self.min_size > self.max_size:
            raise ValueError("halftone_grid min_size must be <= max_size")
        return self


ShapeSpec = Annotated[
    Union[
        GridPathShape,
        ArcBandShape,
        CircleShape,
        RingShape,
        EllipseShape,
        SquircleShape,
        CurvePathShape,
        RectShape,
        PolygonShape,
        LineScreenShape,
        RadialBladesShape,
        HalftoneGridShape,
    ],
    Field(discriminator="type"),
]


class TransformSpec(BaseModel):
    translate: Point2D = (0.0, 0.0)
    rotate_deg: float = 0.0
    scale_x: float = Field(default=1.0, gt=0.05, le=20.0)
    scale_y: float = Field(default=1.0, gt=0.05, le=20.0)
    skew_x_deg: float = Field(default=0.0, gt=-75.0, lt=75.0)
    skew_y_deg: float = Field(default=0.0, gt=-75.0, lt=75.0)
    pivot: Point2D = (0.0, 0.0)


class LayerSpec(BaseModel):
    id: str = Field(min_length=1)
    op: Literal["unite", "subtract", "intersect", "xor"] = "unite"
    halo: float = Field(default=0.0, ge=0.0)
    halo_join: Literal["round", "miter", "bevel"] = "round"
    halo_cap: Literal["round", "butt", "square"] = "round"
    halo_miter_limit: float = Field(default=4.0, ge=1.0, le=20.0)
    halo_targets: list[str] | None = None
    offset: float = 0.0
    fill: FillSpec | None = None
    transform: TransformSpec | None = None
    shapes: list[ShapeSpec] = Field(min_length=1)
    clip_to: list[ShapeSpec] | None = None
    symmetry: SymmetrySpec | None = None


class MarkSpec(BaseModel):
    schemaVersion: Literal[1] = 1
    name: str
    concept: str
    category: Literal["geometric", "effect", "monogram"] = "geometric"
    unit: float = Field(default=40.0, gt=1.0)
    grid: GridSpec = Field(default_factory=GridSpec)
    layers: list[LayerSpec] = Field(min_length=1)
    symmetry: SymmetrySpec | None = None
    post: PostProcessSpec = Field(default_factory=PostProcessSpec)

    @model_validator(mode="after")
    def _validate_layers(self) -> "MarkSpec":
        seen: set[str] = set()
        for idx, layer in enumerate(self.layers):
            if layer.id == "__acc__":
                raise ValueError("Layer id '__acc__' is reserved.")
            if layer.id in seen:
                raise ValueError(f"Duplicate layer id '{layer.id}'.")
            if idx == 0 and layer.op != "unite":
                raise ValueError(f"First layer '{layer.id}' must use op='unite', got {layer.op!r}.")
            if layer.halo_targets is not None:
                for tid in layer.halo_targets:
                    if tid not in seen:
                        raise ValueError(
                            f"Unknown halo_target '{tid}' in layer '{layer.id}' "
                            "(targets must reference an earlier layer)."
                        )
            seen.add(layer.id)
        return self


LogoSpec = MarkSpec
