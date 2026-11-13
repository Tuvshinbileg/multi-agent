"use client";

import { ErrorState } from "@/components/layout/ErrorState";

/** Dashboard, AI and any page without its own boundary. The sidebar (layout above) stays usable. */
export default function AppError({ error, retry }: { error: unknown; retry: () => void }) {
  return <ErrorState error={error} retry={retry} title="Хуудсыг ачаалж чадсангүй" />;
}
