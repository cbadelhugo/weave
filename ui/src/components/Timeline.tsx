import { useMemo, useRef, useState } from "react";
import type { Cut, HookCandidate } from "../lib/types";
import { formatHMS, formatHMSShort, formatDuration } from "../lib/format";

interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
}

interface Props {
  durationSec: number;
  allCuts: Cut[];
  /** Cuántos cuts del array son del cuts.json original (los demás son custom). */
  originalCount: number;
  rejected: Set<number>;
  hook?: HookCandidate;
  playheadSec?: number;
  transcript?: TranscriptSegment[];
  onSeek?: (sec: number) => void;
}

const ZOOM_LEVELS = [1, 2, 4, 8, 16, 32];

export function Timeline({
  durationSec,
  allCuts,
  originalCount,
  rejected,
  hook,
  playheadSec = 0,
  transcript = [],
  onSeek,
}: Props) {
  const [zoomIdx, setZoomIdx] = useState(0);
  const zoom = ZOOM_LEVELS[zoomIdx];
  const scrollRef = useRef<HTMLDivElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const [hoverCut, setHoverCut] = useState<{ idx: number; x: number; y: number } | null>(null);

  const { applied, ignored } = useMemo(() => {
    const a: { cut: Cut; idx: number }[] = [];
    const ig: { cut: Cut; idx: number }[] = [];
    allCuts.forEach((c, i) => (rejected.has(i) ? ig.push({ cut: c, idx: i }) : a.push({ cut: c, idx: i })));
    return { applied: a, ignored: ig };
  }, [allCuts, rejected]);

  const ticks = useMemo(() => buildTicks(durationSec, Math.max(6, zoom * 3)), [durationSec, zoom]);
  const playheadPct = (playheadSec / durationSec) * 100;
  const pct = (sec: number) => (sec / durationSec) * 100;

  const xToSec = (clientX: number): number => {
    const rect = trackRef.current?.getBoundingClientRect();
    if (!rect) return 0;
    const x = clientX - rect.left;
    return Math.max(0, Math.min(1, x / rect.width)) * durationSec;
  };

  const handleSeek = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!onSeek) return;
    onSeek(xToSec(e.clientX));
  };

  const zoomIn = () => zoomIdx < ZOOM_LEVELS.length - 1 && setZoomIdx(zoomIdx + 1);
  const zoomOut = () => zoomIdx > 0 && setZoomIdx(zoomIdx - 1);
  const centerOnPlayhead = () => {
    const sc = scrollRef.current;
    if (!sc) return;
    const targetLeft = (playheadSec / durationSec) * sc.scrollWidth - sc.clientWidth / 2;
    sc.scrollTo({ left: Math.max(0, targetLeft), behavior: "smooth" });
  };

  const transcriptAround = (start: number, end: number): string => {
    if (!transcript.length) return "";
    const matched = transcript.filter((s) => s.end >= start && s.start <= end);
    return matched.map((s) => s.text).join(" ").trim().slice(0, 160);
  };

  return (
    <div className="bg-surface border border-line rounded-[18px] p-4 mb-[18px] relative">
      <div className="flex justify-between items-center mb-3">
        <div className="text-[13px] font-semibold text-ink-2 uppercase tracking-[0.08em]">
          Timeline · {applied.length.toLocaleString("es-CO")} aplicados
          {ignored.length > 0 && (
            <span className="text-danger ml-2">· {ignored.length} ignorados (siguen en el render)</span>
          )}
        </div>
        <div className="flex items-center gap-1.5 text-ink-3 text-xs mono">
          <button onClick={zoomOut} disabled={zoomIdx === 0}
            className="w-6 h-6 rounded-md border border-line bg-bg hover:bg-elevated disabled:opacity-30 grid place-items-center">−</button>
          <span className="min-w-[3rem] text-center">{zoom * 100}%</span>
          <button onClick={zoomIn} disabled={zoomIdx === ZOOM_LEVELS.length - 1}
            className="w-6 h-6 rounded-md border border-line bg-bg hover:bg-elevated disabled:opacity-30 grid place-items-center">+</button>
          <button onClick={centerOnPlayhead}
            className="ml-1.5 text-[10.5px] font-semibold text-ink-3 hover:text-ink px-1.5"
            title="Centrar en playhead">⊙</button>
        </div>
      </div>

      <div ref={scrollRef} className="overflow-x-auto overflow-y-hidden">
        <div style={{ width: `${zoom * 100}%`, minWidth: "100%" }}>
          <div className="flex justify-between mono text-[10.5px] text-ink-3 px-1 mb-1">
            {ticks.map((t, i) => <span key={i}>{formatHMS(t)}</span>)}
          </div>
          <div
            ref={trackRef}
            onClick={handleSeek}
            onMouseLeave={() => setHoverCut(null)}
            className="h-[46px] rounded-lg bg-gradient-to-b from-[#22262f] to-[#1c1f26] border border-line relative overflow-hidden cursor-pointer select-none"
          >
            {applied.map(({ cut, idx }) => {
              const isCustom = idx >= originalCount;
              return (
                <div
                  key={`a-${idx}`}
                  onMouseMove={(e) => setHoverCut({ idx, x: e.clientX, y: e.clientY })}
                  className={
                    "absolute top-0 bottom-0 pointer-events-auto " +
                    (isCustom ? "bg-lime/35 border-l border-r border-lime/60" : "bg-ink-3/15")
                  }
                  style={{ left: `${pct(cut.start)}%`, width: `${Math.max(pct(cut.end) - pct(cut.start), 0.04)}%` }}
                />
              );
            })}
            {ignored.map(({ cut, idx }) => {
              const isZoom = cut.reason === "zoom_chatter";
              return (
                <div
                  key={`ig-${idx}`}
                  onMouseMove={(e) => setHoverCut({ idx, x: e.clientX, y: e.clientY })}
                  className={
                    "absolute top-0 bottom-0 pointer-events-auto " +
                    (isZoom
                      ? "[background:repeating-linear-gradient(45deg,rgba(169,157,251,0.5)_0_6px,rgba(169,157,251,0.25)_6px_12px)] border-r border-dashed border-lila"
                      : "[background:repeating-linear-gradient(45deg,rgba(255,107,92,0.5)_0_6px,rgba(255,107,92,0.25)_6px_12px)] border-r border-dashed border-danger")
                  }
                  style={{ left: `${pct(cut.start)}%`, width: `${Math.max(pct(cut.end) - pct(cut.start), 0.05)}%` }}
                />
              );
            })}
            {hook && (
              <div
                className="absolute top-0 bottom-0 bg-lime shadow-[inset_0_0_0_1px_rgba(14,15,18,0.2)] pointer-events-none"
                style={{ left: `${pct(hook.start)}%`, width: `${Math.max(pct(hook.end) - pct(hook.start), 0.05)}%` }}
              />
            )}
            <Playhead pct={playheadPct} />
          </div>
        </div>
      </div>

      <Legend />

      {hoverCut && allCuts[hoverCut.idx] && (
        <Tooltip
          cut={allCuts[hoverCut.idx]}
          x={hoverCut.x}
          y={hoverCut.y}
          isCustom={hoverCut.idx >= originalCount}
          transcriptText={transcriptAround(allCuts[hoverCut.idx].start, allCuts[hoverCut.idx].end)}
        />
      )}
    </div>
  );
}

function Tooltip({ cut, x, y, isCustom, transcriptText }: {
  cut: Cut; x: number; y: number; isCustom: boolean; transcriptText: string;
}) {
  return (
    <div
      className="fixed z-50 pointer-events-none bg-surface border border-line rounded-lg p-2.5 shadow-xl max-w-[300px] text-[11.5px]"
      style={{ left: x + 14, top: y + 14 }}
    >
      <div className="flex items-center justify-between mb-1">
        <span className="text-[10.5px] uppercase tracking-[0.08em] font-bold text-ink-3">
          {isCustom ? "Custom" : cut.reason}
        </span>
        <span className="mono text-[10.5px] text-ink-3">{formatDuration(cut.end - cut.start)}</span>
      </div>
      {cut.detail && <div className="text-ink-2 leading-tight mb-1">{cut.detail}</div>}
      {transcriptText && <div className="text-ink-3 italic leading-snug">"{transcriptText}"</div>}
      <div className="mt-1 mono text-[10.5px] text-ink-3">
        {formatHMSShort(cut.start)} → {formatHMSShort(cut.end)}
      </div>
    </div>
  );
}

function Playhead({ pct }: { pct: number }) {
  return (
    <div className="absolute top-0 bottom-0 pointer-events-none z-20" style={{ left: `${pct}%`, transform: "translateX(-50%)" }}>
      <div className="absolute -top-1 left-1/2 -translate-x-1/2 w-2.5 h-2.5 rounded-full bg-lime shadow-[0_0_10px_rgba(201,248,74,0.9)]" />
      <div className="w-[3px] h-full bg-lime shadow-[0_0_8px_rgba(201,248,74,0.9)] mx-auto" />
    </div>
  );
}

function Legend() {
  const items = [
    { label: "Mantenido (edit)", swatch: "bg-[#22262f] border-line" },
    { label: "Gancho", swatch: "bg-lime border-transparent" },
    { label: "Corte aplicado", swatch: "bg-ink-3/15 border-line" },
    { label: "Ignorado (sigue en el render)", swatch: "bg-danger/30 border-dashed border-danger" },
  ];
  return (
    <div className="flex gap-3.5 mt-3 text-[10.5px] text-ink-3 uppercase tracking-[0.08em] font-semibold flex-wrap">
      {items.map((it) => (
        <span key={it.label} className="flex items-center gap-1.5">
          <span className={"inline-block w-3.5 h-1.5 rounded-sm border " + it.swatch} />
          {it.label}
        </span>
      ))}
      <span className="text-ink-3/70 normal-case font-normal tracking-normal ml-auto">
        Editás seleccionando frases en la transcripción de arriba
      </span>
    </div>
  );
}

function buildTicks(durationSec: number, count: number): number[] {
  return Array.from({ length: count + 1 }).map((_, i) => (durationSec * i) / count);
}
