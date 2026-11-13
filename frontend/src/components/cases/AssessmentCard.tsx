"use client";

import { useState } from "react";
import {
  ArrowRightIcon,
  ChevronDownIcon,
  CircleCheckIcon,
  CircleMinusIcon,
  FileWarningIcon,
  RefreshCwIcon,
  SparklesIcon,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill, type Tone } from "@/components/ui/status-pill";
import {
  DECISIONS,
  DTI_LIMIT,
  INFO_SOURCES,
  INFO_SOURCE_CODES,
  SCORE_MAX,
  type CaseAssessment,
  type Decision,
} from "@/lib/los/domain";
import { factorQuestion } from "@/lib/los/case-questions";
import { cn } from "@/lib/utils";
import { AskButton } from "./AskButton";
import { useCaseContext } from "./case-context";

export const ASSESSMENT_ANCHOR = "ai-assessment";

/** The question both "Шийдвэр гаргах" and "Үнэлэх" send: an evaluation ending in a decision proposal. */
export const evaluateQuestion = (id: number) => {
  const text = `#${id} хүсэлтийг үнэлж, шийдвэрийн санал гарга`;
  return { display: text, content: text };
};

export const DECISION_TONE: Record<Decision, Tone> = { approve: "success", reject: "danger", request_info: "warning" };
const RISK: Record<CaseAssessment["risk_level"], { label: string; tone: Tone }> = {
  low: { label: "Бага эрсдэл", tone: "success" },
  medium: { label: "Дунд эрсдэл", tone: "warning" },
  high: { label: "Өндөр эрсдэл", tone: "danger" },
};
/** Factors shown before "Бүгдийг харах". */
const TOP = 3;

const when = (iso: string) => new Date(iso).toLocaleString("mn-MN", { dateStyle: "short", timeStyle: "short" });

/**
 * What reached the case after the evaluation, as phrases for the out-of-date notice. A basis the
 * assessment doesn't carry (older records) is not compared rather than flagged.
 */
function changesSince(a: CaseAssessment, ctx: NonNullable<ReturnType<typeof useCaseContext>>): string[] {
  const out: string[] = [];
  if (a.statement_ids) {
    const n = ctx.statements.filter((d) => !a.statement_ids!.includes(d.id)).length;
    if (n) out.push(`${n} шинэ баримт нэмэгдсэн`);
  }
  if (a.info_fetched) {
    const info = ctx.applicant?.info ?? {};
    const pulled = INFO_SOURCE_CODES.filter((src) => info[src] && info[src].fetched_at !== a.info_fetched![src]);
    if (pulled.length) out.push(`${pulled.map((src) => INFO_SOURCES[src].label).join(", ")} шинээр татсан`);
  }
  if (a.alert_ids) {
    // Only signals still in play: info-level notes and ones the officer already settled don't change the call.
    const n = ctx.alerts.filter((x) => !x.resolution && x.severity !== "info" && !a.alert_ids!.includes(x.id)).length;
    if (n) out.push(`${n} шинэ анхааруулга гарсан`);
  }
  return out;
}

/** The AI's recommendation next to what the officer decided, for a decided case. */
function DecisionComparison({ a }: { a: CaseAssessment }) {
  const d = a.decision!;
  const agreed = d.decision === a.recommendation;
  return (
    <div
      className={cn(
        "flex flex-col gap-1 rounded-lg border px-3 py-2 text-sm",
        agreed ? "bg-muted/50" : "border-amber-500/30 bg-amber-500/5",
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-muted-foreground">AI санал</span>
        <StatusPill tone={DECISION_TONE[a.recommendation]}>{DECISIONS[a.recommendation]}</StatusPill>
        <ArrowRightIcon className="size-3.5 text-muted-foreground" aria-label="→" />
        <span className="text-muted-foreground">Эцсийн шийдвэр</span>
        <StatusPill tone={DECISION_TONE[d.decision]}>{DECISIONS[d.decision]}</StatusPill>
        {!agreed && <span className="text-xs text-amber-700 dark:text-amber-400">AI саналаас өөр</span>}
      </div>
      <p className="text-xs text-muted-foreground">
        {when(d.at)}
        {d.comment && <> · {d.comment}</>}
      </p>
    </div>
  );
}

/** Pinned summary of the AI's latest evaluation, so it outlives the chat thread and a reload. */
export function AssessmentCard() {
  const ctx = useCaseContext();
  const [showAll, setShowAll] = useState(false);
  if (!ctx || ctx.assessment === undefined) return null;
  const a = ctx.assessment;
  const evaluate = () => ctx.ask(evaluateQuestion(ctx.caseId));

  if (!a)
    return (
      <Card id={ASSESSMENT_ANCHOR} size="sm" className="scroll-mt-4">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <SparklesIcon className="size-4 text-muted-foreground" />
            AI дүгнэлт
          </CardTitle>
          <CardDescription>Энэ кейсэд AI үнэлгээ хийгдээгүй байна.</CardDescription>
          <CardAction>
            <Button size="sm" variant="outline" onClick={evaluate}>
              <SparklesIcon data-icon="inline-start" />
              Үнэлэх
            </Button>
          </CardAction>
        </CardHeader>
      </Card>
    );

  const docs = a.statement_ids?.length ?? 0;
  const changes = changesSince(a, ctx);
  const decided = !!a.decision;
  // Risks first: they are what the officer has to weigh against the recommendation.
  const factors = [...a.factors].sort((x, y) => Number(x.impact === "positive") - Number(y.impact === "positive"));
  const shown = showAll ? factors : factors.slice(0, TOP);
  const risk = RISK[a.risk_level];
  const dtiOver = a.dti >= DTI_LIMIT;

  return (
    <Card id={ASSESSMENT_ANCHOR} className="scroll-mt-4">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <SparklesIcon className="size-4 text-violet-600 dark:text-violet-400" />
          AI дүгнэлт
        </CardTitle>
        <CardDescription className="tabular-nums">
          {when(a.generated_at)}
          {docs > 0 && <> · {docs} баримтад үндэслэв</>}
        </CardDescription>
        <CardAction>
          <StatusPill tone={DECISION_TONE[a.recommendation]} className="h-6 px-2 text-xs">
            Санал: {DECISIONS[a.recommendation]}
          </StatusPill>
        </CardAction>
      </CardHeader>

      <CardContent className="flex flex-col gap-3">
        {decided && <DecisionComparison a={a} />}

        {changes.length > 0 && !decided && (
          <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/5 px-3 py-2 text-sm">
            <FileWarningIcon className="mt-0.5 size-4 shrink-0 text-amber-600" />
            <span className="flex-1">
              Үнэлгээ хийснээс хойш {changes.join(", ")}. Дүгнэлт хуучирсан байж болзошгүй.
            </span>
            <Button size="xs" variant="outline" onClick={evaluate}>
              Дахин үнэлэх
            </Button>
          </div>
        )}

        <p className="text-sm">{a.summary}</p>

        <dl className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm tabular-nums">
          <div className="flex items-baseline gap-1">
            <dt className="text-muted-foreground">Скор</dt>
            <dd>
              <b>{a.score}</b>
              <span className="text-muted-foreground"> / {SCORE_MAX}</span>
            </dd>
          </div>
          <div className="flex items-baseline gap-1">
            <dt className="text-muted-foreground">DTI</dt>
            <dd>
              <b className={cn(dtiOver && "text-destructive")}>{a.dti.toFixed(1)}%</b>
              <span className="text-muted-foreground"> / {DTI_LIMIT}%</span>
            </dd>
          </div>
          <div>
            <dt className="sr-only">Эрсдэл</dt>
            <dd>
              <StatusPill tone={risk.tone}>{risk.label}</StatusPill>
            </dd>
          </div>
        </dl>

        {factors.length > 0 && (
          <ul className="flex flex-col gap-1.5 border-t pt-3">
            {shown.map((f) => {
              const positive = f.impact === "positive";
              const Icon = positive ? CircleCheckIcon : CircleMinusIcon;
              return (
                <li key={f.label} className="flex items-start gap-2 text-sm">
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
                  {!positive && !decided && (
                    <AskButton
                      question={factorQuestion(ctx.caseId, f)}
                      className="-my-0.5 ml-auto shrink-0"
                    >
                      Яагаад?
                    </AskButton>
                  )}
                </li>
              );
            })}
          </ul>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs text-muted-foreground">AI санал нь туслах мэдээлэл. Эцсийн шийдвэрийг та гаргана.</p>
          <div className="flex gap-1">
            {factors.length > TOP && (
              <Button size="sm" variant="ghost" onClick={() => setShowAll((v) => !v)} aria-expanded={showAll}>
                <ChevronDownIcon data-icon="inline-start" className={cn("transition-transform", showAll && "rotate-180")} />
                {showAll ? "Хураах" : `Бүгдийг харах (${factors.length})`}
              </Button>
            )}
            {!decided && (
              <Button size="sm" variant="ghost" onClick={evaluate}>
                <RefreshCwIcon data-icon="inline-start" />
                Дахин үнэлэх
              </Button>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

/** "AI: Батлах" chip for the case header; jumps to the card. */
export function AssessmentBadge() {
  const ctx = useCaseContext();
  const a = ctx?.assessment;
  if (!a) return null;
  return (
    <button
      type="button"
      className="rounded-md focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      title="AI дүгнэлт рүү очих"
      onClick={() =>
        document.getElementById(ASSESSMENT_ANCHOR)?.scrollIntoView({ behavior: "smooth", block: "start" })
      }
    >
      <StatusPill tone={DECISION_TONE[a.recommendation]}>AI: {DECISIONS[a.recommendation]}</StatusPill>
    </button>
  );
}
