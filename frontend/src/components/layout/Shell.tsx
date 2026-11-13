"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

/**
 * "auto": expanded, except on pages that mark themselves `data-rail` (the 4-pane case workspace).
 * "open" / "closed": the user's explicit choice, which wins everywhere.
 * The collapsed look itself is pure CSS (the `rail:` variant in globals.css), so there is no flash.
 */
type SidebarPref = "auto" | "open" | "closed";
const KEY = "los.sidebar";

const Ctx = createContext<{ toggle: () => void } | null>(null);
export const useSidebar = () => useContext(Ctx);

export function Shell({ children }: { children: React.ReactNode }) {
  const [pref, setPref] = useState<SidebarPref>("auto");
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(KEY);
      // eslint-disable-next-line react-hooks/set-state-in-effect -- one-time restore of a per-viewer setting
      if (saved === "open" || saved === "closed") setPref(saved);
    } catch {
      /* storage unavailable: stay on "auto" */
    }
  }, []);

  const toggle = useCallback(() => {
    setPref((p) => {
      const collapsed = p === "closed" || (p === "auto" && !!root.current?.querySelector("[data-rail]"));
      const next = collapsed ? "open" : "closed";
      try {
        localStorage.setItem(KEY, next);
      } catch {
        /* ignore */
      }
      return next;
    });
  }, []);

  const ctx = useMemo(() => ({ toggle }), [toggle]);

  return (
    <Ctx.Provider value={ctx}>
      <div ref={root} data-sidebar={pref} className="group/shell flex h-dvh bg-sidebar">
        {children}
      </div>
    </Ctx.Provider>
  );
}
