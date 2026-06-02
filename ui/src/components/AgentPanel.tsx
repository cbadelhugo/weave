import { useState } from "react";
import type { Cut, HookCandidate } from "../lib/types";
import { formatHMSShort, formatDuration, formatHMS } from "../lib/format";

interface Props {
  hooks: HookCandidate[];
  cuts: Cut[];
  durationFinalSec: number;
  rejected: Set<number>;
  setRejected: (s: Set<number>) => void;
  onRender?: () => void;
  durationOriginalSec: number;
}

type ListFilter = "ignorados" | "aplicados" | "todos";

export function AgentPanel({ hooks, cuts, durationFinalSec, rejected, setRejected, durationOriginalSec }: Props) {
  const [hookIdx, setHookIdx] = useState(0);
  const [showAlts, setShowAlts] = useState(false);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [filter, setFilter] = useState<ListFilter>("ignorados");
  const [listOpen, setListOpen] = useState(false);

  const hook = hooks[hookIdx];
  const applied = cuts.length - rejected.size;
  const hasSelection = selected.size > 0;

  const visibleIndices = (): number[] => {
    return cuts
      .map((_, i) => i)
      .filter((i) => {
        if (filter === "ignorados") return rejected.has(i);
        if (filter === "aplicados") return !rejected.has(i);
        return true;
      });
  };

  const visible = visibleIndices();

  const allIdx = (): number[] => cuts.map((_, i) => i);

  const applyAll = () => setRejected(new Set());
  const ignoreAll = () => setRejected(new Set(allIdx()));
  const applySelected = () => {
    const nr = new Set(rejected);
    selected.forEach((i) => nr.delete(i));
    setRejected(nr);
    setSelected(new Set());
  };
  const ignoreSelected = () => {
    const nr = new Set(rejected);
    selected.forEach((i) => nr.add(i));
    setRejected(nr);
    setSelected(new Set());
  };
  const toggleSelect = (i: number) => {
    const n = new Set(selected);
    if (n.has(i)) n.delete(i);
    else n.add(i);
    setSelected(n);
  };
  const toggleSelectAllVisible = (visibleIdx: number[]) => {
    const allSelected = visibleIdx.every((i) => selected.has(i));
    const n = new Set(selected);
    if (allSelected) visibleIdx.forEach((i) => n.delete(i));
    else visibleIdx.forEach((i) => n.add(i));
    setSelected(n);
  };

  const visibleIdx = visible.slice(0, 50);
  const allVisibleSelected = visibleIdx.length > 0 && visibleIdx.every((i) => selected.has(i));

  return (
    <div className="bg-bg p-5 flex flex-col gap-3 w-[460px] shrink-0 h-full min-h-0 overflow-hidden">
      <div className="text-xs uppercase tracking-[0.12em] text-ink-3 font-bold mb-1">
        Decisiones del agente
      </div>

      {hook && (
        <div className="bg-gradient-to-b from-lime/15 to-transparent bg-surface border border-lime/30 rounded-xl p-3.5 shrink-0">
          <div className="flex items-center justify-between mb-1.5">
            <div className="text-[10.5px] uppercase tracking-[0.1em] text-lime font-bold">
              Gancho elegido · score {hook.score.toFixed(0)}
            </div>
            <span className="mono text-[10.5px] text-ink-3">
              {formatHMSShort(hook.start)} → {formatHMSShort(hook.end)}
            </span>
          </div>
          <p className="text-[13.5px] font-medium leading-snug tracking-[-0.005em] m-0 line-clamp-2">
            "{hookExcerpt(hook.text)}"
          </p>
          <div className="flex gap-1.5 mt-2.5">
            <button
              onClick={() => setHookIdx((i) => (i + 1) % hooks.length)}
              className="text-[11.5px] font-semibold py-1.5 px-2.5 rounded-md bg-elevated text-ink border border-line hover:bg-line"
            >
              Cambiar
            </button>
            <button
              onClick={() => setShowAlts((v) => !v)}
              className="text-[11.5px] font-semibold py-1.5 px-2.5 rounded-md text-ink-2 hover:bg-elevated hover:text-ink"
            >
              {showAlts ? "Ocultar" : `Ver ${hooks.length - 1} alternativas`}
            </button>
          </div>
          {showAlts && (
            <div className="mt-2 flex flex-col gap-1">
              {hooks.map((h, i) => (
                <button
                  key={i}
                  onClick={() => setHookIdx(i)}
                  className={
                    "text-left text-[11.5px] p-1.5 px-2 rounded border " +
                    (i === hookIdx
                      ? "border-lime/40 bg-lime/10 text-ink"
                      : "border-line bg-surface text-ink-2 hover:text-ink")
                  }
                >
                  <span className="mono text-ink-3 mr-2">{formatHMSShort(h.start)}</span>
                  <span className="mono text-ink-3">· {h.score.toFixed(0)}</span>
                  <div className="mt-0.5 line-clamp-2">{h.text.split("—")[0]}</div>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="bg-surface border border-line rounded-2xl overflow-hidden flex flex-col flex-1 min-h-0">
        <div className="px-[18px] py-3 border-b border-line">
          <div className="flex justify-between items-center mb-1.5">
            <h4 className="m-0 text-[13px] font-semibold">Cortes</h4>
            <div className="text-[11px] mono flex gap-2">
              <span className="text-lime">{applied.toLocaleString("es-CO")} aplicados</span>
              {rejected.size > 0 && (
                <span className="text-danger">{rejected.size.toLocaleString("es-CO")} ignorados</span>
              )}
            </div>
          </div>
          <div className="text-[10.5px] text-ink-3 mono flex justify-between">
            <span>{formatHMS(durationOriginalSec)} → {formatHMS(durationFinalSec)}</span>
            <span>{((1 - durationFinalSec / durationOriginalSec) * 100).toFixed(1)}% recortado</span>
          </div>
        </div>

        <div className="px-3.5 py-2 border-b border-line-soft flex items-center gap-1.5">
          <button
            onClick={applyAll}
            className="text-[11px] font-semibold py-1 px-2 rounded-md bg-lime/15 text-lime hover:bg-lime/25"
          >
            ✓ Aplicar todos
          </button>
          <button
            onClick={ignoreAll}
            className="text-[11px] font-semibold py-1 px-2 rounded-md bg-danger/15 text-danger hover:bg-danger/25"
          >
            ✕ Ignorar todos
          </button>
          <button
            onClick={() => setListOpen((v) => !v)}
            className="ml-auto text-[11px] font-semibold py-1 px-2 rounded-md text-ink-3 hover:bg-elevated hover:text-ink"
          >
            {listOpen ? "Ocultar lista ▾" : "Revisar lista ▸"}
          </button>
        </div>

        {listOpen && (
          <>
            <div className="px-3.5 py-1.5 border-b border-line-soft flex items-center gap-1 text-[10.5px]">
              <FilterChip active={filter === "ignorados"} onClick={() => setFilter("ignorados")}>
                Ignorados ({rejected.size})
              </FilterChip>
              <FilterChip active={filter === "aplicados"} onClick={() => setFilter("aplicados")}>
                Aplicados ({applied})
              </FilterChip>
              <FilterChip active={filter === "todos"} onClick={() => setFilter("todos")}>
                Todos ({cuts.length})
              </FilterChip>
              <label className="flex items-center gap-1.5 text-[10.5px] text-ink-2 cursor-pointer select-none ml-auto">
                <input
                  type="checkbox"
                  checked={allVisibleSelected}
                  onChange={() => toggleSelectAllVisible(visibleIdx)}
                  className="accent-lime w-3 h-3"
                />
                Sel. visibles
              </label>
            </div>

            {hasSelection && (
              <div className="px-3.5 py-1.5 border-b border-line-soft flex items-center gap-1.5 bg-elevated/40">
                <span className="text-[10.5px] text-ink-2 mono">{selected.size} sel.</span>
                <button
                  onClick={applySelected}
                  className="text-[10.5px] font-semibold py-0.5 px-1.5 rounded bg-lime text-bg"
                >
                  Aplicar
                </button>
                <button
                  onClick={ignoreSelected}
                  className="text-[10.5px] font-semibold py-0.5 px-1.5 rounded bg-danger/80 text-bg"
                >
                  Ignorar
                </button>
                <button
                  onClick={() => setSelected(new Set())}
                  className="ml-auto text-[10.5px] text-ink-3 hover:text-ink"
                >
                  Deseleccionar
                </button>
              </div>
            )}

            <div className="flex-1 min-h-0 overflow-auto">
              {visibleIdx.length === 0 ? (
                <div className="p-6 text-center text-xs text-ink-3">
                  {filter === "ignorados"
                    ? "No hay cortes ignorados. Todo está aplicado al video."
                    : "Sin resultados."}
                </div>
              ) : (
                visibleIdx.map((i) => (
                  <CutItem
                    key={i}
                    cut={cuts[i]}
                    applied={!rejected.has(i)}
                    selected={selected.has(i)}
                    onToggleApplied={() => {
                      const nr = new Set(rejected);
                      if (nr.has(i)) nr.delete(i);
                      else nr.add(i);
                      setRejected(nr);
                    }}
                    onToggleSelect={() => toggleSelect(i)}
                  />
                ))
              )}
              {visible.length > 50 && (
                <div className="px-[18px] py-3 text-xs text-ink-3 mono text-center">
                  +{(visible.length - 50).toLocaleString("es-CO")} más
                </div>
              )}
            </div>
          </>
        )}
      </div>

    </div>
  );
}

function FilterChip({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      className={
        "text-[10.5px] font-semibold py-1 px-2 rounded-md border transition " +
        (active
          ? "bg-lime/15 text-lime border-lime/30"
          : "bg-transparent text-ink-3 border-line hover:text-ink hover:bg-elevated")
      }
    >
      {children}
    </button>
  );
}

function CutItem({
  cut,
  applied,
  selected,
  onToggleApplied,
  onToggleSelect,
}: {
  cut: Cut;
  applied: boolean;
  selected: boolean;
  onToggleApplied: () => void;
  onToggleSelect: () => void;
}) {
  const icon = iconForReason(cut.reason);
  return (
    <div
      className={
        "px-[18px] py-2.5 border-b border-line-soft flex items-center gap-3 last:border-0 transition-colors " +
        (selected ? "bg-elevated/60 " : "") +
        (!applied ? "opacity-50" : "")
      }
    >
      <input
        type="checkbox"
        checked={selected}
        onChange={onToggleSelect}
        className="accent-lime w-3.5 h-3.5 shrink-0"
      />
      <div
        className={
          "w-7 h-7 rounded-lg grid place-items-center text-[13px] shrink-0 text-bg font-bold " +
          icon.cls
        }
      >
        {icon.label}
      </div>
      <div className="flex-1 min-w-0">
        <div className="text-[13px] font-medium truncate">{cut.detail || icon.name}</div>
        <div className="mono text-[11px] text-ink-3">
          {formatHMSShort(cut.start)} → {formatHMSShort(cut.end)} ·{" "}
          {formatDuration(cut.end - cut.start)}
        </div>
      </div>
      <button
        onClick={onToggleApplied}
        title={applied ? "Aplicado — click para ignorar" : "Ignorado — click para aplicar"}
        className={
          "w-7 h-6 rounded-md border text-[10.5px] font-bold grid place-items-center transition " +
          (applied
            ? "bg-lime border-lime text-bg"
            : "bg-transparent border-line text-ink-3 hover:text-ink hover:bg-elevated")
        }
      >
        {applied ? "✓" : "—"}
      </button>
    </div>
  );
}

function iconForReason(reason: string): { label: string; cls: string; name: string } {
  switch (reason) {
    case "zoom_chatter":
      return { label: "Z", cls: "bg-lila", name: "Zoom-chatter" };
    case "pause":
      return { label: "⏸", cls: "bg-ink-2", name: "Pausa" };
    case "low_density":
      return { label: "M", cls: "bg-warn", name: "Muletilla" };
    case "mixed":
      return { label: "F", cls: "bg-rose", name: "Arrastre" };
    case "repetition":
      return { label: "R", cls: "bg-rose", name: "Repetición" };
    case "filler":
      return { label: "M", cls: "bg-warn", name: "Muletilla" };
    default:
      return { label: "·", cls: "bg-ink-3", name: reason };
  }
}

function hookExcerpt(text: string): string {
  const i = text.indexOf("—");
  if (i > 0) return text.slice(0, i).trim();
  return text.slice(0, 140).trim();
}
