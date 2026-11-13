"use client";

import { defineComponent } from "@openuidev/react-lang";
import { SearchIcon, UserSearchIcon } from "lucide-react";
import { useState } from "react";
import { z } from "zod/v4";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { lookupByRegister } from "@/lib/los/api";
import {
  APPLICATION_COLUMNS as COL,
  LOAN_TYPES,
  REGISTER_HINT,
  REGISTER_RE,
  STATUSES,
  formatDate,
  formatMNT,
  type ApplicantLookup,
} from "@/lib/los/domain";
import { ApplicantDetails } from "./ApplicantCard";
import { ApplicationList, CaseIdLink, EvaluateButton } from "./rows";
import { Badge, Panel, PanelHeader } from "./ui";

function LoanLookupView({ title }: { title?: string }) {
  const [registerNo, setRegisterNo] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ApplicantLookup | null>(null);

  // The register number goes straight to the LOS API; the model only ever sees application ids.
  const search = async (e: React.FormEvent) => {
    e.preventDefault();
    const value = registerNo.trim();
    if (!REGISTER_RE.test(value)) {
      setError(REGISTER_HINT);
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    const res = await lookupByRegister(value);
    setLoading(false);
    if (res.ok) setResult(res.data);
    else setError(res.error);
  };

  const a = result?.applicant;
  return (
    <Panel>
      <PanelHeader
        icon={UserSearchIcon}
        title={title ?? "Регистрээр зээл хайх"}
        subtitle="Регистрийн дугаар зөвхөн системд илгээгдэнэ, туслахад дамжихгүй."
      />
      <form onSubmit={search} className="flex gap-2">
        <Input
          aria-label="Регистрийн дугаар"
          aria-invalid={error ? true : undefined}
          placeholder="УБ12345678"
          autoComplete="off"
          className="h-9 flex-1"
          value={registerNo}
          onChange={(e) => {
            setRegisterNo(e.target.value.toUpperCase());
            setError(null);
          }}
        />
        <Button type="submit" size="lg" disabled={loading || !registerNo.trim()}>
          <SearchIcon data-icon="inline-start" />
          {loading ? "Хайж байна…" : "Хайх"}
        </Button>
      </form>
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      {a && result && (
        <>
          <Separator />
          <ApplicantDetails
            fullName={a.full_name}
            registerMasked={a.register_masked}
            phone={a.phone}
            employmentType={a.employment_type}
            monthlyIncome={a.monthly_income}
            customerSince={a.customer_since}
            activeLoans={a.active_loans}
            overdueLoans={a.overdue_loans}
          />
          <div className="flex flex-col gap-1">
            <h4 className="text-sm font-semibold">Зээлийн хүсэлтүүд ({result.applications.length})</h4>
            <p className="text-xs text-muted-foreground">Дугаар дээр дарж кейсийг нээнэ</p>
          </div>
          <ApplicationList
            className="@md:hidden"
            items={result.applications.map((r) => ({
              id: r.id,
              title: LOAN_TYPES[r.loan_type]?.label ?? r.loan_type,
              meta: `${formatMNT(r.amount)} · ${r.term_months} сар · ${formatDate(r.submitted_at)}`,
              status: <Badge tone={STATUSES[r.status].tone}>{STATUSES[r.status].label}</Badge>,
            }))}
          />
          <div className="hidden @md:block">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{COL.id}</TableHead>
                  <TableHead>{COL.loanType}</TableHead>
                  <TableHead className="text-right">{COL.amount}</TableHead>
                  <TableHead className="hidden @lg:table-cell text-right">{COL.term}</TableHead>
                  <TableHead className="hidden @lg:table-cell">{COL.submittedAt}</TableHead>
                  <TableHead>{COL.status}</TableHead>
                  <TableHead>
                    <span className="sr-only">Үйлдэл</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {result.applications.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell>
                      <CaseIdLink id={r.id} />
                    </TableCell>
                    <TableCell>{LOAN_TYPES[r.loan_type]?.label ?? r.loan_type}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatMNT(r.amount)}</TableCell>
                    <TableCell className="hidden @lg:table-cell text-right tabular-nums">{r.term_months} сар</TableCell>
                    <TableCell className="hidden @lg:table-cell tabular-nums text-muted-foreground">
                      {formatDate(r.submitted_at)}
                    </TableCell>
                    <TableCell>
                      <Badge tone={STATUSES[r.status].tone}>{STATUSES[r.status].label}</Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      <EvaluateButton id={r.id} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </>
      )}
    </Panel>
  );
}

export const LoanLookup = defineComponent({
  name: "LoanLookup",
  description:
    "Search box where the loan officer types a register number to see that applicant's profile and loan applications. The lookup goes directly to the LOS API, not to you. Never pass or ask for a register number. Each application's number opens its case workspace; its \"Үнэлэх\" button asks you to evaluate it.",
  props: z.object({
    title: z.string().optional(),
  }),
  component: ({ props }) => <LoanLookupView title={props.title} />,
});
