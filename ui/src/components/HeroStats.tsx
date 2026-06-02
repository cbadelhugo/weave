import { formatHMS, formatPercent } from "../lib/format";
import type { ProjectMeta } from "../lib/types";

interface Props {
  meta: ProjectMeta;
  status?: "ready" | "analyzing" | "rendering" | "error";
  /** Banner slim de una sola fila (Daydream-style). Sin cards grandes. */
  compact?: boolean;
}

const STATUS_LABEL = {
  ready: "Análisis listo",
  analyzing: "Analizando…",
  rendering: "Renderizando…",
  error: "Error",
} as const;

export function HeroStats({ meta, status = "ready", compact = false }: Props) {
  const reduction = (meta.duration_original - meta.duration_final) / meta.duration_original;

  if (compact) {
    return (
      <div className="flex flex-col gap-1.5">
        {/* Fila 1: nombre + meta + estado */}
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-baseline gap-3 min-w-0 flex-1">
            <h1 className="text-[16px] font-semibold tracking-tight m-0 shrink-0">{meta.name}</h1>
            <div className="text-ink-3 text-[11px] mono truncate min-w-0">
              {meta.source_file} · {meta.source_meta}
            </div>
          </div>
          <div className="flex gap-1.5 items-center text-[10px] uppercase tracking-[0.1em] text-lime font-bold shrink-0">
            <span className="inline-block w-1.5 h-1.5 rounded-full bg-lime shadow-[0_0_6px_var(--color-lime)]" />
            {STATUS_LABEL[status]}
          </div>
        </div>
        {/* Fila 2: stats inline */}
        <div className="flex items-center flex-wrap gap-x-5 gap-y-1">
          <InlineStat value={formatHMS(meta.duration_original)} label="Original" />
          <Sep />
          <InlineStat value={formatHMS(meta.duration_final)} label="Final" highlight />
          <Sep />
          <InlineStat value={formatPercent(reduction)} label="Reducción" />
          <Sep />
          <InlineStat value={String(meta.cuts_count)} label="Cortes" />
        </div>
      </div>
    );
  }

  return (
    <div className="bg-surface border border-line rounded-[18px] p-[22px] mb-[18px]">
      <div className="flex justify-between items-start mb-3.5">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight m-0">{meta.name}</h1>
          <div className="text-ink-2 text-[13px] mt-1 mono">
            {meta.source_file} · {meta.source_meta}
          </div>
        </div>
        <div className="flex gap-1.5 items-center text-[11px] uppercase tracking-[0.1em] text-lime font-bold">
          <span className="inline-block w-1.5 h-1.5 rounded-full bg-lime shadow-[0_0_6px_var(--color-lime)]" />
          {STATUS_LABEL[status]}
        </div>
      </div>
      <div className="grid grid-cols-4 gap-3 mt-2">
        <Stat value={formatHMS(meta.duration_original)} label="Duración original" />
        <Stat value={formatHMS(meta.duration_final)} label="Duración final" highlight />
        <Stat value={formatPercent(reduction)} label="Reducción" />
        <Stat value={String(meta.cuts_count)} label="Cortes propuestos" />
      </div>
    </div>
  );
}

function InlineStat({ value, label, highlight }: { value: string; label: string; highlight?: boolean }) {
  return (
    <div className="flex items-baseline gap-2">
      <span className={"text-[14px] font-bold tracking-tight leading-none " + (highlight ? "text-lime" : "text-ink")}>
        {value}
      </span>
      <span className="text-[10px] text-ink-3 uppercase tracking-[0.06em] font-semibold">
        {label}
      </span>
    </div>
  );
}

function Sep() {
  return <span className="text-ink-3 text-[10px]">·</span>;
}

function Stat({ value, label, highlight }: { value: string; label: string; highlight?: boolean }) {
  return (
    <div className="bg-bg border border-line rounded-xl px-4 py-3.5">
      <div className={"text-[22px] font-bold tracking-tight leading-none " + (highlight ? "text-lime" : "")}>
        {value}
      </div>
      <div className="text-[11px] text-ink-3 uppercase tracking-[0.06em] mt-1.5 font-semibold">
        {label}
      </div>
    </div>
  );
}
