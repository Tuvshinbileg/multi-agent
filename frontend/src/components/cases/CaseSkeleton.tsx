import { cn } from "@/lib/utils";

/** One placeholder shape. The pulse sits on the page container so every bone breathes in sync. */
function Bone({ className }: { className?: string }) {
  return <div className={cn("rounded-md bg-muted", className)} />;
}

/** Same frame as the real cards (radius, ring, padding), so swapping in content doesn't shift the layout. */
function CardBone({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <div className={cn("flex flex-col gap-4 rounded-xl bg-card p-4 ring-1 ring-foreground/10", className)}>{children}</div>
  );
}

/** Card title row: icon + title, a short description, an optional chip on the right. */
function HeaderBone({ chip = true, title = "w-28" }: { chip?: boolean; title?: string }) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="flex flex-col gap-2">
        <div className="flex items-center gap-2">
          <Bone className="size-4 rounded" />
          <Bone className={cn("h-4", title)} />
        </div>
        <Bone className="h-3 w-40" />
      </div>
      {chip && <Bone className="h-5 w-20" />}
    </div>
  );
}

/** Centre column of a case: progress, KPIs, AI assessment, alerts, borrower tabs, documents. */
export function CaseBodySkeleton() {
  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-4 px-4 py-6">
      {/* Судалгааны явц: six steps on a rail */}
      <CardBone className="gap-3 p-3">
        <HeaderBone title="w-32" />
        <div className="grid grid-cols-6">
          {Array.from({ length: 6 }, (_, i) => (
            <div key={i} className="flex flex-col items-center gap-1.5">
              <Bone className="size-7 rounded-full" />
              <Bone className="hidden h-2.5 w-14 sm:block" />
            </div>
          ))}
        </div>
      </CardBone>

      {/* KPI row */}
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <CardBone key={i} className="gap-3">
            <div className="flex items-center gap-2">
              <Bone className="size-7 rounded-lg" />
              <Bone className="h-3.5 w-20" />
            </div>
            <Bone className="h-7 w-28" />
            <Bone className="h-3 w-24" />
          </CardBone>
        ))}
      </div>

      {/* AI дүгнэлт */}
      <CardBone>
        <HeaderBone chip />
        <div className="flex flex-col gap-2">
          <Bone className="h-3.5 w-full" />
          <Bone className="h-3.5 w-3/4" />
        </div>
        <div className="flex gap-4">
          <Bone className="h-4 w-24" />
          <Bone className="h-4 w-24" />
          <Bone className="h-4 w-20" />
        </div>
        <div className="flex flex-col gap-2 border-t pt-3">
          {["w-2/3", "w-1/2", "w-3/5"].map((w) => (
            <div key={w} className="flex items-center gap-2">
              <Bone className="size-4 rounded-full" />
              <Bone className={cn("h-3.5", w)} />
            </div>
          ))}
        </div>
      </CardBone>

      {/* Анхааруулга */}
      <CardBone>
        <HeaderBone chip={false} title="w-24" />
        {Array.from({ length: 2 }, (_, i) => (
          <div key={i} className="flex gap-3 rounded-lg border border-l-4 p-3">
            <Bone className="size-4 rounded-full" />
            <div className="flex flex-1 flex-col gap-2">
              <Bone className="h-3.5 w-1/2" />
              <Bone className="h-3 w-3/4" />
            </div>
          </div>
        ))}
      </CardBone>

      {/* Зээлдэгч: income check, tabs, profile rows */}
      <CardBone>
        <HeaderBone chip={false} title="w-20" />
        <Bone className="h-9 w-full rounded-lg" />
        <Bone className="h-8 w-72 max-w-full rounded-lg" />
        <div className="flex flex-col">
          {Array.from({ length: 5 }, (_, i) => (
            <div key={i} className={cn("flex justify-between py-2.5", i > 0 && "border-t")}>
              <Bone className="h-3.5 w-24" />
              <Bone className="h-3.5 w-28" />
            </div>
          ))}
        </div>
      </CardBone>

      {/* Баримт */}
      <CardBone>
        <HeaderBone chip={false} title="w-16" />
        <Bone className="h-8 w-32" />
      </CardBone>
    </div>
  );
}

/** Sidecar chat frame: header bar, empty thread, input box. */
function ChatSkeleton() {
  return (
    <aside className="hidden w-[420px] shrink-0 flex-col border-l bg-background lg:flex">
      <div className="flex h-14 shrink-0 items-center gap-2 border-b px-4">
        <Bone className="size-4 rounded" />
        <Bone className="h-4 w-20" />
        <Bone className="h-5 w-12" />
      </div>
      <div className="flex flex-1 flex-col items-center justify-center gap-3 bg-surface px-6">
        <Bone className="size-10 rounded-full" />
        <Bone className="h-4 w-40" />
        <Bone className="h-3 w-56" />
      </div>
      <div className="bg-surface px-4 pt-1 pb-4">
        <Bone className="h-[88px] w-full rounded-xl" />
      </div>
    </aside>
  );
}

/**
 * Whole case page while it loads: header, centre column and the chat sidecar, laid out like
 * CaseWorkspace. Shown on navigation between cases (route fallback) and while the case's data loads.
 */
export function CaseSkeleton() {
  return (
    <div role="status" aria-busy="true" className="flex h-full min-w-0 motion-safe:*:animate-pulse">
      <span className="sr-only">Кейс ачаалж байна…</span>
      <div className="flex min-w-0 flex-1 flex-col bg-surface">
        <div className="flex h-14 shrink-0 items-center gap-3 border-b bg-background px-4">
          <Bone className="-ml-1.5 hidden size-8 rounded-lg md:block" />
          <Bone className="h-4 w-16" />
          <Bone className="h-4 w-44" />
          <Bone className="h-5 w-16" />
          <div className="ml-auto flex gap-2">
            <Bone className="h-8 w-8 lg:w-60" />
            <Bone className="h-8 w-32" />
          </div>
        </div>
        <div className="flex-1 overflow-hidden">
          <CaseBodySkeleton />
        </div>
      </div>
      <ChatSkeleton />
    </div>
  );
}
