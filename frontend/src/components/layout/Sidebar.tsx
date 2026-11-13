import { FolderOpenIcon, LandmarkIcon, LayoutDashboardIcon, SparklesIcon } from "lucide-react";
import { listApplications } from "@/lib/los/server-api";
import { cn } from "@/lib/utils";
import { ActiveLink } from "./ActiveLink";
import { ThemeToggle } from "./ThemeToggle";

// Collapsed state is the `rail:` variant (globals.css): driven by the user's toggle (Shell) or, on
// "auto", by a page that sets `data-rail` (the 4-pane case workspace). Below md it is always a rail.
const LABEL = "hidden md:inline md:rail:hidden";

const GROUPS = [
  {
    label: "Үндсэн",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: LayoutDashboardIcon },
      { href: "/ai", label: "AI туслах", icon: SparklesIcon },
    ],
  },
  {
    label: "Хяналт",
    items: [{ href: "/cases", label: "Кейсүүд", icon: FolderOpenIcon, countKey: "new" as const }],
  },
];

/** New applications waiting, as a pill (a dot in rail mode). Nothing while loading or when there are none. */
export async function NewCaseBadge() {
  const { total } = await listApplications({ status: ["new"], limit: 1 }).catch(() => ({ total: 0 }));
  if (total === 0) return null;
  return (
    <>
      <span
        className={cn(LABEL, "rounded-full bg-blue-600 px-1.5 py-px text-[11px] font-medium text-white tabular-nums")}
      >
        {total}
      </span>
      {/* Rail mode: the count becomes a dot. */}
      <span className="absolute top-1.5 right-1.5 size-1.5 rounded-full bg-blue-600 md:hidden md:rail:block" />
    </>
  );
}

/** `newBadge`: the Кейсүүд count, streamed in (see NewCaseBadge) so the sidebar itself prerenders. */
export function Sidebar({ newBadge }: { newBadge?: React.ReactNode }) {
  return (
    <aside className="flex w-14 shrink-0 flex-col overflow-hidden text-sidebar-foreground transition-[width] duration-200 md:w-56 md:rail:w-14">
      <div className="flex h-14 items-center gap-2.5 px-3">
        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-linear-to-br from-blue-500 to-blue-700 text-white shadow-sm">
          <LandmarkIcon className="size-4" />
        </span>
        <span className={cn(LABEL, "min-w-0 leading-tight")}>
          <span className="block text-sm font-semibold">LOS</span>
          <span className="block truncate text-xs text-muted-foreground">Зээлийн туслах</span>
        </span>
      </div>

      <nav className="flex flex-1 flex-col gap-4 px-2 pt-2">
        {GROUPS.map((g) => (
          <div key={g.label} className="flex flex-col gap-0.5">
            <p className={cn(LABEL, "px-2.5 pb-1 text-[11px] font-medium tracking-wider text-muted-foreground uppercase")}>
              {g.label}
            </p>
            {g.items.map(({ href, label, icon: Icon, ...rest }) => {
              return (
                <ActiveLink
                  key={href}
                  href={href}
                  title={label}
                  match="prefix"
                  className="relative flex h-9 items-center gap-3 rounded-lg px-2.5 text-sm transition-colors"
                  activeClassName="bg-background font-medium text-foreground shadow-xs ring-1 ring-border"
                  inactiveClassName="text-muted-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
                >
                  <Icon className="size-4 shrink-0" />
                  <span className={cn(LABEL, "flex-1")}>{label}</span>
                  {"countKey" in rest && newBadge}
                </ActiveLink>
              );
            })}
          </div>
        ))}
      </nav>

      <div className="flex flex-col gap-1 p-2">
        <ThemeToggle />
        <div className="flex items-center gap-2.5 rounded-lg p-1.5 md:rail:justify-center">
          <span
            title="Зээлийн шинжээч"
            className="flex size-8 shrink-0 items-center justify-center rounded-full bg-linear-to-br from-emerald-400 to-teal-600 text-xs font-semibold text-white"
          >
            ЗШ
          </span>
          <span className={cn(LABEL, "min-w-0 leading-tight")}>
            <span className="block truncate text-sm font-medium">Зээлийн шинжээч</span>
            <span className="block truncate text-xs text-muted-foreground">Demo хэрэглэгч</span>
          </span>
        </div>
      </div>
    </aside>
  );
}
