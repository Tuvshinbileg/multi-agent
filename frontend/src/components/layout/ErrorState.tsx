"use client";

import { useEffect } from "react";
import { AlertTriangleIcon, RotateCwIcon } from "lucide-react";
import { Button } from "@/components/ui/button";

/**
 * Fallback for a route segment that failed to render (error.tsx). In production the message of a
 * Server Component error is replaced by a generic one, so the copy here never relies on it; the digest
 * matches the server log line.
 */
export function ErrorState({ error, retry, title }: { error: unknown; retry: () => void; title: string }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  const digest = error instanceof Error && "digest" in error ? String(error.digest) : null;

  return (
    <div role="alert" className="flex h-full min-h-64 flex-col items-center justify-center gap-3 p-8 text-center">
      <div className="flex size-10 items-center justify-center rounded-full bg-destructive/10 text-destructive">
        <AlertTriangleIcon className="size-5" />
      </div>
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="max-w-sm text-sm text-muted-foreground">
        Сервер хариу өгсөнгүй эсвэл алдаа гарлаа. Хэсэг хугацааны дараа дахин оролдоно уу.
      </p>
      <Button variant="outline" size="sm" onClick={() => retry()}>
        <RotateCwIcon />
        Дахин ачаалах
      </Button>
      {digest && <p className="font-mono text-xs text-muted-foreground">Код: {digest}</p>}
    </div>
  );
}
