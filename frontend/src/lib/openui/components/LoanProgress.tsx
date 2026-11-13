"use client";

import { defineComponent } from "@openuidev/react-lang";
import { CheckIcon, ChevronsDownUpIcon, ClockIcon, ListChecksIcon, MoreHorizontalIcon, XIcon } from "lucide-react";
import { useState } from "react";
import { z } from "zod/v4";
import { Progress } from "@/components/ui/progress";
import { LOAN_STEPS, LOAN_STEP_CODES, STEP_STATES, type LoanStep, type StepState } from "@/lib/los/domain";
import { cn } from "@/lib/utils";
import { Badge, Panel, PanelHeader, type Tone } from "./ui";

export type Mark = "done" | "active" | "waiting" | "rejected" | "pending" | "skipped";

export const STATE_BADGE = {
  active: { label: "Явагдаж буй", tone: "info" },
  waiting: { label: "Хүлээгдэж буй", tone: "warning" },
  rejected: { label: "Зогссон", tone: "danger" },
  done: { label: "Дууссан", tone: "success" },
} as const satisfies Record<StepState, { label: string; tone: Tone }>;

export const DOT: Record<Mark, string> = {
  done: "border-green-600 bg-green-600 text-white",
  active: "border-blue-600 bg-blue-600 text-white ring-4 ring-blue-500/20",
  waiting: "border-amber-500 bg-amber-500 text-white ring-4 ring-amber-500/20",
  rejected: "border-red-600 bg-red-600 text-white",
  pending: "border-border bg-background text-muted-foreground",
  skipped: "border-dashed border-border bg-background text-muted-foreground/50",
};

const BAR: Record<StepState, string> = {
  active: "*:data-[slot=progress-indicator]:bg-blue-600",
  waiting: "*:data-[slot=progress-indicator]:bg-amber-500",
  rejected: "*:data-[slot=progress-indicator]:bg-red-600",
  done: "*:data-[slot=progress-indicator]:bg-green-600",
};

export function markFor(index: number, current: number, state: StepState): Mark {
  if (index < current) return "done";
  if (index > current) return state === "rejected" ? "skipped" : "pending";
  return state;
}

const eventSchema = z.object({
  step: z.enum(LOAN_STEP_CODES),
  date: z.string().optional(),
  note: z.string().optional(),
});

type Props = {
  applicationId: number;
  currentStep: LoanStep;
  state?: StepState;
  applicant?: string;
  events?: z.infer<typeof eventSchema>[];
};

/** Rail cell for a collapsed group: same column as the step dots, so the line stays continuous. */
function SummaryRow({
  icon: Icon,
  label,
  onClick,
  last = false,
}: {
  icon: typeof CheckIcon;
  label: string;
  onClick: () => void;
  /** The final row of the list: no connector below it. */
  last?: boolean;
}) {
  return (
    <li className="flex gap-3 @lg:hidden">
      <div className="flex flex-col items-center">
        <span className="flex size-7 shrink-0 items-center justify-center rounded-full border-2 border-dashed border-border text-muted-foreground">
          <Icon className="size-3.5" />
        </span>
        {!last && <span className="my-1 w-0.5 flex-1 bg-border" />}
      </div>
      <button
        type="button"
        onClick={onClick}
        className={cn(
          "self-start rounded-md px-1 py-1 text-xs font-medium text-muted-foreground hover:text-foreground",
          !last && "mb-4",
        )}
      >
        {label}
      </button>
    </li>
  );
}

function LoanProgressView(props: Props) {
  // Narrow panels (the case sidecar) collapse finished steps and all but the next upcoming one.
  const [expanded, setExpanded] = useState(false);
  const state = props.state ?? "active";
  const current = Math.max(0, LOAN_STEP_CODES.indexOf(props.currentStep));
  const total = LOAN_STEP_CODES.length;
  const completed = current + (state === "done" ? 1 : 0);
  const pct = Math.round((completed / total) * 100);
  const byStep = new Map<LoanStep, z.infer<typeof eventSchema>>();
  for (const e of props.events ?? []) if (e?.step) byStep.set(e.step, e);
  const badge = STATE_BADGE[state];

  const doneHidden = current >= 2 ? current : 0; // steps 0..current-1, only if there are 2+
  const futureFrom = current + 2; // keep current + the next one
  const futureHidden = Math.max(0, total - futureFrom);
  const isHidden = (i: number) => !expanded && (i < doneHidden || i >= futureFrom);

  return (
    <Panel>
      <PanelHeader
        icon={ListChecksIcon}
        title="Зээлийн судалгааны явц"
        subtitle={[`Хүсэлт #${props.applicationId}`, props.applicant].filter(Boolean).join(" · ")}
        actions={<Badge tone={badge.tone}>{badge.label}</Badge>}
      />

      <div className="flex flex-col gap-1.5">
        <div className="flex items-baseline justify-between text-sm">
          <span>
            <span className="text-muted-foreground">Одоогийн алхам: </span>
            <span className="font-medium">{LOAN_STEPS[LOAN_STEP_CODES[current]].label}</span>
          </span>
          <span className="tabular-nums text-muted-foreground">
            {completed}/{total} · <b className="text-foreground">{pct}%</b>
          </span>
        </div>
        <Progress value={pct} className={cn("h-2", BAR[state])} />
      </div>

      <ol className="flex flex-col">
        {!expanded && doneHidden > 0 && (
          <SummaryRow
            icon={CheckIcon}
            label={`${doneHidden} алхам дууссан · харуулах`}
            onClick={() => setExpanded(true)}
          />
        )}
        {LOAN_STEP_CODES.map((code, i) => {
          const mark = markFor(i, current, state);
          const event = byStep.get(code);
          const last = i === total - 1;
          return (
            <li
              key={code}
              className={cn("flex gap-3", isHidden(i) && "hidden @lg:flex")}
              aria-current={i === current ? "step" : undefined}
            >
              <div className="flex flex-col items-center">
                <span
                  className={cn(
                    "flex size-7 shrink-0 items-center justify-center rounded-full border-2 text-xs font-semibold",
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
                {!last && <span className={cn("my-1 w-0.5 flex-1", i < completed ? "bg-green-600" : "bg-border")} />}
              </div>
              <div className={cn("flex min-w-0 flex-1 flex-col gap-0.5", last ? "pb-0" : "pb-4")}>
                <div className="flex flex-wrap items-baseline justify-between gap-x-2">
                  <span
                    className={cn(
                      "text-sm",
                      i === current ? "font-semibold" : "font-medium",
                      (mark === "pending" || mark === "skipped") && "text-muted-foreground",
                    )}
                  >
                    {LOAN_STEPS[code].label}
                  </span>
                  {event?.date && <span className="text-xs tabular-nums text-muted-foreground">{event.date}</span>}
                </div>
                <span className="text-xs text-muted-foreground">{event?.note ?? LOAN_STEPS[code].description}</span>
              </div>
            </li>
          );
        })}
        {!expanded && futureHidden > 0 && (
          <SummaryRow
            icon={MoreHorizontalIcon}
            label={`+${futureHidden} алхам үлдсэн · харуулах`}
            onClick={() => setExpanded(true)}
            last
          />
        )}
      </ol>
      {expanded && (doneHidden > 0 || futureHidden > 0) && (
        <button
          type="button"
          onClick={() => setExpanded(false)}
          className="flex items-center gap-1.5 self-start text-xs font-medium text-muted-foreground hover:text-foreground @lg:hidden"
        >
          <ChevronsDownUpIcon className="size-3.5" />
          Хураах
        </button>
      )}
    </Panel>
  );
}

export const LoanProgress = defineComponent({
  name: "LoanProgress",
  description:
    "Stepper showing where a loan application is in the review process, with a progress bar. Steps in order: received, data_fetch (ЗМС/ХУР), analysis (income, DTI, scoring), decision, contract, disbursement. currentStep and state come from get_application. state: active (in progress), waiting (blocked on more info), rejected (stopped at this step), done (finished up to and including this step). events optionally add a date / short note to individual steps.",
  props: z.object({
    applicationId: z.number(),
    currentStep: z.enum(LOAN_STEP_CODES),
    state: z.enum(STEP_STATES).optional(),
    applicant: z.string().optional(),
    events: z.array(eventSchema).optional(),
  }),
  component: ({ props }) => <LoanProgressView {...props} />,
});
