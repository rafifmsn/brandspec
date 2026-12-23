import JSZip from "jszip";
import type { BentoItem, CanvasFrame } from "../types";
import { fillToCss, sortStops } from "./color";
import { renderStyledSvg } from "./svg";

function triggerDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function safeFilename(name: string): string {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9-_]+/g, "-")
    .replace(/^-+|-+$/g, "") || "frame";
}

function loadSvgImage(svgMarkup: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const blob = new Blob([svgMarkup], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Failed to rasterize SVG"));
    };
    img.src = url;
  });
}

function fillCanvasRect(
  ctx: CanvasRenderingContext2D,
  frame: CanvasFrame,
  x: number,
  y: number,
  w: number,
  h: number
): void {
  const fill = frame.surfaceFill;
  if (fill.type === "solid") {
    ctx.fillStyle = fillToCss(fill);
    ctx.fillRect(x, y, w, h);
    return;
  }
  const cx = x + w / 2;
  const cy = y + h / 2;
  let grad: CanvasGradient;
  if (fill.gradientType === "radial") {
    grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(w, h) / 2);
  } else {
    const rad = ((fill.angle - 90) * Math.PI) / 180;
    const r = Math.hypot(w, h) / 2;
    grad = ctx.createLinearGradient(
      cx - Math.cos(rad) * r,
      cy - Math.sin(rad) * r,
      cx + Math.cos(rad) * r,
      cy + Math.sin(rad) * r
    );
  }
  for (const s of sortStops(fill.stops)) {
    grad.addColorStop(s.offset, fillToCss({ type: "solid", color: s.color, opacity: s.opacity }));
  }
  ctx.fillStyle = grad;
  ctx.fillRect(x, y, w, h);
}

function fitAspectBox(
  img: HTMLImageElement,
  maxW: number,
  maxH: number
): { drawW: number; drawH: number } {
  const nw = img.naturalWidth || 1000;
  const nh = img.naturalHeight || 1000;
  const scale = Math.min(maxW / nw, maxH / nh);
  return { drawW: nw * scale, drawH: nh * scale };
}

export async function renderFrameToPngBlob(
  frame: CanvasFrame,
  rawSvg: string,
  scaleFactor = 2
): Promise<Blob> {
  const width = Math.max(16, Math.round(frame.width * scaleFactor));
  const height = Math.max(16, Math.round(frame.height * scaleFactor));
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas 2D context unavailable");

  fillCanvasRect(ctx, frame, 0, 0, width, height);

  const styledSvg = renderStyledSvg(rawSvg, frame.markFill, `exp-${frame.id}`, null, frame.layerFills);
  const img = await loadSvgImage(styledSvg);

  const pad = Math.min(width, height) * 0.1;
  const maxW = width - pad * 2;
  const maxH = height - pad * 2;
  const targetW = frame.scalePreset === "fit" ? maxW : Math.min(frame.scalePreset * scaleFactor, maxW);
  const targetH = frame.scalePreset === "fit" ? maxH : Math.min(frame.scalePreset * scaleFactor, maxH);
  const { drawW, drawH } = fitAspectBox(img, targetW, targetH);
  const dx = (width - drawW) / 2;
  const dy = (height - drawH) / 2;
  ctx.drawImage(img, dx, dy, drawW, drawH);

  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("PNG export failed"));
    }, "image/png");
  });
}

export function exportFrameSvg(frame: CanvasFrame, rawSvg: string): void {
  const svg = renderStyledSvg(rawSvg, frame.markFill, `svg-${frame.id}`, frame.surfaceFill, frame.layerFills);
  const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
  triggerDownload(blob, `${safeFilename(frame.name)}.svg`);
}

export async function exportFramePng(frame: CanvasFrame, rawSvg: string): Promise<void> {
  const blob = await renderFrameToPngBlob(frame, rawSvg, 2);
  triggerDownload(blob, `${safeFilename(frame.name)}.png`);
}

export async function exportFramesZip(
  frames: CanvasFrame[],
  svgByCandidate: Record<string, string>,
  zipName = "brandspec-frames.zip"
): Promise<void> {
  const zip = new JSZip();
  const used = new Map<string, number>();

  for (const frame of frames) {
    const rawSvg = svgByCandidate[frame.candidateId];
    if (!rawSvg) continue;
    const base = safeFilename(frame.name);
    const count = used.get(base) ?? 0;
    used.set(base, count + 1);
    const stem = count === 0 ? base : `${base}-${count + 1}`;

    const styledSvg = renderStyledSvg(
      rawSvg,
      frame.markFill,
      `zip-${frame.id}`,
      frame.surfaceFill,
      frame.layerFills
    );
    zip.file(`${stem}.svg`, styledSvg);
    const pngBlob = await renderFrameToPngBlob(frame, rawSvg, 2);
    zip.file(`${stem}.png`, pngBlob);
  }

  const out = await zip.generateAsync({ type: "blob" });
  triggerDownload(out, zipName);
}

export async function exportBentoPng(
  items: BentoItem[],
  framesById: Record<string, CanvasFrame>,
  svgByCandidate: Record<string, string>
): Promise<void> {
  const cols = 4;
  const cell = 280;
  const gap = 20;
  const pad = 32;

  const occupied = new Set<string>();
  const placements: Array<{ item: BentoItem; col: number; row: number; wSpan: number; hSpan: number }> = [];

  for (const item of items) {
    if (!framesById[item.frameId]) continue;
    const [wSpan, hSpan] = item.span.split("x").map(Number);
    let placed = false;
    for (let r = 0; !placed && r < 40; r++) {
      for (let c = 0; !placed && c <= cols - wSpan; c++) {
        let fits = true;
        for (let dr = 0; dr < hSpan && fits; dr++) {
          for (let dc = 0; dc < wSpan && fits; dc++) {
            if (occupied.has(`${c + dc},${r + dr}`)) fits = false;
          }
        }
        if (fits) {
          for (let dr = 0; dr < hSpan; dr++) {
            for (let dc = 0; dc < wSpan; dc++) {
              occupied.add(`${c + dc},${r + dr}`);
            }
          }
          placements.push({ item, col: c, row: r, wSpan, hSpan });
          placed = true;
        }
      }
    }
  }

  const maxRow = placements.reduce((acc, p) => Math.max(acc, p.row + p.hSpan), 1);
  const width = pad * 2 + cols * cell + (cols - 1) * gap;
  const height = pad * 2 + maxRow * cell + (maxRow - 1) * gap;

  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  ctx.fillStyle = "#0b0c0e";
  ctx.fillRect(0, 0, width, height);

  for (const p of placements) {
    const frame = framesById[p.item.frameId];
    const rawSvg = svgByCandidate[frame.candidateId];
    const x = pad + p.col * (cell + gap);
    const y = pad + p.row * (cell + gap);
    const w = p.wSpan * cell + (p.wSpan - 1) * gap;
    const h = p.hSpan * cell + (p.hSpan - 1) * gap;

    ctx.save();
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, 16);
    ctx.clip();
    fillCanvasRect(ctx, frame, x, y, w, h);

    if (rawSvg) {
      const styled = renderStyledSvg(rawSvg, frame.markFill, `bento-${frame.id}`, null, frame.layerFills);
      const img = await loadSvgImage(styled);
      const { drawW, drawH } = fitAspectBox(img, w * 0.72, h * 0.62);
      ctx.drawImage(img, x + (w - drawW) / 2, y + (h - drawH) / 2, drawW, drawH);
    }

    ctx.restore();
    ctx.strokeStyle = "#26282e";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, 16);
    ctx.stroke();
  }

  canvas.toBlob((blob) => {
    if (blob) triggerDownload(blob, "brandspec-bento.png");
  }, "image/png");
}
