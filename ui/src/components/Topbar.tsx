interface Props {
  crumbs: { label: string; active?: boolean; onClick?: () => void }[];
  onReanalyze?: () => void;
  onRender?: () => void;
  activeTab?: TabKey;
  onTabChange?: (k: TabKey) => void;
}

export type TabKey = "editor" | "assets" | "templates" | "properties";

const TABS: { key: TabKey; label: string }[] = [
  { key: "editor", label: "Editor" },
  { key: "assets", label: "Assets" },
  { key: "templates", label: "Templates" },
  { key: "properties", label: "Properties" },
];

export function Topbar({ crumbs, onReanalyze, onRender, activeTab = "editor", onTabChange }: Props) {
  return (
    <div className="flex items-center justify-between px-6 border-b border-line bg-bg h-16">
      <div className="flex items-center gap-6">
        <div className="flex items-center gap-2.5 text-ink-2 text-[13px]">
          {crumbs.map((c, i) => (
            <span key={i} className="flex items-center gap-2.5">
              {c.onClick ? (
                <button
                  onClick={c.onClick}
                  className={
                    (c.active ? "text-ink font-semibold" : "text-ink-2 hover:text-ink") +
                    " bg-transparent border-0 p-0 cursor-pointer"
                  }
                >
                  {c.label}
                </button>
              ) : (
                <span className={c.active ? "text-ink font-semibold" : ""}>{c.label}</span>
              )}
              {i < crumbs.length - 1 && <span className="text-ink-3">/</span>}
            </span>
          ))}
        </div>
        <nav className="flex items-center gap-1 ml-2">
          {TABS.map((t) => {
            const isActive = t.key === activeTab;
            const enabled = t.key === "editor"; // resto son placeholders en H3
            return (
              <button
                key={t.key}
                onClick={() => enabled && onTabChange?.(t.key)}
                disabled={!enabled}
                className={
                  "text-[13px] py-1.5 px-3 rounded-[8px] border transition-colors " +
                  (isActive
                    ? "bg-elevated text-ink border-line font-semibold"
                    : enabled
                      ? "bg-transparent text-ink-2 border-transparent hover:text-ink hover:bg-elevated/60"
                      : "bg-transparent text-ink-3 border-transparent cursor-not-allowed opacity-50")
                }
                title={enabled ? "" : "Disponible en hitos siguientes"}
              >
                {t.label}
              </button>
            );
          })}
        </nav>
      </div>
      <div className="flex items-center gap-2">
        <button
          onClick={onReanalyze}
          className="text-[13px] font-semibold py-2 px-4 rounded-[10px] bg-elevated text-ink border border-line hover:bg-line"
        >
          Re-analizar
        </button>
        <button
          onClick={onRender}
          className="text-[13px] font-semibold py-2 px-4 rounded-[10px] bg-lime text-bg hover:brightness-110"
        >
          Exportar MP4
        </button>
      </div>
    </div>
  );
}
