"use client";

import { useEffect } from "react";
import { PanelLeftCloseIcon, PanelLeftOpenIcon } from "lucide-react";
import { useSidebar } from "./Shell";

/**
 * Collapse / expand the sidebar, at the start of every page's TopBar (md+ only; below md the
 * sidebar is always an icon rail). Also on ⌘B / Ctrl+B.
 */
export function SidebarToggle() {
  const sidebar = useSidebar();
  const toggle = sidebar?.toggle;

  useEffect(() => {
    if (!toggle) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "b" && (e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey) {
        e.preventDefault();
        toggle();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggle]);

  if (!toggle) return null;
  return (
    <button
      type="button"
      onClick={toggle}
      title="Sidebar дэлгэх/хураах (⌘B)"
      className="hidden size-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none md:flex"
    >
      <span className="sr-only">Sidebar дэлгэх/хураах</span>
      <PanelLeftCloseIcon aria-hidden className="size-4 rail:hidden" />
      <PanelLeftOpenIcon aria-hidden className="hidden size-4 rail:block" />
    </button>
  );
}
