# BrandSpec Studio Guide

BrandSpec Studio is an infinite-canvas review and presentation workspace served directly by `brandspec review --dir <out_dir>`.

## Tools and Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `V` | Select, move, and marquee-select frames on the canvas |
| `H` | Hand tool for panning the canvas |
| `Space` (hold) | Temporarily switch to Hand pan |
| `C` | Comment Pin tool for dropping grid-calibrated pins inside frames |
| `F` | Duplicate the selected frame (or add a frame from the active candidate) |
| `F2` or `Ctrl/Cmd + R` | Inline rename the selected frame |
| `Delete` / `Backspace` | Delete selected duplicated frames (or selected gradient stop when picker is open) |
| `Click + Drag` (Select tool) | Draw a marquee box on empty canvas to multi-select intersecting frames |
| `Shift` / `Ctrl` / `Cmd` + Click or Drag | Add or toggle frames in the current selection |
| `Ctrl/Cmd + A` | Select all frames on the active round page |
| `Ctrl/Cmd + Z` | Undo last canvas change on the active round |
| `Ctrl/Cmd + Y` or `Ctrl/Cmd + Shift + Z` | Redo canvas change on the active round |
| `Scroll Wheel` | Pan canvas vertically |
| `Shift + Scroll Wheel` | Pan canvas horizontally |
| `Ctrl/Cmd + Scroll Wheel` | Zoom in and out around the pointer |
| `Ctrl/Cmd + 0` | Reset canvas zoom to 50% |
| `Esc` | Close active color picker or cancel inline rename |

## Canvas, Marquee Selection, and Batch Editing

Each compiled candidate loads as an independent frame on the infinite dot-grid canvas.
Drag frames freely, resize from any corner handle, or double-click a frame title (on the canvas or in the left sidebar) to rename it inline.
Duplicate frames with `F` to compare multiple sizes, construction grid overlays, surface colors, or mark fills side by side.
Drag across empty canvas with the Select tool (`V`) or press `Ctrl/Cmd + A` to select multiple frames at once.
When multiple frames are selected, the right inspector displays shared layout and fill values directly and labels differing properties as `Mixed`, allowing you to batch-edit dimensions, scale presets, construction grids, surface fills, and mark fills in a single undoable step.

## Solid, Gradient, and Per-Layer Color Pickers

Select any frame and click **Surface Fill** or **Mark Fill** in the right inspector to open the color picker.
Studio parses compiled solid colors, linear gradients, and radial gradients directly from each SVG so previews and picker controls reflect the compiled artwork accurately.
Switch between **Solid** and **Gradient** modes at the top of the popover, and toggle between **Linear** and **Radial** inside Gradient mode.
In Gradient mode, click anywhere along the gradient bar to add a color stop, click a stop to edit its color and opacity, drag stops to reposition them, or click **Delete stop** (enabled when a stop is selected and more than two stops exist).
For multi-layer colored marks, **Mark Fills** lists every compiled layer individually; hover a layer row to highlight that path on the canvas, click a layer to recolor or reset it independently, or click **Override all** to apply a single unified fill across all layers.

## Pages (Rounds) and Review Handoff

Pages in the left sidebar map directly to review rounds (`Round 01`, `Round 02`, ...).
The current round displays an `Active` badge (or `Pending` while awaiting an agent rebuild), and switching to earlier pages displays archived round snapshots.
Use the **Activity** tab to inspect past decisions and pending rebuild status.
Submitting a review writes `review.json` (`schemaVersion: 2`) with `status` (`revise` or `reject`), `message`, `selected_candidate`, `pins`, and `frame_overrides` (including per-layer `layer_fills` when set), and snapshots `rounds/round-N/` on disk.
Canvas positions, sizes, fills, per-layer overrides, and Bento layouts persist automatically to `studio.json` inside the reviewed directory.

## Bento Preview and Export

Switch the top-bar mode to **Bento** to compose a presentation grid from your canvas frames.
Use the **Frames (N/M)** dropdown to search and toggle included frames, drag cards to reorder them, click a card's span button to cycle sizes (`1x1`, `2x1`, `1x2`, `2x2`), and export the board as PNG.
From the Canvas right inspector footer, export a single selected frame as PNG or SVG, or export multiple selected frames (or the full round) as a ZIP archive.
