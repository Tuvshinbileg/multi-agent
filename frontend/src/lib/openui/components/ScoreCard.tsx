"use client";

import { defineComponent, useIsStreaming } from "@openuidev/react-lang";
import { CircleCheckIcon, CircleMinusIcon, GaugeIcon } from "lucide-react";
import { z } from "zod/v4";
import { DTI_LIMIT, SCORE_BANDS, SCORE_MAX } from "@/lib/los/domain";
import { cn } from "@/lib/utils";
import { Badge, Panel, PanelHeader, PanelSkeleton, type Tone } from "./ui";

const RISK = {
  low: { label: "Бага эрсдэлтэй", tone: "success" },
  medium: { label: "Дунд эрсдэлтэй", tone: "warning" },
  high: { label: "Өндөр эрсдэлтэй", tone: "danger" },
} as const satisfies Record<string, { label: string; tone: Tone }>;

/** Score bands left → right, with the cut-offs the decision uses. */
const BANDS = [
  { from: 0, to: SCORE_BANDS.medium, className: "bg-red-500/25" },
  { from: SCORE_BANDS.medium, to: SCORE_BANDS.low, className: "bg-amber-500/30" },
  { from: SCORE_BANDS.low, to: SCORE_MAX, className: "bg-emerald-500/30" },
];
/** DTI bar spans 0..DTI_SCALE so the limit sits at two thirds, with room either side. */
const DTI_SCALE = DTI_LIMIT * 1.5;

const pct = (v: number, max: number) => `${Math.max(0, Math.min(100, (v / max) * 100))}%`;

const factorSchema = z.object({
  label: z.string(),
  impact: z.enum(["positive", "negative"]),
  detail: z.string().optional(),
});

/** Where the score sits against the risk bands: a marker on a three-zone track, cut-offs labelled. */
function ScoreBands({ score }: { score: number }) {
  return (
    <div className="flex flex-col gap-1">
      <div className="relative">
        <div className="flex h-2 gap-0.5 overflow-hidden rounded-full">
          {BANDS.map((b) => (
            <span key={b.from} className={b.className} style={{ width: pct(b.to - b.from, SCORE_MAX) }} />
          ))}
        </div>
        <span
          aria-hidden
          className="absolute top-1/2 size-3.5 -translate-1/2 rounded-full border-2 border-card bg-foreground shadow-sm"
          style={{ left: pct(score, SCORE_MAX) }}
        />
      </div>
      <div className="relative h-4 text-[11px] text-muted-foreground tabular-nums">
        {[SCORE_BANDS.medium, SCORE_BANDS.low].map((t) => (
          <span key={t} className="absolute -translate-x-1/2" style={{ left: pct(t, SCORE_MAX) }}>
            {t}
          </span>
        ))}
      </div>
    </div>
  );
}

/** DTI against its ceiling: fill to the value, a tick at the limit. */
function DtiBar({ dti }: { dti: number }) {
  const over = dti >= DTI_LIMIT;
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between text-sm">
        <span className="text-muted-foreground">Өр/орлогын харьцаа (DTI)</span>
        <span className="tabular-nums">
          <b className={cn(over && "text-destructive")}>{dti.toFixed(1)}%</b>
          <span className="text-muted-foreground"> / {DTI_LIMIT}% хязгаар</span>
        </span>
      </div>
      <div className="relative h-1.5 rounded-full bg-muted">
        <span
          className={cn("absolute inset-y-0 left-0 rounded-full", over ? "bg-red-500" : "bg-emerald-500")}
          style={{ width: pct(dti, DTI_SCALE) }}
        />
        <span
          aria-hidden
          className="absolute -inset-y-1 w-0.5 rounded-full bg-foreground/70"
          style={{ left: pct(DTI_LIMIT, DTI_SCALE) }}
        />
      </div>
    </div>
  );
}

type ScoreCardProps = {
  applicationId: number;
  score: number;
  riskLevel: "low" | "medium" | "high";
  factors: z.infer<typeof factorSchema>[];
  dti?: number;
};

function ScoreCardView(props: ScoreCardProps) {
  const isStreaming = useIsStreaming();
  const risk = RISK[props.riskLevel] ?? RISK.medium;
  // Strongest drivers first: positives, then negatives, each keeping the tool's order.
  const factors = (props.factors ?? [])
    .filter((f) => f?.label)
    .sort((a, b) => Number(a.impact === "negative") - Number(b.impact === "negative"));
  const hasScore = typeof props.score === "number";
  if (!hasScore && isStreaming) return <PanelSkeleton title="Скоринг" lines={4} />;

  return (
    <Panel>
      <PanelHeader
        icon={GaugeIcon}
        title="Скоринг"
        subtitle={`Хүсэлт #${props.applicationId}`}
        actions={<Badge tone={risk.tone}>{risk.label}</Badge>}
      />
      <div className="flex items-baseline gap-1.5">
        <span className="text-4xl font-semibold tracking-tight tabular-nums">{hasScore ? props.score : "—"}</span>
        <span className="text-sm text-muted-foreground">/ {SCORE_MAX}</span>
      </div>
      {hasScore && <ScoreBands score={props.score} />}
      {props.dti != null && <DtiBar dti={props.dti} />}
      {factors.length > 0 && (
        <ul className="flex flex-col gap-2 border-t pt-3">
          {factors.map((f, i) => {
            const positive = f.impact === "positive";
            const Icon = positive ? CircleCheckIcon : CircleMinusIcon;
            return (
              <li key={i} className="flex gap-2 text-sm">
                <Icon
                  aria-label={positive ? "Эерэг" : "Сөрөг"}
                  className={cn(
                    "mt-0.5 size-4 shrink-0",
                    positive ? "text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400",
                  )}
                />
                <span>
                  <span className="font-medium">{f.label}</span>
                  {f.detail && <span className="text-muted-foreground"> — {f.detail}</span>}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}

export const ScoreCard = defineComponent({
  name: "ScoreCard",
  description:
    "Credit score result from calculate_score. score is 0–1000. riskLevel: low | medium | high. dti is debt-to-income in percent. factors are the main drivers, copied from the tool result.",
  props: z.object({
    applicationId: z.number(),
    score: z.number(),
    riskLevel: z.enum(["low", "medium", "high"]),
    factors: z.array(factorSchema),
    dti: z.number().optional(),
  }),
  component: ({ props }) => <ScoreCardView {...props} />,
});
