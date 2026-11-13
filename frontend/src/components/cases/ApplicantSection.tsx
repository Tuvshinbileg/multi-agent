"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AlertTriangleIcon, CircleCheckIcon, DownloadIcon, RefreshCwIcon, UserIcon } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { fetchCaseInfo } from "@/lib/los/api";
import { incomeChecks, incomeQuestion, sourceQuestions } from "@/lib/los/case-questions";
import {
  APPLICANT_TABS,
  EMPLOYMENT_TYPES,
  INFO_SOURCES,
  LOAN_TYPES,
  formatDate,
  formatMNT,
  type ApplicantTab,
  type ApplicationDetail,
  type InfoFetchResult,
  type InfoSource,
} from "@/lib/los/domain";
import { InfoResultBody } from "@/lib/openui/components/InfoFetch";
import { cn } from "@/lib/utils";
import { AskButton, AskRow } from "./AskButton";
import { useCaseContext } from "./case-context";
import { StatusBadge } from "./StatusBadge";

const ANCHOR = "applicant";
const isTab = (v: string | null): v is ApplicantTab => v != null && v in APPLICANT_TABS;

/**
 * Opens a tab of the Зээлдэгч card and scrolls to it (alerts, "ЗМС харах").
 * The tab lives in the URL (?tab=) so a shared link or a reload lands on the same view.
 */
export function openApplicantTab(tab: ApplicantTab) {
  selectTab(tab);
  // Let the tab render before measuring where to scroll.
  requestAnimationFrame(() =>
    document.getElementById(ANCHOR)?.scrollIntoView({ behavior: "smooth", block: "start" }),
  );
}

/** Replace, not push: switching tabs shouldn't fill the back button. */
function selectTab(tab: ApplicantTab) {
  const params = new URLSearchParams(window.location.search);
  params.set("tab", tab);
  window.history.replaceState(null, "", `?${params}`);
}

/**
 * Declared income against what the statement and ХУР show. Above the tabs on purpose: the officer
 * compares these three, and tabs would make that a back-and-forth. A gap offers to ask the AI why.
 */
function IncomeCheck() {
  const ctx = useCaseContext()!;
  const declared = ctx.declaredIncome;
  const khur = ctx.applicant?.info.khur;
  const checks = incomeChecks(declared, ctx.statements, ctx.applicant?.info ?? {});
  const missing = {
    statement: { text: ctx.statements.length ? "цалин илрээгүй" : "хуулга алга" },
    khur: { text: khur ? "НДШ-гүй" : "татаагүй", open: khur ? undefined : () => openApplicantTab("khur") },
  };
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 rounded-lg bg-muted/50 px-3 py-2 text-sm tabular-nums">
      <span>
        <span className="text-muted-foreground">Мэдүүлсэн орлого </span>
        <b>{formatMNT(declared)}</b>
      </span>
      {checks.map((it) => {
        const m = missing[it.key];
        if (it.value == null)
          return (
            <span key={it.key} className="text-muted-foreground">
              {it.label}:{" "}
              {"open" in m && m.open ? (
                <button type="button" onClick={m.open} className="underline underline-offset-2 hover:text-foreground">
                  {m.text}
                </button>
              ) : (
                m.text
              )}
            </span>
          );
        const Icon = it.short ? AlertTriangleIcon : CircleCheckIcon;
        return (
          <span key={it.key} className="flex items-center gap-1">
            <span className="text-muted-foreground">{it.label}</span>
            <b>{formatMNT(it.value)}</b>
            <Icon
              aria-label={it.short ? "Мэдүүлснээс бага" : "Таарч байна"}
              className={cn("size-3.5", it.short ? "text-amber-600" : "text-emerald-600 dark:text-emerald-400")}
            />
          </span>
        );
      })}
      {checks.some((x) => x.short) && (
        <AskButton question={incomeQuestion(ctx.caseId)} className="ml-auto">
          Зөрүүг асуух
        </AskButton>
      )}
    </div>
  );
}

function Profile({ app }: { app: ApplicationDetail }) {
  // Amount, term, income, loan type and active loans are already in the KPI row above.
  const rows = [
    ["Регистр", app.register_masked],
    ["Утас", app.phone],
    ["Ажил эрхлэлт", EMPLOYMENT_TYPES[app.employment_type]],
    ["Харилцагч болсон", formatDate(app.customer_since)],
    ["Хүсэлт илгээсэн", formatDate(app.submitted_at)],
  ];
  return (
    <dl className="flex flex-col">
      {rows.map(([label, value], i) => (
        <div key={label}>
          {i > 0 && <Separator />}
          <div className="flex justify-between gap-4 py-2">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="text-right tabular-nums">{value}</dd>
          </div>
        </div>
      ))}
    </dl>
  );
}

function History() {
  const history = useCaseContext()!.applicant?.history ?? [];
  if (history.length === 0)
    return <p className="py-2 text-sm text-muted-foreground">Энэ зээлдэгчээс өмнө ирсэн хүсэлт алга.</p>;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Хүсэлт</TableHead>
          <TableHead>Төрөл</TableHead>
          <TableHead className="text-right">Дүн</TableHead>
          <TableHead className="text-right">Хугацаа</TableHead>
          <TableHead>Төлөв</TableHead>
          <TableHead>Огноо</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {history.map((h) => (
          <TableRow key={h.id}>
            <TableCell>
              <Link href={`/cases/${h.id}`} className="font-medium tabular-nums underline-offset-2 hover:underline">
                #{h.id}
              </Link>
            </TableCell>
            <TableCell>{LOAN_TYPES[h.loan_type].label}</TableCell>
            <TableCell className="text-right tabular-nums">{formatMNT(h.amount)}</TableCell>
            <TableCell className="text-right tabular-nums">{h.term_months} сар</TableCell>
            <TableCell>
              <StatusBadge status={h.status} />
            </TableCell>
            <TableCell className="tabular-nums">{formatDate(h.submitted_at)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

/** One external source: the saved pull, or a button to pull it for this applicant. */
function SourcePanel({ source }: { source: InfoSource }) {
  const ctx = useCaseContext()!;
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const result = ctx.applicant?.info[source];
  const label = INFO_SOURCES[source].label;

  const pull = async () => {
    setLoading(true);
    setError(null);
    const res = await fetchCaseInfo(ctx.caseId, source);
    setLoading(false);
    if (res.ok) ctx.setInfo(res.data);
    else setError(res.error);
  };

  return (
    <div className="@container flex flex-col gap-3">
      {result ? (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
          <span>
            {INFO_SOURCES[source].description} · {result.fetched_at}
          </span>
          <Button size="xs" variant="ghost" onClick={pull} disabled={loading}>
            <RefreshCwIcon data-icon="inline-start" className={cn(loading && "animate-spin")} />
            {loading ? "Татаж байна…" : "Дахин татах"}
          </Button>
        </div>
      ) : (
        <div className="flex flex-col items-start gap-3 py-2 text-sm text-muted-foreground">
          <p>
            {INFO_SOURCES[source].description}-с энэ зээлдэгчийн мэдээллийг татаагүй байна. Регистрийг кейсээс авна.
          </p>
          <Button size="sm" variant="outline" onClick={pull} disabled={loading}>
            <DownloadIcon data-icon="inline-start" />
            {loading ? "Татаж байна…" : `${label}-ээс татах`}
          </Button>
        </div>
      )}
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      {result && <AskRow questions={sourceQuestions(ctx.caseId, source, result)} />}
      {result && <InfoResultBody result={result} />}
    </div>
  );
}

/** The worst tone a pull's summary carries, shown as a dot on its tab so a closed tab still signals. */
function signal(result: InfoFetchResult | undefined) {
  const tones = result?.summary.map((s) => s.tone) ?? [];
  return tones.includes("danger") ? "bg-red-500" : tones.includes("warning") ? "bg-amber-500" : null;
}

/** Everything about the borrower beyond the application, one view at a time. */
export function ApplicantSection({ app }: { app: ApplicationDetail }) {
  const ctx = useCaseContext();
  const param = useSearchParams().get("tab");
  const tab: ApplicantTab = isTab(param) ? param : "profile";
  if (!ctx) return null;
  const info = ctx.applicant?.info ?? {};
  const historyCount = ctx.applicant?.history.length ?? 0;

  const triggers: { value: ApplicantTab; extra?: React.ReactNode }[] = [
    { value: "profile" },
    {
      value: "history",
      extra: historyCount > 0 && <span className="text-xs text-muted-foreground tabular-nums">{historyCount}</span>,
    },
    { value: "zms", extra: signal(info.zms) },
    { value: "khur", extra: signal(info.khur) },
  ];

  return (
    <Card id={ANCHOR} className="scroll-mt-4">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <UserIcon className="size-4 text-muted-foreground" />
          Зээлдэгч
        </CardTitle>
        <CardDescription>{app.applicant}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <IncomeCheck />
        <Tabs value={tab} onValueChange={(v) => selectTab(v as ApplicantTab)}>
          <div className="-mx-1 overflow-x-auto px-1">
            <TabsList>
              {triggers.map(({ value, extra }) => (
                <TabsTrigger key={value} value={value} className="gap-1.5">
                  {APPLICANT_TABS[value]}
                  {typeof extra === "string" ? (
                    <span aria-label="Анхаарах мэдээлэлтэй" className={cn("size-1.5 rounded-full", extra)} />
                  ) : (
                    extra
                  )}
                </TabsTrigger>
              ))}
            </TabsList>
          </div>
          <TabsContent value="profile">
            <Profile app={app} />
          </TabsContent>
          <TabsContent value="history">
            <History />
          </TabsContent>
          <TabsContent value="zms">
            <SourcePanel source="zms" />
          </TabsContent>
          <TabsContent value="khur">
            <SourcePanel source="khur" />
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  );
}
