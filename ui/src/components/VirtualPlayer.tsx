import { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { exists } from "@tauri-apps/plugin-fs";
import type { Cut, HookCandidate } from "../lib/types";
import {
  findSkipEnd,
  mergeRanges,
  editedDuration,
  sourceToEdited,
  editedToSource,
} from "../lib/ranges";
import { formatHMSShort } from "../lib/format";
import { isTauri } from "../lib/weave";

interface Props {
  sourcePath: string;
  cuts: Cut[];
  rejected: Set<number>;
  acceptedExplicit?: Set<number>;
  applyAllProposed?: boolean;
  /** When set, playback starts with this hook segment, then continues from source 0 */
  hook?: HookCandidate;
  hookFirst?: boolean;
  onPosition?: (sourceSec: number) => void;
}

export interface VirtualPlayerHandle {
  seek: (sec: number) => void;
}

export const VirtualPlayer = forwardRef<VirtualPlayerHandle, Props>(function VirtualPlayer(
  {
    sourcePath,
    cuts,
    rejected,
    acceptedExplicit,
    applyAllProposed = true,
    hook,
    hookFirst = true,
    onPosition,
  },
  ref
) {
  const [src, setSrc] = useState<string | null>(null);
  const [sourceDuration, setSourceDuration] = useState<number | null>(null);
  const [position, setPosition] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [missing, setMissing] = useState(false);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [hookConsumed, setHookConsumed] = useState(false);
  const [, setUserSeeked] = useState(false);
  const [hookStarted, setHookStarted] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);
  const seekBarRef = useRef<HTMLDivElement>(null);
  // refs paralelos para evitar race conditions con state durante el reset post-hook
  const hookConsumedRef = useRef(false);
  const userSeekedRef = useRef(false);
  // timer determinístico para reset al final del hook (evita depender de timeupdate)
  const hookResetTimerRef = useRef<number | null>(null);

  const cancelHookReset = () => {
    if (hookResetTimerRef.current !== null) {
      window.clearTimeout(hookResetTimerRef.current);
      hookResetTimerRef.current = null;
    }
  };

  const scheduleHookReset = () => {
    const v = videoRef.current;
    if (!v || !hook) return;
    cancelHookReset();
    const remainingMs = Math.max(0, (hook.end - v.currentTime) * 1000);
    hookResetTimerRef.current = window.setTimeout(() => {
      const vv = videoRef.current;
      if (!vv) return;
      if (hookConsumedRef.current || userSeekedRef.current) return;
      hookConsumedRef.current = true;
      setHookConsumed(true);
      vv.currentTime = 0;
      setPosition(0);
      onPosition?.(0);
    }, remainingMs);
  };

  useEffect(() => () => cancelHookReset(), []);

  useImperativeHandle(ref, () => ({
    seek: (sec: number) => {
      const v = videoRef.current;
      if (!v) return;
      userSeekedRef.current = true;
      hookConsumedRef.current = true;
      cancelHookReset();
      setUserSeeked(true);
      setHookConsumed(true); // user took control — don't auto-reset to 0
      v.currentTime = Math.max(0, Math.min(sec, v.duration || sec));
    },
  }));

  const baseSkipRanges = useMemo(() => {
    const applied = cuts.filter((_, i) => {
      if (rejected.has(i)) return false;
      if (acceptedExplicit) return acceptedExplicit.has(i);
      return applyAllProposed;
    });
    return mergeRanges(applied.map((c) => ({ start: c.start, end: c.end })));
  }, [cuts, rejected, acceptedExplicit, applyAllProposed]);

  // When hook-first is active AND it's already been consumed, also skip the hook range
  const skipRanges = useMemo(() => {
    if (!hook || !hookFirst || !hookConsumed) return baseSkipRanges;
    return mergeRanges([...baseSkipRanges, { start: hook.start, end: hook.end }]);
  }, [baseSkipRanges, hook, hookFirst, hookConsumed]);

  useEffect(() => {
    if (!isTauri()) {
      setSrc(null);
      setMissing(true);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const ok = await exists(sourcePath);
        if (cancelled) return;
        if (!ok) {
          setMissing(true);
          return;
        }
        setSrc(convertFileSrc(sourcePath));
        setMissing(false);
      } catch {
        if (!cancelled) setMissing(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [sourcePath]);

  const handleTimeUpdate = () => {
    const v = videoRef.current;
    if (!v) return;
    const t = v.currentTime;

    // hook-first: cuando termina el hook, reset a source 0 (refs evitan race)
    if (hook && hookFirst && !hookConsumedRef.current && !userSeekedRef.current && t >= hook.end - 0.05) {
      hookConsumedRef.current = true;
      setHookConsumed(true);
      v.currentTime = 0;
      setPosition(0);
      onPosition?.(0);
      return;
    }

    // Mientras reproduce el hook no aplicamos otros skip ranges
    if (hook && hookFirst && hookStarted && !hookConsumedRef.current && !userSeekedRef.current) {
      setPosition(t);
      onPosition?.(t);
      return;
    }

    const jumpTo = findSkipEnd(skipRanges, t);
    if (jumpTo !== null) {
      const next = jumpTo + 0.01;
      const dur = v.duration || sourceDuration || Infinity;
      if (next >= dur) {
        v.pause();
      } else {
        v.currentTime = next;
      }
      setPosition(next);
      onPosition?.(next);
    } else {
      setPosition(t);
      onPosition?.(t);
    }
  };

  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    const jumpTo = findSkipEnd(skipRanges, v.currentTime);
    if (jumpTo !== null) {
      v.currentTime = jumpTo + 0.01;
    }
  }, [skipRanges]);

  const togglePlay = () => {
    const v = videoRef.current;
    if (!v) return;
    if (v.paused) {
      // Primer play con hook activo: posiciona en hook.start antes de reproducir
      if (hook && hookFirst && !hookStarted && !hookConsumedRef.current && !userSeekedRef.current) {
        v.currentTime = hook.start;
        setHookStarted(true);
        // schedule el reset a 0 cuando se acabe el hook (no depende de timeupdate)
        scheduleHookReset();
      } else if (hook && hookFirst && hookStarted && !hookConsumedRef.current && !userSeekedRef.current) {
        // reanudar reproducción de hook: re-schedule por si la pausa interrumpió
        scheduleHookReset();
      }
      v.play();
    } else {
      cancelHookReset();
      v.pause();
    }
  };
  const skip = (delta: number) => {
    const v = videoRef.current;
    if (!v) return;
    userSeekedRef.current = true;
    hookConsumedRef.current = true;
    cancelHookReset();
    setUserSeeked(true);
    setHookConsumed(true);
    v.currentTime = Math.max(0, Math.min((v.duration || 0) - 0.1, v.currentTime + delta));
  };
  const toggleMute = () => {
    const v = videoRef.current;
    if (!v) return;
    v.muted = !v.muted;
    setMuted(v.muted);
  };
  const setVol = (val: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.volume = val;
    setVolume(val);
    if (val > 0 && muted) {
      v.muted = false;
      setMuted(false);
    }
  };
  const fullscreen = () => {
    const v = videoRef.current;
    if (!v) return;
    if (document.fullscreenElement) document.exitFullscreen();
    else v.requestFullscreen();
  };

  const handleSeekBarClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const v = videoRef.current;
    const bar = seekBarRef.current;
    if (!v || !bar || !editedDur) return;
    userSeekedRef.current = true;
    hookConsumedRef.current = true;
    cancelHookReset();
    setUserSeeked(true);
    setHookConsumed(true);
    const rect = bar.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const editedTarget = frac * editedDur;
    const sourceTarget = editedToSource(editedTarget, skipRanges);
    v.currentTime = sourceTarget;
  };

  const editedDur = sourceDuration ? editedDuration(sourceDuration, skipRanges) : 0;
  const editedPos = sourceToEdited(position, skipRanges);
  const editedPct = editedDur > 0 ? (editedPos / editedDur) * 100 : 0;

  return (
    <div className="bg-surface border border-line rounded-[18px] overflow-hidden mb-[18px]">
      <div
        className="bg-black relative grid place-items-center"
        style={{ aspectRatio: sourceDuration && videoRef.current
          ? `${videoRef.current.videoWidth || 16}/${videoRef.current.videoHeight || 9}`
          : "16/9" }}
      >
        {src ? (
          <video
            ref={videoRef}
            src={src}
            preload="metadata"
            className="w-full h-full"
            style={{ objectFit: "contain" }}
            onTimeUpdate={handleTimeUpdate}
            onLoadedMetadata={(e) => {
              setSourceDuration(e.currentTarget.duration);
              setVolume(e.currentTarget.volume);
            }}
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onSeeked={handleTimeUpdate}
            onClick={togglePlay}
          />
        ) : (
          <PlaceholderBlock missing={missing} inTauri={isTauri()} />
        )}
      </div>

      {/* custom control bar */}
      {src && (
        <div className="px-4 py-3 border-t border-line-soft bg-bg/40 flex items-center gap-3">
          <IconBtn onClick={() => skip(-15)} title="−15s">
            <Skip15Back />
          </IconBtn>
          <IconBtn onClick={togglePlay} title={playing ? "Pausa" : "Play"} accent>
            {playing ? <IconPause /> : <IconPlay />}
          </IconBtn>
          <IconBtn onClick={() => skip(15)} title="+15s">
            <Skip15Fwd />
          </IconBtn>

          <span className="mono text-[12px] text-ink-2 tabular-nums whitespace-nowrap">
            {formatHMSShort(editedPos)} / {formatHMSShort(editedDur)}
          </span>

          <div
            ref={seekBarRef}
            onClick={handleSeekBarClick}
            className="flex-1 h-2 bg-elevated rounded-full relative cursor-pointer group"
          >
            <div
              className="absolute left-0 top-0 bottom-0 bg-lime rounded-full"
              style={{ width: `${editedPct}%` }}
            />
            <div
              className="absolute top-1/2 -translate-y-1/2 w-3 h-3 rounded-full bg-lime shadow-[0_0_6px_rgba(201,248,74,0.7)] opacity-0 group-hover:opacity-100 transition"
              style={{ left: `calc(${editedPct}% - 6px)` }}
            />
          </div>

          <IconBtn onClick={toggleMute} title={muted ? "Activar audio" : "Silenciar"}>
            {muted || volume === 0 ? <IconMute /> : <IconVolume />}
          </IconBtn>
          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={muted ? 0 : volume}
            onChange={(e) => setVol(Number(e.currentTarget.value))}
            className="w-16 accent-lime"
          />

          <IconBtn onClick={fullscreen} title="Pantalla completa">
            <IconFs />
          </IconBtn>
        </div>
      )}

      <div className="px-4 py-2 flex justify-between items-center text-[11px] text-ink-3 border-t border-line-soft mono">
        <span>
          edit {formatHMSShort(editedPos)} / {formatHMSShort(editedDur)}
        </span>
        <span>
          fuente {formatHMSShort(position)} / {formatHMSShort(sourceDuration ?? 0)} ·{" "}
          <span className={playing ? "text-lime" : ""}>{playing ? "▶ live" : "pausa"}</span>
        </span>
      </div>
    </div>
  );
});

function IconBtn({
  children,
  onClick,
  title,
  accent,
}: {
  children: React.ReactNode;
  onClick: () => void;
  title: string;
  accent?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      title={title}
      className={
        "w-9 h-9 rounded-full grid place-items-center transition shrink-0 " +
        (accent
          ? "bg-lime text-bg hover:brightness-110"
          : "text-ink-2 hover:text-ink hover:bg-elevated")
      }
    >
      {children}
    </button>
  );
}

const sw = 2;
const stroke = "currentColor";
const fill = "currentColor";

function IconPlay() {
  return (
    <svg viewBox="0 0 24 24" fill={fill} className="w-4 h-4 ml-0.5">
      <polygon points="6 4 20 12 6 20 6 4" />
    </svg>
  );
}
function IconPause() {
  return (
    <svg viewBox="0 0 24 24" fill={fill} className="w-4 h-4">
      <rect x="6" y="4" width="4" height="16" />
      <rect x="14" y="4" width="4" height="16" />
    </svg>
  );
}
function Skip15Back() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={sw} className="w-4 h-4">
      <path d="M3 12a9 9 0 1 0 3-6.7L3 8" />
      <path d="M3 3v5h5" />
      <text x="12" y="15" fontSize="7" fill={fill} stroke="none" textAnchor="middle">15</text>
    </svg>
  );
}
function Skip15Fwd() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={sw} className="w-4 h-4">
      <path d="M21 12a9 9 0 1 1-3-6.7L21 8" />
      <path d="M21 3v5h-5" />
      <text x="12" y="15" fontSize="7" fill={fill} stroke="none" textAnchor="middle">15</text>
    </svg>
  );
}
function IconVolume() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={sw} className="w-4 h-4">
      <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" fill={fill} />
      <path d="M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07" />
    </svg>
  );
}
function IconMute() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={sw} className="w-4 h-4">
      <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" fill={fill} />
      <line x1="23" y1="9" x2="17" y2="15" />
      <line x1="17" y1="9" x2="23" y2="15" />
    </svg>
  );
}
function IconFs() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={sw} className="w-4 h-4">
      <path d="M3 8V3h5M21 8V3h-5M3 16v5h5M21 16v5h-5" />
    </svg>
  );
}

function PlaceholderBlock({ missing, inTauri }: { missing: boolean; inTauri: boolean }) {
  return (
    <div className="flex flex-col items-center gap-2 text-ink-3 text-[13px] py-10">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} className="w-11 h-11 opacity-40">
        <polygon points="23 7 16 12 23 17 23 7" />
        <rect x="1" y="5" width="15" height="14" rx="2" />
      </svg>
      {!inTauri ? (
        <div className="text-center max-w-xs">Solo se puede reproducir dentro de la app Tauri</div>
      ) : missing ? (
        <div>No se encuentra el video fuente</div>
      ) : (
        <div>Cargando…</div>
      )}
    </div>
  );
}
