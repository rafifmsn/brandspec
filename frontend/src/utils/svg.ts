import type { CandidateMeta, FillValue } from "../types";
import { hexWithOpacity, normalizeHex, sortStops } from "./color";

export function extractDefaultSvgFill(rawSvg: string | undefined, fallback = "#000000"): string {
  if (!rawSvg) return fallback;
  const match = rawSvg.match(/\bfill\s*=\s*["'](#[0-9a-fA-F]{3,6})["']/i);
  if (!match) return fallback;
  const hex = match[1];
  if (hex.length === 4) {
    const r = hex[1];
    const g = hex[2];
    const b = hex[3];
    return `#${r}${r}${g}${g}${b}${b}`.toUpperCase();
  }
  return normalizeHex(hex, fallback).toUpperCase();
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
  const coords = angleToSvgCoords(fill.angle);
  const stops = sortStops(fill.stops)
    .map(
      (s) =>
        `<stop offset="${Math.round(s.offset * 100)}%" stop-color="${s.color}" stop-opacity="${Number(s.opacity.toFixed(3))}" />`
    )
    .join("");
  return `<linearGradient id="${id}" x1="${coords.x1}" y1="${coords.y1}" x2="${coords.x2}" y2="${coords.y2}">${stops}</linearGradient>`;
}

export function renderStyledSvg(
  rawSvg: string,
  markFill: FillValue | null,
  uniqueId: string,
  surfaceFill?: FillValue | null
): string {
  if (!rawSvg) return "";
  try {
    const parser = new DOMParser();
    const doc = parser.parseFromString(rawSvg, "image/svg+xml");
    const svg = doc.querySelector("svg");
    if (!svg) return rawSvg;

    svg.setAttribute("width", "100%");
    svg.setAttribute("height", "100%");
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");

    const rects = Array.from(svg.children).filter((el) => el.tagName.toLowerCase() === "rect");
    for (const r of rects) {
      const w = r.getAttribute("width") || "";
      const h = r.getAttribute("height") || "";
      if (w === "100%" || h === "100%" || (w === "1000" && h === "1000")) {
        r.remove();
      }
    }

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
        const bgId = `bs-bg-${uniqueId}`;
        const d = ensureDefs();
        const gradDoc = parser.parseFromString(
          `<svg xmlns="http://www.w3.org/2000/svg">${buildGradientDef(surfaceFill, bgId)}</svg>`,
          "image/svg+xml"
        );
        const gradEl = gradDoc.querySelector("linearGradient");
        if (gradEl) d.appendChild(doc.importNode(gradEl, true));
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
        const gradId = `bs-mark-${uniqueId}`;
        const d = ensureDefs();
        const gradDoc = parser.parseFromString(
          `<svg xmlns="http://www.w3.org/2000/svg">${buildGradientDef(markFill, gradId)}</svg>`,
          "image/svg+xml"
        );
        const gradEl = gradDoc.querySelector("linearGradient");
        if (gradEl) d.appendChild(doc.importNode(gradEl, true));
        fillAttr = `url(#${gradId})`;
      }

      const shapes = svg.querySelectorAll("path, circle, ellipse, polygon, polyline, rect");
      shapes.forEach((shape, idx) => {
        if (surfaceFill && shape.tagName.toLowerCase() === "rect" && idx === 0) return;
        const currentFill = shape.getAttribute("fill");
        if (currentFill !== "none") {
          shape.setAttribute("fill", fillAttr);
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
