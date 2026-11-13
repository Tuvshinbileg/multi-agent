"use client";

import { defineComponent, useIsStreaming, useTriggerAction } from "@openuidev/react-lang";
import { FileSpreadsheetIcon, FileTextIcon, PlayIcon, UploadIcon, XIcon } from "lucide-react";
import { useId, useRef, useState } from "react";
import { z } from "zod/v4";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { analyzeStatement } from "@/lib/los/api";
import {
  BANKS,
  BANK_CODES,
  STATEMENT_MAX_MB,
  formatMNT,
  statementAlerts,
  type Bank,
  type StatementAnalysis,
} from "@/lib/los/domain";
import { ATTACH_STATEMENT, RAISE_ALERTS } from "@/lib/los/actions";
import { useCaseContext } from "@/components/cases/case-context";
import { cn } from "@/lib/utils";
import { AdviceButton } from "./AdviceButton";
import { BalanceChart, CategoryBars, ChartCard, CompositionBar, MonthlyFlowChart } from "./charts";
import { Badge, KeyValue, Panel, PanelHeader } from "./ui";

function formatSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function isPdf(file: File) {
  return file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
}

function BankStatementUploadView({ applicationId, bank: initialBank }: { applicationId?: number; bank?: Bank }) {
  const trigger = useTriggerAction();
  const caseCtx = useCaseContext();
  const isStreaming = useIsStreaming();
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [bank, setBank] = useState<Bank | "">(initialBank ?? "");
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<StatementAnalysis | null>(null);

  const pickFile = (f: File | undefined) => {
    if (!f) return;
    setResult(null);
    if (!isPdf(f)) return setError("Зөвхөн PDF файл оруулна уу.");
    if (f.size > STATEMENT_MAX_MB * 1024 * 1024)
      return setError(`Файлын хэмжээ ${STATEMENT_MAX_MB}MB-аас ихгүй байна.`);
    setError(null);
    setFile(f);
  };

  const clearFile = () => {
    setFile(null);
    setResult(null);
    if (inputRef.current) inputRef.current.value = "";
  };

  // The PDF goes straight to the LOS API; the model only gets the aggregates if the officer sends them.
  const analyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bank || !file) return;
    setLoading(true);
    setError(null);
    setResult(null);
    // Inside a case the statement belongs to it even when the model didn't name the application,
    // so the API keeps it on the case (it survives a reload).
    const res = await analyzeStatement({ bank, file, application_id: applicationId ?? caseCtx?.caseId });
    setLoading(false);
    if (!res.ok) return setError(res.error);
    setResult(res.data);
    // The statement opens in the case's document viewer, and warning/danger flags become case alerts
    // pointing at their lines. Nothing here goes to the model.
    const r = res.data;
    trigger("Хуулга нээх", undefined, { type: ATTACH_STATEMENT, params: { analysis: r } });
    const alerts = statementAlerts(r);
    if (alerts.length) trigger("Анхааруулга нэмэх", undefined, { type: RAISE_ALERTS, params: { alerts } });
  };

  const sendToAssistant = (r: StatementAnalysis) => {
    const parts = [
      `Дансны хуулгын шинжилгээ дууссан${applicationId ? ` (хүсэлт #${applicationId})` : ""}`,
      `${BANKS[r.bank]}, ${r.period_from} – ${r.period_to}`,
      `дундаж орлого ${formatMNT(r.avg_inflow)}`,
      `дундаж зарлага ${formatMNT(r.avg_outflow)}`,
      r.salary ? `цалин ${formatMNT(r.salary.amount)}` : "тогтмол цалин илрээгүй",
      `бусад зээлийн төлөлт ${formatMNT(r.loan_payments)}/сар`,
    ];
    trigger(parts.join(", "));
  };

  return (
    <Panel>
      <PanelHeader
        icon={FileSpreadsheetIcon}
        title="Дансны хуулгын шинжилгээ"
        subtitle={`${applicationId ? `Хүсэлт #${applicationId} · ` : ""}Банкаа сонгоод хуулгын PDF-ээ оруулна уу. Файл туслахад дамжихгүй.`}
      />
      <form onSubmit={analyze} className="flex flex-col gap-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${inputId}-bank`}>Банк</Label>
          <Select value={bank} onValueChange={(v) => setBank(v as Bank)} disabled={loading}>
            <SelectTrigger id={`${inputId}-bank`} className="w-full">
              <SelectValue placeholder="Банк сонгох…" />
            </SelectTrigger>
            <SelectContent>
              {BANK_CODES.map((code) => (
                <SelectItem key={code} value={code}>
                  {BANKS[code]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor={inputId}>Дансны хуулга (PDF)</Label>
          <input
            ref={inputRef}
            id={inputId}
            type="file"
            accept="application/pdf,.pdf"
            className="sr-only"
            disabled={loading}
            onChange={(e) => pickFile(e.target.files?.[0])}
          />
          {file ? (
            <div className="flex items-center gap-3 rounded-lg border bg-background px-3 py-2.5">
              <FileTextIcon className="size-5 shrink-0 text-red-600" />
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="truncate text-sm font-medium">{file.name}</span>
                <span className="text-xs text-muted-foreground">{formatSize(file.size)}</span>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                onClick={clearFile}
                disabled={loading}
                aria-label="Файл хасах"
              >
                <XIcon />
              </Button>
            </div>
          ) : (
            <label
              htmlFor={inputId}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                pickFile(e.dataTransfer.files?.[0]);
              }}
              className={cn(
                "flex cursor-pointer flex-col items-center gap-1 rounded-lg border-2 border-dashed px-4 py-6 text-center transition-colors",
                dragging ? "border-blue-500 bg-blue-500/10" : "hover:border-blue-500/50 hover:bg-blue-500/5",
              )}
            >
              <UploadIcon className="size-5 text-muted-foreground" />
              <span className="text-sm font-medium">PDF файлаа энд чирж оруулах эсвэл дарж сонгох</span>
              <span className="text-xs text-muted-foreground">
                Сүүлийн 6 сарын хуулга · {STATEMENT_MAX_MB}MB хүртэл
              </span>
            </label>
          )}
        </div>

        {loading && (
          <div className="flex flex-col gap-1.5">
            <span className="text-xs text-muted-foreground">Хуулгыг уншиж, гүйлгээг ангилж байна…</span>
            <Progress value={66} className="h-1.5 animate-pulse" />
          </div>
        )}
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}
        {!result && (
          <Button type="submit" size="lg" disabled={!bank || !file || loading} className="self-start">
            <PlayIcon data-icon="inline-start" />
            {loading ? "Шинжилж байна…" : "Шинжилгээ эхлүүлэх"}
          </Button>
        )}
      </form>

      {result && (
        <>
          <Separator />
          <StatementResult result={result} />
          <div className="flex flex-wrap items-start gap-2">
            <AdviceButton
              key={result.id}
              params={{
                title: `Дансны хуулга · ${BANKS[result.bank]}`,
                request: {
                  kind: "statement",
                  application_id: applicationId,
                  // The analysis has no name or register number; drop the upload's own fields and the
                  // transaction lines (descriptions name counterparties), so only aggregates reach the model.
                  data: {
                    ...result,
                    id: undefined,
                    file_name: undefined,
                    transactions: undefined,
                    flags: result.flags.map(({ label, tone }) => ({ label, tone })),
                  },
                },
              }}
            />
            <Button size="lg" variant="outline" disabled={isStreaming} onClick={() => sendToAssistant(result)}>
              Үнэлгээнд ашиглах
            </Button>
            <Button size="lg" variant="ghost" onClick={clearFile}>
              Өөр хуулга оруулах
            </Button>
          </div>
        </>
      )}
    </Panel>
  );
}

function StatementResult({ result: r }: { result: StatementAnalysis }) {
  return (
    <>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h4 className="text-sm font-semibold">Шинжилгээний үр дүн</h4>
        <span className="text-xs text-muted-foreground">
          {BANKS[r.bank]} · {r.period_from} – {r.period_to}
        </span>
      </div>
      <dl className="grid grid-cols-2 gap-3 @lg:grid-cols-3">
        <KeyValue label="Сарын дундаж орлого" value={formatMNT(r.avg_inflow)} />
        <KeyValue label="Сарын дундаж зарлага" value={formatMNT(r.avg_outflow)} />
        <KeyValue label="Дундаж үлдэгдэл" value={formatMNT(r.avg_balance)} />
        <KeyValue
          label="Цалин"
          value={r.salary ? `${formatMNT(r.salary.amount)} · ${r.salary.employer}` : "Илрээгүй"}
        />
        <KeyValue label="Бусад зээлийн төлөлт" value={`${formatMNT(r.loan_payments)}/сар`} />
        <KeyValue label="Шинжилсэн гүйлгээ" value={`${r.transaction_count.toLocaleString("en-US")} гүйлгээ`} />
      </dl>
      {r.flags.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {r.flags.map((f) => (
            <Badge key={f.label} tone={f.tone}>
              {f.label}
            </Badge>
          ))}
        </div>
      )}
      <ChartCard
        title="Сар бүрийн орлого ба зарлага"
        subtitle="Дансанд орсон ба гарсан гүйлгээний нийлбэр"
        table={{
          columns: ["Сар", "Орлого", "Зарлага", "Цэвэр"],
          rows: r.monthly.map((m) => [
            m.month,
            formatMNT(m.inflow),
            formatMNT(m.outflow),
            formatMNT(m.inflow - m.outflow),
          ]),
        }}
      >
        <MonthlyFlowChart data={r.monthly} />
      </ChartCard>
      <ChartCard
        title="Дансны үлдэгдэл"
        subtitle="Долоо хоног бүрийн эцсийн үлдэгдэл"
        table={{
          columns: ["Долоо хоног", "Үлдэгдэл"],
          rows: r.balance_trend.map((b) => [b.date, formatMNT(b.balance)]),
        }}
      >
        <BalanceChart data={r.balance_trend} />
      </ChartCard>
      <div className="grid grid-cols-1 gap-3 @xl:grid-cols-[3fr_2fr]">
        <ChartCard title="Зарлагын ангилал" subtitle="Сарын дундаж, гүйлгээний утгаар ангилсан">
          <CategoryBars data={r.outflow_by_category} />
        </ChartCard>
        <ChartCard title="Орлогын эх үүсвэр" subtitle="Сарын дундаж">
          <CompositionBar data={r.inflow_by_source} />
        </ChartCard>
      </div>
      <details className="group text-sm">
        <summary className="cursor-pointer text-xs text-muted-foreground hover:text-foreground">
          Сар бүрийн дүнг хүснэгтээр харах
        </summary>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Сар</TableHead>
              <TableHead className="text-right">Орлого</TableHead>
              <TableHead className="text-right">Зарлага</TableHead>
              <TableHead className="text-right">Цэвэр</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {r.monthly.map((m) => {
              const net = m.inflow - m.outflow;
              return (
                <TableRow key={m.month}>
                  <TableCell className="tabular-nums">{m.month}</TableCell>
                  <TableCell className="text-right tabular-nums">{formatMNT(m.inflow)}</TableCell>
                  <TableCell className="text-right tabular-nums">{formatMNT(m.outflow)}</TableCell>
                  <TableCell
                    className={cn(
                      "text-right tabular-nums",
                      net < 0 ? "text-red-600 dark:text-red-400" : "text-green-700 dark:text-green-400",
                    )}
                  >
                    {formatMNT(net)}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </details>
    </>
  );
}

export const BankStatementUpload = defineComponent({
  name: "BankStatementUpload",
  description:
    "Bank statement analysis: the officer picks the bank and uploads the statement PDF, then starts the analysis (income, spending, salary, other loan repayments, risk flags). The file goes directly to the LOS API, not to you. Pass applicationId when the statement is for a specific application, and bank only if the user named it. If the officer clicks 'Үнэлгээнд ашиглах', the aggregates come back to you as a message.",
  props: z.object({
    applicationId: z.number().optional(),
    bank: z.enum(BANK_CODES).optional(),
  }),
  component: ({ props }) => <BankStatementUploadView applicationId={props.applicationId} bank={props.bank} />,
});
