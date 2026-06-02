import { useEffect, useMemo, useRef } from "react";

interface Props {
  title: string;
  lines: string[];
  running: boolean;
  exitCode?: number | null;
  onClose: () => void;
  onCancel?: () => void;
}

interface ProgressState {
  stage: string;
  current: number;
  total: number;
}

function parseProgress(lines: string[]): ProgressState | null {
  // Recorre desde el final buscando la última línea `PROGRESS <stage> <n>/<m>`
  for (let i = lines.length - 1; i >= 0; i--) {
    const m = lines[i].match(/PROGRESS\s+(\S+)\s+(\d+)\/(\d+)/);
    if (m) return { stage: m[1], current: parseInt(m[2], 10), total: parseInt(m[3], 10) };
  }
  return null;
}

const STAGE_LABEL: Record<string, string> = {
  extract: "Extrayendo segmentos",
  concat: "Concatenando MP4",
};

export function RunOverlay({ title, lines, running, exitCode, onClose, onCancel }: Props) {
  const logRef = useRef<HTMLPreElement>(null);
  const progress = useMemo(() => parseProgress(lines), [lines]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [lines]);

  const pct = progress && progress.total > 0 ? (progress.current / progress.total) * 100 : 0;

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm grid place-items-center p-6">
      <div className="bg-surface border border-line rounded-2xl w-full max-w-3xl max-h-[80vh] flex flex-col overflow-hidden">
        <div className="px-5 py-3.5 border-b border-line flex items-center justify-between">
          <div className="flex items-center gap-3">
            {running && (
              <span className="w-2 h-2 rounded-full bg-lime animate-pulse shadow-[0_0_8px_var(--color-lime)]" />
            )}
            <h3 className="text-[14px] font-semibold m-0">{title}</h3>
            {!running && exitCode !== undefined && (
              <span
                className={
                  "text-[11px] font-bold uppercase tracking-wider " +
                  (exitCode === 0 ? "text-lime" : "text-danger")
                }
              >
                {exitCode === 0 ? "OK" : `Exit ${exitCode}`}
              </span>
            )}
          </div>
          <div className="flex gap-2">
            {running && onCancel && (
              <button
                onClick={onCancel}
                className="text-[12px] font-semibold py-1.5 px-3 rounded-md bg-danger/15 text-danger hover:bg-danger/25"
              >
                Cancelar
              </button>
            )}
            <button
              onClick={onClose}
              disabled={running}
              className="text-[12px] font-semibold py-1.5 px-3 rounded-md bg-elevated text-ink border border-line hover:bg-line disabled:opacity-40"
            >
              Cerrar
            </button>
          </div>
        </div>

        {progress && (
          <div className="px-5 py-3 border-b border-line-soft bg-bg/30">
            <div className="flex items-center justify-between text-[11.5px] mono mb-1.5">
              <span className="text-ink-2 font-semibold">
                {STAGE_LABEL[progress.stage] ?? progress.stage}
              </span>
              <span className="text-ink-3">
                {progress.current} / {progress.total} · {pct.toFixed(1)}%
              </span>
            </div>
            <div className="h-1.5 bg-elevated rounded-full overflow-hidden">
              <div
                className="h-full bg-lime transition-[width] duration-200 ease-out shadow-[0_0_6px_rgba(201,248,74,0.6)]"
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        )}

        <pre
          ref={logRef}
          className="mono text-[12px] text-ink-2 p-4 overflow-auto flex-1 min-h-0 whitespace-pre-wrap"
        >
          {lines.length === 0 ? "Esperando salida…" : lines.join("")}
        </pre>
      </div>
    </div>
  );
}
