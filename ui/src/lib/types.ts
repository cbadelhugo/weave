export type CutReason =
  | "zoom_chatter"
  | "pause"
  | "low_density"
  | "mixed"
  | "repetition"
  | "filler"
  | string;

export interface Cut {
  start: number;
  end: number;
  reason: CutReason;
  detail: string;
}

export interface CutsFile {
  cuts: Cut[];
}

export interface HookCandidate {
  start: number;
  end: number;
  text: string;
  score: number;
  reasons: string[];
}

export interface ProjectMeta {
  name: string;
  source_file: string;
  source_meta: string;
  duration_original: number;
  duration_final: number;
  cuts_count: number;
}
