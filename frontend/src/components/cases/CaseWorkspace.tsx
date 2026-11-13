"use client";

import { useCallback, useState, useSyncExternalStore } from "react";
import { AlertTriangleIcon, BanknoteIcon, CalendarClockIcon, GavelIcon, SparklesIcon, WalletIcon } from "lucide-react";
import { TopBar } from "@/components/layout/TopBar";
import { Chat } from "@/components/chat/Chat";
import { Button } from "@/components/ui/button";
import { StatCard } from "@/components/ui/stat-card";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { LOAN_TYPES, formatMNT, type ApplicationDetail, type Status } from "@/lib/los/domain";
import { AlertCounts, AlertStrip } from "./AlertStrip";
import { ApplicantSection } from "./ApplicantSection";
import { AssessmentBadge, AssessmentCard, evaluateQuestion } from "./AssessmentCard";
import { CaseProvider, useCaseContext } from "./case-context";
import { DocumentViewer } from "./DocumentViewer";
import { CaseBodySkeleton } from "./CaseSkeleton";
import { ProgressCard, isDecided } from "./ProgressCard";
import { StatusBadge } from "./StatusBadge";

const LG = "(min-width: 1024px)";
const subscribe = (cb: () => void) => {
  const mq = window.matchMedia(LG);
  mq.addEventListener("change", cb);
  return () => mq.removeEventListener("change", cb);
};
/** Renders exactly one Chat instance: docked on large screens, in a sheet otherwise. */
function useIsLarge() {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(LG).matches,
    () => true,
  );
}

const DECIDED: Status[] = ["approved", "rejected"];

/** Primary case action: asks the sidecar for an evaluation that ends in a decision proposal. */
function DecisionAction({ app }: { app: ApplicationDetail }) {
  const ctx = useCaseContext();
  // The live step wins: a decision recorded in the chat locks the button without a reload.
  const decided = ctx?.progress ? isDecided(ctx.progress) : DECIDED.includes(app.status);
  return (
    <Button
      size="sm"
      disabled={decided || !ctx}
      title={decided ? "Энэ хүсэлтэд шийдвэр гарсан" : undefined}
      onClick={() => ctx?.ask(evaluateQuestion(app.id))}
    >
      <GavelIcon data-icon="inline-start" />
      {decided ? "Шийдвэр гарсан" : "Шийдвэр гаргах"}
    </Button>
  );
}

/** The centre column once the case's records are in; its skeleton until then (first visit only). */
function WhenReady({ children }: { children: React.ReactNode }) {
  const ctx = useCaseContext();
  if (ctx && !ctx.ready)
    return (
      <div role="status" aria-busy="true" className="motion-safe:animate-pulse">
        <span className="sr-only">Кейс ачаалж байна…</span>
        <CaseBodySkeleton />
      </div>
    );
  return children;
}

/** Center pane (case context) + right pane (sidecar chat scoped to this case). */
export function CaseWorkspace({ app }: { app: ApplicationDetail }) {
  const isLarge = useIsLarge();
  const [chatOpen, setChatOpen] = useState(false);
  // "Чатаар асуух" on a small screen opens the chat sheet; the docked chat is already visible.
  const openChat = useCallback(() => setChatOpen(true), []);
  const chat = <Chat key={app.id} caseId={app.id} variant="sidecar" />;

  const loanType = LOAN_TYPES[app.loan_type];
  const kpis = [
    {
      icon: BanknoteIcon,
      label: "Хүссэн дүн",
      value: formatMNT(app.amount),
      context: (
        <>
          <b>{loanType.label}</b> зээл
        </>
      ),
    },
    {
      icon: CalendarClockIcon,
      label: "Хугацаа",
      value: `${app.term_months} сар`,
      context: (
        <>
          Дээд хязгаар <b>{loanType.maxTerm} сар</b>
        </>
      ),
    },
    {
      icon: WalletIcon,
      label: "Сарын орлого",
      value: formatMNT(app.monthly_income),
      context: (
        <>
          Хүссэн дүн орлогын{" "}
          <b>
            {(app.amount / app.monthly_income).toLocaleString("mn-MN", {
              maximumFractionDigits: 1,
            })}
            ×
          </b>
        </>
      ),
    },
    {
      icon: AlertTriangleIcon,
      label: "Хугацаа хэтэрсэн",
      value: app.overdue_loans,
      tone: app.overdue_loans > 0 ? ("danger" as const) : undefined,
      context: (
        <>
          Идэвхтэй зээл <b>{app.active_loans}</b>
        </>
      ),
    },
  ];
  return (
    <CaseProvider key={app.id} caseId={app.id} declaredIncome={app.monthly_income} onAsk={isLarge ? undefined : openChat}>
      <div className="flex h-full min-w-0">
        <div className="flex min-w-0 flex-1 flex-col bg-surface">
          <TopBar
            crumbs={[
              { label: "Кейсүүд", href: "/cases" },
              {
                label: (
                  <>
                    <span className="tabular-nums">#{app.id}</span> · {app.applicant}
                  </>
                ),
              },
            ]}
            meta={
              <>
                <StatusBadge status={app.status} />
                <AssessmentBadge />
                <AlertCounts />
              </>
            }
            actions={
              <>
                {!isLarge && (
                  <Sheet open={chatOpen} onOpenChange={setChatOpen}>
                    <SheetTrigger asChild>
                      <Button size="sm" variant="outline">
                        <SparklesIcon data-icon="inline-start" />
                        AI туслах
                      </Button>
                    </SheetTrigger>
                    <SheetContent className="w-full gap-0 p-0 sm:max-w-md" showCloseButton={false}>
                      <SheetTitle className="sr-only">AI туслах · #{app.id}</SheetTitle>
                      {chat}
                    </SheetContent>
                  </Sheet>
                )}
                <DecisionAction app={app} />
              </>
            }
          />

          <main className="flex-1 overflow-y-auto">
            <WhenReady>
              <div className="mx-auto flex max-w-4xl flex-col gap-4 px-4 py-6">
                <ProgressCard />
                <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
                  {kpis.map((k) => (
                    <StatCard key={k.label} size="sm" {...k} />
                  ))}
                </div>

                <AssessmentCard />
                <AlertStrip />
                <ApplicantSection app={app} />
                <DocumentViewer />

              </div>
            </WhenReady>
          </main>
        </div>

        {isLarge && <aside className="flex w-[420px] shrink-0 flex-col border-l bg-background">{chat}</aside>}
      </div>
    </CaseProvider>
  );
}
