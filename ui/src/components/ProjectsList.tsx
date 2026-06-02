import { formatHMS } from "../lib/format";

export interface ProjectListItem {
  id: string;
  name: string;
  durationOriginal: number;
  durationFinal: number;
  cutsCount: number;
}

interface Props {
  items: ProjectListItem[];
  onOpen: (id: string) => void;
}

export function ProjectsList({ items, onOpen }: Props) {
  return (
    <div className="overflow-auto px-7 py-6">
      <div className="flex items-baseline justify-between mb-5">
        <h2 className="text-[22px] font-semibold tracking-tight">Proyectos</h2>
        <div className="text-xs text-ink-3 mono uppercase tracking-[0.1em]">
          {items.length} analizado{items.length === 1 ? "" : "s"}
        </div>
      </div>
      {items.length === 0 ? (
        <div className="text-ink-3 text-sm p-8 text-center bg-surface border border-line rounded-2xl">
          No hay proyectos analizados todavía. Corre <span className="mono text-ink-2">weave analyze &lt;video&gt;</span>.
        </div>
      ) : (
        <div className="grid gap-3" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))" }}>
          {items.map((p) => {
            const reduction = p.durationOriginal > 0
              ? Math.round((1 - p.durationFinal / p.durationOriginal) * 100)
              : 0;
            return (
              <button
                key={p.id}
                onClick={() => onOpen(p.id)}
                className="text-left bg-surface border border-line hover:border-lime/40 hover:bg-elevated rounded-2xl p-4 transition-colors"
              >
                <div className="text-[14px] font-semibold leading-snug truncate">{p.name}</div>
                <div className="mt-2 mono text-[11px] text-ink-3 flex justify-between">
                  <span>{formatHMS(p.durationOriginal)} → {formatHMS(p.durationFinal)}</span>
                  <span className="text-lime">−{reduction}%</span>
                </div>
                <div className="mt-1 text-[11px] text-ink-3 mono">
                  {p.cutsCount.toLocaleString("es-CO")} cortes
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
