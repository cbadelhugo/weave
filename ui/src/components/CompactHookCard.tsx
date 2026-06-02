import { useState } from "react";
import type { HookCandidate } from "../lib/types";
import { formatHMSShort } from "../lib/format";

interface Props {
  hooks: HookCandidate[];
}

function hookExcerpt(text: string): string {
  const i = text.indexOf("—");
  if (i > 0) return text.slice(0, i).trim();
  return text.slice(0, 140).trim();
}

export function CompactHookCard({ hooks }: Props) {
  const [hookIdx, setHookIdx] = useState(0);
  const [showAlts, setShowAlts] = useState(false);
  const hook = hooks[hookIdx];
  if (!hook) return null;

  return (
    <div className="px-5 pt-4 pb-3 border-b border-line-soft bg-gradient-to-b from-lime/10 to-transparent">
      <div className="flex items-center justify-between mb-1.5">
        <div className="text-[10.5px] uppercase tracking-[0.1em] text-lime font-bold">
          Gancho elegido · score {hook.score.toFixed(0)}
        </div>
        <span className="mono text-[10.5px] text-ink-3">
          {formatHMSShort(hook.start)} → {formatHMSShort(hook.end)}
        </span>
      </div>
      <p className="text-[13.5px] font-medium leading-snug tracking-[-0.005em] m-0 line-clamp-2 text-ink">
        "{hookExcerpt(hook.text)}"
      </p>
      <div className="flex gap-1.5 mt-2">
        <button
          onClick={() => setHookIdx((i) => (i + 1) % hooks.length)}
          className="text-[11px] font-semibold py-1 px-2 rounded-md bg-elevated text-ink border border-line hover:bg-line"
        >
          Cambiar
        </button>
        <button
          onClick={() => setShowAlts((v) => !v)}
          className="text-[11px] font-semibold py-1 px-2 rounded-md text-ink-2 hover:bg-elevated hover:text-ink"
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
  );
}
