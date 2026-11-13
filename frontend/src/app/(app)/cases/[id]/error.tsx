"use client";

import { ErrorState } from "@/components/layout/ErrorState";

/** One case failed to load; the queue (cases layout) stays so the officer can open another. */
export default function CaseError({ error, retry }: { error: unknown; retry: () => void }) {
  return <ErrorState error={error} retry={retry} title="Кейсийг ачаалж чадсангүй" />;
}
