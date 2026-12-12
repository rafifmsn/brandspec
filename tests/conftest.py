"""Shared test helpers for brandspec pytest suite."""

from __future__ import annotations

from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen


def build_fixture_ttf(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "A", "V", "I"])
    fb.setupCharacterMap({ord("A"): "A", ord("V"): "V", ord("I"): "I"})

    glyphs = {}

    pen_nd = TTGlyphPen(None)
    pen_nd.moveTo((50, 0))
    pen_nd.lineTo((50, 700))
    pen_nd.lineTo((450, 700))
    pen_nd.lineTo((450, 0))
    pen_nd.closePath()
    glyphs[".notdef"] = pen_nd.glyph()

    pen_a = TTGlyphPen(None)
    pen_a.moveTo((40, 0))
    pen_a.lineTo((300, 720))
    pen_a.lineTo((560, 0))
    pen_a.lineTo((440, 0))
    pen_a.lineTo((300, 420))
    pen_a.lineTo((160, 0))
    pen_a.closePath()
    glyphs["A"] = pen_a.glyph()

    pen_v = TTGlyphPen(None)
    pen_v.moveTo((40, 720))
    pen_v.lineTo((160, 720))
    pen_v.lineTo((300, 200))
    pen_v.lineTo((440, 720))
    pen_v.lineTo((560, 720))
    pen_v.lineTo((300, 0))
    pen_v.closePath()
    glyphs["V"] = pen_v.glyph()

    pen_i = TTGlyphPen(None)
    pen_i.moveTo((100, 0))
    pen_i.lineTo((100, 720))
    pen_i.lineTo((240, 720))
    pen_i.lineTo((240, 0))
    pen_i.closePath()
    glyphs["I"] = pen_i.glyph()

    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics({".notdef": (500, 50), "A": (600, 40), "V": (600, 40), "I": (340, 100)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "TestGeom", "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    fb.save(dest)
    return dest
