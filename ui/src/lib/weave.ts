import { Command } from "@tauri-apps/plugin-shell";

export interface WeaveRunHandle {
  cancel: () => Promise<void>;
  done: Promise<{ code: number | null }>;
}

export interface WeaveRunOpts {
  args: string[];
  onStdout?: (line: string) => void;
  onStderr?: (line: string) => void;
}

/**
 * Tauri runtime detection. In plain `vite dev` (browser), Tauri APIs are absent.
 */
export function isTauri(): boolean {
  // Tauri 2 injects __TAURI_INTERNALS__ on window
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export async function runWeave({ args, onStdout, onStderr }: WeaveRunOpts): Promise<WeaveRunHandle> {
  if (!isTauri()) {
    throw new Error("runWeave: Tauri runtime not available — abre la app con `npm run tauri dev`, no con el navegador.");
  }

  const cmd = Command.create("weave", args);
  cmd.stdout.on("data", (line) => onStdout?.(String(line)));
  cmd.stderr.on("data", (line) => onStderr?.(String(line)));

  const child = await cmd.spawn();
  const done = new Promise<{ code: number | null }>((resolve) => {
    cmd.on("close", (data) => resolve({ code: data.code ?? null }));
  });

  return {
    cancel: () => child.kill(),
    done,
  };
}
