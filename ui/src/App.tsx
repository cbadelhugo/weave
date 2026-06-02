import { useEffect, useMemo, useRef, useState } from "react";
import { Sidebar } from "./components/Sidebar";
import { Topbar, type TabKey } from "./components/Topbar";
import { HeroStats } from "./components/HeroStats";
import { VirtualPlayer, type VirtualPlayerHandle } from "./components/VirtualPlayer";
import { Timeline } from "./components/Timeline";
import { CompactHookCard } from "./components/CompactHookCard";
import { RunOverlay } from "./components/RunOverlay";
import { ProjectsList, type ProjectListItem } from "./components/ProjectsList";
import { TranscriptPanel } from "./components/TranscriptPanel";
import type { Cut, CutsFile, HookCandidate, ProjectMeta } from "./lib/types";
import { runWeave, isTauri, type WeaveRunHandle } from "./lib/weave";
import { editedDuration, mergeRanges } from "./lib/ranges";
import { loadEdits, saveEdits, type Edits, type CutOverride } from "./lib/edits";

interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
}

interface ProjectData {
  meta: ProjectMeta;
  cuts: Cut[];
  hooks: HookCandidate[];
  transcript: TranscriptSegment[];
}

const SAMPLE = "/sample/session-series";
const SAMPLE_VIDEO_PATH =
  "./Entregables Mayo/202504 Café Ritual 5 excusas/GMT20250425-140555_Recording_1362x720.mp4";
const SAMPLE_OUTPUT_DIR = "./output/session-series-5-excusas";

async function loadSample(): Promise<ProjectData> {
  const [metaR, cutsR, hookR, trR] = await Promise.all([
    fetch(`${SAMPLE}/meta.json`),
    fetch(`${SAMPLE}/cuts.json`),
    fetch(`${SAMPLE}/hook.json`),
    fetch(`${SAMPLE}/transcript.json`).catch(() => null),
  ]);
  const meta = (await metaR.json()) as ProjectMeta;
  const cutsData = (await cutsR.json()) as CutsFile;
  const hooks = (await hookR.json()) as HookCandidate[];
  let transcript: TranscriptSegment[] = [];
  if (trR && trR.ok) {
    try {
      const tj = await trR.json();
      transcript = Array.isArray(tj?.segments) ? tj.segments : [];
    } catch { /* ignore */ }
  }
  return { meta, cuts: cutsData.cuts, hooks, transcript };
}

interface RunState {
  title: string;
  lines: string[];
  running: boolean;
  exitCode?: number | null;
  handle?: WeaveRunHandle;
}

function App() {
  const [data, setData] = useState<ProjectData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [run, setRun] = useState<RunState | null>(null);
  const [rejected, setRejected] = useState<Set<number>>(new Set());
  const [overrides, setOverrides] = useState<Record<string, CutOverride>>({});
  const [customCuts, setCustomCuts] = useState<Cut[]>([]);
  const [editsLoaded, setEditsLoaded] = useState(false);
  const [playheadSec, setPlayheadSec] = useState(0);
  const [showProjects, setShowProjects] = useState(false);
  const [activeTab, setActiveTab] = useState<TabKey>("editor");
  const playerRef = useRef<VirtualPlayerHandle>(null);

  const reload = async () => {
    try {
      const project = await loadSample();
      setData(project);
      const edits = await loadEdits(SAMPLE_OUTPUT_DIR);
      setRejected(new Set(edits.rejected));
      setOverrides(edits.overrides ?? {});
      setCustomCuts(edits.custom_cuts ?? []);
      setEditsLoaded(true);
    } catch (e) {
      setError(String(e));
    }
  };

  useEffect(() => {
    void reload();
  }, []);

  // Autosave (debounced) cuando cambia cualquier parte de edits
  useEffect(() => {
    if (!editsLoaded || !data) return;
    const timer = setTimeout(() => {
      const edits: Edits = {
        version: 1,
        rejected: Array.from(rejected).sort((a, b) => a - b),
        overrides,
        custom_cuts: customCuts,
      };
      void saveEdits(SAMPLE_OUTPUT_DIR, edits);
    }, 400);
    return () => clearTimeout(timer);
  }, [rejected, overrides, customCuts, editsLoaded, data]);

  // Cuts originales + overrides aplicados + custom al final
  const effectiveCuts = useMemo<Cut[]>(() => {
    if (!data) return [];
    const base: Cut[] = data.cuts.map((c, i) => {
      const o = overrides[String(i)];
      if (!o) return c;
      return {
        ...c,
        start: o.start ?? c.start,
        end: o.end ?? c.end,
      };
    });
    return [...base, ...customCuts];
  }, [data, overrides, customCuts]);

  const runCommand = async (title: string, args: string[], refreshOnSuccess = false) => {
    if (!isTauri()) {
      alert("Esta acción solo funciona dentro de la app Tauri (npm run tauri dev), no en el navegador.");
      return;
    }
    setRun({ title, lines: [], running: true });
    try {
      const handle = await runWeave({
        args,
        onStdout: (line) =>
          setRun((r) => (r ? { ...r, lines: [...r.lines, line] } : r)),
        onStderr: (line) =>
          setRun((r) => (r ? { ...r, lines: [...r.lines, line] } : r)),
      });
      setRun((r) => (r ? { ...r, handle } : r));
      const { code } = await handle.done;
      setRun((r) => (r ? { ...r, running: false, exitCode: code } : r));
      if (refreshOnSuccess && code === 0) {
        await reload();
      }
    } catch (e) {
      setRun((r) =>
        r ? { ...r, running: false, exitCode: -1, lines: [...r.lines, `\n[error] ${e}\n`] } : r
      );
    }
  };

  const onReanalyze = () =>
    runCommand("Re-analizando Café Ritual", ["analyze", SAMPLE_VIDEO_PATH], true);

  const onRender = () =>
    runCommand("Exportar MP4", ["render", SAMPLE_VIDEO_PATH, "--analysis-dir", SAMPLE_OUTPUT_DIR]);

  // Edición Daydream-style: el usuario selecciona texto en el transcript.
  // "Eliminar" → custom_cut sobre el rango. "Restaurar" → ignora cortes auto que cubren el rango.
  const handleDeleteRange = (start: number, end: number) => {
    if (!data || end <= start) return;
    setCustomCuts((prev) => [
      ...prev,
      { start, end, reason: "custom", detail: "Selección eliminada" },
    ]);
  };

  const handleRestoreRange = (start: number, end: number) => {
    if (!data) return;
    // 1) Marcar como rejected los cortes auto cuyo rango se solapa con [start, end]
    const nr = new Set(rejected);
    data.cuts.forEach((c, i) => {
      if (c.end > start && c.start < end) nr.add(i);
    });
    setRejected(nr);
    // 2) Eliminar custom_cuts que se solapan con la selección
    setCustomCuts((prev) => prev.filter((c) => !(c.end > start && c.start < end)));
  };

  // Stats derivadas usando cuts efectivos
  const stats = useMemo(() => {
    if (!data) return null;
    const effRejected = rejected; // los índices custom no están en rejected
    const filteredRanges = effectiveCuts
      .filter((_, i) => !effRejected.has(i))
      .map((c) => ({ start: c.start, end: c.end }));
    const finalDur = editedDuration(data.meta.duration_original, mergeRanges(filteredRanges));
    return { finalDur, count: effectiveCuts.length - effRejected.size };
  }, [data, effectiveCuts, rejected]);

  const samplProject: ProjectListItem | null = data
    ? {
        id: "session-series-5-excusas",
        name: data.meta.name,
        durationOriginal: data.meta.duration_original,
        durationFinal: stats?.finalDur ?? data.meta.duration_final,
        cutsCount: stats?.count ?? data.meta.cuts_count,
      }
    : null;

  return (
    <div className="grid h-screen overflow-hidden" style={{ gridTemplateColumns: "64px 1fr" }}>
      <Sidebar
        active={showProjects ? "projects" : "editor"}
        onChange={(k) => {
          if (k === "projects") setShowProjects(true);
          if (k === "editor") setShowProjects(false);
        }}
      />
      <div className="grid overflow-hidden" style={{ gridTemplateRows: "64px 1fr" }}>
        <Topbar
          crumbs={[
            { label: "Projects", onClick: () => setShowProjects(true), active: showProjects },
            ...(!showProjects ? [{ label: data?.meta.name ?? "—", active: true }] : []),
          ]}
          onReanalyze={onReanalyze}
          onRender={onRender}
          activeTab={activeTab}
          onTabChange={setActiveTab}
        />
        {showProjects ? (
          <ProjectsList
            items={samplProject ? [samplProject] : []}
            onOpen={() => setShowProjects(false)}
          />
        ) : (
          /* Daydream-style: banner stats + middle [transcript | video] + bottom timeline full-width */
          <div className="grid overflow-hidden" style={{ gridTemplateRows: "auto minmax(0, 1fr) auto" }}>
            {/* Banner slim: meta del proyecto + stats inline (Daydream-style) */}
            {data && stats && (
              <div className="px-7 py-2.5 border-b border-line">
                <HeroStats
                  meta={{
                    ...data.meta,
                    duration_final: stats.finalDur,
                    cuts_count: stats.count,
                  }}
                  compact
                />
              </div>
            )}
            {/* Middle row */}
            <div className="grid overflow-hidden border-b border-line" style={{ gridTemplateColumns: "minmax(420px, 1fr) minmax(520px, 1.1fr)" }}>
              {/* Izquierda: transcript-as-paragraph (placeholder en H3 — actual TranscriptPanel sigue aquí hasta Bloque B) */}
              <div className="bg-bg overflow-hidden flex flex-col h-full border-r border-line">
                {error && (
                  <div className="text-danger text-sm mono m-5 p-4 bg-surface border border-danger/30 rounded-xl">
                    Error cargando datos: {error}
                  </div>
                )}
                {data && stats && (
                  <div className="flex-1 min-h-0 px-5 pt-4 pb-5 overflow-hidden flex flex-col">
                    <TranscriptPanel
                      segments={data.transcript}
                      cuts={effectiveCuts}
                      rejected={rejected}
                      hook={data.hooks[0]}
                      playheadSec={playheadSec}
                      onSeek={(s) => playerRef.current?.seek(s)}
                      onDeleteRange={handleDeleteRange}
                      onRestoreRange={handleRestoreRange}
                      fillHeight
                    />
                  </div>
                )}
                {!data && !error && (
                  <div className="text-ink-3 text-sm p-8 text-center">Cargando proyecto…</div>
                )}
              </div>

              {/* Derecha: video preview + hook card overlay arriba */}
              {data && stats && (
                <div className="bg-bg overflow-hidden flex flex-col h-full">
                  <CompactHookCard hooks={data.hooks} />
                  <div className="flex-1 min-h-0 px-5 pb-5 overflow-hidden flex items-center justify-center">
                    <VirtualPlayer
                      ref={playerRef}
                      sourcePath={SAMPLE_VIDEO_PATH}
                      cuts={effectiveCuts}
                      rejected={rejected}
                      hook={data.hooks[0]}
                      hookFirst
                      onPosition={setPlayheadSec}
                    />
                  </div>
                </div>
              )}
            </div>

            {/* Bottom row: timeline full-width — altura ajustada al contenido. Tracks CC/V2/V1/A1 vienen en Bloque C */}
            {data && stats && (
              <div className="bg-bg px-7 py-3">
                <Timeline
                  durationSec={data.meta.duration_original}
                  allCuts={effectiveCuts}
                  originalCount={data.cuts.length}
                  rejected={rejected}
                  hook={data.hooks[0]}
                  playheadSec={playheadSec}
                  transcript={data.transcript}
                  onSeek={(s) => playerRef.current?.seek(s)}
                />
              </div>
            )}
          </div>
        )}
      </div>
      {run && (
        <RunOverlay
          title={run.title}
          lines={run.lines}
          running={run.running}
          exitCode={run.exitCode}
          onClose={() => setRun(null)}
          onCancel={run.handle ? () => run.handle?.cancel() : undefined}
        />
      )}
    </div>
  );
}

export default App;
