import { ActiveLink } from "@/components/layout/ActiveLink";
import { ScrollArea } from "@/components/ui/scroll-area";
import { LOAN_TYPES, formatMNT, type ApplicationListItem } from "@/lib/los/domain";
import { StatusBadge } from "./StatusBadge";

/** Left pane: the underwriter's case queue. The active case is highlighted. */
export function CaseQueue({ cases, total }: { cases: ApplicationListItem[]; total: number }) {
  return (
    <QueueFrame count={total}>
      <ScrollArea className="min-h-0 flex-1">
        <nav className="flex flex-col gap-1 p-2">
          {cases.map((c) => {
            return (
              <ActiveLink
                key={c.id}
                href={`/cases/${c.id}`}
                className="flex flex-col gap-1 rounded-md px-3 py-2 text-sm transition-colors"
                activeClassName="bg-accent text-accent-foreground"
                inactiveClassName="hover:bg-accent/60"
              >
                <span className="flex items-center justify-between gap-2">
                  <span className="font-medium tabular-nums">#{c.id}</span>
                  <StatusBadge status={c.status} />
                </span>
                <span className="truncate">{c.applicant}</span>
                <span className="text-xs text-muted-foreground tabular-nums">
                  {LOAN_TYPES[c.loan_type].label} · {formatMNT(c.amount)}
                </span>
              </ActiveLink>
            );
          })}
        </nav>
      </ScrollArea>
    </QueueFrame>
  );
}

function QueueFrame({ count, children }: { count?: number; children: React.ReactNode }) {
  return (
    <aside className="hidden w-64 shrink-0 flex-col border-r bg-background md:flex">
      <div className="flex h-14 shrink-0 items-center gap-2 border-b px-4">
        <span className="text-sm font-semibold">Кейсүүд</span>
        {count != null && (
          <span className="rounded-full bg-muted px-1.5 py-px text-xs text-muted-foreground tabular-nums">{count}</span>
        )}
      </div>
      {children}
    </aside>
  );
}

/** The queue's frame while the list loads, so the workspace doesn't shift when it arrives. */
export function CaseQueueSkeleton() {
  return (
    <QueueFrame>
      <div role="status" aria-busy="true" className="flex flex-col gap-1 p-2 motion-safe:animate-pulse">
        <span className="sr-only">Кейсүүд ачаалж байна…</span>
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="flex flex-col gap-2 px-3 py-2">
            <div className="h-4 w-16 rounded-md bg-muted" />
            <div className="h-3.5 w-40 rounded-md bg-muted" />
            <div className="h-3 w-32 rounded-md bg-muted" />
          </div>
        ))}
      </div>
    </QueueFrame>
  );
}
