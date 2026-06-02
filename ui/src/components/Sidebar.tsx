type NavKey = "projects" | "editor" | "library" | "templates" | "settings";

interface Props {
  active: NavKey;
  onChange?: (k: NavKey) => void;
}

function Icon({ name }: { name: NavKey }) {
  const stroke = "currentColor";
  const sw = 2;
  switch (name) {
    case "projects":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={sw}>
          <rect x="3" y="3" width="7" height="9" rx="1.5" />
          <rect x="14" y="3" width="7" height="5" rx="1.5" />
          <rect x="14" y="12" width="7" height="9" rx="1.5" />
          <rect x="3" y="16" width="7" height="5" rx="1.5" />
        </svg>
      );
    case "editor":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={sw}>
          <polygon points="5 3 19 12 5 21 5 3" />
        </svg>
      );
    case "library":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={sw}>
          <path d="M4 6h16M7 12h10M10 18h4" />
        </svg>
      );
    case "templates":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={sw}>
          <rect x="3" y="3" width="18" height="18" rx="2" />
          <path d="M3 9h18M9 21V9" />
        </svg>
      );
    case "settings":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={sw}>
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
        </svg>
      );
  }
}

export function Sidebar({ active, onChange }: Props) {
  const items: NavKey[] = ["projects", "editor", "library", "templates"];
  return (
    <aside className="bg-bg border-r border-line flex flex-col items-center py-4 gap-1.5 w-16">
      <div className="w-9 h-9 rounded-[10px] bg-lime grid place-items-center text-bg font-extrabold text-lg tracking-tight mb-2.5">
        W
      </div>
      {items.map((k) => {
        const isActive = active === k;
        return (
          <button
            key={k}
            title={k}
            onClick={() => onChange?.(k)}
            className={
              "w-10 h-10 rounded-[10px] grid place-items-center transition-all duration-100 " +
              (isActive
                ? "bg-lime text-bg"
                : "text-ink-3 hover:bg-elevated hover:text-ink")
            }
          >
            <span className="w-[18px] h-[18px] block">
              <Icon name={k} />
            </span>
          </button>
        );
      })}
      <div className="flex-1" />
      <button
        title="settings"
        onClick={() => onChange?.("settings")}
        className={
          "w-10 h-10 rounded-[10px] grid place-items-center " +
          (active === "settings"
            ? "bg-lime text-bg"
            : "text-ink-3 hover:bg-elevated hover:text-ink")
        }
      >
        <span className="w-[18px] h-[18px] block">
          <Icon name="settings" />
        </span>
      </button>
    </aside>
  );
}
