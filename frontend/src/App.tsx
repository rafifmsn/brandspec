import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Archive,
  Check,
  CopyPlus,
  Download,
  Frame as FrameIcon,
  Grid,
  Hand,
  HelpCircle,
  MapPin,
  MousePointer2,
  Redo2,
  Search,
  Trash2,
  Undo2,
} from "lucide-react";
import type {
  BentoItem,
  CanvasFrame,
  Candidate,
  FillValue,
  FrameOverride,
  InspectorTab,
  LeftTab,
  PinItem,
  ReviewStatus,
  ScalePreset,
  SessionPayload,
  StudioPersisted,
  ToolMode,
  ViewMode,
} from "./types";
import { fillOpacityPercent, fillSummaryLabel, fillToCss } from "./utils/color";
import {
  exportBentoPng,
  exportFramePng,
  exportFrameSvg,
  exportFramesZip,
} from "./utils/export";
import { framePctToGrid, renderStyledSvg } from "./utils/svg";
import { BentoView } from "./components/BentoView";
import { ColorPickerPopover } from "./components/ColorPickerPopover";

const HELP_URL = "https://github.com/rafifmsn/brandspec/blob/main/docs/studio.md";

const DEFAULT_SURFACE_FILL: FillValue = {
  type: "solid",
  color: "#ffffff",
  opacity: 1,
};

function buildDefaultFrames(candidates: Candidate[]): CanvasFrame[] {
  const startX = 360;
  const startY = 120;
  const gap = 48;
  const size = 340;
  return candidates.map((cand, idx) => ({
    id: `frame-${cand.id}`,
    candidateId: cand.id,
    name: cand.meta?.name || cand.label || `Mark ${idx + 1}`,
    x: startX + idx * (size + gap),
    y: startY,
    width: size,
    height: size,
    scalePreset: "fit",
    showGrid: false,
    surfaceFill: { ...DEFAULT_SURFACE_FILL },
    markFill: null,
  }));
}

function buildDefaultBento(frames: CanvasFrame[]): BentoItem[] {
  return frames.map((f, idx) => ({
    frameId: f.id,
    span: idx === 0 ? "2x2" : "1x1",
  }));
}

type ResizeHandle = "tl" | "tr" | "bl" | "br";

export const App: React.FC = () => {
  const [session, setSession] = useState<SessionPayload | null>(null);
  const [activeRoundKey, setActiveRoundKey] = useState<string>("current");
  const [framesByRound, setFramesByRound] = useState<Record<string, CanvasFrame[]>>({});
  const [bentoByRound, setBentoByRound] = useState<Record<string, BentoItem[]>>({});
  const [svgCache, setSvgCache] = useState<Record<string, string>>({});

  const [viewMode, setViewMode] = useState<ViewMode>("canvas");
  const [leftTab, setLeftTab] = useState<LeftTab>("frames");
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("design");
  const [tool, setTool] = useState<ToolMode>("select");
  const [spacePressed, setSpacePressed] = useState(false);

  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [frameQuery, setFrameQuery] = useState("");

  const [pickerTarget, setPickerTarget] = useState<"surface" | "mark" | null>(null);

  const [status, setStatus] = useState<ReviewStatus>("revise");
  const [roundMessage, setRoundMessage] = useState("");
  const [pins, setPins] = useState<PinItem[]>([]);
  const [activePinId, setActivePinId] = useState<number | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [waitClosedDesc, setWaitClosedDesc] = useState<string | null>(null);

  const [historyByRound, setHistoryByRound] = useState<
    Record<string, { past: CanvasFrame[][]; future: CanvasFrame[][] }>
  >({});

  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [scale, setScale] = useState(1);
  const [isPanning, setIsPanning] = useState(false);

  const viewportRef = useRef<HTMLDivElement | null>(null);
  const saveTimerRef = useRef<number | null>(null);
  const hydratedRef = useRef(false);

  const roundPages = useMemo(() => {
    if (!session) return [];
    const pages: Array<{ key: string; round: number; label: string; candidates: Candidate[]; readOnly: boolean }> = [
      {
        key: "current",
        round: session.round,
        label: `Round ${String(session.round).padStart(2, "0")}`,
        candidates: session.candidates,
        readOnly: false,
      },
    ];
    for (const grp of session.round_groups) {
      pages.push({
        key: `round-${grp.round}`,
        round: grp.round,
        label: `Round ${String(grp.round).padStart(2, "0")}`,
        candidates: grp.candidates,
        readOnly: true,
      });
    }
    return pages;
  }, [session]);

  const activePage = useMemo(
    () => roundPages.find((p) => p.key === activeRoundKey) ?? roundPages[0] ?? null,
    [roundPages, activeRoundKey]
  );

  const activeCandidatesById = useMemo(() => {
    const map: Record<string, Candidate> = {};
    for (const c of activePage?.candidates ?? []) {
      map[c.id] = c;
    }
    return map;
  }, [activePage]);

  const activeFrames = useMemo(
    () => framesByRound[activeRoundKey] ?? [],
    [framesByRound, activeRoundKey]
  );

  const activeBento = useMemo(
    () => bentoByRound[activeRoundKey] ?? [],
    [bentoByRound, activeRoundKey]
  );

  const primaryFrame = useMemo(() => {
    if (selectedIds.length === 0) return null;
    return activeFrames.find((f) => f.id === selectedIds[0]) ?? null;
  }, [activeFrames, selectedIds]);

  const selectedFrames = useMemo(
    () => activeFrames.filter((f) => selectedIds.includes(f.id)),
    [activeFrames, selectedIds]
  );

  const filteredSidebarFrames = useMemo(() => {
    const q = frameQuery.trim().toLowerCase();
    if (!q) return activeFrames;
    return activeFrames.filter((f) => f.name.toLowerCase().includes(q));
  }, [activeFrames, frameQuery]);

  const loadSession = useCallback(async () => {
    const resp = await fetch("/api/session");
    if (!resp.ok) return;
    const data: SessionPayload = await resp.json();
    setSession(data);

    const savedFrames = data.studio?.framesByRound ?? {};
    const savedBento = data.studio?.bentoByRound ?? {};

    const nextFrames: Record<string, CanvasFrame[]> = { ...savedFrames };
    const nextBento: Record<string, BentoItem[]> = { ...savedBento };

    const validCurrentCids = new Set(data.candidates.map((c) => c.id));
    const existingCurrent = (nextFrames["current"] ?? []).filter((f) =>
      validCurrentCids.has(f.candidateId)
    );
    nextFrames["current"] =
      existingCurrent.length > 0 ? existingCurrent : buildDefaultFrames(data.candidates);
    if (!nextBento["current"] || nextBento["current"].length === 0) {
      nextBento["current"] = buildDefaultBento(nextFrames["current"]);
    }

    for (const grp of data.round_groups) {
      const key = `round-${grp.round}`;
      if (!nextFrames[key] || nextFrames[key].length === 0) {
        nextFrames[key] = buildDefaultFrames(grp.candidates);
      }
      if (!nextBento[key] || nextBento[key].length === 0) {
        nextBento[key] = buildDefaultBento(nextFrames[key]);
      }
    }

    setFramesByRound(nextFrames);
    setBentoByRound(nextBento);
    setSelectedIds((prev) =>
      prev.length > 0 ? prev : nextFrames["current"][0] ? [nextFrames["current"][0].id] : []
    );
    hydratedRef.current = true;
  }, []);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  useEffect(() => {
    if (!activePage) return;
    for (const cand of activePage.candidates) {
      if (svgCache[cand.id]) continue;
      fetch(cand.files.logo_svg)
        .then((r) => (r.ok ? r.text() : ""))
        .then((markup) => {
          if (!markup) return;
          setSvgCache((prev) => (prev[cand.id] ? prev : { ...prev, [cand.id]: markup }));
        })
        .catch(() => {});
    }
  }, [activePage, svgCache]);

  const schedulePersist = useCallback(
    (nextFrames: Record<string, CanvasFrame[]>, nextBento: Record<string, BentoItem[]>) => {
      if (!hydratedRef.current) return;
      if (saveTimerRef.current !== null) {
        window.clearTimeout(saveTimerRef.current);
      }
      saveTimerRef.current = window.setTimeout(() => {
        const body: StudioPersisted = {
          framesByRound: nextFrames,
          bentoByRound: nextBento,
        };
        fetch("/api/studio", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }).catch(() => {});
      }, 350);
    },
    []
  );

  const updateActiveFrames = useCallback(
    (updater: (prev: CanvasFrame[]) => CanvasFrame[]) => {
      setFramesByRound((prev) => {
        const cur = prev[activeRoundKey] ?? [];
        const updated = updater(cur);
        const next = { ...prev, [activeRoundKey]: updated };
        schedulePersist(next, bentoByRound);
        return next;
      });
    },
    [activeRoundKey, bentoByRound, schedulePersist]
  );

  const updateActiveBento = useCallback(
    (nextItems: BentoItem[]) => {
      setBentoByRound((prev) => {
        const next = { ...prev, [activeRoundKey]: nextItems };
        schedulePersist(framesByRound, next);
        return next;
      });
    },
    [activeRoundKey, framesByRound, schedulePersist]
  );

  const framesByRoundRef = useRef(framesByRound);
  framesByRoundRef.current = framesByRound;

  const pushUndoSnapshot = useCallback(() => {
    const cur = framesByRoundRef.current[activeRoundKey] ?? [];
    const snapshot = structuredClone(cur);
    setHistoryByRound((prev) => {
      const entry = prev[activeRoundKey] ?? { past: [], future: [] };
      const past = [...entry.past.slice(-49), snapshot];
      return { ...prev, [activeRoundKey]: { past, future: [] } };
    });
  }, [activeRoundKey]);

  const activeHistory = historyByRound[activeRoundKey] ?? { past: [], future: [] };
  const canUndo = activeHistory.past.length > 0;
  const canRedo = activeHistory.future.length > 0;

  const handleUndo = useCallback(() => {
    const entry = historyByRound[activeRoundKey];
    if (!entry || entry.past.length === 0) return;
    const previous = entry.past[entry.past.length - 1];
    const current = structuredClone(framesByRoundRef.current[activeRoundKey] ?? []);
    setHistoryByRound((prev) => {
      const curEntry = prev[activeRoundKey];
      if (!curEntry || curEntry.past.length === 0) return prev;
      return {
        ...prev,
        [activeRoundKey]: {
          past: curEntry.past.slice(0, -1),
          future: [current, ...curEntry.future.slice(0, 49)],
        },
      };
    });
    setFramesByRound((prev) => {
      const next = { ...prev, [activeRoundKey]: previous };
      schedulePersist(next, bentoByRound);
      return next;
    });
  }, [activeRoundKey, historyByRound, bentoByRound, schedulePersist]);

  const handleRedo = useCallback(() => {
    const entry = historyByRound[activeRoundKey];
    if (!entry || entry.future.length === 0) return;
    const nextFrames = entry.future[0];
    const current = structuredClone(framesByRoundRef.current[activeRoundKey] ?? []);
    setHistoryByRound((prev) => {
      const curEntry = prev[activeRoundKey];
      if (!curEntry || curEntry.future.length === 0) return prev;
      return {
        ...prev,
        [activeRoundKey]: {
          past: [...curEntry.past.slice(-49), current],
          future: curEntry.future.slice(1),
        },
      };
    });
    setFramesByRound((prev) => {
      const next = { ...prev, [activeRoundKey]: nextFrames };
      schedulePersist(next, bentoByRound);
      return next;
    });
  }, [activeRoundKey, historyByRound, bentoByRound, schedulePersist]);

  const duplicateOrAddFrame = useCallback(() => {
    const source = primaryFrame ?? activeFrames[0];
    if (!source) return;
    pushUndoSnapshot();
    const copyId = `frame-${source.candidateId}-${Date.now()}`;
    const nextFrame: CanvasFrame = {
      ...source,
      id: copyId,
      name: `${source.name} copy`,
      x: source.x + source.width + 36,
      y: source.y,
      surfaceFill:
        source.surfaceFill.type === "solid"
          ? { ...source.surfaceFill }
          : {
              ...source.surfaceFill,
              stops: source.surfaceFill.stops.map((s) => ({ ...s })),
            },
      markFill: source.markFill
        ? source.markFill.type === "solid"
          ? { ...source.markFill }
          : { ...source.markFill, stops: source.markFill.stops.map((s) => ({ ...s })) }
        : null,
    };
    updateActiveFrames((prev) => [...prev, nextFrame]);
    setSelectedIds([copyId]);
  }, [primaryFrame, activeFrames, updateActiveFrames, pushUndoSnapshot]);

  const startRename = useCallback((frame: CanvasFrame) => {
    setRenamingId(frame.id);
    setRenameDraft(frame.name);
  }, []);

  const commitRename = useCallback(() => {
    if (!renamingId) return;
    const trimmed = renameDraft.trim();
    if (trimmed) {
      pushUndoSnapshot();
      updateActiveFrames((prev) =>
        prev.map((f) => (f.id === renamingId ? { ...f, name: trimmed } : f))
      );
    }
    setRenamingId(null);
  }, [renamingId, renameDraft, updateActiveFrames, pushUndoSnapshot]);

  const deleteSelectedFrames = useCallback(() => {
    if (selectedIds.length === 0 || activeFrames.length <= 1) return;
    const remaining = activeFrames.filter((f) => !selectedIds.includes(f.id));
    if (remaining.length === 0) return;
    pushUndoSnapshot();
    updateActiveFrames(() => remaining);
    setSelectedIds([remaining[0].id]);
    setPickerTarget(null);
  }, [selectedIds, activeFrames, updateActiveFrames, pushUndoSnapshot]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inInput =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable);

      if (e.code === "Space" && !inInput) {
        e.preventDefault();
        setSpacePressed(true);
        return;
      }

      if ((e.metaKey || e.ctrlKey) && !inInput) {
        const k = e.key.toLowerCase();
        if (k === "z" && !e.shiftKey) {
          e.preventDefault();
          handleUndo();
          return;
        }
        if (k === "y" || (k === "z" && e.shiftKey)) {
          e.preventDefault();
          handleRedo();
          return;
        }
        if (k === "r" && primaryFrame) {
          e.preventDefault();
          startRename(primaryFrame);
          return;
        }
        if (k === "0") {
          e.preventDefault();
          setPan({ x: 0, y: 0 });
          setScale(1);
          return;
        }
      }

      if (inInput) return;

      const key = e.key.toLowerCase();
      if (key === "v") setTool("select");
      else if (key === "h") setTool("hand");
      else if (key === "c") setTool("pin");
      else if (key === "f") duplicateOrAddFrame();
      else if (e.key === "F2" && primaryFrame) startRename(primaryFrame);
      else if ((e.key === "Delete" || e.key === "Backspace") && !pickerTarget) {
        deleteSelectedFrames();
      } else if (e.key === "Escape") {
        setPickerTarget(null);
        setRenamingId(null);
      }
    };

    const onKeyUp = (e: KeyboardEvent) => {
      if (e.code === "Space") setSpacePressed(false);
    };

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
    };
  }, [primaryFrame, pickerTarget, startRename, duplicateOrAddFrame, deleteSelectedFrames, handleUndo, handleRedo]);

  const effectiveTool: ToolMode = spacePressed ? "hand" : tool;

  const scaleRef = useRef(scale);
  scaleRef.current = scale;

  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      if (e.ctrlKey || e.metaKey) {
        const rect = el.getBoundingClientRect();
        const curScale = scaleRef.current;
        const factor = e.deltaY < 0 ? 1.08 : 0.92;
        const next = Math.min(3.5, Math.max(0.2, curScale * factor));
        const cx = e.clientX - rect.left;
        const cy = e.clientY - rect.top;
        setPan((prev) => ({
          x: cx - ((cx - prev.x) * next) / curScale,
          y: cy - ((cy - prev.y) * next) / curScale,
        }));
        setScale(next);
        return;
      }

      if (e.shiftKey) {
        const delta = e.deltaX !== 0 ? e.deltaX : e.deltaY;
        setPan((prev) => ({ x: prev.x - delta, y: prev.y }));
        return;
      }

      setPan((prev) => ({ x: prev.x - e.deltaX, y: prev.y - e.deltaY }));
    };

    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  const startCanvasPan = (e: React.PointerEvent) => {
    setIsPanning(true);
    const startX = e.clientX - pan.x;
    const startY = e.clientY - pan.y;
    const move = (ev: PointerEvent) => {
      setPan({ x: ev.clientX - startX, y: ev.clientY - startY });
    };
    const up = () => {
      setIsPanning(false);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const handleViewportPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button === 1 || effectiveTool === "hand") {
      startCanvasPan(e);
      return;
    }
    if (e.target === viewportRef.current || (e.target as HTMLElement).id === "canvas-world") {
      if (effectiveTool === "select") {
        setSelectedIds([]);
        setPickerTarget(null);
      }
      startCanvasPan(e);
    }
  };

  const handleFramePointerDown = (
    frame: CanvasFrame,
    e: React.PointerEvent<HTMLDivElement>
  ) => {
    e.stopPropagation();
    if (e.button === 1 || effectiveTool === "hand") {
      startCanvasPan(e);
      return;
    }

    if (effectiveTool === "pin") {
      const bodyEl = e.currentTarget.querySelector(".art-frame-body") as HTMLElement | null;
      if (!bodyEl) return;
      const rect = bodyEl.getBoundingClientRect();
      if (
        e.clientX < rect.left ||
        e.clientX > rect.right ||
        e.clientY < rect.top ||
        e.clientY > rect.bottom
      ) {
        return;
      }
      const xPct = ((e.clientX - rect.left) / rect.width) * 100;
      const yPct = ((e.clientY - rect.top) / rect.height) * 100;
      const cand = activeCandidatesById[frame.candidateId];
      const { x_grid, y_grid } = framePctToGrid(xPct, yPct, cand?.meta ?? null);

      setPins((prev) => {
        const nextId = prev.length + 1;
        setActivePinId(nextId);
        return [
          ...prev,
          {
            id: nextId,
            frame_id: frame.id,
            candidate_id: frame.candidateId,
            x_pct: Number(xPct.toFixed(2)),
            y_pct: Number(yPct.toFixed(2)),
            x_grid,
            y_grid,
            comment: "",
          },
        ];
      });
      setSelectedIds([frame.id]);
      setInspectorTab("review");
      return;
    }

    const multi = e.shiftKey || e.metaKey || e.ctrlKey;
    if (multi) {
      setSelectedIds((prev) =>
        prev.includes(frame.id) ? prev.filter((id) => id !== frame.id) : [...prev, frame.id]
      );
      return;
    }

    const movingIds = selectedIds.includes(frame.id) ? selectedIds : [frame.id];
    if (!selectedIds.includes(frame.id)) {
      setSelectedIds([frame.id]);
    }

    const startPointerX = e.clientX;
    const startPointerY = e.clientY;
    const initialPositions = new Map<string, { x: number; y: number }>();
    for (const f of activeFrames) {
      if (movingIds.includes(f.id)) {
        initialPositions.set(f.id, { x: f.x, y: f.y });
      }
    }
    let pushedUndo = false;

    const move = (ev: PointerEvent) => {
      const dx = (ev.clientX - startPointerX) / scale;
      const dy = (ev.clientY - startPointerY) / scale;
      if (!pushedUndo && (Math.abs(dx) > 1 || Math.abs(dy) > 1)) {
        pushedUndo = true;
        pushUndoSnapshot();
      }
      updateActiveFrames((prev) =>
        prev.map((f) => {
          const orig = initialPositions.get(f.id);
          if (!orig) return f;
          return { ...f, x: Math.round(orig.x + dx), y: Math.round(orig.y + dy) };
        })
      );
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const startResizeFrame = (
    frame: CanvasFrame,
    handle: ResizeHandle,
    e: React.PointerEvent<HTMLSpanElement>
  ) => {
    e.stopPropagation();
    const startX = e.clientX;
    const startY = e.clientY;
    const orig = { x: frame.x, y: frame.y, w: frame.width, h: frame.height };
    let pushedUndo = false;

    const move = (ev: PointerEvent) => {
      const dx = (ev.clientX - startX) / scale;
      const dy = (ev.clientY - startY) / scale;
      if (!pushedUndo && (Math.abs(dx) > 1 || Math.abs(dy) > 1)) {
        pushedUndo = true;
        pushUndoSnapshot();
      }
      let nx = orig.x;
      let ny = orig.y;
      let nw = orig.w;
      let nh = orig.h;

      if (handle.includes("r")) nw = Math.max(80, orig.w + dx);
      if (handle.includes("b")) nh = Math.max(80, orig.h + dy);
      if (handle.includes("l")) {
        nw = Math.max(80, orig.w - dx);
        nx = orig.x + (orig.w - nw);
      }
      if (handle.includes("t")) {
        nh = Math.max(80, orig.h - dy);
        ny = orig.y + (orig.h - nh);
      }

      updateActiveFrames((prev) =>
        prev.map((f) =>
          f.id === frame.id
            ? { ...f, x: Math.round(nx), y: Math.round(ny), width: Math.round(nw), height: Math.round(nh) }
            : f
        )
      );
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const renumberAndRemovePin = (pinId: number) => {
    setPins((prev) =>
      prev
        .filter((p) => p.id !== pinId)
        .map((p, idx) => ({ ...p, id: idx + 1 }))
    );
    if (activePinId === pinId) setActivePinId(null);
  };

  const canSubmitReview =
    !submitting &&
    !activePage?.readOnly &&
    (roundMessage.trim().length > 0 || pins.length > 0);

  const handleSubmitReview = async () => {
    if (!session || !canSubmitReview) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const overrides: FrameOverride[] = activeFrames.map((f) => ({
        frame_id: f.id,
        candidate_id: f.candidateId,
        name: f.name,
        width: f.width,
        height: f.height,
        surface_fill: f.surfaceFill,
        mark_fill: f.markFill,
      }));
      const selectedCand =
        primaryFrame?.candidateId ?? session.candidates[0]?.id ?? "default";
      const resp = await fetch("/api/review", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          status,
          selected_candidate: selectedCand,
          message: roundMessage.trim(),
          pins: pins.map((p) => ({
            id: p.id,
            frame_id: p.frame_id,
            candidate_id: p.candidate_id,
            x_grid: p.x_grid,
            y_grid: p.y_grid,
            comment: p.comment,
          })),
          frame_overrides: overrides,
        }),
      });
      const body = await resp.json();
      if (!resp.ok) {
        setSubmitError(body.error || "Failed to submit review");
        return;
      }
      if (body.wait_mode) {
        setWaitClosedDesc(
          `Round ${body.round} recorded (${body.status}) with ${pins.length} pin(s).`
        );
      } else {
        setPins([]);
        setRoundMessage("");
        await loadSession();
      }
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Network error");
    } finally {
      setSubmitting(false);
    }
  };

  const projectName = useMemo(() => {
    const tokenName = session?.tokens?.name;
    if (typeof tokenName === "string" && tokenName.trim()) {
      return tokenName.trim();
    }
    if (session?.candidates.length === 1) {
      const singleName = session.candidates[0]?.meta?.name;
      if (typeof singleName === "string" && singleName.trim()) {
        return singleName.trim();
      }
    }
    if (!session?.dir) return "studio";
    const parts = session.dir.split(/[\\/]/).filter(Boolean);
    return parts[parts.length - 1] || "studio";
  }, [session]);

  const activityItems = useMemo(() => {
    if (!session) return [];
    const list = [...session.history];
    if (session.latest_review) list.push(session.latest_review);
    return list.sort((a, b) => b.round - a.round);
  }, [session]);

  const primaryWarnings = useMemo(() => {
    if (!primaryFrame) return [];
    const cand = activeCandidatesById[primaryFrame.candidateId];
    return Array.isArray(cand?.metrics?.warnings) ? cand.metrics.warnings : [];
  }, [primaryFrame, activeCandidatesById]);

  const exportTargets = selectedFrames.length > 0 ? selectedFrames : activeFrames;

  const updatePrimaryFrame = (patch: Partial<CanvasFrame>, recordUndo = false) => {
    if (!primaryFrame) return;
    if (recordUndo) pushUndoSnapshot();
    updateActiveFrames((prev) =>
      prev.map((f) => (f.id === primaryFrame.id ? { ...f, ...patch } : f))
    );
  };

  return (
    <div className="studio-root">
      {/* Infinite Canvas */}
      <div
        ref={viewportRef}
        className={`canvas-viewport ${isPanning ? "is-panning" : ""}`}
        data-tool={effectiveTool}
        hidden={viewMode !== "canvas"}
        style={{
          backgroundPosition: `${pan.x}px ${pan.y}px`,
          backgroundSize: `${20 * scale}px ${20 * scale}px`,
        }}
        onPointerDown={handleViewportPointerDown}
      >
        <div
          id="canvas-world"
          className="canvas-world"
          style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${scale})` }}
        >
          {activeFrames.map((frame) => {
            const isSelected = selectedIds.includes(frame.id);
            const rawSvg = svgCache[frame.candidateId] ?? "";
            const styledSvg = renderStyledSvg(rawSvg, frame.markFill, frame.id, null);
            const framePins = pins.filter((p) => p.frame_id === frame.id);
            const markBoxSize =
              frame.scalePreset === "fit"
                ? Math.min(frame.width, frame.height) * 0.8
                : Math.min(frame.scalePreset, frame.width - 16, frame.height - 16);

            return (
              <div
                key={frame.id}
                className={`art-frame ${isSelected ? "is-selected" : ""}`}
                style={{ left: `${frame.x}px`, top: `${frame.y}px` }}
                onPointerDown={(e) => handleFramePointerDown(frame, e)}
              >
                <div className="art-frame-header" style={{ maxWidth: `${frame.width}px` }}>
                  {renamingId === frame.id ? (
                    <input
                      className="inline-rename-input"
                      value={renameDraft}
                      autoFocus
                      onPointerDown={(e) => e.stopPropagation()}
                      onChange={(e) => setRenameDraft(e.target.value)}
                      onBlur={commitRename}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") commitRename();
                        if (e.key === "Escape") setRenamingId(null);
                      }}
                    />
                  ) : (
                    <span
                      className="art-frame-title"
                      title="Double-click to rename"
                      onDoubleClick={(e) => {
                        e.stopPropagation();
                        startRename(frame);
                      }}
                    >
                      # {frame.name}
                    </span>
                  )}
                </div>

                <div
                  className="art-frame-body"
                  style={{
                    width: `${frame.width}px`,
                    height: `${frame.height}px`,
                    background: fillToCss(frame.surfaceFill),
                  }}
                >
                  <div className="art-frame-clip">
                    <div
                      className="frame-svg-layer"
                      style={{ width: `${markBoxSize}px`, height: `${markBoxSize}px` }}
                      dangerouslySetInnerHTML={{ __html: styledSvg }}
                    />
                    {frame.showGrid && <div className="frame-grid-overlay" />}
                  </div>

                  {framePins.map((pin) => (
                    <button
                      key={pin.id}
                      type="button"
                      className={`pin-dot ${activePinId === pin.id ? "is-active" : ""}`}
                      style={{ left: `${pin.x_pct}%`, top: `${pin.y_pct}%` }}
                      title={pin.comment || `Pin ${pin.id}`}
                      onPointerDown={(e) => e.stopPropagation()}
                      onClick={(e) => {
                        e.stopPropagation();
                        setActivePinId(pin.id);
                        setInspectorTab("review");
                      }}
                    >
                      {pin.id}
                    </button>
                  ))}

                  {isSelected && selectedIds.length === 1 && (
                    <>
                      <span
                        className="handle tl"
                        onPointerDown={(e) => startResizeFrame(frame, "tl", e)}
                      />
                      <span
                        className="handle tr"
                        onPointerDown={(e) => startResizeFrame(frame, "tr", e)}
                      />
                      <span
                        className="handle bl"
                        onPointerDown={(e) => startResizeFrame(frame, "bl", e)}
                      />
                      <span
                        className="handle br"
                        onPointerDown={(e) => startResizeFrame(frame, "br", e)}
                      />
                    </>
                  )}
                </div>

                {isSelected && (
                  <div className="dim-pill tabular">
                    {Math.round(frame.width)} × {Math.round(frame.height)}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Bento Preview Mode */}
      {viewMode === "bento" && (
        <BentoView
          frames={activeFrames}
          items={activeBento}
          svgByCandidate={svgCache}
          onChangeItems={updateActiveBento}
          onExportPng={() => {
            const byId: Record<string, CanvasFrame> = {};
            for (const f of activeFrames) byId[f.id] = f;
            exportBentoPng(activeBento, byId, svgCache);
          }}
        />
      )}

      {/* Floating Top Bar */}
      <header className="topbar">
        <div className="topbar-group">
          <img className="brand-logo" src="/assets/logo.svg" alt="Brandspec" />
          <span className="crumb-strong">Brandspec</span>
          <span className="crumb-sep">/</span>
          <span className="crumb-muted" title={session?.dir}>
            {projectName}
          </span>
        </div>

        <div className="topbar-group">
          <button
            type="button"
            className={`mode-pill ${viewMode === "canvas" ? "is-active" : ""}`}
            onClick={() => setViewMode("canvas")}
          >
            Canvas
          </button>
          <button
            type="button"
            className={`mode-pill ${viewMode === "bento" ? "is-active" : ""}`}
            onClick={() => {
              setViewMode("bento");
              setPickerTarget(null);
            }}
          >
            Bento
          </button>
        </div>

        <div className="topbar-group">
          <span className="round-badge tabular">
            {session?.awaiting_agent && (
              <span className="status-dot" title="Awaiting agent rebuild" />
            )}
            {activePage?.label ?? "Round 01"}
          </span>
          <button
            type="button"
            className="btn-cta"
            disabled={!canSubmitReview}
            title={
              activePage?.readOnly
                ? "Switch to the current round page to submit review"
                : !canSubmitReview
                  ? "Add a round message or at least one pin to submit"
                  : "Submit review to review.json"
            }
            onClick={handleSubmitReview}
          >
            {submitting ? "Saving..." : "Submit Review"}
          </button>
        </div>
      </header>

      {/* Left Floating Dock */}
      {viewMode === "canvas" && (
        <aside className="left-dock">
          <div className="panel-tabs">
            <button
              type="button"
              className={`panel-tab ${leftTab === "frames" ? "is-active" : ""}`}
              onClick={() => setLeftTab("frames")}
            >
              Frames
            </button>
            <button
              type="button"
              className={`panel-tab ${leftTab === "activity" ? "is-active" : ""}`}
              onClick={() => setLeftTab("activity")}
            >
              <span>Activity</span>
              {session?.awaiting_agent && <span className="status-dot" />}
            </button>
          </div>

          {leftTab === "frames" ? (
            <>
              <div className="dock-section">
                <div className="section-kicker-row">
                  <span className="section-kicker">Pages</span>
                </div>
                {roundPages.map((page) => (
                  <button
                    key={page.key}
                    type="button"
                    className={`layer-row ${activeRoundKey === page.key ? "is-active" : ""}`}
                    onClick={() => {
                      setActiveRoundKey(page.key);
                      const first = framesByRound[page.key]?.[0];
                      setSelectedIds(first ? [first.id] : []);
                      setPickerTarget(null);
                    }}
                  >
                    <span className="layer-name">{page.label}</span>
                    {page.readOnly && <span className="layer-meta">Archived</span>}
                  </button>
                ))}
              </div>

              <div className="dock-section grow">
                <div className="section-kicker-row">
                  <span className="section-kicker">Frames</span>
                  <button
                    type="button"
                    className="icon-btn-xs"
                    title="Duplicate / Add Frame (F)"
                    onClick={duplicateOrAddFrame}
                  >
                    <CopyPlus size={12} />
                  </button>
                </div>

                {filteredSidebarFrames.map((frame) => {
                  const isSelected = selectedIds.includes(frame.id);
                  return (
                    <div
                      key={frame.id}
                      className={`layer-row ${isSelected ? "is-active" : ""}`}
                      onClick={(e) => {
                        const multi = e.shiftKey || e.metaKey || e.ctrlKey;
                        if (multi) {
                          setSelectedIds((prev) =>
                            prev.includes(frame.id)
                              ? prev.filter((id) => id !== frame.id)
                              : [...prev, frame.id]
                          );
                        } else {
                          setSelectedIds([frame.id]);
                        }
                      }}
                      onDoubleClick={() => startRename(frame)}
                    >
                      <FrameIcon size={12} />
                      {renamingId === frame.id ? (
                        <input
                          className="inline-rename-input"
                          value={renameDraft}
                          autoFocus
                          onClick={(e) => e.stopPropagation()}
                          onChange={(e) => setRenameDraft(e.target.value)}
                          onBlur={commitRename}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") commitRename();
                            if (e.key === "Escape") setRenamingId(null);
                          }}
                        />
                      ) : (
                        <span className="layer-name">{frame.name}</span>
                      )}
                      <span className="layer-meta tabular">
                        {Math.round(frame.width)}
                      </span>
                    </div>
                  );
                })}

                {filteredSidebarFrames.length === 0 && (
                  <div className="empty-hint">No matching frames</div>
                )}
              </div>

              <div className="left-footer">
                <div className="search-bar">
                  <Search size={12} />
                  <input
                    type="text"
                    placeholder="Filter frames..."
                    value={frameQuery}
                    onChange={(e) => setFrameQuery(e.target.value)}
                  />
                </div>
                <a
                  className="help-link-btn"
                  href={HELP_URL}
                  target="_blank"
                  rel="noreferrer"
                  title="Shortcuts and Studio Guide"
                >
                  <HelpCircle size={14} />
                </a>
              </div>
            </>
          ) : (
            <div className="activity-list">
              {session?.awaiting_agent && (
                <div className="activity-card">
                  <div className="activity-head">
                    <span>Awaiting rebuild</span>
                    <span className="status-dot" />
                  </div>
                  <div className="activity-meta">
                    Review saved. Rebuild into this directory to start the next round.
                  </div>
                </div>
              )}

              {activityItems.length === 0 ? (
                <div className="empty-hint">No reviews submitted yet.</div>
              ) : (
                activityItems.map((rev) => (
                  <div key={rev.round} className="activity-card">
                    <div className="activity-head">
                      <span>Round {rev.round}</span>
                      <span className={`status-chip ${rev.status}`}>{rev.status}</span>
                    </div>
                    <div className="activity-meta">
                      Candidate: {rev.selected_candidate || "default"} · {rev.pins.length} pin(s)
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </aside>
      )}

      {/* Floating Vertical Tool Rail */}
      {viewMode === "canvas" && (
        <nav className="tool-rail" aria-label="Canvas tools">
          <button
            type="button"
            className={`rail-tool ${effectiveTool === "select" ? "is-active" : ""}`}
            title="Select / Move (V)"
            onClick={() => setTool("select")}
          >
            <MousePointer2 size={14} />
          </button>
          <button
            type="button"
            className={`rail-tool ${effectiveTool === "hand" ? "is-active" : ""}`}
            title="Hand / Pan (H or Space)"
            onClick={() => setTool("hand")}
          >
            <Hand size={14} />
          </button>
          <button
            type="button"
            className={`rail-tool ${effectiveTool === "pin" ? "is-active" : ""}`}
            title="Comment Pin (C)"
            onClick={() => setTool("pin")}
          >
            <MapPin size={14} />
          </button>
          <div className="rail-sep" />
          <button
            type="button"
            className="rail-tool"
            title="Duplicate / Add Frame (F)"
            onClick={duplicateOrAddFrame}
          >
            <CopyPlus size={14} />
          </button>
        </nav>
      )}

      {/* Right Floating Inspector */}
      {viewMode === "canvas" && (
        <aside className="right-dock">
          <div className="panel-tabs">
            <button
              type="button"
              className={`panel-tab ${inspectorTab === "design" ? "is-active" : ""}`}
              onClick={() => setInspectorTab("design")}
            >
              Design
            </button>
            <button
              type="button"
              className={`panel-tab ${inspectorTab === "review" ? "is-active" : ""}`}
              onClick={() => setInspectorTab("review")}
            >
              <span>Review</span>
              {pins.length > 0 && <span className="tab-count tabular">{pins.length}</span>}
            </button>
          </div>

          <div className="insp-scroll">
            {inspectorTab === "design" ? (
              selectedFrames.length > 1 ? (
                <div className="insp-group" style={{ borderBottom: 0 }}>
                  <div className="section-kicker">Selection</div>
                  <div className="empty-hint">
                    {selectedFrames.length} frames selected. Select a single frame to edit layout
                    or fills, or export all selected frames together below.
                  </div>
                </div>
              ) : primaryFrame ? (
                <>
                  <div className="insp-group">
                    <div className="section-kicker">Layout</div>
                    <div className="prop-grid-2">
                      <label className="prop-field">
                        <span className="prop-label">W</span>
                        <input
                          type="number"
                          className="prop-input tabular"
                          min={80}
                          max={2400}
                          value={Math.round(primaryFrame.width)}
                          onChange={(e) => {
                            const val = Math.max(80, Number(e.target.value) || 80);
                            updatePrimaryFrame({ width: val }, true);
                          }}
                        />
                      </label>
                      <label className="prop-field">
                        <span className="prop-label">H</span>
                        <input
                          type="number"
                          className="prop-input tabular"
                          min={80}
                          max={2400}
                          value={Math.round(primaryFrame.height)}
                          onChange={(e) => {
                            const val = Math.max(80, Number(e.target.value) || 80);
                            updatePrimaryFrame({ height: val }, true);
                          }}
                        />
                      </label>
                    </div>

                    <div className="prop-grid-4">
                      {(["fit", 96, 48, 24] as ScalePreset[]).map((preset) => (
                        <button
                          key={String(preset)}
                          type="button"
                          className={`preset-btn tabular ${
                            primaryFrame.scalePreset === preset ? "is-active" : ""
                          }`}
                          onClick={() => updatePrimaryFrame({ scalePreset: preset }, true)}
                        >
                          {preset === "fit" ? "Fit" : preset}
                        </button>
                      ))}
                    </div>

                    <button
                      type="button"
                      className={`toggle-row ${primaryFrame.showGrid ? "is-active" : ""}`}
                      onClick={() =>
                        updatePrimaryFrame({ showGrid: !primaryFrame.showGrid }, true)
                      }
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                        <Grid size={12} />
                        Construction Grid
                      </span>
                      <span>{primaryFrame.showGrid ? "On" : "Off"}</span>
                    </button>
                  </div>

                  <div className="insp-group">
                    <div className="section-kicker">Surface Fill</div>
                    <button
                      type="button"
                      className="color-row"
                      onClick={() =>
                        setPickerTarget((cur) => (cur === "surface" ? null : "surface"))
                      }
                    >
                      <span
                        className="color-swatch"
                        style={{ background: fillToCss(primaryFrame.surfaceFill) }}
                      />
                      <span className="color-label tabular">
                        {fillSummaryLabel(primaryFrame.surfaceFill)}
                      </span>
                      <span className="color-alpha tabular">
                        {fillOpacityPercent(primaryFrame.surfaceFill)}%
                      </span>
                    </button>
                  </div>

                  <div className="insp-group" style={{ borderBottom: 0 }}>
                    <div className="section-kicker">Mark Fill</div>
                    <button
                      type="button"
                      className="color-row"
                      onClick={() =>
                        setPickerTarget((cur) => (cur === "mark" ? null : "mark"))
                      }
                    >
                      <span
                        className="color-swatch"
                        style={{
                          background: primaryFrame.markFill
                            ? fillToCss(primaryFrame.markFill)
                            : "#111111",
                        }}
                      />
                      <span className="color-label tabular">
                        {fillSummaryLabel(primaryFrame.markFill, "Compiled")}
                      </span>
                      <span className="color-alpha tabular">
                        {fillOpacityPercent(primaryFrame.markFill)}%
                      </span>
                    </button>
                  </div>
                </>
              ) : (
                <div className="insp-group" style={{ borderBottom: 0 }}>
                  <div className="empty-hint">
                    Select a frame on the canvas to inspect layout, surface, and mark fill.
                  </div>
                </div>
              )
            ) : (
              <>
                <div className="insp-group">
                  <div className="section-kicker">Decision</div>
                  <div className="decision-row">
                    {(["revise", "reject"] as ReviewStatus[]).map((st) => (
                      <button
                        key={st}
                        type="button"
                        className={`decision-pill ${status === st ? "is-active" : ""}`}
                        onClick={() => setStatus(st)}
                      >
                        {st[0].toUpperCase() + st.slice(1)}
                      </button>
                    ))}
                  </div>
                  <textarea
                    className="round-message-input"
                    rows={3}
                    placeholder="Round note for the agent (required if no pins are placed)..."
                    value={roundMessage}
                    onChange={(e) => setRoundMessage(e.target.value)}
                  />
                  {submitError && <div className="submit-error">{submitError}</div>}
                </div>

                <div className="insp-group" style={{ borderBottom: primaryWarnings.length ? undefined : 0 }}>
                  <div className="section-kicker-row">
                    <span className="section-kicker">Pins ({pins.length})</span>
                    {pins.length > 0 && (
                      <button
                        type="button"
                        className="icon-btn-xs"
                        title="Clear all pins"
                        onClick={() => setPins([])}
                      >
                        <Trash2 size={12} />
                      </button>
                    )}
                  </div>

                  {pins.length === 0 ? (
                    <div className="empty-hint">
                      Select the Pin tool (C) and click inside any frame to place a comment pin.
                    </div>
                  ) : (
                    pins.map((pin) => (
                      <div
                        key={pin.id}
                        className={`pin-card ${activePinId === pin.id ? "is-active" : ""}`}
                        onClick={() => setActivePinId(pin.id)}
                      >
                        <div className="pin-card-head">
                          <span className="pin-badge">{pin.id}</span>
                          <span className="pin-coords tabular">
                            {pin.x_grid}, {pin.y_grid}
                          </span>
                          <button
                            type="button"
                            className="icon-btn-xs"
                            title="Delete pin"
                            onClick={(e) => {
                              e.stopPropagation();
                              renumberAndRemovePin(pin.id);
                            }}
                          >
                            <Trash2 size={11} />
                          </button>
                        </div>
                        <textarea
                          className="pin-input"
                          rows={2}
                          placeholder="Add revision note..."
                          value={pin.comment}
                          onChange={(e) => {
                            const val = e.target.value;
                            setPins((prev) =>
                              prev.map((p) => (p.id === pin.id ? { ...p, comment: val } : p))
                            );
                          }}
                        />
                      </div>
                    ))
                  )}
                </div>

                {primaryWarnings.length > 0 && (
                  <div className="insp-group" style={{ borderBottom: 0 }}>
                    <div className="section-kicker">
                      Audit Warnings ({primaryWarnings.length})
                    </div>
                    {primaryWarnings.map((w, i) => (
                      <div key={i} className="activity-meta">
                        {w}
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>

          <div className="insp-footer">
            {selectedFrames.length === 1 && primaryFrame ? (
              <div className="export-row">
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => {
                    const raw = svgCache[primaryFrame.candidateId];
                    if (raw) exportFramePng(primaryFrame, raw);
                  }}
                >
                  <Download size={12} />
                  <span>PNG</span>
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => {
                    const raw = svgCache[primaryFrame.candidateId];
                    if (raw) exportFrameSvg(primaryFrame, raw);
                  }}
                >
                  <Download size={12} />
                  <span>SVG</span>
                </button>
              </div>
            ) : (
              <button
                type="button"
                className="btn-secondary"
                disabled={exportTargets.length === 0}
                onClick={() =>
                  exportFramesZip(
                    exportTargets,
                    svgCache,
                    `brandspec-${activeRoundKey}.zip`
                  )
                }
              >
                <Archive size={12} />
                <span>
                  Export ZIP ({exportTargets.length}{" "}
                  {exportTargets.length === 1 ? "frame" : "frames"})
                </span>
              </button>
            )}
          </div>
        </aside>
      )}

      {/* Floating Color & Gradient Picker Popover */}
      {viewMode === "canvas" && pickerTarget && primaryFrame && selectedFrames.length === 1 && (
        <ColorPickerPopover
          title={pickerTarget === "surface" ? "Surface Fill" : "Mark Fill"}
          value={
            pickerTarget === "surface"
              ? primaryFrame.surfaceFill
              : primaryFrame.markFill ?? { type: "solid", color: "#111111", opacity: 1 }
          }
          allowReset={pickerTarget === "mark" && primaryFrame.markFill !== null}
          onReset={() => updatePrimaryFrame({ markFill: null }, true)}
          onBeforeChange={pushUndoSnapshot}
          onChange={(next) => {
            if (pickerTarget === "surface") {
              updatePrimaryFrame({ surfaceFill: next });
            } else {
              updatePrimaryFrame({ markFill: next });
            }
          }}
          onClose={() => setPickerTarget(null)}
        />
      )}

      {/* Bottom Floating Undo/Redo + Zoom Pill */}
      {viewMode === "canvas" && (
        <div className="bottom-bar">
          <div className="zoom-pill">
            <button
              type="button"
              className="zoom-btn"
              disabled={!canUndo}
              title="Undo (Ctrl+Z)"
              onClick={handleUndo}
            >
              <Undo2 size={13} />
            </button>
            <button
              type="button"
              className="zoom-btn"
              disabled={!canRedo}
              title="Redo (Ctrl+Y)"
              onClick={handleRedo}
            >
              <Redo2 size={13} />
            </button>
          </div>

          <div className="zoom-pill tabular">
            <button
              type="button"
              className="zoom-btn"
              onClick={() => setScale((s) => Math.max(0.2, s * 0.85))}
            >
              -
            </button>
            <button
              type="button"
              className="zoom-btn"
              title="Reset zoom (Ctrl+0)"
              onClick={() => {
                setPan({ x: 0, y: 0 });
                setScale(1);
              }}
            >
              {Math.round(scale * 100)}%
            </button>
            <button
              type="button"
              className="zoom-btn"
              onClick={() => setScale((s) => Math.min(3.5, s * 1.15))}
            >
              +
            </button>
          </div>
        </div>
      )}

      {/* Wait Mode Overlay */}
      {waitClosedDesc && (
        <div className="wait-closed-layer" role="dialog" aria-modal="true">
          <div className="wait-closed-card">
            <Check size={22} />
            <h2>Review submitted</h2>
            <p>{waitClosedDesc}</p>
            <p>
              Return to your terminal or agent. Run <code>brandspec review</code> without{" "}
              <code>--wait</code> to keep Studio open across rounds.
            </p>
          </div>
        </div>
      )}
    </div>
  );
};
