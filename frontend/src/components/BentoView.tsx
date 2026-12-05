import React, { useMemo, useState } from "react";
import { Check, ChevronDown, Download, Maximize2, Search, X } from "lucide-react";
import type { BentoItem, BentoSpan, CanvasFrame } from "../types";
import { fillToCss } from "../utils/color";
import { renderStyledSvg } from "../utils/svg";

interface BentoViewProps {
  frames: CanvasFrame[];
  items: BentoItem[];
  svgByCandidate: Record<string, string>;
  onChangeItems: (next: BentoItem[]) => void;
  onExportPng: () => void;
}

const SPAN_CYCLE: BentoSpan[] = ["1x1", "2x1", "1x2", "2x2"];

export const BentoView: React.FC<BentoViewProps> = ({
  frames,
  items,
  svgByCandidate,
  onChangeItems,
  onExportPng,
}) => {
  const [pickerOpen, setPickerOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [draggedId, setDraggedId] = useState<string | null>(null);
  const [dragOverId, setDragOverId] = useState<string | null>(null);

  const framesById = useMemo(() => {
    const map: Record<string, CanvasFrame> = {};
    for (const f of frames) map[f.id] = f;
    return map;
  }, [frames]);

  const includedSet = useMemo(() => new Set(items.map((i) => i.frameId)), [items]);

  const filteredFrames = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return frames;
    return frames.filter((f) => f.name.toLowerCase().includes(q));
  }, [frames, query]);

  const toggleFrame = (frameId: string) => {
    if (includedSet.has(frameId)) {
      onChangeItems(items.filter((i) => i.frameId !== frameId));
    } else {
      const f = framesById[frameId];
      const defaultSpan: BentoSpan =
        f && f.width > f.height * 1.4 ? "2x1" : f && f.height > f.width * 1.4 ? "1x2" : "1x1";
      onChangeItems([...items, { frameId, span: defaultSpan }]);
    }
  };

  const cycleSpan = (frameId: string) => {
    onChangeItems(
      items.map((item) => {
        if (item.frameId !== frameId) return item;
        const idx = SPAN_CYCLE.indexOf(item.span);
        return { ...item, span: SPAN_CYCLE[(idx + 1) % SPAN_CYCLE.length] };
      })
    );
  };

  const removeCard = (frameId: string) => {
    onChangeItems(items.filter((i) => i.frameId !== frameId));
  };

  const handleDrop = (targetId: string) => {
    if (!draggedId || draggedId === targetId) return;
    const fromIdx = items.findIndex((i) => i.frameId === draggedId);
    const toIdx = items.findIndex((i) => i.frameId === targetId);
    if (fromIdx < 0 || toIdx < 0) return;
    const next = [...items];
    const [moved] = next.splice(fromIdx, 1);
    next.splice(toIdx, 0, moved);
    onChangeItems(next);
    setDraggedId(null);
    setDragOverId(null);
  };

  const visibleItems = items.filter((i) => Boolean(framesById[i.frameId]));

  return (
    <section className="bento-view">
      <div className="bento-toolbar">
        <div className="bento-picker-wrap">
          <button
            type="button"
            className={`bento-trigger ${pickerOpen ? "is-open" : ""}`}
            onClick={() => setPickerOpen((v) => !v)}
          >
            <span>
              Frames ({visibleItems.length}/{frames.length})
            </span>
            <ChevronDown size={13} />
          </button>

          {pickerOpen && (
            <div className="bento-popover">
              <div className="bento-search">
                <Search size={12} />
                <input
                  type="text"
                  placeholder="Filter frames..."
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  autoFocus
                />
              </div>
              <div className="bento-popover-list">
                {filteredFrames.map((frame) => {
                  const checked = includedSet.has(frame.id);
                  return (
                    <button
                      key={frame.id}
                      type="button"
                      className={`bento-check-row ${checked ? "is-checked" : ""}`}
                      onClick={() => toggleFrame(frame.id)}
                    >
                      <span className="bento-checkbox">{checked && <Check size={10} />}</span>
                      <span className="bento-check-name">{frame.name}</span>
                      <span className="bento-check-dim tabular">
                        {Math.round(frame.width)}x{Math.round(frame.height)}
                      </span>
                    </button>
                  );
                })}
                {filteredFrames.length === 0 && (
                  <div className="empty-hint">No matching frames</div>
                )}
              </div>
            </div>
          )}
        </div>

        <div className="bento-toolbar-right">
          <span className="bento-hint">Drag cards to reorder</span>
          <button
            type="button"
            className="btn-secondary"
            disabled={visibleItems.length === 0}
            onClick={onExportPng}
          >
            <Download size={13} />
            <span>Export PNG</span>
          </button>
        </div>
      </div>

      {visibleItems.length === 0 ? (
        <div className="bento-empty">
          No frames selected for Bento preview. Open Frames above to add cards.
        </div>
      ) : (
        <div className="bento-grid">
          {visibleItems.map((item) => {
            const frame = framesById[item.frameId];
            const rawSvg = svgByCandidate[frame.candidateId] ?? "";
            const styledSvg = renderStyledSvg(rawSvg, frame.markFill, `bento-${frame.id}`, null);
            return (
              <div
                key={item.frameId}
                className={`bento-card span-${item.span} ${
                  draggedId === item.frameId ? "is-dragging" : ""
                } ${dragOverId === item.frameId ? "is-drag-over" : ""}`}
                style={{ background: fillToCss(frame.surfaceFill) }}
                draggable
                onDragStart={() => setDraggedId(item.frameId)}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOverId(item.frameId);
                }}
                onDragLeave={() => setDragOverId((cur) => (cur === item.frameId ? null : cur))}
                onDrop={(e) => {
                  e.preventDefault();
                  handleDrop(item.frameId);
                }}
                onDragEnd={() => {
                  setDraggedId(null);
                  setDragOverId(null);
                }}
              >
                <div className="bento-card-actions">
                  <button
                    type="button"
                    className="bento-card-btn"
                    title={`Resize card (${item.span})`}
                    onClick={() => cycleSpan(item.frameId)}
                  >
                    <Maximize2 size={11} />
                    <span>{item.span}</span>
                  </button>
                  <button
                    type="button"
                    className="bento-card-btn"
                    title="Remove from Bento"
                    onClick={() => removeCard(item.frameId)}
                  >
                    <X size={12} />
                  </button>
                </div>

                <div className="bento-card-body">
                  <div
                    className="bento-svg-wrap"
                    dangerouslySetInnerHTML={{ __html: styledSvg }}
                  />
                </div>

                <div className="bento-card-meta">
                  <span>{frame.name}</span>
                  <span className="tabular">
                    {Math.round(frame.width)} × {Math.round(frame.height)}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
};
