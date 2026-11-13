import { redirect } from "next/navigation";
import { Suspense } from "react";
import { CaseSkeleton } from "@/components/cases/CaseSkeleton";
import { listApplications } from "@/lib/los/server-api";

/** Opens the newest case. */
async function ToNewest(): Promise<React.ReactNode> {
  const { items } = await listApplications({ limit: 1 });
  redirect(items.length ? `/cases/${items[0].id}` : "/dashboard");
}

export default function CasesIndex() {
  return (
    <Suspense fallback={<CaseSkeleton />}>
      <ToNewest />
    </Suspense>
  );
}
