"use client";

import { CheckIcon, ClockIcon, ListChecksIcon, XIcon } from "lucide-react";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import { LOAN_STEPS, LOAN_STEP_CODES, type CaseProgress } from "@/lib/los/domain";
import { DOT, STATE_BADGE, markFor } from "@/lib/openui/components/LoanProgress";
import { cn } from "@/lib/utils";
import { useCaseContext } from "./case-context";

/** Whether the case is past its decision (approved onwards, or stopped there). */
export function isDecided(p: CaseProgress | null | undefined) {
  if (!p) return false;
  return p.state === "rejected" || LOAN_STEP_CODES.indexOf(p.current_step) > LOAN_STEP_CODES.indexOf("decision");
}

/**
 * Horizontal version of the chat's LoanProgress, pinned to the case: all six steps at a glance,
 * the current one labelled even when the pane is too narrow for the rest.
 */
export function ProgressCard() {
  const ctx = useCaseContext();
  const p = ctx?.progress;
  if (p === undefined)
    return <div aria-busy="true" className="h-[118px] animate-pulse rounded-xl bg-card ring-1 ring-foreground/10" />;
  if (!p) return null;

  const current = Math.max(0, LOAN_STEP_CODES.indexOf(p.current_step));
  const total = LOAN_STEP_CODES.length;
  const completed = current + (p.state === "done" ? 1 : 0);
  const byStep = new Map(p.events.map((e) => [e.step, e]));
  const note = byStep.get(p.current_step)?.note;
  const badge = STATE_BADGE[p.state];

  return (
    <Card size="sm" className="@container">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <ListChecksIcon className="size-4 text-muted-foreground" />
          Судалгааны явц
        </CardTitle>
        <CardDescription className="tabular-nums">
          Алхам {current + 1}/{total} · {LOAN_STEPS[p.current_step].label}
        </CardDescription>
        <CardAction>
          <StatusPill tone={badge.tone}>{badge.label}</StatusPill>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <ol className="grid grid-cols-6">
          {LOAN_STEP_CODES.map((code, i) => {
            const mark = markFor(i, current, p.state);
            const date = byStep.get(code)?.date;
            const isCurrent = i === current;
            return (
              <li
                key={code}
                className="relative flex min-w-0 flex-col items-center gap-1 px-1 text-center"
                aria-current={isCurrent ? "step" : undefined}
                title={`${LOAN_STEPS[code].label} — ${LOAN_STEPS[code].description}`}
              >
                {i < total - 1 && (
                  <span
                    aria-hidden
                    className={cn(
                      "absolute top-3.5 left-1/2 h-0.5 w-full",
                      i < completed ? "bg-green-600" : "bg-border",
                    )}
                  />
                )}
                <span
                  className={cn(
                    "relative flex size-7 shrink-0 items-center justify-center rounded-full border-2 text-xs font-semibold",
                    DOT[mark],
                  )}
                >
                  {mark === "done" ? (
                    <CheckIcon className="size-4" />
                  ) : mark === "rejected" ? (
                    <XIcon className="size-4" />
                  ) : mark === "waiting" ? (
                    <ClockIcon className="size-4" />
                  ) : (
                    i + 1
                  )}
                </span>
                <span
                  className={cn(
                    "line-clamp-2 text-[11px] leading-tight",
                    isCurrent ? "font-semibold" : "hidden text-muted-foreground @lg:block",
                    mark === "done" && "text-foreground",
                  )}
                >
                  {LOAN_STEPS[code].label}
                </span>
                {date && <span className="hidden text-[10px] text-muted-foreground tabular-nums @lg:block">{date}</span>}
              </li>
            );
          })}
        </ol>
        {note && (
          <p
            className={cn(
              "rounded-lg border px-3 py-2 text-sm",
              p.state === "rejected"
                ? "border-red-500/25 bg-red-500/5"
                : p.state === "waiting"
                  ? "border-amber-500/30 bg-amber-500/5"
                  : "bg-muted/50",
            )}
          >
            {note}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
