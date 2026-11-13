"use client";

import { AlertTriangleIcon, CheckCircle2Icon, SparklesIcon, XCircleIcon, XIcon } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Advice } from "@/lib/los/domain";
import { cn } from "@/lib/utils";

export interface AdviceItem {
  id: string;
  title: string;
  status: "loading" | "done" | "error";
  advice?: Advice;
  error?: string;
}

const VERDICT = {
  positive: { label: "Эерэг", className: "border-emerald-500/25 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400", bar: "bg-green-500" },
  caution: { label: "Анхаарах", className: "border-amber-500/25 bg-amber-500/10 text-amber-800 dark:text-amber-400", bar: "bg-amber-500" },
  negative: { label: "Эрсдэлтэй", className: "border-red-500/25 bg-red-500/10 text-red-700 dark:text-red-400", bar: "bg-red-500" },
} as const;

const POINT_ICON = {
  success: <CheckCircle2Icon className="mt-0.5 size-4 shrink-0 text-green-600" />,
  warning: <AlertTriangleIcon className="mt-0.5 size-4 shrink-0 text-amber-600" />,
  danger: <XCircleIcon className="mt-0.5 size-4 shrink-0 text-red-600" />,
};

function AdviceCard({ item, onRemove }: { item: AdviceItem; onRemove: () => void }) {
  const a = item.advice;
  const verdict = a ? VERDICT[a.verdict] : null;
  return (
    <article className="relative flex shrink-0 flex-col gap-3 overflow-hidden rounded-xl bg-card p-4 text-sm ring-1 ring-foreground/10">
      {verdict && <span className={cn("absolute inset-y-0 left-0 w-1", verdict.bar)} />}
      <header className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col">
          <span className="truncate font-semibold">{item.title}</span>
          <span className="text-xs text-muted-foreground">
            {item.status === "loading" ? "AI шинжилж байна…" : a ? a.generated_at : "Алдаа"}
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {verdict && (
            <Badge variant="outline" className={verdict.className}>
              {verdict.label}
            </Badge>
          )}
          <Button variant="ghost" size="icon-sm" onClick={onRemove} aria-label="Зөвлөгөө хаах">
            <XIcon />
          </Button>
        </div>
      </header>

      {item.status === "loading" && (
        <div className="flex animate-pulse flex-col gap-2" aria-busy="true">
          <div className="h-4 w-4/5 rounded bg-muted" />
          <div className="h-3 w-full rounded bg-muted" />
          <div className="h-3 w-11/12 rounded bg-muted" />
          <div className="h-3 w-3/5 rounded bg-muted" />
        </div>
      )}

      {item.status === "error" && (
        <Alert variant="destructive">
          <AlertDescription>{item.error}</AlertDescription>
        </Alert>
      )}

      {a && (
        <>
          <div className="flex flex-col gap-1">
            <p className="font-semibold">{a.headline}</p>
            <p className="text-muted-foreground">{a.summary}</p>
          </div>
          <ul className="flex flex-col gap-2">
            {a.points.map((p) => (
              <li key={p.label} className="flex gap-2">
                {POINT_ICON[p.tone]}
                <span>
                  <span className="font-medium">{p.label}:</span> <span className="text-muted-foreground">{p.detail}</span>
                </span>
              </li>
            ))}
          </ul>
          {a.recommendations.length > 0 && (
            <div className="flex flex-col gap-1.5 rounded-lg bg-muted/60 p-3">
              <span className="text-xs font-semibold">Зөвлөмж</span>
              <ol className="flex list-decimal flex-col gap-1 pl-4 text-muted-foreground">
                {a.recommendations.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ol>
            </div>
          )}
        </>
      )}
    </article>
  );
}

export function AdvicePanel({
  items,
  onRemove,
  onClose,
}: {
  items: AdviceItem[];
  onRemove: (id: string) => void;
  onClose?: () => void;
}) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-12 shrink-0 items-center justify-between border-b px-4">
        <span className="flex items-center gap-2 text-sm font-semibold">
          <SparklesIcon className="size-4 text-blue-600" />
          AI зөвлөгөө
          <span className="font-normal text-muted-foreground">({items.length})</span>
        </span>
        {onClose && (
          <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="Самбар хаах">
            <XIcon />
          </Button>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-3 overflow-y-auto p-4">
        {items.map((item) => (
          <AdviceCard key={item.id} item={item} onRemove={() => onRemove(item.id)} />
        ))}
        <p className="text-center text-xs text-muted-foreground">
          AI зөвлөгөө нь туслах мэдээлэл. Эцсийн шийдвэрийг зээлийн ажилтан гаргана.
        </p>
      </div>
    </div>
  );
}
