import { Suspense } from "react";
import { CaseQueue, CaseQueueSkeleton } from "@/components/cases/CaseQueue";
import { listApplications } from "@/lib/los/server-api";

async function Queue() {
  // Newest first from the API. On failure the queue is just empty; the case page shows its own error.
  const { items, total } = await listApplications().catch(() => ({ items: [], total: 0 }));
  return <CaseQueue cases={items} total={total} />;
}

export default function CasesLayout({ children }: { children: React.ReactNode }) {
  return (
    <div data-rail className="flex h-full">
      {/* The list is fetched per request; the frame prerenders with the layout. */}
      <Suspense fallback={<CaseQueueSkeleton />}>
        <Queue />
      </Suspense>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
