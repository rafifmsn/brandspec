"""Deterministic brand identity specification compiler and visual audit CLI."""

from .engines.kit.exporter import build_brand_bundle, export_brand_bundle
from .engines.kit.schema import BrandManifest

__version__ = "0.5.1"

__all__ = [
    "BrandManifest",
    "__version__",
    "build_brand_bundle",
    "export_brand_bundle",
]
