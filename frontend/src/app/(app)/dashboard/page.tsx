import Link from "next/link";
import { Suspense } from "react";
import {
  BanknoteIcon,
  ClipboardCheckIcon,
  InboxIcon,
  SparklesIcon,
  TrendingDownIcon,
} from "lucide-react";
import { PortfolioChart, type PortfolioSeries } from "@/components/dashboard/PortfolioChart";
import { TopBar } from "@/components/layout/TopBar";
import { StatusBadge } from "@/components/cases/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Delta, StatCard } from "@/components/ui/stat-card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { APPLICATION_COLUMNS as COL, LOAN_TYPES, formatDate, formatMNT, type Portfolio } from "@/lib/los/domain";
import { getPortfolio, listApplications } from "@/lib/los/server-api";

/** Sum of in-review amounts over at most this many rows (the API's page cap). */
const SUM_LIMIT = 500;

const toSeries = (p: Portfolio): PortfolioSeries => ({
  months: p.months,
  disbursedMln: p.disbursed_mln,
  counts: p.counts,
  nplPct: p.npl_pct,
});

/** Month-over-month change for the KPI context; nothing when there's no earlier month to compare. */
function change(series: number[], kind: "pct" | "pp") {
  const [prev, cur] = series.slice(-2);
  if (series.length < 2 || (kind === "pct" && prev === 0)) return null;
  return kind === "pct" ? ((cur - prev) / prev) * 100 : cur - prev;
}

async function Overview() {
  const [newApps, newThisWeek, inReview, recent, portfolio] = await Promise.all([
    listApplications({ status: ["new"], limit: 1 }),
    listApplications({ status: ["new"], week: "current", limit: 1 }),
    listApplications({ status: ["in_review"], limit: SUM_LIMIT }),
    listApplications({ limit: 6 }),
    getPortfolio(6),
  ]);
  const inReviewMln = inReview.items.reduce((s, a) => s + a.amount, 0) / 1e6;
  const last = portfolio.months.length - 1;
  const disbursedDelta = change(portfolio.disbursed_mln, "pct");
  const nplDelta = change(portfolio.npl_pct, "pp");
  const stats = [
    {
      icon: InboxIcon,
      label: "Шинэ хүсэлт",
      value: newApps.total,
      context: <>Энэ долоо хоногт <b>{newThisWeek.total}</b> ирсэн</>,
    },
    {
      icon: ClipboardCheckIcon,
      label: "Хянаж буй",
      value: inReview.total,
      context: <>Нийт <b>{inReviewMln.toLocaleString("mn-MN")} сая₮</b> дүнтэй</>,
    },
    {
      icon: BanknoteIcon,
      label: last >= 0 ? `Олголт · ${portfolio.months[last]}` : "Олголт",
      value: (
        <>
          {last >= 0 ? portfolio.disbursed_mln[last].toLocaleString("mn-MN") : "—"}
          <span className="ml-1 text-base font-medium text-muted-foreground">сая₮</span>
        </>
      ),
      context: disbursedDelta != null && <>Өмнөх сараас <Delta value={disbursedDelta} goodWhen="up" /></>,
    },
    {
      icon: TrendingDownIcon,
      label: "NPL",
      value: last >= 0 ? `${portfolio.npl_pct[last]}%` : "—",
      context: nplDelta != null && <>Өмнөх сараас <Delta value={nplDelta} unit=" пп" goodWhen="down" /></>,
    },
  ];

  return (
    <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map((s) => (
          <StatCard key={s.label} {...s} />
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Сүүлийн хүсэлтүүд</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{COL.id}</TableHead>
                <TableHead>{COL.applicant}</TableHead>
                <TableHead>{COL.loanType}</TableHead>
                <TableHead className="text-right">{COL.amount}</TableHead>
                <TableHead>{COL.submittedAt}</TableHead>
                <TableHead>{COL.status}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {recent.items.map((a) => (
                <TableRow key={a.id}>
                  <TableCell className="tabular-nums">{a.id}</TableCell>
                  <TableCell>
                    <Link href={`/cases/${a.id}`} className="font-medium hover:underline">
                      {a.applicant}
                    </Link>
                  </TableCell>
                  <TableCell>{LOAN_TYPES[a.loan_type].label}</TableCell>
                  <TableCell className="text-right tabular-nums">{formatMNT(a.amount)}</TableCell>
                  <TableCell className="tabular-nums">{formatDate(a.submitted_at)}</TableCell>
                  <TableCell>
                    <StatusBadge status={a.status} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <PortfolioChart data={toSeries(portfolio)} />
    </>
  );
}

/** The API failed: say so in place of the numbers instead of crashing the page. */
async function OverviewOrError() {
  try {
    return await Overview();
  } catch {
    return (
      <Alert variant="destructive">
        <AlertDescription>Тоймын өгөгдлийг татаж чадсангүй. Сервертэй холбогдох боломжгүй байна.</AlertDescription>
      </Alert>
    );
  }
}

function OverviewSkeleton() {
  const bone = "rounded-xl bg-card ring-1 ring-foreground/10";
  return (
    <div role="status" aria-busy="true" className="flex flex-col gap-4 motion-safe:animate-pulse">
      <span className="sr-only">Тойм ачаалж байна…</span>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <div key={i} className={`h-[122px] ${bone}`} />
        ))}
      </div>
      <div className={`h-80 ${bone}`} />
      <div className={`h-96 ${bone}`} />
    </div>
  );
}

export default function DashboardPage() {
  return (
    <div className="flex h-full flex-col bg-surface">
      <TopBar
        crumbs={[{ label: "Dashboard" }]}
        actions={
          <Button asChild size="sm">
            <Link href="/ai">
              <SparklesIcon data-icon="inline-start" />
              AI туслах
            </Link>
          </Button>
        }
      />

      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-5xl flex-col gap-4 px-4 py-6">
          <div>
            <h1 className="text-xl font-semibold tracking-tight">Зээлийн тойм</h1>
            <p className="text-sm text-muted-foreground">Зээлийн хүсэлт, багцын тойм (demo дата)</p>
          </div>
          <Suspense fallback={<OverviewSkeleton />}>
            <OverviewOrError />
          </Suspense>
        </div>
      </main>
    </div>
  );
}
