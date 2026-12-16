"""Deterministic brand identity specification compiler and visual audit CLI."""

from .engines.kit.exporter import build_brand_bundle, export_brand_bundle
from .engines.kit.schema import BrandManifest
from .engines.mark.batch import BatchResult, run_batch
from .inspect.audit import SvgAuditReport, audit_svg

__version__ = "0.5.3"

__all__ = [
    "BatchResult",
    "BrandManifest",
    "SvgAuditReport",
    "__version__",
    "audit_svg",
    "build_brand_bundle",
    "export_brand_bundle",
    "run_batch",
]
