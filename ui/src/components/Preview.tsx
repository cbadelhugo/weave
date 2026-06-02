import { useEffect, useRef, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { exists } from "@tauri-apps/plugin-fs";
import { formatHMSShort } from "../lib/format";
import { isTauri } from "../lib/weave";

interface Props {
  durationSec: number;
  outputDir?: string;
  onRequestGenerate?: () => void;
}

export function Preview({ durationSec, outputDir, onRequestGenerate }: Props) {
  const [videoSrc, setVideoSrc] = useState<string | null>(null);
  const [checking, setChecking] = useState(true);
  const [position, setPosition] = useState(0);
  const [actualDuration, setActualDuration] = useState<number | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    if (!isTauri() || !outputDir) {
      setChecking(false);
      return;
    }
    let cancelled = false;
    (async () => {
      const candidates = [`${outputDir}/preview.mp4`, `${outputDir}/edited.mp4`];
      for (const path of candidates) {
        try {
          const ok = await exists(path);
          if (ok && !cancelled) {
            setVideoSrc(convertFileSrc(path));
            setChecking(false);
            return;
          }
        } catch {
          // ignore
        }
      }
      if (!cancelled) setChecking(false);
    })();
    return () => {
      cancelled = true;
    };
  }, [outputDir]);

  const shownDuration = actualDuration ?? durationSec;

  return (
    <div className="bg-surface border border-line rounded-[18px] overflow-hidden mb-[18px]">
      <div className="aspect-video bg-black relative grid place-items-center">
        {videoSrc ? (
          <video
            ref={videoRef}
            src={videoSrc}
            controls
            className="w-full h-full"
            onTimeUpdate={(e) => setPosition(e.currentTarget.currentTime)}
            onLoadedMetadata={(e) => setActualDuration(e.currentTarget.duration)}
          />
        ) : (
          <PreviewPlaceholder
            checking={checking}
            inTauri={isTauri()}
            onRequestGenerate={onRequestGenerate}
          />
        )}
      </div>
      <div className="px-[18px] py-3.5 flex justify-between items-center text-[13px] text-ink-2 border-t border-line-soft">
        <span className="mono">
          {formatHMSShort(position)} / {formatHMSShort(shownDuration)}
        </span>
        <span>
          {videoSrc ? "Preview con cortes aplicados · gancho al inicio" : "Sin preview generado"}
        </span>
      </div>
    </div>
  );
}

function PreviewPlaceholder({
  checking,
  inTauri,
  onRequestGenerate,
}: {
  checking: boolean;
  inTauri: boolean;
  onRequestGenerate?: () => void;
}) {
  return (
    <div className="bg-gradient-to-br from-elevated to-bg w-full h-full grid place-items-center">
      <div className="flex flex-col items-center gap-3 text-ink-3 text-[13px]">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} className="w-11 h-11 opacity-40">
          <polygon points="23 7 16 12 23 17 23 7" />
          <rect x="1" y="5" width="15" height="14" rx="2" />
        </svg>
        {checking ? (
          <div>Buscando preview…</div>
        ) : !inTauri ? (
          <div className="text-center max-w-xs">
            Solo se puede reproducir dentro de la app Tauri
          </div>
        ) : (
          <>
            <div>No hay preview generado todavía</div>
            {onRequestGenerate && (
              <button
                onClick={onRequestGenerate}
                className="mt-1 bg-lime text-bg font-semibold text-[12.5px] py-1.5 px-3.5 rounded-md hover:brightness-110"
              >
                Generar preview 480p
              </button>
            )}
          </>
        )}
      </div>
    </div>
  );
}
