export interface GradientStop {
  id: string;
  offset: number;
  color: string;
  opacity: number;
}

export type GradientKind = "linear" | "radial";

export type FillValue =
  | {
      type: "solid";
      color: string;
      opacity: number;
    }
  | {
      type: "gradient";
      gradientType?: GradientKind;
      angle: number;
      stops: GradientStop[];
    };

export interface SvgLayerInfo {
  key: string;
  index: number;
  label: string;
  compiledFill: FillValue;
}

export interface CandidateMeta {
  kind?: string;
  primary_svg?: string;
  name?: string;
  canvas_size?: number;
  canvas_width?: number;
  canvas_height?: number;
  unit?: number;
  affine?: [number, number, number, number, number, number];
  grid?: {
    cols?: number;
    rows?: number;
  };
}

export interface CandidateMetrics {
  fill_ratio?: number;
  aspect_ratio?: number;
  min_feature_px?: number;
  path_count?: number;
  warnings?: string[];
  [key: string]: unknown;
}

export interface CandidateFiles {
  logo_svg: string;
  overlay_svg: string | null;
}

export interface Candidate {
  id: string;
  label: string;
  meta: CandidateMeta | null;
  metrics: CandidateMetrics | null;
  spec: Record<string, unknown> | null;
  files: CandidateFiles;
}

export interface RoundGroup {
  round: number;
  candidates: Candidate[];
}

export type ReviewStatus = "revise" | "reject" | "approve";

export interface PinItem {
  id: number;
  frame_id: string;
  candidate_id: string;
  x_pct: number;
  y_pct: number;
  x_grid: number;
  y_grid: number;
  comment: string;
}

export interface FrameOverride {
  frame_id: string;
  candidate_id: string;
  name: string;
  width: number;
  height: number;
  surface_fill: FillValue;
  mark_fill: FillValue | null;
  layer_fills?: Record<string, FillValue>;
}

export interface ReviewRecord {
  schemaVersion?: number;
  round: number;
  status: ReviewStatus;
  selected_candidate: string | null;
  pins: Array<{
    id: number;
    candidate_id: string;
    frame_id?: string;
    x_grid: number;
    y_grid: number;
    comment: string;
  }>;
  frame_overrides?: FrameOverride[];
  message?: string;
  summary?: string;
  created_at?: string;
}

export type ScalePreset = "fit" | 96 | 48 | 24;

export interface CanvasFrame {
  id: string;
  candidateId: string;
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
  scalePreset: ScalePreset;
  showGrid: boolean;
  surfaceFill: FillValue;
  markFill: FillValue | null;
  layerFills?: Record<string, FillValue>;
}

export type BentoSpan = "1x1" | "2x1" | "1x2" | "2x2";

export interface BentoItem {
  frameId: string;
  span: BentoSpan;
}

export interface StudioPersisted {
  framesByRound: Record<string, CanvasFrame[]>;
  bentoByRound: Record<string, BentoItem[]>;
}

export interface SessionPayload {
  dir: string;
  candidates: Candidate[];
  round_groups: RoundGroup[];
  variants: unknown[] | null;
  tokens: Record<string, unknown> | null;
  studio: Partial<StudioPersisted> | null;
  awaiting_agent: boolean;
  wait_mode: boolean;
  round: number;
  latest_review: ReviewRecord | null;
  history: ReviewRecord[];
}

export type ToolMode = "select" | "hand" | "pin";
export type ViewMode = "canvas" | "bento";
export type LeftTab = "frames" | "activity";
export type InspectorTab = "design" | "review";
