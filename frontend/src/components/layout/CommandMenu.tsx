"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { Dialog } from "radix-ui";
import { CornerDownLeftIcon, FileTextIcon, LayoutDashboardIcon, SearchIcon, SparklesIcon } from "lucide-react";
import { StatusBadge } from "@/components/cases/StatusBadge";
import { listApplications } from "@/lib/los/api";
import { LOAN_TYPES, formatMNT, type ApplicationListItem } from "@/lib/los/domain";
import { cn } from "@/lib/utils";

/** A list row is all the palette shows: no register numbers or other PII reach the client. */
type CommandCase = ApplicationListItem;
/** The whole queue is small (one branch); the palette filters it locally as the officer types. */
const CASE_LIMIT = 500;

type Item =
  | { kind: "page"; key: string; label: string; href: string; icon: React.ComponentType<{ className?: string }> }
  | { kind: "case"; key: string; href: string; c: CommandCase };

const PAGES: Extract<Item, { kind: "page" }>[] = [
  { kind: "page", key: "p-dash", label: "Dashboard", href: "/dashboard", icon: LayoutDashboardIcon },
  { kind: "page", key: "p-cases", label: "Кейсүүд", href: "/cases", icon: FileTextIcon },
  { kind: "page", key: "p-ai", label: "AI туслах", href: "/ai", icon: SparklesIcon },
];

const Ctx = createContext<{ open: () => void } | null>(null);

export function useCommandMenu() {
  return useContext(Ctx);
}

export function CommandMenuProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [isOpen, setOpen] = useState(false);
  const [cases, setCases] = useState<CommandCase[]>([]);

  // Fetched on open, so a case created since the last open shows up. Pages still match meanwhile.
  useEffect(() => {
    if (!isOpen) return;
    let live = true;
    listApplications({ limit: CASE_LIMIT })
      .then((list) => live && setCases(list.items))
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [isOpen]);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const items = useMemo<Item[]>(() => {
    const q = query.trim().toLowerCase().replace(/^#/, "");
    const pages = PAGES.filter((p) => !q || p.label.toLowerCase().includes(q));
    const matches = cases
      .filter((c) => !q || String(c.id).includes(q) || c.applicant.toLowerCase().includes(q))
      .slice(0, 8)
      .map<Item>((c) => ({ kind: "case", key: `c-${c.id}`, href: `/cases/${c.id}`, c }));
    return [...pages, ...matches];
  }, [query, cases]);

  const onOpenChange = (o: boolean) => {
    setOpen(o);
    if (!o) {
      setQuery("");
      setActive(0);
    }
  };

  const go = (item: Item | undefined) => {
    if (!item) return;
    onOpenChange(false);
    router.push(item.href);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => Math.min(i + 1, items.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      go(items[active]);
    }
  };

  const open = useCallback(() => setOpen(true), []);
  const ctx = useMemo(() => ({ open }), [open]);
  const firstCase = items.findIndex((i) => i.kind === "case");

  return (
    <Ctx.Provider value={ctx}>
      {children}
      <Dialog.Root open={isOpen} onOpenChange={onOpenChange}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/20 supports-backdrop-filter:backdrop-blur-xs data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0" />
          <Dialog.Content
            aria-describedby={undefined}
            onKeyDown={onKeyDown}
            className="fixed top-[15vh] left-1/2 z-50 flex w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 flex-col overflow-hidden rounded-xl border bg-popover text-popover-foreground shadow-2xl data-open:animate-in data-open:fade-in-0 data-open:zoom-in-95"
          >
            <Dialog.Title className="sr-only">Хайлт</Dialog.Title>
            <div className="flex items-center gap-2 border-b px-3">
              <SearchIcon className="size-4 text-muted-foreground" />
              <input
                autoFocus
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setActive(0);
                }}
                placeholder="Кейсийн дугаар, зээлдэгчийн нэр, хуудас…"
                className="h-11 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
              />
              <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">ESC</kbd>
            </div>
            <div className="max-h-[50vh] overflow-y-auto p-1.5" role="listbox">
              {items.length === 0 && <p className="px-3 py-6 text-center text-sm text-muted-foreground">Илэрц олдсонгүй</p>}
              {items.map((item, i) => (
                <div key={item.key}>
                  {(i === 0 && item.kind === "page") || i === firstCase ? (
                    <p className="px-2.5 pt-2 pb-1 text-[11px] font-medium tracking-wider text-muted-foreground uppercase">
                      {item.kind === "page" ? "Хуудас" : "Кейс"}
                    </p>
                  ) : null}
                  <button
                    type="button"
                    role="option"
                    aria-selected={i === active}
                    onMouseMove={() => setActive(i)}
                    onClick={() => go(item)}
                    className={cn(
                      "flex w-full items-center gap-3 rounded-md px-2.5 py-2 text-left text-sm",
                      i === active && "bg-accent text-accent-foreground",
                    )}
                  >
                    {item.kind === "page" ? (
                      <>
                        <item.icon className="size-4 text-muted-foreground" />
                        <span className="flex-1">{item.label}</span>
                      </>
                    ) : (
                      <>
                        <span className="w-12 shrink-0 font-medium tabular-nums text-muted-foreground">#{item.c.id}</span>
                        <span className="min-w-0 flex-1 truncate">{item.c.applicant}</span>
                        <span className="hidden text-xs text-muted-foreground tabular-nums sm:inline">
                          {LOAN_TYPES[item.c.loan_type].label} · {formatMNT(item.c.amount)}
                        </span>
                        <StatusBadge status={item.c.status} />
                      </>
                    )}
                    {i === active && <CornerDownLeftIcon className="size-3.5 text-muted-foreground" />}
                  </button>
                </div>
              ))}
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </Ctx.Provider>
  );
}
