import { useEffect, useMemo, useRef, useState } from "react";
import type { Cut, HookCandidate } from "../lib/types";
import { formatHMSShort, formatDuration } from "../lib/format";

interface Segment {
  start: number;
  end: number;
  text: string;
}

interface Props {
  segments: Segment[];
  cuts: Cut[];
  rejected: Set<number>;
  hook?: HookCandidate;
  playheadSec: number;
  onSeek?: (sec: number) => void;
  onDeleteRange?: (start: number, end: number) => void;
  onRestoreRange?: (start: number, end: number) => void;
  /** Si true, el panel ocupa todo el alto del contenedor (modo lateral) */
  fillHeight?: boolean;
}

interface SegmentState {
  seg: Segment;
  idx: number;
  cutOut: boolean;
  inHook: boolean;
  /** Pausa hasta el próximo segmento (sec). 0 si no aplica o no significativa. */
  pauseAfter: number;
}

interface SelectionInfo {
  startSec: number;
  endSec: number;
  mostlyCutOut: boolean;
  /** Coordenadas absolutas del lado derecho del rango seleccionado */
  right: number;
  top: number;
  /** Bottom del rango (para fallback si toolbar no cabe a la derecha) */
  bottom: number;
  text: string;
}

const PAUSE_THRESHOLD = 0.5;

export function TranscriptPanel({
  segments,
  cuts,
  rejected,
  hook,
  playheadSec,
  onSeek,
  onDeleteRange,
  onRestoreRange,
  fillHeight = false,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const [selection, setSelection] = useState<SelectionInfo | null>(null);
  const [showCuts, setShowCuts] = useState(true);

  const appliedCuts = useMemo(
    () => cuts.filter((_, i) => !rejected.has(i)).map((c) => ({ start: c.start, end: c.end })),
    [cuts, rejected]
  );

  const states = useMemo<SegmentState[]>(() => {
    return segments.map((seg, idx) => {
      const mid = (seg.start + seg.end) / 2;
      const cutOut = appliedCuts.some((c) => mid >= c.start && mid <= c.end);
      const inHook = hook ? mid >= hook.start && mid <= hook.end : false;
      const next = segments[idx + 1];
      const pauseAfter = next ? Math.max(0, next.start - seg.end) : 0;
      return { seg, idx, cutOut, inHook, pauseAfter };
    });
  }, [segments, appliedCuts, hook]);

  const activeIdx = useMemo(() => {
    for (let i = 0; i < segments.length; i++) {
      const s = segments[i];
      if (playheadSec >= s.start && playheadSec < s.end) return i;
    }
    return -1;
  }, [segments, playheadSec]);

  useEffect(() => {
    if (activeIdx < 0 || !scrollRef.current) return;
    const el = scrollRef.current.querySelector<HTMLElement>(`[data-idx="${activeIdx}"]`);
    if (!el) return;
    const c = scrollRef.current;
    const elTop = el.offsetTop;
    const elBot = elTop + el.offsetHeight;
    const viewTop = c.scrollTop;
    const viewBot = viewTop + c.clientHeight;
    if (elTop < viewTop || elBot > viewBot) {
      c.scrollTo({ top: elTop - c.clientHeight / 3, behavior: "smooth" });
    }
  }, [activeIdx]);

  const checkSelection = () => {
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || sel.rangeCount === 0) {
      setSelection(null);
      return;
    }
    const range = sel.getRangeAt(0);
    const container = scrollRef.current;
    if (!container) return;
    if (!container.contains(range.commonAncestorContainer)) {
      setSelection(null);
      return;
    }

    const allSpans = Array.from(container.querySelectorAll<HTMLElement>("span[data-start]"));
    let firstSpan: HTMLElement | null = null;
    let lastSpan: HTMLElement | null = null;
    for (const sp of allSpans) {
      if (range.intersectsNode(sp)) {
        if (!firstSpan) firstSpan = sp;
        lastSpan = sp;
      }
    }
    if (!firstSpan || !lastSpan) {
      setSelection(null);
      return;
    }
    const startSec = parseFloat(firstSpan.dataset.start || "0");
    const endSec = parseFloat(lastSpan.dataset.end || "0");
    if (!Number.isFinite(startSec) || !Number.isFinite(endSec) || endSec <= startSec) {
      setSelection(null);
      return;
    }

    const totalSpan = endSec - startSec;
    let cutOutSpan = 0;
    for (const sp of allSpans) {
      if (!range.intersectsNode(sp)) continue;
      if ((sp.dataset.cut ?? "0") === "1") {
        const a = parseFloat(sp.dataset.start || "0");
        const b = parseFloat(sp.dataset.end || "0");
        cutOutSpan += Math.max(0, b - a);
      }
    }
    const mostlyCutOut = cutOutSpan / totalSpan > 0.5;

    // Usamos getClientRects() y agarramos la última (último renglón de la selección)
    const rects = range.getClientRects();
    const rect = rects.length > 0 ? rects[rects.length - 1] : range.getBoundingClientRect();
    setSelection({
      startSec,
      endSec,
      mostlyCutOut,
      right: rect.right,
      top: rect.top,
      bottom: rect.bottom,
      text: sel.toString().slice(0, 80),
    });
  };

  useEffect(() => {
    const onSelChange = () => {
      requestAnimationFrame(checkSelection);
    };
    document.addEventListener("selectionchange", onSelChange);
    return () => document.removeEventListener("selectionchange", onSelChange);
  }, [appliedCuts]); // eslint-disable-line react-hooks/exhaustive-deps

  const clearSelection = () => {
    window.getSelection()?.removeAllRanges();
    setSelection(null);
  };

  // Esc cierra toolbar
  useEffect(() => {
    if (!selection) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") clearSelection();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selection]);

  if (!segments.length) {
    return (
      <div className="bg-surface border border-line rounded-[18px] p-4 mb-[18px] text-ink-3 text-sm">
        Sin transcripción disponible para este proyecto.
      </div>
    );
  }

  const kept = states.filter((s) => !s.cutOut).length;

  const containerCls = fillHeight
    ? "bg-surface border border-line rounded-[18px] overflow-hidden flex flex-col relative flex-1 min-h-0"
    : "bg-surface border border-line rounded-[18px] mb-[18px] overflow-hidden flex flex-col relative";
  const scrollStyle: React.CSSProperties = fillHeight ? {} : { maxHeight: 280 };

  return (
    <div className={containerCls} ref={containerRef}>
      <div className="px-4 py-2.5 border-b border-line-soft flex items-center justify-between text-[11.5px] mono shrink-0">
        <span className="text-ink-2 uppercase tracking-[0.08em] font-bold">
          Transcripción · {kept.toLocaleString("es-CO")}/{segments.length.toLocaleString("es-CO")} mantenidos
        </span>
        <div className="flex items-center gap-3">
          <ShowCutsToggle on={showCuts} onChange={setShowCuts} />
          <span className="text-ink-3 normal-case tracking-normal hidden xl:inline">
            click = seleccionar · ⏎ doble click = saltar al video
          </span>
        </div>
      </div>
      <div
        ref={scrollRef}
        className={
          "overflow-y-auto px-6 py-5 leading-[1.85] selection:bg-lime/40 " +
          (fillHeight ? "text-[15px] flex-1 min-h-0" : "text-[13.5px]")
        }
        style={scrollStyle}
      >
        {/* Texto continuo: cada segment es un span inline; pause markers inline también */}
        {states.map((st) => {
          const active = st.idx === activeIdx;
          const hidden = st.cutOut && !showCuts;
          return (
            <span key={st.idx} style={{ display: hidden ? "none" : undefined }}>
              <span
                data-idx={st.idx}
                data-start={st.seg.start}
                data-end={st.seg.end}
                data-cut={st.cutOut ? "1" : "0"}
                onClick={(e) => {
                  e.stopPropagation();
                  const range = document.createRange();
                  range.selectNodeContents(e.currentTarget);
                  const sel = window.getSelection();
                  if (sel) {
                    sel.removeAllRanges();
                    sel.addRange(range);
                  }
                }}
                onDoubleClick={(e) => {
                  e.stopPropagation();
                  onSeek?.(st.seg.start);
                }}
                className={
                  "cursor-pointer transition-colors rounded-sm " +
                  (st.cutOut ? "line-through text-ink-3 opacity-50 " : "text-ink ") +
                  (st.inHook && !st.cutOut ? "bg-lime/10 " : "") +
                  (active ? "bg-lime/40 text-ink font-medium " : "")
                }
                title={`${formatHMSShort(st.seg.start)} → ${formatHMSShort(st.seg.end)}`}
              >
                {st.seg.text}
              </span>
              {/* Espacio entre segments + pause marker si aplica */}
              {st.pauseAfter >= PAUSE_THRESHOLD ? (
                <>
                  {" "}
                  <span
                    className="text-ink-3 text-[0.82em] mono select-none mx-0.5"
                    title={`Pausa de ${st.pauseAfter.toFixed(1)}s`}
                  >
                    [{st.pauseAfter.toFixed(1)}s]
                  </span>{" "}
                </>
              ) : (
                " "
              )}
            </span>
          );
        })}
      </div>

      {selection && containerRef.current && (
        <InlineSelectionToolbar
          info={selection}
          panelRect={containerRef.current.getBoundingClientRect()}
          onDelete={() => {
            onDeleteRange?.(selection.startSec, selection.endSec);
            clearSelection();
          }}
          onRestore={() => {
            onRestoreRange?.(selection.startSec, selection.endSec);
            clearSelection();
          }}
          onSeek={() => {
            onSeek?.(selection.startSec);
          }}
          onCancel={clearSelection}
        />
      )}
    </div>
  );
}

function ShowCutsToggle({ on, onChange }: { on: boolean; onChange: (v: boolean) => void }) {
  return (
    <label
      className="flex items-center gap-1.5 text-[10.5px] uppercase tracking-[0.08em] text-ink-2 cursor-pointer select-none"
      onMouseDown={(e) => e.preventDefault()}
    >
      <span>Show cuts</span>
      <button
        type="button"
        onClick={() => onChange(!on)}
        className={
          "relative inline-block w-7 h-4 rounded-full transition-colors " +
          (on ? "bg-lime" : "bg-elevated border border-line")
        }
        aria-pressed={on}
      >
        <span
          className={
            "absolute top-0.5 left-0.5 w-3 h-3 rounded-full bg-bg transition-transform " +
            (on ? "translate-x-3" : "")
          }
        />
      </button>
    </label>
  );
}

function InlineSelectionToolbar({
  info,
  panelRect,
  onDelete,
  onRestore,
  onSeek,
  onCancel,
}: {
  info: SelectionInfo;
  panelRect: DOMRect;
  onDelete: () => void;
  onRestore: () => void;
  onSeek: () => void;
  onCancel: () => void;
}) {
  // Toolbar inline a la derecha del rango seleccionado.
  // Si no cabe (muy pegado al borde derecho del panel), se va debajo.
  const TOOLBAR_W_EST = 290;
  const GAP = 8;
  const fitsRight = info.right + GAP + TOOLBAR_W_EST <= panelRect.right;
  const left = fitsRight ? info.right + GAP : panelRect.right - TOOLBAR_W_EST - 12;
  const top = fitsRight ? Math.max(panelRect.top + 8, info.top - 4) : info.bottom + GAP;
  return (
    <div
      className="fixed z-50 bg-surface border border-line rounded-xl shadow-2xl px-2 py-1.5 flex items-center gap-1.5 text-[12px]"
      style={{ left, top }}
      onMouseDown={(e) => e.preventDefault()}
    >
      <span className="mono text-[10.5px] text-ink-3 px-1.5 whitespace-nowrap">
        {formatHMSShort(info.startSec)} · {formatDuration(info.endSec - info.startSec)}
      </span>
      {info.mostlyCutOut ? (
        <button
          onClick={onRestore}
          className="font-semibold py-1 px-2.5 rounded-md bg-lime text-bg hover:brightness-110"
          title="Restaurar al render"
        >
          ↶ Restaurar
        </button>
      ) : (
        <button
          onClick={onDelete}
          className="font-semibold py-1 px-2.5 rounded-md bg-danger text-bg hover:brightness-110"
          title="Eliminar del render"
        >
          ✂ Eliminar
        </button>
      )}
      <button
        onClick={onSeek}
        className="font-semibold py-1 px-2 rounded-md bg-elevated text-ink border border-line hover:bg-line"
        title="Ir al video en este punto"
      >
        🎞 Ir
      </button>
      <button
        onClick={onCancel}
        className="text-ink-3 hover:text-ink px-1.5 text-[11px]"
        title="Cancelar (Esc)"
      >
        ✕
      </button>
    </div>
  );
}
