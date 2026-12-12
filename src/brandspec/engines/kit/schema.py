"""Pydantic schemas for BrandManifest and export kit specifications."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class BrandManifest(BaseModel):
    schemaVersion: Literal[1] = 1
    name: str
    tagline: str = ""
    mark: str | None = None
    tokens: str | None = None
    wordmark: str | None = None
    lockup: str | None = None
    lockups: dict[str, str] = Field(default_factory=dict)
    kit: str | None = None
    icons: str | None = None
    pattern: str | None = None
    png_widths: list[int] = Field(default_factory=lambda: [512, 1024])
    jpg_widths: list[int] = Field(default_factory=lambda: [1024])
    og_size: tuple[int, int] = (1200, 630)
    pwa_padding: float = Field(default=0.22, ge=0.20, le=0.40)

    def resolved_lockups(self) -> dict[str, str]:
        items = dict(self.lockups)
        if self.lockup and "primary" not in items:
            items["primary"] = self.lockup
        return items


class KitSpec(BaseModel):
    schemaVersion: Literal[1] = 1
    brand_name: str
    tagline: str = ""
    mark_spec: str | None = None
    wordmark_spec: str | None = None
    lockup_spec: str | None = None
    lockups: dict[str, str] = Field(default_factory=dict)
    tokens_spec: str | None = None
    png_widths: list[int] = Field(default_factory=lambda: [512, 1024])
    jpg_widths: list[int] = Field(default_factory=lambda: [1024])
    og_size: tuple[int, int] = (1200, 630)
    pwa_padding: float = Field(default=0.22, ge=0.20, le=0.40)

    @model_validator(mode="after")
    def _require_asset_source(self) -> "KitSpec":
        if not (self.mark_spec or self.wordmark_spec or self.lockup_spec or self.lockups):
            raise ValueError(
                "KitSpec requires at least one of mark_spec, wordmark_spec, lockup_spec, or lockups."
            )
        return self

    def to_manifest(self) -> BrandManifest:
        return BrandManifest(
            schemaVersion=1,
            name=self.brand_name,
            tagline=self.tagline,
            mark=self.mark_spec,
            wordmark=self.wordmark_spec,
            lockup=self.lockup_spec,
            lockups=dict(self.lockups),
            tokens=self.tokens_spec,
            png_widths=list(self.png_widths),
            jpg_widths=list(self.jpg_widths),
            og_size=self.og_size,
            pwa_padding=self.pwa_padding,
        )
