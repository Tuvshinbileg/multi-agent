"use client";

import Link from "next/link";
import { useIsStreaming, useTriggerAction } from "@openuidev/react-lang";
import { GaugeIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** Application number that opens its case workspace. A real link: focusable, Enter works, new tab works. */
export function CaseIdLink({ id }: { id: number }) {
  return (
    <Link
      href={`/cases/${id}`}
      title="Кейс нээх"
      className="rounded-sm font-medium text-blue-700 tabular-nums underline-offset-2 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring/60 dark:text-blue-400"
    >
      #{id}
    </Link>
  );
}

/** Asks the assistant to evaluate one application (what clicking the whole row used to do). */
export function EvaluateButton({ id }: { id: number }) {
  const trigger = useTriggerAction();
  const isStreaming = useIsStreaming();
  return (
    <Button
      type="button"
      size="xs"
      variant="ghost"
      disabled={isStreaming}
      aria-label={`#${id} хүсэлтийг үнэлэх`}
      title="Үнэлэх"
      onClick={() => trigger(`#${id} хүсэлтийг үнэл`)}
      className="text-muted-foreground hover:text-foreground"
    >
      <GaugeIcon data-icon="inline-start" />
      <span className="hidden @4xl:inline">Үнэлэх</span>
    </Button>
  );
}

export interface ApplicationListItem {
  id: number;
  title?: string;
  meta: React.ReactNode;
  status: React.ReactNode;
}

/**
 * Narrow-panel alternative to the application table (e.g. the 420px case sidecar), where 5+
 * columns cannot fit: two lines per application, same actions as the table rows.
 */
export function ApplicationList({ items, className }: { items: ApplicationListItem[]; className?: string }) {
  return (
    <ul className={cn("flex flex-col divide-y rounded-lg border", className)}>
      {items.map((it) => (
        <li key={it.id} className="flex items-center gap-2 px-3 py-2">
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <div className="flex min-w-0 items-center gap-2 text-sm">
              <CaseIdLink id={it.id} />
              {it.title && <span className="truncate">{it.title}</span>}
              <span className="ml-auto shrink-0">{it.status}</span>
            </div>
            <div className="truncate text-xs text-muted-foreground tabular-nums">{it.meta}</div>
          </div>
          <EvaluateButton id={it.id} />
        </li>
      ))}
    </ul>
  );
}
