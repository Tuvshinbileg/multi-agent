"use client";

import Link from "next/link";
import { Fragment } from "react";
import { ChevronRightIcon, SearchIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { useCommandMenu } from "./CommandMenu";
import { SidebarToggle } from "./SidebarToggle";

export interface Crumb {
  label: React.ReactNode;
  href?: string;
}

/** Pane header: sidebar toggle, breadcrumb (+ inline meta such as status), global search, page actions. */
export function TopBar({
  crumbs,
  meta,
  actions,
  className,
}: {
  crumbs: Crumb[];
  meta?: React.ReactNode;
  actions?: React.ReactNode;
  className?: string;
}) {
  const menu = useCommandMenu();
  return (
    // @container: the pane can be narrow on a wide screen (case page with the docked chat), so the bar
    // adapts to its own width rather than the viewport's.
    <header className={cn("@container flex h-14 shrink-0 items-center gap-3 border-b bg-background px-4", className)}>
      <div className="-ml-1.5 hidden items-center gap-2 md:flex">
        <SidebarToggle />
        <span aria-hidden className="h-4 w-px bg-border" />
      </div>
      <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 overflow-hidden text-sm">
        {crumbs.map((c, i) => {
          const last = i === crumbs.length - 1;
          return (
            <Fragment key={i}>
              {i > 0 && <ChevronRightIcon className="hidden size-3.5 shrink-0 text-muted-foreground/60 @2xl:block" />}
              {c.href && !last ? (
                <Link
                  href={c.href}
                  className="hidden shrink-0 text-muted-foreground transition-colors hover:text-foreground @2xl:inline"
                >
                  {c.label}
                </Link>
              ) : (
                <span
                  aria-current={last ? "page" : undefined}
                  className={cn("truncate", last ? "font-medium text-foreground" : "text-muted-foreground")}
                >
                  {c.label}
                </span>
              )}
            </Fragment>
          );
        })}
      </nav>
      {meta && <div className="flex min-w-0 shrink items-center gap-2 overflow-hidden">{meta}</div>}

      <div className="ml-auto flex shrink-0 items-center gap-2">
        {menu && (
          <button
            type="button"
            onClick={menu.open}
            aria-label="Хайх"
            className="flex h-8 items-center gap-2 rounded-lg border bg-muted/40 px-2.5 text-sm text-muted-foreground transition-colors hover:bg-muted @4xl:w-60"
          >
            <SearchIcon className="size-4" />
            <span className="hidden flex-1 text-left @4xl:inline">Хайх…</span>
            <kbd className="hidden rounded border bg-background px-1.5 py-0.5 font-mono text-[10px] @4xl:inline">⌘K</kbd>
          </button>
        )}
        {actions}
      </div>
    </header>
  );
}
