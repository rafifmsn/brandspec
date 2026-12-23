import type { CandidateMeta, FillValue, GradientStop, SvgLayerInfo } from "../types";
import { clamp, hexWithOpacity, normalizeHex, rgbToHex, sortStops } from "./color";

const SHAPE_SELECTOR = "path, circle, ellipse, polygon, polyline, rect";
const URL_REF_RE = /url\(\s*['"]?#([^)'"]+)['"]?\s*\)/g;
const NAMED_COLORS: Record<string, string> = {
  black: "#000000",
  white: "#ffffff",
  red: "#ff0000",
  green: "#008000",
  blue: "#0000ff",
  gray: "#808080",
  grey: "#808080",
};

function sanitizeSvgId(raw: string): string {
  return raw.replace(/[^a-zA-Z0-9_-]+/g, "-").replace(/^-+|-+$/g, "") || "frame";
}

function parseStyleProp(el: Element, prop: string): string | null {
  const attr = el.getAttribute(prop);
  if (attr && attr.trim()) return attr.trim();
  const style = el.getAttribute("style");
  if (!style) return null;
  const re = new RegExp(`(?:^|;)\\s*${prop}\\s*:\\s*([^;]+)`, "i");
  const match = style.match(re);
  return match ? match[1].trim() : null;
}

function parseColorString(raw: string | null): { color: string; opacity: number } | null {
  if (!raw) return null;
  const cleaned = raw.trim();
  if (!cleaned || cleaned.toLowerCase() === "none") return null;
  if (cleaned.toLowerCase() === "transparent") {
    return { color: "#000000", opacity: 0 };
  }
  const named = NAMED_COLORS[cleaned.toLowerCase()];
  if (named) {
    return { color: named, opacity: 1 };
  }
  if (/^#[0-9a-fA-F]{3}$/.test(cleaned) || /^#[0-9a-fA-F]{6}$/.test(cleaned)) {
    return { color: normalizeHex(cleaned, "#000000"), opacity: 1 };
  }
  if (/^#[0-9a-fA-F]{8}$/.test(cleaned)) {
    const rgb = `#${cleaned.slice(1, 7).toLowerCase()}`;
    const alpha = parseInt(cleaned.slice(7, 9), 16) / 255;
    return { color: rgb, opacity: Number(clamp(alpha, 0, 1).toFixed(3)) };
  }
  const rgbMatch = cleaned.match(
    /^rgba?\(\s*([0-9.]+)\s*[,\s]\s*([0-9.]+)\s*[,\s]\s*([0-9.]+)(?:\s*[,/]\s*([0-9.]+%?))?\s*\)$/i
  );
  if (rgbMatch) {
    const r = Number(rgbMatch[1]);
    const g = Number(rgbMatch[2]);
    const b = Number(rgbMatch[3]);
    let alpha = 1;
    if (rgbMatch[4] !== undefined) {
      alpha = rgbMatch[4].endsWith("%")
        ? parseFloat(rgbMatch[4]) / 100
        : parseFloat(rgbMatch[4]);
    }
    return {
      color: rgbToHex(r, g, b),
      opacity: Number(clamp(Number.isNaN(alpha) ? 1 : alpha, 0, 1).toFixed(3)),
    };
  }
  return null;
}

function parseCoordFraction(raw: string | null, fallback: number): number {
  if (!raw) return fallback;
  const trimmed = raw.trim();
  if (trimmed.endsWith("%")) {
    const n = parseFloat(trimmed);
    return Number.isNaN(n) ? fallback : n / 100;
  }
  const n = parseFloat(trimmed);
  return Number.isNaN(n) ? fallback : n;
}

function parseGradientElement(gradEl: Element): FillValue | null {
  const tag = gradEl.tagName.toLowerCase();
  const stopEls = Array.from(gradEl.querySelectorAll("stop"));
  const stops: GradientStop[] = [];

  stopEls.forEach((stopEl, idx) => {
    const rawOffset = stopEl.getAttribute("offset");
    const fallbackOffset = stopEls.length > 1 ? idx / (stopEls.length - 1) : 0;
    const offset = clamp(parseCoordFraction(rawOffset, fallbackOffset), 0, 1);
    const rawColor = parseStyleProp(stopEl, "stop-color");
    const parsedColor = parseColorString(rawColor) ?? { color: "#000000", opacity: 1 };
    const rawStopOpacity = parseStyleProp(stopEl, "stop-opacity");
    const parsedStopOpacity =
      rawStopOpacity !== null && !Number.isNaN(parseFloat(rawStopOpacity))
        ? clamp(parseFloat(rawStopOpacity), 0, 1)
        : 1;
    stops.push({
      id: `s-${idx + 1}`,
      offset: Number(offset.toFixed(3)),
      color: parsedColor.color,
      opacity: Number(clamp(parsedColor.opacity * parsedStopOpacity, 0, 1).toFixed(3)),
    });
  });

  if (stops.length === 0) return null;
  if (stops.length === 1) {
    return { type: "solid", color: stops[0].color, opacity: stops[0].opacity };
  }

  if (tag === "radialgradient") {
    return {
      type: "gradient",
      gradientType: "radial",
      angle: 0,
      stops: sortStops(stops),
    };
  }

  const x1 = parseCoordFraction(gradEl.getAttribute("x1"), 0);
  const y1 = parseCoordFraction(gradEl.getAttribute("y1"), 0);
  const x2 = parseCoordFraction(gradEl.getAttribute("x2"), 1);
  const y2 = parseCoordFraction(gradEl.getAttribute("y2"), 0);
  const dx = x2 - x1;
  const dy = y2 - y1;
  const cssAngle =
    Math.hypot(dx, dy) > 1e-6
      ? ((Math.round((Math.atan2(dy, dx) * 180) / Math.PI + 90) % 360) + 360) % 360
      : 90;

  return {
    type: "gradient",
    gradientType: "linear",
    angle: cssAngle,
    stops: sortStops(stops),
  };
}

function isInsideNonRenderedContainer(el: Element): boolean {
  let cur: Element | null = el.parentElement;
  while (cur) {
    const tag = cur.tagName.toLowerCase();
    if (tag === "defs" || tag === "clippath" || tag === "mask" || tag === "pattern") {
      return true;
    }
    cur = cur.parentElement;
  }
  return false;
}

function stripFullCanvasBackgroundRects(svg: SVGSVGElement): void {
  const rects = Array.from(svg.children).filter((el) => el.tagName.toLowerCase() === "rect");
  for (const r of rects) {
    const w = r.getAttribute("width") || "";
    const h = r.getAttribute("height") || "";
    if (w === "100%" || h === "100%" || (w === "1000" && h === "1000")) {
      r.remove();
    }
  }
}

function findPaintedShapes(svg: SVGSVGElement): Element[] {
  return Array.from(svg.querySelectorAll(SHAPE_SELECTOR)).filter((el) => {
    if (isInsideNonRenderedContainer(el)) return false;
    const fill = parseStyleProp(el, "fill");
    return fill !== "none";
  });
}

function resolveInheritedAttr(el: Element, prop: string): string | null {
  let cur: Element | null = el;
  while (cur) {
    const val = parseStyleProp(cur, prop);
    if (val) return val;
    if (cur.tagName.toLowerCase() === "svg") break;
    cur = cur.parentElement;
  }
  return null;
}

function resolveShapeCompiledFill(
  shape: Element,
  gradById: Map<string, Element>
): FillValue {
  const rawFill = resolveInheritedAttr(shape, "fill");
  const rawFillOpacity = resolveInheritedAttr(shape, "fill-opacity");
  const rawOpacity = resolveInheritedAttr(shape, "opacity");
  const extraOpacity =
    (rawFillOpacity && !Number.isNaN(parseFloat(rawFillOpacity))
      ? clamp(parseFloat(rawFillOpacity), 0, 1)
      : 1) *
    (rawOpacity && !Number.isNaN(parseFloat(rawOpacity))
      ? clamp(parseFloat(rawOpacity), 0, 1)
      : 1);

  if (rawFill) {
    const urlMatch = rawFill.match(/url\(\s*['"]?#([^)'"]+)['"]?\s*\)/i);
    if (urlMatch) {
      const gradEl = gradById.get(urlMatch[1]);
      if (gradEl) {
        const parsed = parseGradientElement(gradEl);
        if (parsed) {
          if (extraOpacity < 0.999) {
            if (parsed.type === "solid") {
              return { ...parsed, opacity: Number((parsed.opacity * extraOpacity).toFixed(3)) };
            }
            return {
              ...parsed,
              stops: parsed.stops.map((s) => ({
                ...s,
                opacity: Number((s.opacity * extraOpacity).toFixed(3)),
              })),
            };
          }
          return parsed;
        }
      }
    }
    const solid = parseColorString(rawFill);
    if (solid) {
      return {
        type: "solid",
        color: solid.color,
        opacity: Number(clamp(solid.opacity * extraOpacity, 0, 1).toFixed(3)),
      };
    }
  }

  return { type: "solid", color: "#000000", opacity: Number(extraOpacity.toFixed(3)) };
}

function formatLayerLabel(raw: string): string {
  const cleaned = raw.replace(/[-_]+/g, " ").trim();
  if (!cleaned) return "Layer";
  return cleaned.replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function assignLayerMeta(
  shape: Element,
  index: number,
  usedKeys: Set<string>
): { key: string; label: string } {
  const dataLayerId = shape.getAttribute("data-layer-id")?.trim();
  const elemId = shape.getAttribute("id")?.trim();
  const rawFill = parseStyleProp(shape, "fill") || "";
  const gradNameMatch = rawFill.match(/url\(\s*['"]?#brand-fill-(.+)-\d+['"]?\s*\)/i);

  let baseKey = dataLayerId || elemId || (gradNameMatch ? gradNameMatch[1] : `layer-${index + 1}`);
  const baseLabel = dataLayerId
    ? formatLayerLabel(dataLayerId)
    : elemId
      ? formatLayerLabel(elemId)
      : gradNameMatch
        ? formatLayerLabel(gradNameMatch[1])
        : `Layer ${index + 1}`;

  let key = baseKey;
  let suffix = 2;
  while (usedKeys.has(key)) {
    key = `${baseKey}-${suffix}`;
    suffix += 1;
  }
  usedKeys.add(key);
  return { key, label: suffix > 2 ? `${baseLabel} ${suffix - 1}` : baseLabel };
}

function scopeSvgDefIds(svg: SVGSVGElement, prefix: string): void {
  const idMap = new Map<string, string>();
  const elementsWithId = Array.from(svg.querySelectorAll("[id]"));
  for (const el of elementsWithId) {
    const oldId = el.getAttribute("id");
    if (!oldId) continue;
    const nextId = `${prefix}-${oldId}`;
    idMap.set(oldId, nextId);
    el.setAttribute("id", nextId);
  }
  if (idMap.size === 0) return;

  const rewriteUrl = (val: string): string =>
    val.replace(URL_REF_RE, (full, refId: string) => {
      const mapped = idMap.get(refId);
      return mapped ? `url(#${mapped})` : full;
    });

  const allElements = [svg, ...Array.from(svg.querySelectorAll("*"))];
  for (const el of allElements) {
    for (const attr of Array.from(el.attributes)) {
      const name = attr.name.toLowerCase();
      const value = attr.value;
      if (value.includes("url(")) {
        const nextVal = rewriteUrl(value);
        if (nextVal !== value) el.setAttribute(attr.name, nextVal);
      } else if ((name === "href" || name === "xlink:href") && value.startsWith("#")) {
        const mapped = idMap.get(value.slice(1));
        if (mapped) el.setAttribute(attr.name, `#${mapped}`);
      }
    }
  }
}

export function extractSvgLayers(rawSvg: string | undefined): SvgLayerInfo[] {
  if (!rawSvg) return [];
  try {
    const parser = new DOMParser();
    const doc = parser.parseFromString(rawSvg, "image/svg+xml");
    const svg = doc.querySelector("svg");
    if (!svg) return [];

    stripFullCanvasBackgroundRects(svg);

    const gradById = new Map<string, Element>();
    for (const grad of Array.from(svg.querySelectorAll("linearGradient, radialGradient"))) {
      const gid = grad.getAttribute("id");
      if (gid) gradById.set(gid, grad);
    }

    const shapes = findPaintedShapes(svg);
    const usedKeys = new Set<string>();
    return shapes.map((shape, index) => {
      const { key, label } = assignLayerMeta(shape, index, usedKeys);
      const compiledFill = resolveShapeCompiledFill(shape, gradById);
      return { key, index, label, compiledFill };
    });
  } catch {
    return [];
  }
}

export function extractCompiledMarkFill(rawSvg: string | undefined): FillValue {
  const layers = extractSvgLayers(rawSvg);
  if (layers.length > 0) {
    return layers[0].compiledFill;
  }
  return { type: "solid", color: "#000000", opacity: 1 };
}

export function extractDefaultSvgFill(rawSvg: string | undefined, fallback = "#000000"): string {
  const compiled = extractCompiledMarkFill(rawSvg);
  if (compiled.type === "solid") {
    return normalizeHex(compiled.color, fallback).toUpperCase();
  }
  return normalizeHex(compiled.stops[0]?.color ?? fallback, fallback).toUpperCase();
}

function angleToSvgCoords(angleDeg: number): { x1: string; y1: string; x2: string; y2: string } {
  const rad = ((angleDeg - 90) * Math.PI) / 180;
  const x1 = 50 - Math.cos(rad) * 50;
  const y1 = 50 - Math.sin(rad) * 50;
  const x2 = 50 + Math.cos(rad) * 50;
  const y2 = 50 + Math.sin(rad) * 50;
  return {
    x1: `${x1.toFixed(1)}%`,
    y1: `${y1.toFixed(1)}%`,
    x2: `${x2.toFixed(1)}%`,
    y2: `${y2.toFixed(1)}%`,
  };
}

export function buildGradientDef(fill: Extract<FillValue, { type: "gradient" }>, id: string): string {
  const stops = sortStops(fill.stops)
    .map(
      (s) =>
        `<stop offset="${Math.round(s.offset * 100)}%" stop-color="${s.color}" stop-opacity="${Number(s.opacity.toFixed(3))}" />`
    )
    .join("");
  if (fill.gradientType === "radial") {
    return `<radialGradient id="${id}" cx="50%" cy="50%" r="50%">${stops}</radialGradient>`;
  }
  const coords = angleToSvgCoords(fill.angle);
  return `<linearGradient id="${id}" x1="${coords.x1}" y1="${coords.y1}" x2="${coords.x2}" y2="${coords.y2}">${stops}</linearGradient>`;
}

function appendGradientToDefs(
  parser: DOMParser,
  doc: Document,
  defs: Element,
  fill: Extract<FillValue, { type: "gradient" }>,
  gradId: string
): void {
  const gradDoc = parser.parseFromString(
    `<svg xmlns="http://www.w3.org/2000/svg">${buildGradientDef(fill, gradId)}</svg>`,
    "image/svg+xml"
  );
  const gradEl = gradDoc.querySelector("linearGradient, radialGradient");
  if (gradEl) defs.appendChild(doc.importNode(gradEl, true));
}

export function renderStyledSvg(
  rawSvg: string,
  markFill: FillValue | null,
  uniqueId: string,
  surfaceFill?: FillValue | null,
  layerFills?: Record<string, FillValue> | null,
  highlightLayerKey?: string | null
): string {
  if (!rawSvg) return "";
  try {
    const parser = new DOMParser();
    const doc = parser.parseFromString(rawSvg, "image/svg+xml");
    const svg = doc.querySelector("svg");
    if (!svg) return rawSvg;

    const safeId = sanitizeSvgId(uniqueId);

    svg.setAttribute("width", "100%");
    svg.setAttribute("height", "100%");
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");

    stripFullCanvasBackgroundRects(svg);

    const shapes = findPaintedShapes(svg);
    const usedKeys = new Set<string>();
    const shapeKeys = shapes.map((shape, index) => assignLayerMeta(shape, index, usedKeys).key);

    scopeSvgDefIds(svg, `bs-src-${safeId}`);

    let defs = svg.querySelector("defs");
    const ensureDefs = () => {
      if (!defs) {
        defs = doc.createElementNS("http://www.w3.org/2000/svg", "defs");
        svg.insertBefore(defs, svg.firstChild);
      }
      return defs;
    };

    if (surfaceFill) {
      const bgRect = doc.createElementNS("http://www.w3.org/2000/svg", "rect");
      bgRect.setAttribute("x", "0");
      bgRect.setAttribute("y", "0");
      bgRect.setAttribute("width", "100%");
      bgRect.setAttribute("height", "100%");
      if (surfaceFill.type === "solid") {
        bgRect.setAttribute("fill", hexWithOpacity(surfaceFill.color, surfaceFill.opacity));
      } else {
        const bgId = `bs-bg-${safeId}`;
        appendGradientToDefs(parser, doc, ensureDefs(), surfaceFill, bgId);
        bgRect.setAttribute("fill", `url(#${bgId})`);
      }
      const insertAfter = defs ? defs.nextSibling : svg.firstChild;
      svg.insertBefore(bgRect, insertAfter);
    }

    if (markFill) {
      let fillAttr: string;
      if (markFill.type === "solid") {
        fillAttr = hexWithOpacity(markFill.color, markFill.opacity);
      } else {
        const gradId = `bs-mark-${safeId}`;
        appendGradientToDefs(parser, doc, ensureDefs(), markFill, gradId);
        fillAttr = `url(#${gradId})`;
      }
      shapes.forEach((shape) => {
        shape.setAttribute("fill", fillAttr);
      });
    } else if (layerFills && Object.keys(layerFills).length > 0) {
      shapes.forEach((shape, idx) => {
        const override = layerFills[shapeKeys[idx]];
        if (!override) return;
        if (override.type === "solid") {
          shape.setAttribute("fill", hexWithOpacity(override.color, override.opacity));
        } else {
          const gradId = `bs-layer-${safeId}-${idx}`;
          appendGradientToDefs(parser, doc, ensureDefs(), override, gradId);
          shape.setAttribute("fill", `url(#${gradId})`);
        }
      });
    }

    if (highlightLayerKey) {
      shapes.forEach((shape, idx) => {
        if (shapeKeys[idx] !== highlightLayerKey) {
          shape.setAttribute("opacity", "0.22");
        }
      });
    }

    return new XMLSerializer().serializeToString(svg);
  } catch {
    return rawSvg;
  }
}

export function framePctToGrid(
  xPct: number,
  yPct: number,
  meta: CandidateMeta | null
): { x_grid: number; y_grid: number } {
  const canvasW = meta?.canvas_width ?? meta?.canvas_size ?? 1000;
  const canvasH = meta?.canvas_height ?? meta?.canvas_size ?? 1000;
  const cx = (xPct / 100) * canvasW;
  const cy = (yPct / 100) * canvasH;
  const affine = meta?.affine;
  const unit = meta?.unit;

  if (affine && affine.length === 6 && unit && unit > 0) {
    const [a, b, c, d, tx, ty] = affine;
    const det = a * d - b * c;
    if (Math.abs(det) > 1e-9) {
      const dx = cx - tx;
      const dy = cy - ty;
      const gx = (d * dx - b * dy) / det / unit;
      const gy = (-c * dx + a * dy) / det / unit;
      return {
        x_grid: Number(gx.toFixed(3)),
        y_grid: Number(gy.toFixed(3)),
      };
    }
  }

  return {
    x_grid: Number(((xPct - 50) / 10).toFixed(3)),
    y_grid: Number(((50 - yPct) / 10).toFixed(3)),
  };
}
