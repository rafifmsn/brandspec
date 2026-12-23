import type { FillValue, GradientKind, GradientStop } from "../types";

export function clamp(val: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, val));
}

export function normalizeHex(input: string, fallback = "#ffffff"): string {
  const cleaned = input.trim().replace(/^#/, "");
  if (/^[0-9a-fA-F]{3}$/.test(cleaned)) {
    const expanded = cleaned
      .split("")
      .map((c) => c + c)
      .join("");
    return `#${expanded.toLowerCase()}`;
  }
  if (/^[0-9a-fA-F]{6}$/.test(cleaned)) {
    return `#${cleaned.toLowerCase()}`;
  }
  return fallback;
}

export function hexToRgb(hex: string): { r: number; g: number; b: number } {
  const norm = normalizeHex(hex, "#ffffff").slice(1);
  return {
    r: parseInt(norm.slice(0, 2), 16),
    g: parseInt(norm.slice(2, 4), 16),
    b: parseInt(norm.slice(4, 6), 16),
  };
}

export function rgbToHex(r: number, g: number, b: number): string {
  const toByte = (n: number) => clamp(Math.round(n), 0, 255).toString(16).padStart(2, "0");
  return `#${toByte(r)}${toByte(g)}${toByte(b)}`;
}

export function rgbToHsv(r: number, g: number, b: number): { h: number; s: number; v: number } {
  const rn = r / 255;
  const gn = g / 255;
  const bn = b / 255;
  const max = Math.max(rn, gn, bn);
  const min = Math.min(rn, gn, bn);
  const d = max - min;
  let h = 0;
  if (d !== 0) {
    if (max === rn) {
      h = ((gn - bn) / d) % 6;
    } else if (max === gn) {
      h = (bn - rn) / d + 2;
    } else {
      h = (rn - gn) / d + 4;
    }
    h *= 60;
    if (h < 0) h += 360;
  }
  const s = max === 0 ? 0 : d / max;
  return { h, s, v: max };
}

export function hsvToRgb(h: number, s: number, v: number): { r: number; g: number; b: number } {
  const c = v * s;
  const hh = ((h % 360) + 360) % 360;
  const x = c * (1 - Math.abs(((hh / 60) % 2) - 1));
  const m = v - c;
  let rn = 0;
  let gn = 0;
  let bn = 0;
  if (hh < 60) {
    rn = c; gn = x; bn = 0;
  } else if (hh < 120) {
    rn = x; gn = c; bn = 0;
  } else if (hh < 180) {
    rn = 0; gn = c; bn = x;
  } else if (hh < 240) {
    rn = 0; gn = x; bn = c;
  } else if (hh < 300) {
    rn = x; gn = 0; bn = c;
  } else {
    rn = c; gn = 0; bn = x;
  }
  return {
    r: Math.round((rn + m) * 255),
    g: Math.round((gn + m) * 255),
    b: Math.round((bn + m) * 255),
  };
}

export function hexWithOpacity(hex: string, opacity: number): string {
  const { r, g, b } = hexToRgb(hex);
  const a = clamp(opacity, 0, 1);
  if (a >= 0.999) return normalizeHex(hex);
  return `rgba(${r}, ${g}, ${b}, ${Number(a.toFixed(3))})`;
}

export function sortStops(stops: GradientStop[]): GradientStop[] {
  return [...stops].sort((a, b) => a.offset - b.offset);
}

export function cloneFill(fill: FillValue): FillValue {
  if (fill.type === "solid") {
    return { ...fill };
  }
  return {
    ...fill,
    stops: fill.stops.map((s) => ({ ...s })),
  };
}

export function fillsEqual(a: FillValue | null, b: FillValue | null): boolean {
  if (a === b) return true;
  if (!a || !b || a.type !== b.type) return false;
  if (a.type === "solid" && b.type === "solid") {
    return (
      normalizeHex(a.color) === normalizeHex(b.color) &&
      Math.round(clamp(a.opacity, 0, 1) * 1000) === Math.round(clamp(b.opacity, 0, 1) * 1000)
    );
  }
  if (a.type === "gradient" && b.type === "gradient") {
    const kindA: GradientKind = a.gradientType ?? "linear";
    const kindB: GradientKind = b.gradientType ?? "linear";
    if (kindA !== kindB) return false;
    if (kindA === "linear") {
      const angA = ((Math.round(a.angle) % 360) + 360) % 360;
      const angB = ((Math.round(b.angle) % 360) + 360) % 360;
      if (angA !== angB) return false;
    }
    const sa = sortStops(a.stops);
    const sb = sortStops(b.stops);
    if (sa.length !== sb.length) return false;
    for (let i = 0; i < sa.length; i++) {
      if (
        Math.round(sa[i].offset * 1000) !== Math.round(sb[i].offset * 1000) ||
        normalizeHex(sa[i].color) !== normalizeHex(sb[i].color) ||
        Math.round(clamp(sa[i].opacity, 0, 1) * 1000) !==
          Math.round(clamp(sb[i].opacity, 0, 1) * 1000)
      ) {
        return false;
      }
    }
    return true;
  }
  return false;
}

export function fillToCss(fill: FillValue): string {
  if (fill.type === "solid") {
    return hexWithOpacity(fill.color, fill.opacity);
  }
  const ordered = sortStops(fill.stops);
  const stopStr = ordered
    .map((s) => `${hexWithOpacity(s.color, s.opacity)} ${Math.round(s.offset * 100)}%`)
    .join(", ");
  if (fill.gradientType === "radial") {
    return `radial-gradient(circle, ${stopStr})`;
  }
  return `linear-gradient(${Math.round(fill.angle)}deg, ${stopStr})`;
}

export function mixedSwatchCss(fills: FillValue[]): string {
  const swatches: string[] = [];
  for (const f of fills) {
    const c =
      f.type === "solid"
        ? hexWithOpacity(f.color, f.opacity)
        : f.stops[0]
          ? hexWithOpacity(f.stops[0].color, f.stops[0].opacity)
          : "#3b82f6";
    if (!swatches.includes(c)) swatches.push(c);
    if (swatches.length >= 4) break;
  }
  if (swatches.length === 0) {
    return "conic-gradient(#3b82f6 0deg 90deg, #a855f7 90deg 180deg, #f59e0b 180deg 270deg, #10b981 270deg 360deg)";
  }
  if (swatches.length === 1) {
    return `linear-gradient(135deg, ${swatches[0]} 0% 50%, #52525b 50% 100%)`;
  }
  const step = 360 / swatches.length;
  const stops = swatches
    .map((c, idx) => `${c} ${Math.round(idx * step)}deg ${Math.round((idx + 1) * step)}deg`)
    .join(", ");
  return `conic-gradient(${stops})`;
}

export function fillSummaryLabel(fill: FillValue | null, fallbackLabel = "Compiled"): string {
  if (!fill) return fallbackLabel;
  if (fill.type === "solid") {
    return normalizeHex(fill.color).toUpperCase();
  }
  if (fill.gradientType === "radial") {
    return `Radial (${fill.stops.length})`;
  }
  return `Gradient (${fill.stops.length})`;
}

export function fillOpacityPercent(fill: FillValue | null): number {
  if (!fill) return 100;
  if (fill.type === "solid") {
    return Math.round(clamp(fill.opacity, 0, 1) * 100);
  }
  return 100;
}

export function interpolateGradientColor(stops: GradientStop[], offset: number): { color: string; opacity: number } {
  const ordered = sortStops(stops);
  if (ordered.length === 0) return { color: "#3b82f6", opacity: 1 };
  if (offset <= ordered[0].offset) {
    return { color: ordered[0].color, opacity: ordered[0].opacity };
  }
  const last = ordered[ordered.length - 1];
  if (offset >= last.offset) {
    return { color: last.color, opacity: last.opacity };
  }
  for (let i = 0; i < ordered.length - 1; i++) {
    const a = ordered[i];
    const b = ordered[i + 1];
    if (offset >= a.offset && offset <= b.offset) {
      const span = b.offset - a.offset || 1;
      const t = clamp((offset - a.offset) / span, 0, 1);
      const ra = hexToRgb(a.color);
      const rb = hexToRgb(b.color);
      return {
        color: rgbToHex(
          ra.r + (rb.r - ra.r) * t,
          ra.g + (rb.g - ra.g) * t,
          ra.b + (rb.b - ra.b) * t
        ),
        opacity: a.opacity + (b.opacity - a.opacity) * t,
      };
    }
  }
  return { color: "#3b82f6", opacity: 1 };
}

export function makeDefaultGradient(seedHex = "#3b82f6", gradientType: GradientKind = "linear"): FillValue {
  return {
    type: "gradient",
    gradientType,
    angle: 135,
    stops: [
      { id: "s1", offset: 0, color: normalizeHex(seedHex), opacity: 1 },
      { id: "s2", offset: 1, color: "#14161a", opacity: 1 },
    ],
  };
}
