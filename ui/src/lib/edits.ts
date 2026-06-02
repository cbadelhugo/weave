import { readTextFile, writeTextFile, exists } from "@tauri-apps/plugin-fs";
import { isTauri } from "./weave";
import type { Cut } from "./types";

export const EDITS_SCHEMA_VERSION = 1;

export interface CutOverride {
  start?: number;
  end?: number;
}

export interface Edits {
  version: number;
  rejected: number[];
  /** Ajustes manuales (drag de bordes) por índice del cut original. */
  overrides: Record<string, CutOverride>;
  custom_cuts: Cut[];
}

export function emptyEdits(): Edits {
  return { version: EDITS_SCHEMA_VERSION, rejected: [], overrides: {}, custom_cuts: [] };
}

function editsPath(outputDir: string): string {
  return `${outputDir.replace(/\/$/, "")}/edits.json`;
}

export async function loadEdits(outputDir: string): Promise<Edits> {
  if (!isTauri()) return emptyEdits();
  const path = editsPath(outputDir);
  try {
    if (!(await exists(path))) return emptyEdits();
    const raw = await readTextFile(path);
    const parsed = JSON.parse(raw) as Partial<Edits>;
    return {
      version: parsed.version ?? EDITS_SCHEMA_VERSION,
      rejected: Array.isArray(parsed.rejected) ? parsed.rejected : [],
      overrides:
        parsed.overrides && typeof parsed.overrides === "object" ? parsed.overrides : {},
      custom_cuts: Array.isArray(parsed.custom_cuts) ? parsed.custom_cuts : [],
    };
  } catch {
    return emptyEdits();
  }
}

export async function saveEdits(outputDir: string, edits: Edits): Promise<void> {
  if (!isTauri()) return;
  const path = editsPath(outputDir);
  await writeTextFile(path, JSON.stringify(edits, null, 2));
}
