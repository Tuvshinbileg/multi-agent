import { notFound } from "next/navigation";
import { Suspense } from "react";
import { CaseSkeleton } from "@/components/cases/CaseSkeleton";
import { CaseWorkspace } from "@/components/cases/CaseWorkspace";
import { getApplication } from "@/lib/los/server-api";

type Params = Promise<{ id: string }>;

async function CaseContent({ params }: { params: Params }) {
  const { id } = await params;
  const app = /^\d+$/.test(id) ? await getApplication(Number(id)) : null;
  if (!app) notFound();
  return <CaseWorkspace app={app} />;
}

// params are runtime data: read them inside Suspense so the layout (queue, sidebar) prerenders.
// The fallback is part of the prefetched shell, so switching cases shows the page skeleton at once.
export default function CasePage({ params }: { params: Params }) {
  return (
    <Suspense fallback={<CaseSkeleton />}>
      <CaseContent params={params} />
    </Suspense>
  );
}
