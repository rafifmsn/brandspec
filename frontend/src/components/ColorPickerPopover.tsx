import React, { useEffect, useMemo, useRef, useState } from "react";
import { RiCloseLine, RiDeleteBinLine, RiResetLeftLine } from "./RemixIcons";
import { Button, Card, TabsList, TabsTrigger } from "./starwind";
import type { FillValue, GradientKind, GradientStop } from "../types";
import {
  clamp,
  fillToCss,
  hexToRgb,
  hsvToRgb,
  interpolateGradientColor,
  makeDefaultGradient,
  normalizeHex,
  rgbToHex,
  rgbToHsv,
  sortStops,
} from "../utils/color";

interface ColorPickerPopoverProps {
  title: string;
  value: FillValue;
  allowReset?: boolean;
  resetTitle?: string;
  onReset?: () => void;
  onBeforeChange?: () => void;
  onChange: (next: FillValue) => void;
  onClose: () => void;
}

export const ColorPickerPopover: React.FC<ColorPickerPopoverProps> = ({
  title,
  value,
  allowReset,
  resetTitle = "Reset to compiled fill",
  onReset,
  onBeforeChange,
  onChange,
  onClose,
}) => {
  const [selectedStopId, setSelectedStopId] = useState<string | null>(() =>
    value.type === "gradient" ? (value.stops[0]?.id ?? null) : null
  );
  const [hexDraft, setHexDraft] = useState("");
  const barRef = useRef<HTMLDivElement | null>(null);
  const spectrumRef = useRef<HTMLDivElement | null>(null);
  const hueRef = useRef<HTMLDivElement | null>(null);
  const alphaRef = useRef<HTMLDivElement | null>(null);

  const activeStop: GradientStop | null = useMemo(() => {
    if (value.type !== "gradient") return null;
    if (!selectedStopId) return value.stops[0] ?? null;
    return value.stops.find((s) => s.id === selectedStopId) ?? value.stops[0] ?? null;
  }, [value, selectedStopId]);

  const currentColor =
    value.type === "solid"
      ? value.color
      : activeStop?.color ?? value.stops[0]?.color ?? "#3b82f6";
  const currentOpacity =
    value.type === "solid"
      ? value.opacity
      : activeStop?.opacity ?? value.stops[0]?.opacity ?? 1;

  const hsv = useMemo(() => {
    const { r, g, b } = hexToRgb(currentColor);
    return rgbToHsv(r, g, b);
  }, [currentColor]);

  useEffect(() => {
    setHexDraft(normalizeHex(currentColor).toUpperCase());
  }, [currentColor]);

  useEffect(() => {
    if (value.type === "gradient") {
      if (!selectedStopId || !value.stops.some((s) => s.id === selectedStopId)) {
        setSelectedStopId(value.stops[0]?.id ?? null);
      }
    } else if (selectedStopId !== null) {
      setSelectedStopId(null);
    }
  }, [value, selectedStopId]);

  const latestRef = useRef({ value, selectedStopId, hsv, currentColor, currentOpacity, onChange });
  latestRef.current = { value, selectedStopId, hsv, currentColor, currentOpacity, onChange };

  const emitColor = (hex: string, opacity?: number) => {
    const {
      value: curVal,
      selectedStopId: curStopId,
      currentColor: fallbackColor,
      currentOpacity: fallbackOp,
      onChange: emit,
    } = latestRef.current;
    const clean = normalizeHex(hex, fallbackColor);
    const alpha = clamp(opacity ?? fallbackOp, 0, 1);
    if (curVal.type === "solid") {
      emit({ type: "solid", color: clean, opacity: alpha });
      return;
    }
    const targetId = curStopId ?? curVal.stops[0]?.id;
    if (!targetId) return;
    emit({
      ...curVal,
      stops: curVal.stops.map((s) =>
        s.id === targetId ? { ...s, color: clean, opacity: alpha } : s
      ),
    });
  };

  const updateCurrentColor = (hex: string, opacity = currentOpacity) => {
    onBeforeChange?.();
    emitColor(hex, opacity);
  };

  const switchMode = (mode: "solid" | "gradient") => {
    if (mode === value.type) return;
    onBeforeChange?.();
    if (mode === "solid") {
      onChange({ type: "solid", color: currentColor, opacity: currentOpacity });
      setSelectedStopId(null);
    } else {
      const grad = makeDefaultGradient(currentColor, "linear");
      onChange(grad);
      if (grad.type === "gradient") {
        setSelectedStopId(grad.stops[0]?.id ?? null);
      }
    }
  };

  const switchGradientKind = (gradientType: GradientKind) => {
    if (value.type !== "gradient") return;
    if ((value.gradientType ?? "linear") === gradientType) return;
    onBeforeChange?.();
    onChange({ ...value, gradientType });
  };

  const canDeleteStop =
    value.type === "gradient" && selectedStopId !== null && value.stops.length > 2;

  const deleteSelectedStop = () => {
    if (!canDeleteStop || value.type !== "gradient") return;
    onBeforeChange?.();
    const remaining = value.stops.filter((s) => s.id !== selectedStopId);
    onChange({ ...value, stops: remaining });
    setSelectedStopId(remaining[0]?.id ?? null);
  };

  const handleGradientBarClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (value.type !== "gradient" || !barRef.current) return;
    if ((e.target as HTMLElement).dataset.stopHandle) return;
    onBeforeChange?.();
    const rect = barRef.current.getBoundingClientRect();
    const offset = clamp((e.clientX - rect.left) / rect.width, 0, 1);
    const interp = interpolateGradientColor(value.stops, offset);
    const newId = `s-${Date.now()}-${Math.round(offset * 100)}`;
    const nextStops = sortStops([
      ...value.stops,
      { id: newId, offset: Number(offset.toFixed(3)), color: interp.color, opacity: interp.opacity },
    ]);
    onChange({ ...value, stops: nextStops });
    setSelectedStopId(newId);
  };

  const startDragStop = (stopId: string, e: React.PointerEvent<HTMLButtonElement>) => {
    e.stopPropagation();
    e.preventDefault();
    setSelectedStopId(stopId);
    const bar = barRef.current;
    if (!bar || value.type !== "gradient") return;
    onBeforeChange?.();

    const move = (ev: PointerEvent) => {
      const curVal = latestRef.current.value;
      if (curVal.type !== "gradient") return;
      const rect = bar.getBoundingClientRect();
      const offset = clamp((ev.clientX - rect.left) / rect.width, 0, 1);
      latestRef.current.onChange({
        ...curVal,
        stops: curVal.stops.map((s) =>
          s.id === stopId ? { ...s, offset: Number(offset.toFixed(3)) } : s
        ),
      });
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const startSpectrumDrag = (e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    const box = spectrumRef.current;
    if (!box) return;
    onBeforeChange?.();
    const apply = (clientX: number, clientY: number) => {
      const rect = box.getBoundingClientRect();
      const s = clamp((clientX - rect.left) / rect.width, 0, 1);
      const v = clamp(1 - (clientY - rect.top) / rect.height, 0, 1);
      const { r, g, b } = hsvToRgb(latestRef.current.hsv.h, s, v);
      emitColor(rgbToHex(r, g, b));
    };
    apply(e.clientX, e.clientY);
    const move = (ev: PointerEvent) => apply(ev.clientX, ev.clientY);
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const startHueDrag = (e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    const track = hueRef.current;
    if (!track) return;
    onBeforeChange?.();
    const apply = (clientX: number) => {
      const rect = track.getBoundingClientRect();
      const h = clamp(((clientX - rect.left) / rect.width) * 360, 0, 359.9);
      const curHsv = latestRef.current.hsv;
      const sat = curHsv.s < 0.02 ? 1 : curHsv.s;
      const val = curHsv.v < 0.02 ? 1 : curHsv.v;
      const { r, g, b } = hsvToRgb(h, sat, val);
      emitColor(rgbToHex(r, g, b));
    };
    apply(e.clientX);
    const move = (ev: PointerEvent) => apply(ev.clientX);
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const startAlphaDrag = (e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    const track = alphaRef.current;
    if (!track) return;
    onBeforeChange?.();
    const apply = (clientX: number) => {
      const rect = track.getBoundingClientRect();
      const a = clamp((clientX - rect.left) / rect.width, 0, 1);
      emitColor(latestRef.current.currentColor, Number(a.toFixed(2)));
    };
    apply(e.clientX);
    const move = (ev: PointerEvent) => apply(ev.clientX);
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const hueHex = useMemo(() => {
    const { r, g, b } = hsvToRgb(hsv.h, 1, 1);
    return rgbToHex(r, g, b);
  }, [hsv.h]);

  const gradientBarCss = useMemo(() => {
    if (value.type !== "gradient") return "";
    return fillToCss({ ...value, gradientType: "linear", angle: 90 });
  }, [value]);

  const gradientKind: GradientKind =
    value.type === "gradient" ? (value.gradientType ?? "linear") : "linear";

  return (
    <Card
      variant="popover"
      className="picker-popover"
      role="dialog"
      aria-label={title}
      onKeyDown={(e) => {
        if ((e.key === "Delete" || e.key === "Backspace") && canDeleteStop) {
          if ((e.target as HTMLElement).tagName !== "INPUT") {
            e.preventDefault();
            deleteSelectedStop();
          }
        }
      }}
    >
      <div className="picker-head">
        <span className="picker-title">{title}</span>
        <div className="picker-head-actions">
          {allowReset && onReset && (
            <Button
              variant="ghost"
              size="icon-xs"
              title={resetTitle}
              onClick={onReset}
            >
              <RiResetLeftLine size={13} />
            </Button>
          )}
          <Button variant="ghost" size="icon-xs" title="Close" onClick={onClose}>
            <RiCloseLine size={15} />
          </Button>
        </div>
      </div>

      <TabsList variant="segmented" className="grid-cols-2">
        <TabsTrigger
          variant="segmented"
          active={value.type === "solid"}
          onClick={() => switchMode("solid")}
        >
          Solid
        </TabsTrigger>
        <TabsTrigger
          variant="segmented"
          active={value.type === "gradient"}
          onClick={() => switchMode("gradient")}
        >
          Gradient
        </TabsTrigger>
      </TabsList>

      {value.type === "gradient" && (
        <div className="gradient-controls">
          <TabsList variant="segmented" className="grid-cols-2">
            <TabsTrigger
              variant="segmented"
              active={gradientKind === "linear"}
              onClick={() => switchGradientKind("linear")}
            >
              Linear
            </TabsTrigger>
            <TabsTrigger
              variant="segmented"
              active={gradientKind === "radial"}
              onClick={() => switchGradientKind("radial")}
            >
              Radial
            </TabsTrigger>
          </TabsList>

          <div
            ref={barRef}
            className="gradient-bar"
            style={{ background: gradientBarCss }}
            title="Click to add a color stop; drag stops to reposition"
            onClick={handleGradientBarClick}
          >
            {value.stops.map((stop) => {
              const isSelected = stop.id === selectedStopId;
              return (
                <button
                  key={stop.id}
                  type="button"
                  data-stop-handle="true"
                  className={`gradient-stop ${isSelected ? "is-selected" : ""}`}
                  style={{
                    left: `${clamp(stop.offset * 100, 0, 100)}%`,
                    backgroundColor: stop.color,
                  }}
                  title={`Stop ${Math.round(stop.offset * 100)}%`}
                  onPointerDown={(e) => startDragStop(stop.id, e)}
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelectedStopId(stop.id);
                  }}
                />
              );
            })}
          </div>

          <div className={gradientKind === "linear" ? "gradient-meta-row" : "gradient-meta-single"}>
            {gradientKind === "linear" && (
              <label className="prop-field compact">
                <span className="prop-label">Angle</span>
                <input
                  type="number"
                  className="prop-input tabular"
                  min={0}
                  max={360}
                  value={Math.round(value.angle)}
                  onChange={(e) => {
                    const deg = Number(e.target.value);
                    if (!Number.isNaN(deg)) {
                      onBeforeChange?.();
                      onChange({ ...value, angle: ((deg % 360) + 360) % 360 });
                    }
                  }}
                />
              </label>
            )}
            <Button
              variant="outline"
              size="xs"
              className="h-7 hover:border-error hover:text-error"
              disabled={!canDeleteStop}
              title={
                canDeleteStop
                  ? "Delete selected stop"
                  : "Select a stop (minimum 2 stops required)"
              }
              onClick={deleteSelectedStop}
            >
              <RiDeleteBinLine size={12} />
              <span>Delete stop</span>
            </Button>
          </div>
        </div>
      )}

      <div
        ref={spectrumRef}
        className="spectrum-box"
        style={{ backgroundColor: hueHex }}
        onPointerDown={startSpectrumDrag}
      >
        <div className="spectrum-white" />
        <div className="spectrum-black" />
        <span
          className="spectrum-thumb"
          style={{
            left: `${hsv.s * 100}%`,
            top: `${(1 - hsv.v) * 100}%`,
          }}
        />
      </div>

      <div ref={hueRef} className="hue-slider" onPointerDown={startHueDrag}>
        <span className="slider-thumb" style={{ left: `${(hsv.h / 360) * 100}%` }} />
      </div>

      <div ref={alphaRef} className="alpha-slider" onPointerDown={startAlphaDrag}>
        <div
          className="alpha-overlay"
          style={{ background: `linear-gradient(90deg, transparent, ${currentColor})` }}
        />
        <span className="slider-thumb" style={{ left: `${currentOpacity * 100}%` }} />
      </div>

      <div className="prop-grid-2">
        <label className="prop-field">
          <span className="prop-label">Hex</span>
          <input
            type="text"
            className="prop-input tabular"
            value={hexDraft}
            maxLength={7}
            onChange={(e) => {
              const raw = e.target.value;
              setHexDraft(raw);
              if (/^#?[0-9a-fA-F]{6}$/.test(raw.trim())) {
                updateCurrentColor(raw);
              }
            }}
            onBlur={() => setHexDraft(normalizeHex(currentColor).toUpperCase())}
          />
        </label>
        <label className="prop-field">
          <span className="prop-label">Alpha</span>
          <input
            type="number"
            className="prop-input tabular"
            min={0}
            max={100}
            value={Math.round(currentOpacity * 100)}
            onChange={(e) => {
              const pct = clamp(Number(e.target.value) || 0, 0, 100);
              updateCurrentColor(currentColor, pct / 100);
            }}
          />
        </label>
      </div>
    </Card>
  );
};
